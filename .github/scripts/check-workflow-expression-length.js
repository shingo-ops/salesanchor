#!/usr/bin/env node
/**
 * check-workflow-expression-length.js
 *
 * .github/workflows/*.yml (*.yaml) を走査し、`${{ }}` を含む `run:` ブロックの
 * 長さが GitHub の上限（式として解釈されるテンプレートの最大文字数）に
 * 近づいている・達していないかを検査する。
 *
 * 背景（2027-01-02 実測）: metrics-scrape-probe.yml を main に取り込んだ直後、
 * GitHub は次のエラーでワークフローの起動に失敗した。
 *   "failed to parse workflow: (Line: 52, Col: 14): Exceeded max expression length 21000"
 * 原因は、python を埋め込んだ run: | ブロック（22,784文字）の中の1行のコメントに
 * ${{ github.run_id }} が書かれていたこと。`${{ }}` を1つでも含む run: ブロックは
 * 「式（テンプレート）」として扱われ、21,000文字の上限の対象になる。
 * 含まない run: ブロックは対象外（実測: migration-test.yml は40,061文字でも正常動作）。
 *
 * 手元の `python3 -c "import yaml"` による検査は YAML としての妥当性しか見ておらず、
 * この上限には気づけなかった。本スクリプトはその穴を埋める。
 *
 * 使用方法:
 *   node .github/scripts/check-workflow-expression-length.js
 *
 * 依存は Node の標準モジュールのみ（fs・path）。外部パッケージは使わない。
 */

'use strict';

const fs = require('fs');
const path = require('path');

// GitHub が実際に返したエラー原文の数値（2027-01-02実測）。
// 業務上の閾値ではなく、GitHub Actions の仕様に由来する技術的な値。
// 出典: "failed to parse workflow: (Line: 52, Col: 14): Exceeded max expression length 21000"
const MAX_EXPRESSION_LENGTH = 21000;

// 上限に近づいたことを早めに知らせるための警告ライン。業務上の閾値ではなく、
// MAX_EXPRESSION_LENGTH に対する比率として決めた技術的な値（落とさない＝警告のみ）。
const WARN_RATIO = 0.8;

/**
 * 1ファイルの全行から `run: |`・`run: >`・`run: |-`・`run: >-` などの
 * ブロックスカラーの本文を取り出す。
 *
 * ブロックスカラーは「run:」のインデントより深い行が続く限り本文として扱う
 * （空行・コメント行は本文の終わりの判定に使わない＝空行はブロック内の空行の
 * 可能性があるため、後続の非空行のインデントで終端を判断する）。
 *
 * 戻り値: { startLine(1始まり), body(文字列), indent(run:の列数) } の配列
 */
