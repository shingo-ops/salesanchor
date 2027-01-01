#!/usr/bin/env node
/**
 * check-pushed-docs-commits.js
 *
 * 独立審査 H-1 対応: `commit-msg` フックは `git diff --cached`（ステージ済みの差分）しか見ないため、
 * `--amend`・`rebase --exec`/`reword`・`cherry-pick`・`commit --no-verify` で
 * 「docs を名乗るのに記録以外を含むコミット」が commit-msg を経ずに成立してしまう
 * （審査が4通りすべてで実証）。
 *
 * push しようとしている範囲の「既に成立した」コミットを1つずつ検査し、
 * docs 型を名乗るのに記録以外のファイルを含むものがあれば検出する。
 * 判定は check-docs-commit-scope.js の checkDocsCommitScope() をそのまま使う（二重管理にしない）。
 *
 * 使用方法: node check-pushed-docs-commits.js <range>
 *   <range> は `git rev-list` が受け付ける範囲（例: origin/main..HEAD）
 *
 * 呼び出し元: frontend/.husky/pre-push
 */

import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { realpath } from 'node:fs/promises';
import { resolve } from 'node:path';
import { checkDocsCommitScope } from './check-docs-commit-scope.js';

/**
 * range 内の各コミットを検査し、docs を名乗るのに記録以外を含むものを集めて返す。
 * 戻り値: [{ sha, subject, offending }]
 */
export function findBlockedCommits(range) {
  let shas;
  try {
    shas = execFileSync('git', ['rev-list', range], { encoding: 'utf8' })
      .split('\n')
      .filter(Boolean);
  } catch {
    return [];
  }

  const blocked = [];
  for (const sha of shas) {
    const message = execFileSync('git', ['log', '-1', '--format=%B', sha], { encoding: 'utf8' });
    const files = execFileSync(
      'git',
      ['-c', 'core.quotePath=false', 'show', '--name-only', '--format=', '-z', sha],
      { encoding: 'utf8' },
    )
      .split('\0')
      .filter(Boolean);

    const { isDocsCommit, blocked: isBlocked, offending } = checkDocsCommitScope(message, files);
    if (isDocsCommit && isBlocked) {
      blocked.push({ sha, subject: message.split('\n')[0], offending });
    }
  }
  return blocked;
}

function main() {
  const range = process.argv[2];
  if (!range) {
    console.error('使用方法: node check-pushed-docs-commits.js <range>');
    process.exitCode = 1;
    return;
  }

  const blocked = findBlockedCommits(range);
  if (blocked.length > 0) {
    console.error('❌ pre-push: docs を名乗るのに記録以外のファイルを含むコミットがあります');
    console.error('   （--amend・rebase・cherry-pick・commit --no-verify 等で commit-msg を経ずに成立した可能性）');
    console.error('');
    for (const b of blocked) {
      console.error(`   ${b.sha.slice(0, 9)} ${b.subject}`);
      for (const f of b.offending) console.error(`     - ${f}`);
    }
    console.error('');
    console.error('   直し方: git rebase -i でコミットの型を docs 以外（fix/feat 等）に変えるか、');
    console.error('   コードのファイルを別コミットに分けてから push し直してください。');
    process.exitCode = 1;
    return;
  }

  process.exitCode = 0;
}

const entryPath = process.argv[1] ? await realpath(resolve(process.argv[1])).catch(() => undefined) : undefined;
if (entryPath && import.meta.url === pathToFileURL(entryPath).href) {
  main();
}
