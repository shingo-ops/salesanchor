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

// ========== 独立審査での指摘（H-3・L-11）と、その後の2回の訂正の試験 ==========
// 経緯（詳細は docs/handoff/agent-mistake-guards/measurement.md）:
// 1回目: docs/配下でも実行拡張子（.sql等）は記録から外す実装を入れた。
// 2回目: *.md はリポジトリ直下だけ記録とする実装を入れたが、実測で誤りだったため撤回。
// 3回目（本節）: Planner が直近3000件のdocs型コミット1170件を実測し、「docs/配下の
//   実行拡張子除外」自体が docs/handoff/** の測定台本・データ修正SQLという確立した運用の
//   約2.1%を誤って止めることが判明したため撤回。最終的な判定は3行（docs/配下なら記録・
//   *.mdならどこでも記録・それ以外は記録ではない）に戻っている。

// docs/ 配下は拡張子を問わず記録（測定台本・データ修正SQLを docs/handoff/** に置くのが
// この repo の確立した運用のため。H-3の「docs/配下のSQLを無検査で変えられる」懸念は、
// schema-check.ymlが必須チェックである・どの型で commit してもSQLの実行自体は止まらないことから
// 承知のうえで追わない）。
test('docs(x): … with docs/scripts/evil.js (docs/配下なら拡張子を問わず記録) passes', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['docs/scripts/evil.js']);
  assert.equal(result.blocked, false);
});

test('docs(x): … with docs/handoff/x/insert.sql (docs/配下の測定台本・データ修正SQL) passes', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['docs/handoff/x/insert.sql']);
  assert.equal(result.blocked, false);
});

test('docs(x): … with docs/img/a.png (non-executable under docs/) passes', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['docs/img/a.png']);
  assert.equal(result.blocked, false);
});

// *.md はどこにあっても記録（*.md が実行される経路は存在しないため。frontend/src に
// .md の import なし・vite.config.ts に markdown ローダーなし）。
test('docs(x): … with frontend/src/evil.md passes (*.md is not an execution path)', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['frontend/src/evil.md']);
  assert.equal(result.blocked, false);
});

test('docs(x): … with top-level README.md passes', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['README.md']);
  assert.equal(result.blocked, false);
});

// 誤判定の回帰試験: 台帳・AGENTS.md・CLAUDE.md のような、docs型コミットで
// 日常的に触る *.md（docs/配下でもリポジトリ直下でもない）は通る
test('regression: docs: … with .claude-pipeline/active-work.d/release-x.md (ledger) passes', () => {
  const result = checkDocsCommitScope('docs: 台帳更新', ['.claude-pipeline/active-work.d/release-x.md']);
  assert.equal(result.blocked, false);
});

test('regression: docs: … with frontend/AGENTS.md passes', () => {
  const result = checkDocsCommitScope('docs: 記録', ['frontend/AGENTS.md']);
  assert.equal(result.blocked, false);
});

test('regression: docs: … with frontend/CLAUDE.md passes', () => {
  const result = checkDocsCommitScope('docs: 記録', ['frontend/CLAUDE.md']);
  assert.equal(result.blocked, false);
});

// 実害のある方（docs/の外の実行ファイル）は引き続き止まることの回帰確認
test('regression: docs(x): … with frontend/src/evil.ts (outside docs/, executable) is still blocked', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['frontend/src/evil.ts']);
  assert.equal(result.blocked, true);
  assert.deepEqual(result.offending, ['frontend/src/evil.ts']);
});

// 独立審査 H-3(b) 対応: docs/ 接頭辞の判定に試験が1件も無いと、判定そのものを
// 壊す変異（例: 'docs/' → 'zzz-docs/'）を検出できない。docs/配下の1件と、
// 見た目が似ているが docs/ の外（docs という接頭辞を含むが docs/ では始まらない）の1件を
// 対にして、docs/ プレフィックス判定が本物であることを確かめる。
test('H-3(b): docs(x): … with docs/handoff/x/probe.py (inside docs/) passes', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['docs/handoff/x/probe.py']);
  assert.equal(result.blocked, false);
});

test('H-3(b): docs(x): … with handoff/x/probe.py (outside docs/, no docs/ prefix) is blocked', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['handoff/x/probe.py']);
  assert.equal(result.blocked, true);
  assert.deepEqual(result.offending, ['handoff/x/probe.py']);
});

