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
import { tmpdir, platform as osPlatform } from 'node:os';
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

// rebase -i のreword等、非対話で動かすために GIT_SEQUENCE_EDITOR/GIT_EDITOR を
// 差し込む必要がある試験だけが使う（通常の git() は env を引き継ぐだけでよいため分けている）。
function gitEnv(cwd, args, extraEnv) {
  return spawnSync(
    'git',
    ['-c', 'user.name=e2e-tester', '-c', 'user.email=e2e-tester@example.com', ...args],
    { cwd, encoding: 'utf8', env: { ...process.env, ...extraEnv } },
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
// 独立審査 M-2 対応: 上の `process.platform === 'win32'` 判定そのものを
// `if (true)` 等の1トークン変異で無効化されると、assert.fail() のはずの経路が
// 無条件 skip に化ける（node --test は exit 0 のまま・skipped だけ増える）。
// この変異を検知するため、skip が発生した回数を数えておき、ファイル末尾の別試験で
// 「実際の platform（node:os の platform()。process.platform とは別の出どころ）が
// win32 でないのに skip が1件でも発生していたら赤にする」。判定の式を使い回すと
// 1トークンの改変で両方同時に無効化されるため、ここでは process.platform を使わない。
let e2eEnvSkipCount = 0;

function requireE2EEnv(t) {
  if (HOOKS_OK) return true;
  if (process.platform === 'win32') {
    e2eEnvSkipCount++;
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

// ========== 審査 H-1(2回目)・H-2(1回目) 対応: check-pushed-docs-commits.js 単体の試験 ==========
// 「古い局所 origin/main から生やした新しい枝」を使い捨てのbareリポジトリで作り、
// 旧形式(A..B範囲)が誤判定すること・新形式(--tip --not-remotes)は誤判定しないことを確かめる。

// fetchMainUpTo: 'base'ならBADより前でorigin/mainを止める（古いままの再現）。
// 'bad'ならBADの時点までorigin/mainをfetchする（「半日前にfetchしたので、その時点までは
// 取り込み済み」の現実的な再現）。
function setupStaleOriginFixture(fetchMainUpTo = 'base') {
  const dir = mkdtempSync(join(tmpdir(), 'docs-stale-origin-'));
  const bareDir = join(dir, 'origin.git');
  spawnSync('git', ['init', '--bare', '-q', '-b', 'main', bareDir]);

  // upstream を育てる種clone: base -> BAD(docs(x)+code、既にmainに入っている想定) -> after1..3
  const seed = join(dir, 'seed');
  spawnSync('git', ['init', '-q', '-b', 'main', seed]);
  mkdirSync(join(seed, 'docs'), { recursive: true });
  mkdirSync(join(seed, 'frontend', 'src'), { recursive: true });
  git(seed, ['remote', 'add', 'origin', bareDir]);
  writeFileSync(join(seed, 'docs', 'a.md'), 'base\n');
  git(seed, ['add', 'docs/a.md']);
  git(seed, ['commit', '-m', 'docs: base']);
  git(seed, ['push', '-q', 'origin', 'main']);
  const baseSha = git(seed, ['rev-parse', 'HEAD']).stdout.trim();

  writeFileSync(join(seed, 'frontend', 'src', 'bad.ts'), 'console.log(1);\n');
  git(seed, ['add', 'frontend/src/bad.ts']);
  git(seed, ['commit', '-m', 'docs(x): 装ったコミット(BAD・既にmainに入っている想定)']);
  const badSha = git(seed, ['rev-parse', 'HEAD']).stdout.trim();
  git(seed, ['push', '-q', 'origin', 'main']);

  for (let i = 1; i <= 3; i++) {
    writeFileSync(join(seed, 'docs', `after${i}.md`), `after${i}\n`);
    git(seed, ['add', `docs/after${i}.md`]);
    git(seed, ['commit', '-m', `docs: after ${i}`]);
  }
  git(seed, ['push', '-q', 'origin', 'main']);

  // work clone: 「古い局所 origin/main」を再現する
  // （局所origin/mainが、真のupstream(afterまで進んでいる)より遅れている状態）。
  const work = join(dir, 'work');
  spawnSync('git', ['init', '-q', '-b', 'main', work]);
  git(work, ['remote', 'add', 'origin', bareDir]);
  const fetchTarget = fetchMainUpTo === 'bad' ? badSha : baseSha;
  git(work, ['fetch', '-q', 'origin', `${fetchTarget}:refs/remotes/origin/main`]);
  git(work, ['checkout', '-q', '-b', 'mywork', 'origin/main']);

  return { dir, bareDir, work, baseSha, badSha };
}

test('H-1(2回目): stale local origin/main misjudges an already-merged commit with the legacy A..B range', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, work, badSha } = setupStaleOriginFixture('base');
  try {
    // BADを、origin/mainとは別のref経由で取り込み済みにする（旧形式(A..B)の弱点の再現）。
    git(work, ['fetch', '-q', 'origin', `${badSha}:refs/remotes/origin/some-other-ref`]);
    git(work, ['merge', '-q', '--no-edit', 'origin/some-other-ref']);
    writeFileSync(join(work, 'docs', 'mine.md'), 'mine\n');
    git(work, ['add', 'docs/mine.md']);
    git(work, ['commit', '-m', 'docs: 自分の新しい作業']);
    const tipSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, `origin/main..${tipSha}`], { cwd: work, encoding: 'utf8' });
    assert.notEqual(res.status, 0, '旧形式(A..B)は、stale origin/mainのせいで誤判定(blocked)になるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// 独立審査 H-1(3回目)・H-2(2回目) 対応: 「局所origin/mainが古い」の現実的な再現
// (半日fetchしていない＝BADはorigin/mainをfetchした時点で既に取り込み済みだが、
// その後のafter1-3は取り込んでいない)。通常運用でmainをfetchして取り込んだコミットは、
// 局所origin/mainの参照が以後進まなくても(半日fetchしなくても)辿れたままであることを
// 確かめる(2回目のH-1の回帰。check-pushed-docs-commits.js冒頭コメント参照)。
test('H-1(2回目) regression after narrowing to origin/main: realistic staleness (fetched up to BAD, not beyond) does not misjudge', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, work } = setupStaleOriginFixture('bad');
  try {
    // 局所origin/mainは既にBADの位置まで進んでいる(半日前にfetchした時点)。
    // afterは取り込んでいない(半日fetchしていない)が、BADは既に辿れる。
    writeFileSync(join(work, 'docs', 'mine.md'), 'mine\n');
    git(work, ['add', 'docs/mine.md']);
    git(work, ['commit', '-m', 'docs: 自分の新しい作業']);
    const tipSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tipSha, '--not-remotes'], { cwd: work, encoding: 'utf8' });
    assert.equal(res.status, 0, 'BADは局所origin/mainから既に辿れるはずなので誤判定しないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// 独立審査 H-2(2回目) 対応: 一度どこかのリモート枝(統合枝ではない他人の枝)に乗った違反は、
// 除外を「いずれかのリモートref」に広げると永久に無検査になっていた。統合枝(origin/main・
// origin/develop)だけに絞ったので、別の枝に乗っている違反は新しい枝のpushでも検出できる。
test('H-2(2回目): a violation that only lives on a non-integration remote branch is still detected', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, work, badSha } = setupStaleOriginFixture('base');
  try {
    // BADを「統合枝ではない、他人の枝」に相当するrefとして取り込む(origin/main・developとは別)。
    git(work, ['fetch', '-q', 'origin', `${badSha}:refs/remotes/origin/someones-feature-branch`]);
    git(work, ['merge', '-q', '--no-edit', 'origin/someones-feature-branch']);
    writeFileSync(join(work, 'docs', 'mine.md'), 'mine\n');
    git(work, ['add', 'docs/mine.md']);
    git(work, ['commit', '-m', 'docs: 自分の新しい作業']);
    const tipSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tipSha, '--not-remotes'], { cwd: work, encoding: 'utf8' });
    assert.notEqual(res.status, 0, '統合枝だけに絞ったので、他人の枝に乗っているだけの違反は検出されるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// 独立審査 H-1(3回目) 対応: 統合枝もリモート追跡refも1本も無いとき、全履歴を走査してしまう
// (git init直後等)。走査件数の上限を超えたら、黙って通さずrc≠0で明示すること。
test('H-1(3回目): scanning more than MAX_SCAN commits with no integration refs and no remotes fails loudly', (t) => {
  if (!requireE2EEnv(t)) return;
  const dir = mkdtempSync(join(tmpdir(), 'docs-scan-too-large-'));
  try {
    spawnSync('git', ['init', '-q', '-b', 'main', dir]);
    // fast-importで1200件の空コミットを一気に作る(1個ずつcommitするより大幅に速い)。
    const N = 1200;
    const lines = [];
    for (let i = 1; i <= N; i++) {
      lines.push('commit refs/heads/main');
      lines.push(`mark :${i}`);
      lines.push('committer tester <tester@example.com> 1700000000 +0900');
      lines.push('data <<EOF', `c${i}`, 'EOF');
      if (i > 1) lines.push(`from :${i - 1}`);
      lines.push('deleteall');
    }
    const fastImport = spawnSync('git', ['fast-import', '--quiet'], {
      cwd: dir,
      input: lines.join('\n') + '\n',
      encoding: 'utf8',
    });
    assert.equal(fastImport.status, 0, 'fast-importでの下準備が成功しているはず');
    git(dir, ['checkout', '-q', 'main']);
    const tipSha = git(dir, ['rev-parse', 'HEAD']).stdout.trim();
    assert.equal(git(dir, ['rev-list', '--count', 'HEAD']).stdout.trim(), String(N));

    // リモートもorigin/main/developも無いので、--not-remotesは全履歴走査に落ちるはず。
    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tipSha, '--not-remotes'], { cwd: dir, encoding: 'utf8' });
    assert.notEqual(res.status, 0, `走査対象が${N}件(上限1000件超)のときはrc≠0で止まるはず`);
    assert.match(res.stderr + res.stdout, /広すぎ/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// ========== Planner実測(2027-01-02)対応: 旧形式(A..B)でも統合枝を除外する回帰試験 ==========
// 既存の枝を更新するpushでは範囲が remote_sha..local_sha になるが、途中でmainを取り込むと
// 「取り込んだmainのコミット」が範囲に入る。mainの履歴にはdocsを名乗るのにコードを含む
// コミットが実在する（実測: HEAD~150..HEADの480コミットで82f6f579aを理由にrc=1）ため、
// そのままでは押す本人に直せない理由でpushが止まる。
// → revListArgsForの文字列分岐(A..B)にも、{tip, notRemotes}分岐と同じ統合枝の除外を足した。

// 「既存の枝」を使い捨てのbareリポジトリで再現する: baseから生やした枝を一度pushしておき
// （＝remote_sha1を作る）、その後origin/mainとその枝それぞれを別々に進める。
function setupExistingBranchFixture() {
  const dir = mkdtempSync(join(tmpdir(), 'docs-existing-branch-'));
  const bareDir = join(dir, 'origin.git');
  spawnSync('git', ['init', '--bare', '-q', '-b', 'main', bareDir]);

  const seed = join(dir, 'seed');
  spawnSync('git', ['init', '-q', '-b', 'main', seed]);
  mkdirSync(join(seed, 'docs'), { recursive: true });
  mkdirSync(join(seed, 'frontend', 'src'), { recursive: true });
  git(seed, ['remote', 'add', 'origin', bareDir]);
  writeFileSync(join(seed, 'docs', 'a.md'), 'base\n');
  git(seed, ['add', 'docs/a.md']);
  git(seed, ['commit', '-m', 'docs: base']);
  git(seed, ['push', '-q', 'origin', 'main']);
  const baseSha = git(seed, ['rev-parse', 'HEAD']).stdout.trim();

  // work: 既存の枝(feature)をbaseから生やし、先に一度pushしておく
  // （「既存の枝を更新するpush」を再現するため、1回目のpushを先に済ませる）。
  const work = join(dir, 'work');
  spawnSync('git', ['init', '-q', '-b', 'main', work]);
  git(work, ['remote', 'add', 'origin', bareDir]);
  git(work, ['fetch', '-q', 'origin', `${baseSha}:refs/remotes/origin/main`]);
  git(work, ['checkout', '-q', '-b', 'feature', 'origin/main']);
  writeFileSync(join(work, 'docs', 'mine1.md'), 'mine1\n');
  git(work, ['add', 'docs/mine1.md']);
  git(work, ['commit', '-m', 'docs: 自分の最初の作業']);
  git(work, ['push', '-q', 'origin', 'feature']);
  const remoteSha1 = git(work, ['rev-parse', 'HEAD']).stdout.trim();

  return { dir, bareDir, seed, work, remoteSha1 };
}

test('Planner実測(2027-01-02): legacy A..B range does not misjudge a BAD commit already merged into origin/main', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, seed, work, remoteSha1 } = setupExistingBranchFixture();
  try {
    // origin/mainにBAD（docs(x):を名乗るのにコードを含む）を足す。
    writeFileSync(join(seed, 'frontend', 'src', 'bad.ts'), 'console.log(1);\n');
    git(seed, ['add', 'frontend/src/bad.ts']);
    git(seed, ['commit', '-m', 'docs(x): 装ったコミット(main側・BAD)']);
    git(seed, ['push', '-q', 'origin', 'main']);

    // 枝側でorigin/mainを取り込む(pushの途中でmainをmergeする運用の再現)。
    git(work, ['fetch', '-q', 'origin', 'main']);
    git(work, ['merge', '-q', '--no-edit', 'origin/main']);
    const localSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, `${remoteSha1}..${localSha}`], {
      cwd: work,
      encoding: 'utf8',
    });
    assert.equal(
      res.status,
      0,
      '統合枝(origin/main)に既に入っているBADは、remote_sha..local_shaの範囲に含まれても誤判定しないはず',
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('Planner実測(2027-01-02): legacy A..B range still blocks a BAD commit not reachable from any integration ref', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, work, remoteSha1 } = setupExistingBranchFixture();
  try {
    // BADを枝自身の新しいコミットとして直接足す(origin/mainからは辿れない＝本物の違反)。
    mkdirSync(join(work, 'frontend', 'src'), { recursive: true });
    writeFileSync(join(work, 'frontend', 'src', 'evil.ts'), 'console.log(2);\n');
    git(work, ['add', 'frontend/src/evil.ts']);
    git(work, ['commit', '--no-verify', '-m', 'docs(x): 装ったコミット(枝自身・BAD)']);
    const localSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, `${remoteSha1}..${localSha}`], {
      cwd: work,
      encoding: 'utf8',
    });
    assert.notEqual(
      res.status,
      0,
      '統合枝に入っていない本物の違反は、remote_sha..local_shaの範囲で検出されるはず',
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('H-2: an unresolvable range is reported as an error (exit != 0), not silently 0 violations', (t) => {
  if (!requireE2EEnv(t)) return;
  const dir = mkdtempSync(join(tmpdir(), 'docs-h2-'));
  try {
    spawnSync('git', ['init', '-q', '-b', 'main', dir]);
    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, 'origin/nonexistent..HEAD'], { cwd: dir, encoding: 'utf8' });
    assert.notEqual(res.status, 0, '範囲が解決できないときは0以外で終わるはず（違反0件と区別する）');
    assert.match(res.stderr + res.stdout, /解決できません/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// 独立審査 H-1(最重要・3回目) 対応: 37件の試験のうち --tip --not-remotes の分岐を通るのは
// 「rcが0であること」の確認だけで、「違反を止めることを確かめる試験」が1本も無かった
// (E2E push試験4本はすべてremote_sha非0＝A..B経路)。新しい枝の経路が違反を止めることを
// 本物のpushで確かめる。
test('H-1(3回目): pushing a brand-new branch with a docs(x)+code commit is blocked and never reaches origin', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    writeFileSync(join(work, 'frontend', 'src', 'evil-newbranch.ts'), 'console.log(8);\n');
    git(work, ['checkout', '-b', 'feature/new-branch-guard-test']);
    git(work, ['add', 'frontend/src/evil-newbranch.ts']);
    const commit = git(work, ['commit', '--no-verify', '-m', 'docs(x): 新しい枝での装ったコミット']);
    assert.equal(commit.status, 0, '下準備のコミット(--no-verify)は成立するはず');

    // remote_shaが全0(新しい枝)の経路を通す: origin側にまだ存在しない枝名でpushする。
    const push = git(work, ['push', 'origin', 'feature/new-branch-guard-test']);
    assert.notEqual(push.status, 0, 'push は0以外で終わるはず');

    const lsRemote = spawnSync('git', ['ls-remote', bareDir, 'refs/heads/feature/new-branch-guard-test'], { encoding: 'utf8' });
    assert.equal(lsRemote.stdout.trim(), '', 'originに新しい枝は作られていないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('H-1(3回目): check-pushed-docs-commits.js --tip --not-remotes blocks a violation unreachable from any remote ref', (t) => {
  if (!requireE2EEnv(t)) return;
  const dir = mkdtempSync(join(tmpdir(), 'docs-tip-direct-'));
  try {
    spawnSync('git', ['init', '-q', '-b', 'main', dir]);
    mkdirSync(join(dir, 'frontend', 'src'), { recursive: true });
    writeFileSync(join(dir, 'frontend', 'src', 'evil-direct.ts'), 'console.log(9);\n');
    git(dir, ['add', 'frontend/src/evil-direct.ts']);
    const commit = git(dir, ['commit', '--no-verify', '-m', 'docs(x): 直接検査用の装ったコミット']);
    assert.equal(commit.status, 0);
    const tip = git(dir, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tip, '--not-remotes'], { cwd: dir, encoding: 'utf8' });
    assert.notEqual(res.status, 0, '--tip --not-remotes はこの違反を検出してrc!=0になるはず（リモートrefが無い=全部除外対象外）');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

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

// ========== 独立審査 L-3 対応: 4経路のうち試験があるのは --amend だけだった ==========
// design.md は rebase reword・cherry-pick・commit --no-verify も「pre-push が止める」と
// 断定しているが、試験が無かった。残り3経路それぞれの push 通し試験を足す。

test('E2E push: rebase -i reword to docs(x): with a code file is blocked at push time', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);

    // 通常のfix型コミット(commit-msgは普通に通す)を作り、rebase -i reword で
    // commit-msgを経由せずdocs(x):に書き換える(非対話でGIT_SEQUENCE_EDITOR/GIT_EDITORを使う)。
    writeFileSync(join(work, 'frontend', 'src', 'evil-reword.ts'), 'console.log(3);\n');
    git(work, ['add', 'frontend/src/evil-reword.ts']);
    let commit = git(work, ['commit', '-m', 'fix: 一時的な型(reword前)']);
    assert.equal(commit.status, 0, '下準備のfixコミットは成立するはず');

    const rebase = gitEnv(work, ['rebase', '-i', 'HEAD~1'], {
      GIT_SEQUENCE_EDITOR: "sed -i '1s/^pick/reword/'",
      GIT_EDITOR: 'bash -c \'printf "%s\\n" "docs(x): 装ったreword" > "$1"\' --',
    });
    assert.equal(rebase.status, 0, 'rebase -i reword そのものはcommit-msgを経由しないので成立するはず');

    const push = git(work, ['push', 'origin', 'main']);
    assert.notEqual(push.status, 0, 'push は0以外で終わるはず');
    assert.equal(remoteMainSha(bareDir), baseSha, 'originのmainは進んでいないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('E2E push: cherry-pick of a docs(x): commit with a code file is blocked at push time', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);

    // 「既にdocs(x):名義でコードを含んでしまっている」コミットをside branchに作る
    // (作成そのものは --no-verify で素通しする。狙いはcherry-pick自体が
    // commit-msgを経由しないこと=commit-treeの速い経路を通ることの確認のため)。
    git(work, ['checkout', '-b', 'side']);
    writeFileSync(join(work, 'frontend', 'src', 'evil-cherry.ts'), 'console.log(4);\n');
    git(work, ['add', 'frontend/src/evil-cherry.ts']);
    const sideCommit = git(work, ['commit', '--no-verify', '-m', 'docs(x): 装ったコミット(cherry-pick元)']);
    assert.equal(sideCommit.status, 0);
    const badSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();
    git(work, ['checkout', 'main']);

    const cherryPick = git(work, ['cherry-pick', badSha]);
    assert.equal(cherryPick.status, 0, 'cherry-pick そのものはcommit-msgを経由しないので成立するはず');

    const push = git(work, ['push', 'origin', 'main']);
    assert.notEqual(push.status, 0, 'push は0以外で終わるはず');
    assert.equal(remoteMainSha(bareDir), baseSha, 'originのmainは進んでいないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('E2E push: commit --no-verify with a docs(x): message and a code file is blocked at push time', (t) => {
  if (!requireE2EEnv(t)) return;

  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);

    writeFileSync(join(work, 'frontend', 'src', 'evil-noverify.ts'), 'console.log(5);\n');
    git(work, ['add', 'frontend/src/evil-noverify.ts']);
    const commit = git(work, ['commit', '--no-verify', '-m', 'docs(x): --no-verifyで装ったコミット']);
    assert.equal(commit.status, 0, '--no-verify そのものはcommit-msgを経由しないので成立するはず');

    const push = git(work, ['push', 'origin', 'main']);
    assert.notEqual(push.status, 0, 'push は0以外で終わるはず');
    assert.equal(remoteMainSha(bareDir), baseSha, 'originのmainは進んでいないはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// ========== 独立審査(4回目) M-3 対応: 同名のタグ／ローカル枝で関所が無力化されないことの回帰試験 ==========
// `git rev-parse --verify origin/main` は refs/tags/origin/main を refs/remotes/origin/main
// より先に解決する(gitのref優先順位)。origin/mainという名のタグを違反コミット自身に
// 向けて作ると、旧来の(完全修飾していない)INTEGRATION_REFSでは `--not origin/main` が
// タグの指すコミット(=違反そのもの)を除外してしまい、関所が無力化されていた(Planner実測)。
// INTEGRATION_REFSを完全修飾(refs/remotes/...)にしたので、同名のタグがあっても
// 常にリモート追跡refを指し、無力化されないことを両方の経路(旧形式・新形式)で確認する。

test('M-3(4回目): a local tag literally named "origin/main" pointing at the violation does not neutralize the legacy A..B range', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, work, bareDir } = setupPushFixture();
  try {
    const baseSha = remoteMainSha(bareDir);
    writeFileSync(join(work, 'frontend', 'src', 'evil-tag-legacy.ts'), 'console.log(6);\n');
    git(work, ['add', 'frontend/src/evil-tag-legacy.ts']);
    const commit = git(work, ['commit', '--no-verify', '-m', 'docs(x): タグ無力化検証(BAD・legacy形式)']);
    assert.equal(commit.status, 0, '下準備のコミット(--no-verify)は成立するはず');
    const tipSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    // origin/mainという名のタグを、違反コミット自身に向けて作る(無力化の再現条件)。
    const tag = git(work, ['tag', 'origin/main', tipSha]);
    assert.equal(tag.status, 0, 'タグ作成は成立するはず');

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, `${baseSha}..${tipSha}`], { cwd: work, encoding: 'utf8' });
    assert.notEqual(res.status, 0, 'origin/mainという名のタグがあっても、旧形式(A..B)はBADを検出し続けるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('M-3(4回目): a local tag literally named "origin/main" pointing at the violation does not neutralize --tip --not-remotes', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, work } = setupPushFixture();
  try {
    writeFileSync(join(work, 'frontend', 'src', 'evil-tag-tip.ts'), 'console.log(7);\n');
    git(work, ['add', 'frontend/src/evil-tag-tip.ts']);
    const commit = git(work, ['commit', '--no-verify', '-m', 'docs(x): タグ無力化検証(BAD・tip形式)']);
    assert.equal(commit.status, 0, '下準備のコミット(--no-verify)は成立するはず');
    const tipSha = git(work, ['rev-parse', 'HEAD']).stdout.trim();

    const tag = git(work, ['tag', 'origin/main', tipSha]);
    assert.equal(tag.status, 0, 'タグ作成は成立するはず');

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tipSha, '--not-remotes'], { cwd: work, encoding: 'utf8' });
    assert.notEqual(res.status, 0, 'origin/mainという名のタグがあっても、--tip --not-remotes形式はBADを検出し続けるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// ========== 独立審査(4回目) M-1 対応: legacy-bare分岐(文字列spec・統合枝も無い)に試験が無かった ==========
// revListArgsFor()の文字列spec分岐のうち、統合枝が1本も無いときの `return ['rev-list', spec];`
// (legacy-bare分岐)は、rev-list自体が失敗する(スロー)試験でしか通っておらず、
// 「実際に違反を検出する／記録だけなら通す」という本来の動作を確かめる試験が無かった
// (審査が分岐カバレッジを計装して実測: 到達1回。`'--max-count=0'`を足す1トークン変異でも
// 43/43緑のまま)。統合枝もリモートも一切無い使い捨てrepoで、この分岐を直接通す。

function setupNoIntegrationRefsFixture() {
  const dir = mkdtempSync(join(tmpdir(), 'docs-no-integration-refs-'));
  spawnSync('git', ['init', '-q', '-b', 'main', dir]);
  mkdirSync(join(dir, 'docs'), { recursive: true });
  mkdirSync(join(dir, 'frontend', 'src'), { recursive: true });
  writeFileSync(join(dir, 'docs', 'base.md'), 'base\n');
  git(dir, ['add', 'docs/base.md']);
  git(dir, ['commit', '-m', 'docs: base']);
  const baseSha = git(dir, ['rev-parse', 'HEAD']).stdout.trim();
  return { dir, baseSha };
}

test('M-1(4回目): legacy A..B range blocks a real violation with no integration refs at all (legacy-bare branch)', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, baseSha } = setupNoIntegrationRefsFixture();
  try {
    writeFileSync(join(dir, 'frontend', 'src', 'evil-bare.ts'), 'console.log(10);\n');
    git(dir, ['add', 'frontend/src/evil-bare.ts']);
    const commit = git(dir, ['commit', '--no-verify', '-m', 'docs(x): legacy-bare検証(BAD)']);
    assert.equal(commit.status, 0, '下準備のコミット(--no-verify)は成立するはず');
    const tipSha = git(dir, ['rev-parse', 'HEAD']).stdout.trim();

    // origin自体を作っていないので refs/remotes/origin/main・develop はどちらも存在しない。
    // 文字列spec分岐の「統合枝が1本も無い」legacy-bare経路(`return ['rev-list', spec];`)を通す。
    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, `${baseSha}..${tipSha}`], { cwd: dir, encoding: 'utf8' });
    assert.notEqual(res.status, 0, '統合枝が無くても、枝自身の違反はlegacy-bare経路で検出されるはず');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('M-1(4回目): legacy A..B range still passes a docs-only commit with no integration refs at all (legacy-bare branch)', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, baseSha } = setupNoIntegrationRefsFixture();
  try {
    writeFileSync(join(dir, 'docs', 'more.md'), 'more\n');
    git(dir, ['add', 'docs/more.md']);
    const commit = git(dir, ['commit', '-m', 'docs: legacy-bare検証(記録のみ)']);
    assert.equal(commit.status, 0);
    const tipSha = git(dir, ['rev-parse', 'HEAD']).stdout.trim();

    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, `${baseSha}..${tipSha}`], { cwd: dir, encoding: 'utf8' });
    assert.equal(res.status, 0, '記録だけのコミットはlegacy-bare経路でも通るはず(誤判定しない)');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// ========== 独立審査(4回目) L-1 対応: MAX_SCAN の境界(1000件は通る・1001件は止まる) ==========
// `shas.length > MAX_SCAN` の `>` を `>=` に変える1トークン変異は43/43緑のままだった
// (既存のH-1(3回目)試験は1200件=明らかに超過なので、`>`/`>=`どちらでも赤にならない)。
// ちょうど境界(1000件・1001件)を使い捨てrepoで再現し、`>` であって `>=` ではないことを確認する。

function setupFastImportCommits(n, messagePrefix) {
  const dir = mkdtempSync(join(tmpdir(), 'docs-max-scan-boundary-'));
  spawnSync('git', ['init', '-q', '-b', 'main', dir]);
  const lines = [];
  for (let i = 1; i <= n; i++) {
    lines.push('commit refs/heads/main');
    lines.push(`mark :${i}`);
    lines.push('committer tester <tester@example.com> 1700000000 +0900');
    lines.push('data <<EOF', `${messagePrefix} ${i}`, 'EOF');
    if (i > 1) lines.push(`from :${i - 1}`);
    lines.push('deleteall');
  }
  const fastImport = spawnSync('git', ['fast-import', '--quiet'], {
    cwd: dir,
    input: lines.join('\n') + '\n',
    encoding: 'utf8',
  });
  assert.equal(fastImport.status, 0, 'fast-importでの下準備が成功しているはず');
  git(dir, ['checkout', '-q', 'main']);
  const tipSha = git(dir, ['rev-parse', 'HEAD']).stdout.trim();
  assert.equal(git(dir, ['rev-list', '--count', 'HEAD']).stdout.trim(), String(n));
  return { dir, tipSha };
}

test('L-1(4回目): MAX_SCAN boundary: exactly 1000 commits (no integration refs, no remotes) passes', (t) => {
  if (!requireE2EEnv(t)) return;
  // fix: 型(docsではない)なので、検出されるとしたらMAX_SCANの超過判定だけが理由になる。
  const { dir, tipSha } = setupFastImportCommits(1000, 'fix: bulk');
  try {
    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tipSha, '--not-remotes'], { cwd: dir, encoding: 'utf8' });
    assert.equal(res.status, 0, '1000件(上限ちょうど)は超過ではないので通るはず(`>`であって`>=`ではない)');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('L-1(4回目): MAX_SCAN boundary: 1001 commits (no integration refs, no remotes) fails loudly', (t) => {
  if (!requireE2EEnv(t)) return;
  const { dir, tipSha } = setupFastImportCommits(1001, 'fix: bulk');
  try {
    const res = spawnSync('node', [REAL_PUSHED_DOCS_GUARD, '--tip', tipSha, '--not-remotes'], { cwd: dir, encoding: 'utf8' });
    assert.notEqual(res.status, 0, '1001件(上限超過)はScanTooLargeErrorで止まるはず');
    assert.match(res.stderr + res.stdout, /広すぎ/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// ========== 独立審査 M-2 対応: skip の無効化検知（ファイル末尾。他の全試験の後に実行される） ==========
// process.platform とは別の出どころ（node:os の platform()）で実際の環境を確認し、
// 実際は win32 でないのに e2eEnvSkipCount が1件でも増えていたら、
// requireE2EEnv() の win32判定そのものが変異で壊されている(=本来 assert.fail() すべき
// 状況が無条件skipにすり替わっている)ことを示すため、ここで赤にする。
test('M-2: no E2E test was silently skipped on a non-Windows environment', () => {
  const actuallyWin32 = osPlatform() === 'win32';
  if (!actuallyWin32) {
    assert.equal(
      e2eEnvSkipCount,
      0,
      `os.platform()は${osPlatform()}でwin32ではないのに、${e2eEnvSkipCount}件のE2E試験がskipされました` +
      '(requireE2EEnv()のwin32判定が壊されている疑い)',
    );
  }
});
