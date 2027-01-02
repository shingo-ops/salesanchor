/**
 * test-repo-guards.js
 *
 * 独立審査 M-6 対応: `scripts/dev/test_executor_preflight_freshness.sh` と
 * `scripts/dev/test_lessons_view_root.sh` はシェルの試験で、それらを走らせる
 * `.github/workflows/executor-preflight-test.yml` は main の必須チェック17本に
 * 入っていない（実測）。つまり鮮度・教訓の束ね表示の守り手は赤でもマージできてしまう。
 *
 * 一方 `frontend/scripts/test-*.js` は `test:scripts` → `check:all` →
 * `e2e.yml` の lint-run（集約: 必須チェック「Lint & Dark Mode Check (ADR-067)」）を
 * 経由して必須チェックに入っている。ここから2本のシェル試験を spawnSync で実行することで、
 * 必須チェック経由でも鮮度・教訓の守り手が効くようにする。
 *
 * 独立審査 L-7 対応: 「最終判定行（PASS n/n）を消すと exit code 0 になる」壊れ方も、
 * exit code だけでなく出力の "PASS n/n"（n は等しい）行の有無まで確認することで塞ぐ。
 *
 * 独立審査(4回目) M-2 対応【訂正】: 上の assertAllPassed() は実際には
 * "PASS n/n" の n どうし（pass と total）が等しいかしか見ておらず、
 * シェル試験側の `EXPECTED_N` 判定ブロック（試験の総数が増減していないかを見る守り手）を
 * 丸ごと消しても、総数が変わらない限りここでは検知できなかった（design.mdの
 * 「frontend/scripts/test-repo-guards.js が件数を照合」という記述は誤りだった）。
 * → シェル試験ファイルの `EXPECTED_N=<数字>` の行を読み取り、出力の "PASS n/n" の n と
 *   突き合わせる。値の正本はシェル側の `EXPECTED_N=` 1か所のままで、ここは読むだけ
 *   （二重管理にしない）。これにより、シェル側の判定ブロックが消されて総数だけが
 *   ずれた場合も、ここが独立に検知する。
 *
 * 実行方法: node --test scripts/test-repo-guards.js
 * （test:scripts が scripts/test-*.js を自動で拾うため check:all から自動実行される）
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { platform as osPlatform } from 'node:os';

// frontend/scripts/ の2つ上がリポジトリ root（check-claude-size.js と同じ型）
const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');

// シェル試験ファイル自身から `EXPECTED_N=<数字>` の行を読み取る（正本はシェル側のまま）。
function readExpectedN(relPath) {
  const content = readFileSync(join(REPO_ROOT, relPath), 'utf8');
  const match = content.match(/^EXPECTED_N=(\d+)/m);
  assert.ok(match, `${relPath}: "EXPECTED_N=<数字>" の行が見当たりません`);
  return Number(match[1]);
}

/**
 * シェル試験の出力から最終判定行 "PASS n/n"（n は等しい数字）を取り出して確認する。
 * 行が無い、または n が一致しない場合は throw する。
 * さらに、その n がシェル試験ファイル側の EXPECTED_N と一致することも確認する
 * （独立審査(4回目)M-2対応。総数の正本はシェル側のまま、ここは読んで突き合わせるだけ）。
 */
function assertAllPassed(output, label, expectedN) {
  const match = output.match(/^PASS (\d+)\/(\d+)$/m);
  assert.ok(match, `${label}: 最終判定行 "PASS n/n" が見当たりません\n--- output ---\n${output}`);
  const [, pass, total] = match;
  assert.equal(pass, total, `${label}: PASS ${pass}/${total} — 全件緑ではありません`);
  assert.equal(
    Number(total),
    expectedN,
    `${label}: PASS n/n の n(${total}) がシェル試験側の EXPECTED_N(${expectedN}) と一致しません` +
    '(試験を消す/増やす変異・EXPECTED_N判定ブロックの削除を検知するための突き合わせ)',
  );
}

// 独立審査 M-2 対応: `process.platform === 'win32'` 判定を `if (true)` 等の1トークン変異で
// 無効化されると、bashが普通に使える環境でも無条件skipになりexit 0のままになる。
// skip回数を数えておき、末尾の別試験で「process.platformとは別の出どころ（node:os の
// platform()）で実際はwin32でないのにskipが発生していたら赤にする」形で検知する。
let shellGuardSkipCount = 0;

function runShellGuard(relPath, label, t) {
  if (process.platform === 'win32') {
    shellGuardSkipCount++;
    t.skip('Windows環境のためスキップ（bashが無い前提）');
    return;
  }
  const expectedN = readExpectedN(relPath);
  const res = spawnSync('bash', [join(REPO_ROOT, relPath)], { encoding: 'utf8' });
  assert.equal(
    res.status,
    0,
    `${label}: exit code が0ではありません(${res.status})\n--- stdout ---\n${res.stdout}\n--- stderr ---\n${res.stderr}`,
  );
  assertAllPassed(res.stdout, label, expectedN);
}

test('scripts/dev/test_executor_preflight_freshness.sh passes entirely', (t) => {
  runShellGuard('scripts/dev/test_executor_preflight_freshness.sh', 'freshness', t);
});

test('scripts/dev/test_lessons_view_root.sh passes entirely', (t) => {
  runShellGuard('scripts/dev/test_lessons_view_root.sh', 'lessons-view-root', t);
});

test('M-2: no shell guard was silently skipped on a non-Windows environment', () => {
  const actuallyWin32 = osPlatform() === 'win32';
  if (!actuallyWin32) {
    assert.equal(
      shellGuardSkipCount,
      0,
      `os.platform()は${osPlatform()}でwin32ではないのに、${shellGuardSkipCount}件のシェル試験がskipされました` +
      '(runShellGuard()のwin32判定が壊されている疑い)',
    );
  }
});
