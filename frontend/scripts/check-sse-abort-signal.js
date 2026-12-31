#!/usr/bin/env node
/**
 * check-sse-abort-signal.js
 *
 * text/event-stream（SSE・常時接続）を使っている箇所だけを対象に、
 *   1. fetch に中断の合図（signal）を渡しているか
 *   2. 後片付けで中断している（.abort() を呼んでいる）か
 * を機械で確認する。
 *
 * 経緯: 2026-12-31 に常時接続が溜まってテナント単位の上限（10本）に達する障害が発生（PR #6098 で解消）。
 * 本検査はその再発防止（docs/handoff/sse-jitter-and-guard/design.md 判断4・判断5）。
 *
 * 対象を text/event-stream に絞る理由（広く `fetch` 全体に課さない理由）:
 * 安全な別の書き方（印で上書きを防ぐ方式。実例 StaffJoinPage.tsx）まで赤になってしまうため。
 * 詳細: docs/handoff/sse-jitter-and-guard/recon.md §3
 *
 * 基準表（baseline）は作らない。いま該当する2か所（useSSE.ts・RealtimeProvider.tsx）は
 * どちらも合格するため、「今は全部合格、将来足したものだけが赤になる」状態から始められる。
 *
 * 使用方法: node scripts/check-sse-abort-signal.js
 * CI: npm run check:sse-abort-signal（check:all に含まれる）
 */

import { readFileSync, readdirSync, statSync } from 'node:fs';
import { realpath } from 'node:fs/promises';
import { join, relative, resolve } from 'node:path';
import { execSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const SSE_MARKER = 'text/event-stream';
const SIGNAL_PATTERN = /\bsignal\s*:/;
const ABORT_PATTERN = /\.abort\s*\(/;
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
 * srcDir 配下の .ts/.tsx のうち text/event-stream を使っているファイルを調べ、
 * signal を渡していない・abort() していないものを違反として集めて返す。
 *
 * 戻り値: { checked: SSE を使っているファイル数, violations: [{ file, reason }] }
 */
export function checkSseAbortSignal(srcDir) {
  const files = walk(srcDir);
  const violations = [];
  let checked = 0;

  for (const file of files) {
    const content = readFileSync(file, 'utf8');
    if (!content.includes(SSE_MARKER)) continue;
    checked++;

    if (!SIGNAL_PATTERN.test(content)) {
      violations.push({ file, reason: 'fetch に signal（中断の合図）を渡していない' });
    }
    if (!ABORT_PATTERN.test(content)) {
      violations.push({ file, reason: '後片付けで .abort() を呼んでいない' });
    }
  }

  return { checked, violations };
}

function main() {
  const repoRoot = execSync('git rev-parse --show-toplevel', { encoding: 'utf8' }).trim();
  const srcDir = join(repoRoot, 'frontend', 'src');
  const { checked, violations } = checkSseAbortSignal(srcDir);

  if (violations.length > 0) {
    console.error('❌ SSE 中断チェック FAILED: text/event-stream を使う常時接続に中断の仕組みがありません');
    console.error('   常時接続は必ず AbortController の signal を fetch に渡し、後片付けで abort() すること');
    console.error('');
    for (const v of violations) {
      console.error(`   ${relative(repoRoot, v.file)}: ${v.reason}`);
    }
    console.error('');
    process.exitCode = 1;
    return;
  }

  console.log(`✅ SSE 中断チェック PASSED（text/event-stream 使用 ${checked} 件、すべて signal と abort() あり）`);
  process.exitCode = 0;
}

const entryPath = process.argv[1] ? await realpath(resolve(process.argv[1])).catch(() => undefined) : undefined;
if (entryPath && import.meta.url === pathToFileURL(entryPath).href) {
  main();
}
