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
 * 実行方法: node --test scripts/test-repo-guards.js
 * （test:scripts が scripts/test-*.js を自動で拾うため check:all から自動実行される）
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { platform as osPlatform } from 'node:os';

// frontend/scripts/ の2つ上がリポジトリ root（check-claude-size.js と同じ型）
const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');

/**
 * シェル試験の出力から最終判定行 "PASS n/n"（n は等しい数字）を取り出して確認する。
 * 行が無い、または n が一致しない場合は throw する。
 */
function assertAllPassed(output, label) {
  const match = output.match(/^PASS (\d+)\/(\d+)$/m);
  assert.ok(match, `${label}: 最終判定行 "PASS n/n" が見当たりません\n--- output ---\n${output}`);
  const [, pass, total] = match;
  assert.equal(pass, total, `${label}: PASS ${pass}/${total} — 全件緑ではありません`);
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
  const res = spawnSync('bash', [join(REPO_ROOT, relPath)], { encoding: 'utf8' });
  assert.equal(
    res.status,
    0,
    `${label}: exit code が0ではありません(${res.status})\n--- stdout ---\n${res.stdout}\n--- stderr ---\n${res.stderr}`,
  );
  assertAllPassed(res.stdout, label);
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
