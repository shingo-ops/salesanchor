/**
 * check-docs-commit-scope.js の守り手（docs/handoff/agent-mistake-guards/design.md §5 守り手 #1〜#4）。
 * 「docs を名乗るコミットに記録以外のファイルが混ざっていたら止める」判定が本物であることを、
 * 純粋な関数 checkDocsCommitScope() を直接呼んで確かめる。
 *
 * 実行方法: node --test scripts/test-docs-commit-scope.js
 * （frontend/package.json の test:scripts が scripts/test-*.js を自動で拾うため、
 *   npm run check:all から自動で実行される。どこからも実行されないという
 *   欠陥を繰り返さないための配線は design.md 判断3を参照）
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { checkDocsCommitScope } from './check-docs-commit-scope.js';

// #1: docs(x): … + frontend/src/useSSE.ts → 止める（実際の事故の型）
test('#1 docs(x): … commit containing frontend/src/useSSE.ts is blocked', () => {
  const result = checkDocsCommitScope('docs(x): 記録だけのはず', ['frontend/src/useSSE.ts']);
  assert.equal(result.isDocsCommit, true);
  assert.equal(result.blocked, true);
  assert.deepEqual(result.offending, ['frontend/src/useSSE.ts']);
});

// #2: docs(x): … + docs/a.md のみ → 通す
test('#2 docs(x): … commit with only docs/a.md passes', () => {
  const result = checkDocsCommitScope('docs(x): 記録', ['docs/a.md']);
  assert.equal(result.isDocsCommit, true);
  assert.equal(result.blocked, false);
  assert.deepEqual(result.offending, []);
});

// #3: docs: … + docs/a.md + README.md（docs/ 外の .md） → 通す
test('#3 docs: … commit with docs/a.md and README.md (*.md outside docs/) passes', () => {
  const result = checkDocsCommitScope('docs: 記録', ['docs/a.md', 'README.md']);
  assert.equal(result.isDocsCommit, true);
  assert.equal(result.blocked, false);
  assert.deepEqual(result.offending, []);
});

// #4: fix(x): … + frontend/src/useSSE.ts → 通す（docs を名乗っていないので無条件で通す）
test('#4 fix(x): … commit containing frontend/src/useSSE.ts passes (not a docs commit)', () => {
  const result = checkDocsCommitScope('fix(x): バグ修正', ['frontend/src/useSSE.ts']);
  assert.equal(result.isDocsCommit, false);
  assert.equal(result.blocked, false);
  assert.deepEqual(result.offending, []);
});

// 回帰試験: 実際の事故のファイル一覧そのまま（recon.md §2）
test('regression: the actual incident file list (docs + 2 code files) is blocked', () => {
  const result = checkDocsCommitScope(
    'docs(sse-jitter-and-guard): バッククォート内をリポジトリrootからの完全なパスに揃える',
    [
      'docs/handoff/sse-jitter-and-guard/design.md',
      'docs/handoff/sse-jitter-and-guard/measurement.md',
      'docs/handoff/sse-jitter-and-guard/recon.md',
      'frontend/src/hooks/useSSE.ts',
      'frontend/src/lib/realtime/RealtimeProvider.tsx',
    ],
  );
  assert.equal(result.blocked, true);
  assert.deepEqual(result.offending, [
    'frontend/src/hooks/useSSE.ts',
    'frontend/src/lib/realtime/RealtimeProvider.tsx',
  ]);
});

// 先頭行だけを見る（本文に docs: を含む別行があっても惑わされない）
test('only the first line decides the type; later lines are ignored', () => {
  const result = checkDocsCommitScope('fix(x): バグ修正\n\ndocs: これは本文\n', ['frontend/src/a.ts']);
  assert.equal(result.isDocsCommit, false);
  assert.equal(result.blocked, false);
});

// docs という型に似ているが型ではない（docsX: 等）は対象にしない誤判定の境界確認
test('a type that merely starts with "docs" but is not docs(...)/docs: is not treated as a docs commit', () => {
  const result = checkDocsCommitScope('docsx: 何か', ['frontend/src/a.ts']);
  assert.equal(result.isDocsCommit, false);
  assert.equal(result.blocked, false);
});

// ファイルが0件（空コミットではないが diff が空に見えるケース）でも docs コミットは通る
test('a docs commit with zero staged files is not blocked', () => {
  const result = checkDocsCommitScope('docs: 記録', []);
  assert.equal(result.isDocsCommit, true);
  assert.equal(result.blocked, false);
  assert.deepEqual(result.offending, []);
});
