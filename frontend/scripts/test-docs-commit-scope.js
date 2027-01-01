/**
 * check-docs-commit-scope.js の守り手（docs/handoff/agent-mistake-guards/design.md §5 守り手 #1〜#4）。
 * 「docs を名乗るコミットに記録以外のファイルが混ざっていたら止める」判定が本物であることを、
 * 純粋な関数 checkDocsCommitScope() を直接呼んで確かめる。
 *
 * 実行方法: node --test scripts/test-docs-commit-scope.js
 * （frontend/package.json の test:scripts が scripts/test-*.js を自動で拾うため、
 *   npm run check:all から自動で実行される。どこからも実行されないという
 *   欠陥を繰り返さないための配線は design.md 判断3を参照）
 *
 * 追加（通し試験・E2E）: 上の単体試験は判定関数しか見ておらず、
 * `frontend/.husky/commit-msg` そのものを消しても全部緑のままだった
 * （事故当時「守り手16件が全部緑だった」のと同じ壊れ方）。
 * これを防ぐため、使い捨ての git リポジトリに本物の `frontend/.husky/commit-msg` と
 * `frontend/scripts/check-docs-commit-scope.js` をコピーし、本物の `git commit` を
 * 実際に実行してフックが効くかを確かめる試験を追加する。
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { checkDocsCommitScope } from './check-docs-commit-scope.js';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, copyFileSync, chmodSync, rmSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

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

// ========== ここから通し試験（E2E）。フックの実体が本当に git を止めるかを確かめる ==========

const REPO_ROOT = new URL('../..', import.meta.url).pathname; // frontend/scripts/../.. → リポジトリ root
const REAL_HOOK = join(REPO_ROOT, 'frontend', '.husky', 'commit-msg');
const REAL_CHECKER = join(REPO_ROOT, 'frontend', 'scripts', 'check-docs-commit-scope.js');

function git(cwd, args) {
  return spawnSync(
    'git',
    ['-c', 'user.name=e2e-tester', '-c', 'user.email=e2e-tester@example.com', ...args],
    { cwd, encoding: 'utf8' },
  );
}

function gitAvailable() {
  const res = spawnSync('git', ['--version']);
  return !res.error && res.status === 0;
}

// この環境で core.hooksPath が実際に効くかを、本物とは無関係の「必ず止まる」最小フックで確かめる。
// 効かない環境（例: Windows の素の cmd 等）では試験を赤にせず skip する。
function hooksPathSupported() {
  const dir = mkdtempSync(join(tmpdir(), 'hookspath-probe-'));
  try {
    const init = spawnSync('git', ['init', '-q', '-b', 'main', dir]);
    if (init.error || init.status !== 0) return false;
    const huskyDir = join(dir, '.husky');
    mkdirSync(huskyDir, { recursive: true });
    const probeHook = join(huskyDir, 'commit-msg');
    writeFileSync(probeHook, '#!/usr/bin/env sh\nexit 1\n');
    chmodSync(probeHook, 0o755);
    if (git(dir, ['config', 'core.hooksPath', '.husky']).status !== 0) return false;
    writeFileSync(join(dir, 'probe.txt'), 'x');
    git(dir, ['add', 'probe.txt']);
    const commit = git(dir, ['commit', '-m', 'probe']);
    return commit.status !== 0; // 止まっていれば、この環境では hooksPath が効いている
  } catch {
    return false;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

// 使い捨ての git リポジトリに、本物の commit-msg フックと check-docs-commit-scope.js を
// 「読んでコピー」する（内容を書き写さない）。
function setupFixtureRepo() {
  const dir = mkdtempSync(join(tmpdir(), 'docs-commit-scope-e2e-'));
  spawnSync('git', ['init', '-q', '-b', 'main', dir]);
  const huskyDir = join(dir, 'frontend', '.husky');
  const scriptsDir = join(dir, 'frontend', 'scripts');
  mkdirSync(huskyDir, { recursive: true });
  mkdirSync(scriptsDir, { recursive: true });
  mkdirSync(join(dir, 'docs'), { recursive: true });
  mkdirSync(join(dir, 'frontend', 'src'), { recursive: true });

  copyFileSync(REAL_HOOK, join(huskyDir, 'commit-msg'));
  chmodSync(join(huskyDir, 'commit-msg'), 0o755);
  copyFileSync(REAL_CHECKER, join(scriptsDir, 'check-docs-commit-scope.js'));

  git(dir, ['config', 'core.hooksPath', 'frontend/.husky']);
  return dir;
}

function commitCount(dir) {
  const res = git(dir, ['rev-list', '--count', 'HEAD']);
  if (res.status !== 0) return 0;
  return parseInt(res.stdout.trim(), 10) || 0;
}

// この環境で git / core.hooksPath が使えるかを一度だけ判定する（無ければ各 E2E 試験を skip する）。
const GIT_OK = gitAvailable();
const HOOKS_OK = GIT_OK && hooksPathSupported();

test('E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook', (t) => {
  if (!GIT_OK) { t.skip('git が無い環境のためスキップ'); return; }
  if (!HOOKS_OK) { t.skip('この環境では core.hooksPath が効かないためスキップ'); return; }

  const dir = setupFixtureRepo();
  try {
    writeFileSync(join(dir, 'docs', 'a.md'), '記録\n');
    writeFileSync(join(dir, 'frontend', 'src', 'b.ts'), 'console.log(1);\n');
    git(dir, ['add', 'docs/a.md', 'frontend/src/b.ts']);
    const commit = git(dir, ['commit', '-m', 'docs(x): 記録のはずがコードを含む']);

    assert.notEqual(commit.status, 0, 'git commit は0以外で終わるはず');
    assert.equal(commitCount(dir), 0, 'コミットは1件も作られていないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook', (t) => {
  if (!GIT_OK) { t.skip('git が無い環境のためスキップ'); return; }
  if (!HOOKS_OK) { t.skip('この環境では core.hooksPath が効かないためスキップ'); return; }

  const dir = setupFixtureRepo();
  try {
    writeFileSync(join(dir, 'docs', 'a.md'), '記録\n');
    writeFileSync(join(dir, 'frontend', 'src', 'b.ts'), 'console.log(1);\n');
    git(dir, ['add', 'docs/a.md', 'frontend/src/b.ts']);
    const commit = git(dir, ['commit', '-m', 'fix(x): バグ修正']);

    assert.equal(commit.status, 0, 'git commit は成立するはず');
    assert.equal(commitCount(dir), 1, 'コミットが1件作られているはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// フックの実体そのものが消えたり、呼び出し行が抜かれたりしたら赤になることの固定
// （これは使い捨てリポジトリではなく、本物の frontend/.husky/commit-msg を直接見る）。
test('the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js', () => {
  const stat = statSync(REAL_HOOK);
  assert.equal(stat.isFile(), true, 'frontend/.husky/commit-msg が存在するはず');
  assert.notEqual(stat.mode & 0o111, 0, '実行権限が付いているはず');

  const content = readFileSync(REAL_HOOK, 'utf8');
  assert.match(content, /check-docs-commit-scope\.js/, 'check-docs-commit-scope.js を呼んでいるはず');
});
