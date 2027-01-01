#!/usr/bin/env node
/**
 * check-docs-commit-scope.js
 *
 * 「docs」を名乗るコミットに、記録（docs/ 配下または *.md）以外のファイルが
 * 混ざっていないかを確認する。
 *
 * 経緯: コミット 82f6f579a が `docs(sse-jitter-and-guard): …` と名乗りながら
 * frontend/src の2ファイルを含んでいた。当時の守り手16件はこの壊れ方でも全部緑で、
 * 気づけたのは審査役の警告という偶然に近い経路だった（recon.md §2）。
 * 本検査はその再発防止（docs/handoff/agent-mistake-guards/design.md 判断1）。
 *
 * 判定: コミットメッセージの先頭行の型が `docs(...)` または `docs:` のときだけ対象にする。
 * 対象のとき、ステージされたファイルのうち「docs/ 配下」でも「*.md」でもないものを
 * 違反として集める。型が docs 以外のコミットは無条件で通す（逃げ道・誤判定の余地を無くすため。
 * コードを変えるなら docs と名乗らなければよいだけ）。
 *
 * 使用方法（frontend/.husky/commit-msg から呼ばれる。単独実行も可）:
 *   node frontend/scripts/check-docs-commit-scope.js <コミットメッセージファイル>
 */

import { readFileSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { realpath } from 'node:fs/promises';
import { resolve } from 'node:path';

const DOCS_TYPE_PATTERN = /^docs(\([^)]*\))?:/;

function isRecordFile(path) {
  return path.startsWith('docs/') || path.toLowerCase().endsWith('.md');
}

/**
 * message: コミットメッセージ全文（先頭行だけを見る。以降の本文は見ない）
 * files: ステージされたファイルパスの配列（git diff --cached --name-only 相当）
 *
 * 戻り値: { isDocsCommit, blocked, offending }
 *   isDocsCommit: 先頭行の型が docs(...) / docs: か
 *   blocked: 止めるべきか（isDocsCommit かつ offending が1件以上）
 *   offending: docs/ 配下でも *.md でもないファイルの一覧
 */
export function checkDocsCommitScope(message, files) {
  const firstLine = (message ?? '').split('\n', 1)[0].trim();
  const isDocsCommit = DOCS_TYPE_PATTERN.test(firstLine);
  if (!isDocsCommit) {
    return { isDocsCommit: false, blocked: false, offending: [] };
  }
  const offending = (files ?? []).filter((f) => f && !isRecordFile(f));
  return { isDocsCommit: true, blocked: offending.length > 0, offending };
}

function main() {
  const msgFile = process.argv[2];
  if (!msgFile) {
    console.error('使用方法: node check-docs-commit-scope.js <コミットメッセージファイル>');
    process.exitCode = 1;
    return;
  }
  const message = readFileSync(msgFile, 'utf8');
  const files = execSync('git diff --cached --name-only', { encoding: 'utf8' })
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean);

  const { blocked, offending } = checkDocsCommitScope(message, files);

  if (blocked) {
    console.error('❌ commit-msg: docs を名乗るコミットに記録以外のファイルが含まれています');
    console.error('   （docs/ 配下でも *.md でもないファイル）:');
    for (const f of offending) console.error(`   - ${f}`);
    console.error('');
    console.error('   直し方のどちらか:');
    console.error('   ① コードを含めるなら、コミットの型を docs 以外（fix/feat 等）に変える');
    console.error('   ② 記録だけのコミットにするなら、コードのファイルを外す: git restore --staged <path>');
    process.exitCode = 1;
    return;
  }

  process.exitCode = 0;
}

const entryPath = process.argv[1] ? await realpath(resolve(process.argv[1])).catch(() => undefined) : undefined;
if (entryPath && import.meta.url === pathToFileURL(entryPath).href) {
  main();
}