// L-11: 型判定の表記ゆらぎ（大文字小文字・!・空白）を全部 docs 型として認識し、コード混入を止める
// （*.md・docs/配下はもう止められないため、実害のある「docs/の外の実行ファイル」で確認する）
for (const variant of ['Docs(x): msg', 'DOCS: msg', 'docs(x)!: msg', 'docs (x): msg']) {
  test(`L-11: "${variant}" + frontend/src/evil.ts is recognized as a docs commit and blocked`, () => {
    const result = checkDocsCommitScope(variant, ['frontend/src/evil.ts']);
    assert.equal(result.isDocsCommit, true);
    assert.equal(result.blocked, true);
  });
}

// M-4: 日本語ファイル名（docs/ 配下）だけのコミットは通る（非ASCIIパスの誤判定防止は
// commit-msg 側の `-c core.quotePath=false -z` 呼び出しで担保。ここでは関数自体が
// 渡された文字列をそのまま受け取れることを確認する）
test('M-4: docs(x): … with a Japanese filename under docs/ passes', () => {
  const result = checkDocsCommitScope('docs(x): msg', ['docs/日本語ファイル.md']);
  assert.equal(result.blocked, false);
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

// この環境で git / core.hooksPath が使えるかを一度だけ判定する。
const GIT_OK = gitAvailable();
const HOOKS_OK = GIT_OK && hooksPathSupported();

// 独立審査 H-2 対応: 「この環境では動かせない」で skip にしてしまうと、
// hooksPathSupported() 自体が偽を返すように壊されても node --test は exit 0 のままになる
// （守ろうとしている仕組み自身を前提判定に使ってはいけない）。
// Windows（core.hooksPath が通常使えない環境）のときだけ skip にし、
// それ以外の環境で git/hooksPath が使えないときは assert.fail() で赤にする。
function requireE2EEnv(t) {
  if (HOOKS_OK) return true;
  if (process.platform === 'win32') {
    t.skip('Windows環境のためスキップ（core.hooksPath が前提どおり使えない可能性がある）');
    return false;
  }
  assert.fail(
    'この環境では git または core.hooksPath が使えません（GIT_OK=' + GIT_OK + ', HOOKS_OK=' + HOOKS_OK + '）。' +
    'Windows以外でこれが起きるのは環境異常なので、skipにせず赤にする。',
  );
  return false;
}

test('E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook', (t) => {
  if (!requireE2EEnv(t)) return;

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
  if (!requireE2EEnv(t)) return;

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
// 独立審査 H-2 対応: 単に文字列が含まれるかだけを見ていると、呼び出し行を削って
// コメントに名前だけ残す変異をすり抜ける。「コメントでない実行行」に絞って照合する。
test('the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js', () => {
  const stat = statSync(REAL_HOOK);
  assert.equal(stat.isFile(), true, 'frontend/.husky/commit-msg が存在するはず');
  assert.notEqual(stat.mode & 0o111, 0, '実行権限が付いているはず');

  const content = readFileSync(REAL_HOOK, 'utf8');
  assert.match(
    content,
    /^[^#\n]*\bnode\b[^\n]*check-docs-commit-scope\.js/m,
    'コメントではない実行行で check-docs-commit-scope.js を node 呼び出ししているはず',
  );
});

// ========== 審査 H-1 対応: --amend で commit-msg をすり抜けたコミットが push で止まるか ==========

const REAL_PRE_PUSH = join(REPO_ROOT, 'frontend', '.husky', 'pre-push');
const REAL_PUSHED_DOCS_GUARD = join(REPO_ROOT, 'frontend', 'scripts', 'check-pushed-docs-commits.js');

// 使い捨ての bare リポジトリを origin にした作業ツリーを作る（外部通信なし）。
// pre-push・check-docs-commit-scope.js・check-pushed-docs-commits.js は本物を読んでコピーする。
function setupPushFixture() {
  const dir = mkdtempSync(join(tmpdir(), 'docs-push-e2e-'));
  const bareDir = join(dir, 'origin.git');
  spawnSync('git', ['init', '--bare', '-q', '-b', 'main', bareDir]);

  const work = join(dir, 'work');
  spawnSync('git', ['init', '-q', '-b', 'main', work]);
  const huskyDir = join(work, 'frontend', '.husky');
  const scriptsDir = join(work, 'frontend', 'scripts');
  mkdirSync(huskyDir, { recursive: true });
  mkdirSync(scriptsDir, { recursive: true });
  mkdirSync(join(work, 'docs'), { recursive: true });
  mkdirSync(join(work, 'frontend', 'src'), { recursive: true });

  copyFileSync(REAL_PRE_PUSH, join(huskyDir, 'pre-push'));
  chmodSync(join(huskyDir, 'pre-push'), 0o755);
  copyFileSync(REAL_CHECKER, join(scriptsDir, 'check-docs-commit-scope.js'));
  copyFileSync(REAL_PUSHED_DOCS_GUARD, join(scriptsDir, 'check-pushed-docs-commits.js'));

  git(work, ['config', 'core.hooksPath', 'frontend/.husky']);
  git(work, ['remote', 'add', 'origin', bareDir]);

  // 記録のみの最初のコミットを push しておく（origin/main を作る）
  writeFileSync(join(work, 'docs', 'base.md'), 'base\n');
  git(work, ['add', 'docs/base.md']);
  git(work, ['commit', '-m', 'docs: base']);
  git(work, ['push', '-q', 'origin', 'main']);

  return { dir, work, bareDir };
}

function remoteMainSha(bareDir) {
  const res = spawnSync('git', ['-C', bareDir, 'rev-parse', 'main'], { encoding: 'utf8' });
  return res.stdout.trim();
}

test('E2E push: --amend to a docs(x): message with a code file is blocked at push time', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);

    // 通常のコミット（commit-msgはfix型なので普通に成立する）を作り、
    // あとから --amend で docs(x): に書き換える（commit-msgを経由しないすり抜け経路）。
    writeFileSync(join(work, 'frontend', 'src', 'evil.ts'), 'console.log(1);\n');
    git(work, ['add', 'frontend/src/evil.ts']);
    let commit = git(work, ['commit', '-m', 'fix: 一時的な型']);
    assert.equal(commit.status, 0, '下準備のfixコミットは成立するはず');

    commit = git(work, ['commit', '--amend', '-m', 'docs(x): 装ったコミット']);
    assert.equal(commit.status, 0, '--amendそのものはcommit-msgを経由しないので成立するはず');

    const push = git(work, ['push', 'origin', 'main']);
    assert.notEqual(push.status, 0, 'push は0以外で終わるはず');
    assert.equal(remoteMainSha(bareDir), baseSha, 'originのmainは進んでいないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('E2E push: a plain docs-only push still succeeds (no false positive)', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);

    writeFileSync(join(work, 'docs', 'more.md'), 'more\n');
    git(work, ['add', 'docs/more.md']);
    const commit = git(work, ['commit', '-m', 'docs: 追加の記録']);
    assert.equal(commit.status, 0);

    const push = git(work, ['push', 'origin', 'main']);
    assert.equal(push.status, 0, 'push は成立するはず');
    assert.notEqual(remoteMainSha(bareDir), baseSha, 'originのmainは進んでいるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// 誤判定の回帰試験（push経由）: frontend/AGENTS.md のような「docs/配下でもリポジトリ直下でも
// ない*.md」を、台帳・AGENTS.md更新の通常運用として docs: コミットで push できること。
// pre-push は check-docs-commit-scope.js の checkDocsCommitScope() をそのまま使っているため、
// commit-msg と同じ判定になるはず（二重管理にしていないことの確認も兼ねる）。
test('E2E push: docs: … touching frontend/AGENTS.md (routine ledger-style edit) still pushes', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);

    writeFileSync(join(work, 'frontend', 'AGENTS.md'), 'rule\n');
    git(work, ['add', 'frontend/AGENTS.md']);
    const commit = git(work, ['commit', '-m', 'docs: AGENTS.mdの更新']);
    assert.equal(commit.status, 0);

    const push = git(work, ['push', 'origin', 'main']);
    assert.equal(push.status, 0, 'push は成立するはず（誤判定で止まってはいけない）');
    assert.notEqual(remoteMainSha(bareDir), baseSha, 'originのmainは進んでいるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
