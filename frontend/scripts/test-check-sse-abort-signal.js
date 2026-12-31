/**
 * check-sse-abort-signal.js の守り手（docs/handoff/sse-jitter-and-guard/design.md §5 #12〜#14、
 * および独立審査 B-1〜B-4 の指摘への対応）。
 * 検査が「壊れたコードを本当に赤にするか」を、わざと壊した見本（一時ディレクトリ）で確かめる。
 *
 * 実行方法: node --test scripts/test-check-sse-abort-signal.js
 * （独立審査 B-1 の指摘を受け、frontend/package.json の test:scripts から
 *   node --test scripts/test-*.js として check:all に組み込み済み。これ単体では
 *   どこからも実行されないという元の欠陥は解消済み。）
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

// SSE（text/event-stream・EventSource のどちらも）を使わない見本。
// 安全な別の書き方（例: StaffJoinPage.tsx の「印で上書きを防ぐ方式」）はこちらに該当し、対象外になるはず。
const NON_SSE_SAMPLE = `
export function fetchOnce() {
  return fetch("/api/v1/leads");
}
`;

// EventSource を使うが後片付けで close() しない見本 → 赤になるはず（独立審査 B-2）
const EVENT_SOURCE_MISSING_CLOSE_SAMPLE = `
export function connect() {
  const source = new EventSource("/api/v1/events/stream");
  return () => {
    // close() を呼ばない意図的な見本
  };
}
`;

// EventSource を使い、後片付けで close() する見本 → 合格するはず
const EVENT_SOURCE_GOOD_SAMPLE = `
export function connect() {
  const source = new EventSource("/api/v1/events/stream");
  return () => source.close();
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

test('a file without SSE (text/event-stream・EventSource どちらも無し) is not checked (no false positive)', async (t) => {
  // NON_SSE_SAMPLE 単体だと checked が 0 になり、独立審査 B-2 の「対象0件は赤」ルールに
  // 引っかかってしまう（それはそれで正しい挙動だが、この試験の狙いとは別物）。
  // ここで見たいのは「SSE を使わないファイルは対象から正しく除外される（誤検知しない）」ことなので、
  // 対象が0件にならないよう GOOD_SAMPLE を同じディレクトリに同居させる。
  const dir = await fixture(t, { 'safe.ts': NON_SSE_SAMPLE, 'good.ts': GOOD_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1); // good.ts のみが対象（safe.ts は対象外）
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

// 独立審査 B-2 への対応: 対象が0件のときも赤にする（見張りが空振りしていること自体を異常として扱う）。
// 審査役の実測: Accept を "text/event" + "-stream" と分けただけ・new EventSource(...) 未対応、
// のどちらも checked:0・violations:[] で合格していた。
test('B-2: zero connections checked is itself a failure (the watch went blind)', async (t) => {
  const dir = await fixture(t, { 'safe.ts': NON_SSE_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 0);
  assert.equal(violations.length, 1);
  assert.match(violations[0].reason, /0件/);
});

// 独立審査 B-2 への対応: EventSource も対象に含める（recon.md §1 は
// 「text/event-stream または EventSource」で全数確認している）。
test('B-2: new EventSource(...) without close() fails', async (t) => {
  const dir = await fixture(t, { 'event-source.ts': EVENT_SOURCE_MISSING_CLOSE_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  assert.equal(violations.length, 1);
  assert.match(violations[0].reason, /close/);
});

test('B-2: new EventSource(...) with close() passes', async (t) => {
  const dir = await fixture(t, { 'event-source.ts': EVENT_SOURCE_GOOD_SAMPLE });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  assert.deepEqual(violations, []);
});

// 独立審査 B-4 への対応（既知の抜け道（c）を記録として固定する。直してはいない）。
// この検査はファイル単位の文字列一致であり、呼び出し単位の対応付けはしていない。
// そのため、同じファイルの中に「signal も abort() も持つ別の（無関係な）fetch」があると、
// 本当は中断の仕組みを持たない SSE の fetch 呼び出しが同居していても、ファイル全体としては
// 合格してしまう。これは design.md の弊害・トレードオフ欄に記録した既知の限界であり、
// このテストはそれが「直っていない」ことを固定する（将来直したらこのテストを更新すること）。
test('known gap (c): a second, unrelated fetch with signal+abort in the same file lets a non-compliant SSE fetch slip through', async (t) => {
  const sameFileBypass = `
export function unrelatedCancellableFetch() {
  const controller = new AbortController();
  fetch("/api/v1/leads", { signal: controller.signal });
  return () => controller.abort();
}

export function connectSse() {
  // このSSE接続自体には signal も abort() も無いが、
  // 上の無関係な fetch のおかげでファイル全体としては両方の文字列が存在してしまう。
  return fetch("/api/v1/events/stream", { headers: { Accept: "text/event-stream" } });
}
`;
  const dir = await fixture(t, { 'bypass.ts': sameFileBypass });
  const { checked, violations } = checkSseAbortSignal(dir);
  assert.equal(checked, 1);
  // 既知の抜け道: 本来は赤になるべきだが、現状の実装ではすり抜けて合格してしまう。
  assert.deepEqual(violations, []);
});
