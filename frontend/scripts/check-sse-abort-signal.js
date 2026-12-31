#!/usr/bin/env node
/**
 * check-sse-abort-signal.js
 *
 * 常時接続（SSE）を使っている箇所だけを対象に、中断の仕組みがあるかを機械で確認する。
 * 対象は次の2つの書き方（recon.md §1 で全数確認したのと同じ網）:
 *   - fetch + `Accept: text/event-stream`（現状の2か所）
 *       1. fetch に中断の合図（signal）を渡しているか
 *       2. 後片付けで中断している（.abort() を呼んでいる）か
 *   - `new EventSource(...)`（現状は未使用。将来の追加に備える）
 *       3. 後片付けで中断している（.close() を呼んでいる。EventSource に signal は無い）
 *
 * 経緯: 2026-12-31 に常時接続が溜まってテナント単位の上限（10本）に達する障害が発生（PR #6098 で解消）。
 * 本検査はその再発防止（docs/handoff/sse-jitter-and-guard/design.md 判断4・判断5）。
 *
 * 対象を SSE（text/event-stream・EventSource）に絞る理由（広く `fetch` 全体に課さない理由）:
 * 安全な別の書き方（印で上書きを防ぐ方式。実例 StaffJoinPage.tsx）まで赤になってしまうため。
 * 詳細: docs/handoff/sse-jitter-and-guard/recon.md §3
 *
 * 基準表（baseline）は作らない。いま該当する2か所（useSSE.ts・RealtimeProvider.tsx）は
 * どちらも合格するため、「今は全部合格、将来足したものだけが赤になる」状態から始められる。
 *
 * 独立審査（B-2）での指摘を受けて追加した安全策: 対象が0件（checked===0）のときも赤にする。
 * 本物の文字列一致検査は「分割して書く」等ですり抜けられる（例: `"text/event" + "-stream"`）。
 * すり抜けられて対象が消えたのか、本当に常時接続が無くなったのかは区別できないため、
 * どちらであっても「見張りが空振りしている」こと自体を異常として扱う。
 *
 * 注意（独立審査 B-4 で指摘・言い過ぎの訂正）: この検査は文字列一致によるファイル単位の判定であり、
 * 「ファイル内に signal: や .abort( が存在するか」しか見ていない。同じファイルの別の fetch 呼び出しが
 * たまたま条件を満たす（すり抜け型 (c)）・型注釈やコメントの中の文字列に反応する（すり抜け型 (b)）
 * といった、個々の呼び出し単位までは対応できていない（詳細: design.md 弊害・トレードオフ欄）。
 *
 * 使用方法: node scripts/check-sse-abort-signal.js
 * CI: npm run check:sse-abort-signal（check:all に含まれる）
 */

import { readFileSync, readdirSync, statSync } from 'node:fs';
import { realpath } from 'node:fs/promises';
import { join, relative, resolve } from 'node:path';
import { execSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const SSE_FETCH_MARKER = 'text/event-stream';
const EVENT_SOURCE_PATTERN = /\bnew\s+EventSource\s*\(/;
const SIGNAL_PATTERN = /\bsignal\s*:/;
const ABORT_PATTERN = /\.abort\s*\(/;
const CLOSE_PATTERN = /\.close\s*\(/;
const TARGET_EXTENSIONS = ['.ts', '.tsx'];

function walk(dir) {
  const results = [];
  for (const entry of readdirSync(dir)) {
    if (entry === 'node_modules') continue;
    const fullPath = join(dir, entry);
    const stat = statSync(fullPath);
    if (stat.isDirectory()) {
      results.push(...walk(fullPath));
    } else if (TARGET_EXTENSIONS.some((ext) => entry.endsWith(ext))) {
      results.push(fullPath);
    }
  }
  return results;
}

/**
 * srcDir 配下の .ts/.tsx のうち常時接続（text/event-stream・EventSource）を使っているファイルを
 * 調べ、signal を渡していない・abort()/close() していないものを違反として集めて返す。
 * 対象が0件（checked===0）のときも、見張りが空振りした異常として違反に数える。
 *
 * 戻り値: { checked: 常時接続を使っているファイル数, violations: [{ file, reason }] }
 */
export function checkSseAbortSignal(srcDir) {
  const files = walk(srcDir);
  const violations = [];
  let checked = 0;

  for (const file of files) {
    const content = readFileSync(file, 'utf8');
    const usesFetchSse = content.includes(SSE_FETCH_MARKER);
    const usesEventSource = EVENT_SOURCE_PATTERN.test(content);
    if (!usesFetchSse && !usesEventSource) continue;
    checked++;

    if (usesFetchSse) {
      if (!SIGNAL_PATTERN.test(content)) {
        violations.push({ file, reason: 'fetch に signal（中断の合図）を渡していない' });
      }
      if (!ABORT_PATTERN.test(content)) {
        violations.push({ file, reason: '後片付けで .abort() を呼んでいない' });
      }
    }
    if (usesEventSource) {
      if (!CLOSE_PATTERN.test(content)) {
        violations.push({ file, reason: 'EventSource の後片付けで .close() を呼んでいない' });
      }
    }
  }

  if (checked === 0) {
    violations.push({
      file: srcDir,
      reason:
        '常時接続（text/event-stream・EventSource）の使用箇所が0件。見張りの対象が消えた' +
        '（検査をすり抜けた可能性と区別できないため、異常として扱う）',
    });
  }

  return { checked, violations };
}

function main() {
  const repoRoot = execSync('git rev-parse --show-toplevel', { encoding: 'utf8' }).trim();
  const srcDir = join(repoRoot, 'frontend', 'src');
  const { checked, violations } = checkSseAbortSignal(srcDir);

  if (violations.length > 0) {
    console.error('❌ SSE 中断チェック FAILED: 常時接続（text/event-stream・EventSource）に中断の仕組みがありません');
    console.error('   fetch は AbortController の signal を渡し、後片付けで abort()（EventSource は close()）すること');
    console.error('');
    for (const v of violations) {
      console.error(`   ${relative(repoRoot, v.file)}: ${v.reason}`);
    }
    console.error('');
    process.exitCode = 1;
    return;
  }

  console.log(`✅ SSE 中断チェック PASSED（常時接続 使用 ${checked} 件、すべて signal/abort・close あり）`);
  process.exitCode = 0;
}

const entryPath = process.argv[1] ? await realpath(resolve(process.argv[1])).catch(() => undefined) : undefined;
if (entryPath && import.meta.url === pathToFileURL(entryPath).href) {
  main();
}
