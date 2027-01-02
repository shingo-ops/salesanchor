#!/usr/bin/env node
/**
 * check-run-block-python.js
 *
 * .github/workflows/*.yml (*.yaml) を走査し、run: ブロックの中で
 * python3 -c '…'（ダブルクォートの python3 -c "…" も同様）に渡している台本が、
 * 本番（GitHub Actions が実際に python に渡す形）と同じ形のまま
 * 構文として壊れていないかを検査する。
 *
 * 背景（2027-01-02 実測）: .github/workflows/loki-rules-apply.yml を使って
 * 本番反映を走らせたところ、確認の段が次のエラーで落ちた。
 *   File "<string>", line 2
 *     import json, sys
 *   IndentationError: unexpected indent
 *
 * 原因: run: | ブロックの中、while ループの中（run: ブロックの基準より深い位置）に
 * python3 -c '…' への複数行の台本を書いていた。GitHub Actions は run: ブロックの
 * 「基準の字下げ」ぶんだけを取り除き、相対的な字下げは保持したまま shell に渡す。
 * そのため、基準より深い位置に書いた台本は字下げが残ったまま python に渡り、
 * python 側では「トップレベルの文が列0から始まっていない」という
 * IndentationError になる。同じ書き方が2か所あったが、片方は基準と同じ
 * 字下げに置いていたため「たまたま」字下げが0になって通っていた。
 *
 * そして手元の試験はこの不具合をすり抜けた。試験が run: ブロックの本文を
 * 取り出すときに全行の字下げを揃えてしまい（相対的な字下げを潰してしまい）、
 * 本番とは違う、常に字下げの無い形で実行していたためである。
 * 本スクリプトはこの教訓を踏まえ、run: ブロックの本文抽出に
 * check-workflow-expression-length.js の extractRunBlocks をそのまま使う
 * （GitHub と同じ「基準の字下げだけを取り除き、相対的な字下げは保持する」処理を
 * 別の実装でもう一度書いて食い違いが起きるのを避けるため）。
 *
 * なぜ「台本の先頭の行が空白で始まっていないか」だけを見るのか:
 * python の構文そのものが正しいかどうかは、python インタプリタが無い環境でも
 * 確かめられる必要があり、Node 標準モジュールだけでは判定できない。
 * そこで、今回の事故の「型」＝字下げが意図せず残ったまま python に渡る、
 * という事象だけを確実に捕まえることに絞る。python -c に渡す台本は
 * モジュールの最上位の文として実行されるため、台本中の最初の「空行ではない行」が
 * 空白（半角スペース・タブ）で始まっていれば、ほぼ確実に
 * IndentationError: unexpected indent になる。
 *
 * 使用方法:
 *   node .github/scripts/check-run-block-python.js
 *
 * 依存は Node の標準モジュールのみ（fs・path）。外部パッケージは使わない。
 */

'use strict';

const fs = require('fs');
const path = require('path');
const { extractRunBlocks } = require('./check-workflow-expression-length.js');

// python3 -c '…' / python3 -c "…" の中身を取り出す。
// シングルクォートは bash ではエスケープできない（中に \' は書けず、次の ' が必ず終端になる）ので
// 非貪欲マッチで十分。ダブルクォートも同じ正規表現で扱う（\1 で同じ種類のクォートにだけ揃える）。
const PYTHON_C_RE = /python3\s+-c\s+(['"])([\s\S]*?)\1/g;

/**
 * 台本（python3 -c に渡す文字列）の中で、最初の「空行ではない行」が
 * 空白（半角スペース・タブ）で始まっているかを調べる。
 *
 * 戻り値: 空行しかない場合は null。それ以外は
 *   { bad: boolean, lineIndexInScript(0始まり), lineText }
 */
function findLeadingIndentProblem(script) {
  const lines = script.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trim() === '') continue;
    return { bad: /^[ \t]/.test(line), lineIndexInScript: i, lineText: line };
  }
  return null;
}

/** 1ファイルを検査する。戻り値: { blockCount, scriptCount, errors } */
function checkFile(filePath) {
  const content = fs.readFileSync(filePath, 'utf8');
  const lines = content.split('\n');
  const blocks = extractRunBlocks(lines);

  let scriptCount = 0;
  const errors = [];

  for (const block of blocks) {
    PYTHON_C_RE.lastIndex = 0;
    let m;
    while ((m = PYTHON_C_RE.exec(block.body)) !== null) {
      const script = m[2];
      scriptCount += 1;

      const problem = findLeadingIndentProblem(script);
      if (!problem || !problem.bad) continue;

      // m.index は block.body 内でのマッチ全体（"python3 -c '…'"）の開始位置。
      // group(2)（台本本体）の開始位置は、マッチ全体の長さから
      // 「台本の長さ＋終端クォート1文字」を引いた位置（クォートの種類・前後の空白に依らず成り立つ）。
      const scriptStartInBody = m.index + (m[0].length - script.length - 1);

      // 台本の中で問題の行が始まる位置（先頭行なら0、それ以外は直前の行までの長さ＋改行の数）
      const badLineStartInScript =
        problem.lineIndexInScript === 0
          ? 0
          : script.split('\n').slice(0, problem.lineIndexInScript).join('\n').length + 1;

      const posInBody = scriptStartInBody + badLineStartInScript;
      const bodyBeforeBad = block.body.slice(0, posInBody);
      const lineOffsetInBody = (bodyBeforeBad.match(/\n/g) || []).length;

      // block.startLine は「run: |」などのキー行（1始まり）。本文の1行目はその次の行。
      const fileLine = block.startLine + 1 + lineOffsetInBody;

      errors.push({ fileLine, lineText: problem.lineText });
    }
  }

  return { blockCount: blocks.length, scriptCount, errors };
}

function main() {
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
  let totalScripts = 0;
  let errorCount = 0;

  for (const name of files) {
    const filePath = path.join(workflowsDir, name);
    const relPath = path.join('.github/workflows', name);
    const { blockCount, scriptCount, errors } = checkFile(filePath);

    totalRunBlocks += blockCount;
    totalScripts += scriptCount;

    for (const err of errors) {
      errorCount += 1;
      console.error(
        `::error file=${relPath},line=${err.fileLine}::` +
          `${name}:${err.fileLine} の python3 -c の台本で、先頭の実行行に字下げが残っています` +
          `（この行: ${JSON.stringify(err.lineText)}）。` +
          `run: ブロックの基準より深い位置（if・while の中など）に複数行の台本を書くと、` +
          `GitHub は字下げを取り除かずに python に渡すため IndentationError になります`
      );
    }
  }

  if (totalRunBlocks === 0) {
    // 対象0件でも緑にしない。run: ブロックが1つも見つからない＝読み取りが壊れている
    // （飾りの検査になっている）疑いがあるため失敗にする（前の便での教訓）。
    console.error(
      '::error::run: ブロックが1つも見つかりませんでした。' +
        '検査の読み取りが壊れている（飾りの検査になっている）疑いがあるため失敗にします'
    );
    process.exitCode = 1;
    return;
  }

  console.log(
    `対象 ${files.length} 本・調べた台本 ${totalScripts} 個・エラー ${errorCount} 件`
  );

  if (errorCount > 0) {
    process.exitCode = 1;
  }
}

if (require.main === module) {
  main();
}

module.exports = { findLeadingIndentProblem, checkFile, PYTHON_C_RE };
