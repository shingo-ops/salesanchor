/**
 * check-sse-abort-signal.js の守り手（docs/handoff/sse-jitter-and-guard/design.md §5 #12〜#14）。
 * 検査が「壊れたコードを本当に赤にするか」を、わざと壊した見本（一時ディレクトリ）で確かめる。
 *
 * 実行方法: node --test scripts/test-check-sse-abort-signal.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, mkdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { checkSseAbortSignal } from './check-sse-abort-signal.js';

const GOOD_SAMPLE = `
export function connect() {
  const controller = new AbortController();
  fetch("/api/v1/events/stream", {
    headers: { Accept: "text/event-stream" },
    signal: controller.signal,
  });
  return () => controller.abort();
}
`;

// #13: text/event-stream を使うが signal を渡さない見本 → 赤になるはず
// (signal 不足だけを単独で見るため、abort 自体は別途呼んでおく)
const MISSING_SIGNAL_SAMPLE = `
export function connect() {
  const controller = new AbortController();
  fetch("/api/v1/events/stream", {
    headers: { Accept: "text/event-stream" },
  });
  return () => controller.abort();
}
`;

// #14: signal は渡すが後片付けで abort() しない見本 → 赤になるはず
// (コメントにも中断系の呼び出し文字列を書かない。文字列一致の検査なので
// コメント中の文字列で誤って合格してしまわないようにするため)
const MISSING_ABORT_SAMPLE = `
export function connect() {
  const controller = new AbortController();
  fetch("/api/v1/events/stream", {
    headers: { Accept: "text/event-stream" },
    signal: controller.signal,
  });
  return () => {
    // 後片付けで中断しない意図的な見本
  };
}
`;

// SSE を使わない見本（check-content-toolbar.js の対象外にあたる、安全な別の書き方）
const NON_SSE_SAMPLE = `
export function fetchOnce() {
  return fetch("/api/v1/leads");
}
`;

async function fixture(t, files) {
  const dir = await mkdtemp(join(tmpdir(), 'sse-abort-signal-test-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  for (const [relPath, content] of Object.entries(files)) {
    const fullPath = join(dir, relPath);
    await mkdir(join(fullPath, '..'), { recursive: true });
    await writeFile(fullPath, content);
  }
  return dir;
}

test('#12 the current two real files pass (no baseline needed)', async (t) => {
  // design.md: 基準表（baseline）を作らない。今の2か所（useSSE.ts・RealtimeProvider.tsx）は
  // どちらも signal と abort() を持つので、本物の src に対してそのまま合格するはず。
  const repoRoot = new URL('../..', import.meta.url).pathname;
  const srcDir = join(repoRoot, 'frontend', 'src');
  const { checked, violations } = checkSseAbortSignal(srcDir);

  assert.deepEqual(violations, []);
  assert.equal(checked, 2); // useSSE.ts と RealtimeProvider.tsx の2件のみ（recon.md §1 で全数確認済み）
});

test('a file without text/event-stream is not checked at all (no false positive)', async (t) => {
  const dir = await fixture(t, { 'safe.ts': NON_SSE_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 0);
  assert.deepEqual(violations, []);
});

test('a well-formed SSE connection (signal + abort) passes', async (t) => {
  const dir = await fixture(t, { 'good.ts': GOOD_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  assert.deepEqual(violations, []);
});

test('#13 text/event-stream without signal fails', async (t) => {
  const dir = await fixture(t, { 'missing-signal.ts': MISSING_SIGNAL_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  assert.equal(violations.length, 1);
  assert.match(violations[0].reason, /signal/);
});

test('#14 text/event-stream with signal but without abort() fails', async (t) => {
  const dir = await fixture(t, { 'missing-abort.ts': MISSING_ABORT_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  assert.equal(violations.length, 1);
  assert.match(violations[0].reason, /abort/);
});

test('a file missing both signal and abort() reports both violations', async (t) => {
  const bothMissing = `
export function connect() {
  fetch("/x", { headers: { Accept: "text/event-stream" } });
}
`;
  const dir = await fixture(t, { 'missing-both.ts': bothMissing });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  assert.equal(violations.length, 2);
});

test('node_modules is skipped even if it contains a matching file', async (t) => {
  const dir = await fixture(t, {
    'node_modules/some-lib/index.ts': MISSING_SIGNAL_SAMPLE,
    'good.ts': GOOD_SAMPLE,
  });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1); // good.ts のみ（node_modules は対象外）
  assert.deepEqual(violations, []);
});