function extractRunBlocks(lines) {
  const blocks = [];
  const runKeyRe = /^(\s*)run:\s*([|>][+-]?)\s*(?:#.*)?$/;

  for (let i = 0; i < lines.length; i++) {
    const m = lines[i].match(runKeyRe);
    if (!m) continue;

    const keyIndent = m[1].length;
    const startLine = i + 1; // 1始まり（run: の行）

    // 本文の各行のインデントを集め、最初に現れた非空行のインデントを
    // 「本文のインデント」として、それ未満の非空行が出たら終端とみなす。
    const bodyLinesRaw = [];
    let bodyIndent = null;
    let j = i + 1;
    for (; j < lines.length; j++) {
      const line = lines[j];
      if (line.trim() === '') {
        bodyLinesRaw.push({ line, blank: true });
        continue;
      }
      const lineIndent = line.match(/^(\s*)/)[1].length;
      if (lineIndent <= keyIndent) {
        // run: と同じか浅いインデント＝ブロックスカラーの終端
        break;
      }
      if (bodyIndent === null) {
        bodyIndent = lineIndent;
      }
      if (lineIndent < bodyIndent) {
        // 本文より浅い（が run: キーより深い）＝ここで終端
        break;
      }
      bodyLinesRaw.push({ line, blank: false, indent: lineIndent });
    }

    // 末尾の空行（ブロックの後の余白）は本文に含めない
    while (bodyLinesRaw.length > 0 && bodyLinesRaw[bodyLinesRaw.length - 1].blank) {
      bodyLinesRaw.pop();
    }

    const effectiveIndent = bodyIndent === null ? keyIndent + 2 : bodyIndent;
    const bodyText = bodyLinesRaw
      .map(entry => (entry.blank ? '' : entry.line.slice(effectiveIndent)))
      .join('\n');

    blocks.push({ startLine, body: bodyText, indent: effectiveIndent });
  }

  return blocks;
}

/** 本文中の ${{ ... }} の出現数を数える（ネストした {} が無い前提。GitHub Actions 式に妥当） */
function countExpressions(body) {
  const matches = body.match(/\$\{\{/g);
  return matches ? matches.length : 0;
}

function main() {
  // 既定は .github/workflows/ だが、試験（test-check-workflow-expression-length.js）から
  // 疑似ワークフローのディレクトリを指すための上書きを許す（コマンドライン第1引数）
  const workflowsDir = process.argv[2]
    ? path.resolve(process.argv[2])
    : path.join(__dirname, '..', 'workflows');

  if (!fs.existsSync(workflowsDir)) {
    console.error(`::error::ワークフローディレクトリが見つかりません: ${workflowsDir}`);
    process.exitCode = 1;
    return;
  }

  const files = fs
    .readdirSync(workflowsDir)
    .filter(name => name.endsWith('.yml') || name.endsWith('.yaml'))
    .sort();

  let totalRunBlocks = 0;
  let totalExprBlocks = 0;
  let errorCount = 0;
  let warnCount = 0;

  for (const name of files) {
    const filePath = path.join(workflowsDir, name);
    const content = fs.readFileSync(filePath, 'utf8');
    const lines = content.split('\n');

    const blocks = extractRunBlocks(lines);
    totalRunBlocks += blocks.length;

    for (const block of blocks) {
      const exprCount = countExpressions(block.body);
      if (exprCount === 0) {
        // ${{ }} を含まない run: ブロックは上限の対象外
        continue;
      }
      totalExprBlocks += 1;

      const len = block.body.length;
      const ratio = len / MAX_EXPRESSION_LENGTH;

      if (len >= MAX_EXPRESSION_LENGTH) {
        errorCount += 1;
        console.error(
          `::error file=${path.join('.github/workflows', name)},line=${block.startLine}::` +
            `${name}:${block.startLine} の run: ブロックが上限に達しています ` +
            `（長さ ${len} 文字 ／ 上限 ${MAX_EXPRESSION_LENGTH} 文字 ／ 式 ${exprCount} 個）。` +
            `GitHub が "Exceeded max expression length" で起動失敗します`
        );
      } else if (ratio >= WARN_RATIO) {
        warnCount += 1;
        console.warn(
          `::warning file=${path.join('.github/workflows', name)},line=${block.startLine}::` +
            `${name}:${block.startLine} の run: ブロックが上限の${Math.floor(ratio * 100)}%です ` +
            `（長さ ${len} 文字 ／ 上限 ${MAX_EXPRESSION_LENGTH} 文字 ／ 式 ${exprCount} 個）`
        );
      }
    }
  }

  if (totalRunBlocks === 0) {
    // 対象0件でも緑にしない。run: ブロックが1つも見つからない＝読み取りが壊れているとみなす
    console.error(
      '::error::run: ブロックが1つも見つかりませんでした。' +
        '検査の読み取りが壊れている（飾りの検査になっている）疑いがあるため失敗にします'
    );
    process.exitCode = 1;
    return;
  }

  console.log(
    `対象 ${files.length} 本・式を含む run: ブロック ${totalExprBlocks} 個・` +
      `エラー ${errorCount} 件・警告 ${warnCount} 件`
  );

  if (errorCount > 0) {
    process.exitCode = 1;
  }
}

if (require.main === module) {
  main();
}

module.exports = { extractRunBlocks, countExpressions, MAX_EXPRESSION_LENGTH, WARN_RATIO, main };
