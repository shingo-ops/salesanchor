#!/usr/bin/env node
/**
 * check-pushed-docs-commits.js
 *
 * 独立審査 H-1 対応（1回目）: `commit-msg` フックは `git diff --cached`（ステージ済みの差分）しか見ないため、
 * `--amend`・`rebase --exec`/`reword`・`cherry-pick`・`commit --no-verify` で
 * 「docs を名乗るのに記録以外を含むコミット」が commit-msg を経ずに成立してしまう
 * （審査が4通りすべてで実証）。
 *
 * push しようとしている範囲の「既に成立した」コミットを1つずつ検査し、
 * docs 型を名乗るのに記録以外のファイルを含むものがあれば検出する。
 * 判定は check-docs-commit-scope.js の checkDocsCommitScope() をそのまま使う（二重管理にしない）。
 *
 * 独立審査 H-1 対応（2回目）: 新しい枝の初回push（remote_shaが全0）で当初
 * `origin/main..HEAD` という「範囲」を渡していたが、**局所の origin/main が古いと、
 * すでに main に入っている他人のコミットまで走査対象に入り、直しようのない理由で
 * push が止まる**（Planner実測: 事故コミット82f6f579aはorigin/mainから23PR前・
 * origin/main~23から誤判定が発生。mainは20〜30分で進むため半日fetchしないだけで
 * 新しい枝の初回pushが必ず落ちる）。design.md §4「誤判定の多い検査は、無いより危険」。
 * → 範囲（A..B）指定に加え、「この sha から、リモート追跡 ref(origin/*等)に無いものだけ」
 *   を渡す --tip <sha> --not-remotes 形式を足した。内部では
 *   `git rev-list <tip> --not --remotes` を使う。
 *   **なぜ --not --remotes で直るか**: 自分が merge/rebase したコミットは必ず fetch 済み
 *   ＝いずれかの `origin/*`（あるいは他のremote）の追跡refから辿れるので除外される。
 *   逆に局所 origin/main が古くても、そこから生やした自分の枝には他人のコミットは
 *   入っていないので、除外の対象にはならない（＝誤判定が起きない）。
 *   範囲（A..B）指定は後方互換として残す（試験・既存のpush時の通常更新で使用）。
 *
 * 独立審査 H-2 対応: `git rev-list` が失敗（未知のrevision等）したとき、黙って
 * 「違反0件」を返すと、`refs/remotes/origin/main` が無い作業ツリー（まだ fetch していない
 * 枝・初回 push）で悪いコミットがそのままリモートに到達してしまう
 * （審査が本物の push で実証）。design.md §4「逃げ道を作らない。作れば必ず使われる」。
 * → `git rev-list` の失敗は `RangeResolutionError` として投げ、「違反0件」とは
 *   区別する。呼び出し側（main()）は受け取ったら ❌ を出して rc≠0 にする。
 *
 * 使用方法:
 *   node check-pushed-docs-commits.js <range>              旧形式。<range> は
 *     `git rev-list` が受け付ける範囲（例: origin/main..HEAD）。試験・通常更新で使用
 *   node check-pushed-docs-commits.js --tip <sha> --not-remotes
 *     新しい枝の初回pushで使う形式
 *
 * 呼び出し元: frontend/.husky/pre-push
 */

import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { realpath } from 'node:fs/promises';
import { resolve } from 'node:path';
import { checkDocsCommitScope } from './check-docs-commit-scope.js';

// H-2対応: 範囲が解決できないことを「違反0件」と区別して示す専用のエラー型。
export class RangeResolutionError extends Error {
  constructor(message, cause) {
    super(message);
    this.name = 'RangeResolutionError';
    this.cause = cause;
  }
}

// spec が文字列なら旧形式の範囲（A..B）、{ tip, notRemotes: true } 形のオブジェクトなら
// 新形式（--tip <sha> --not-remotes）として rev-list の引数を組み立てる。
function revListArgsFor(spec) {
  if (typeof spec === 'string') {
    return ['rev-list', spec];
  }
  if (spec && typeof spec === 'object' && spec.tip && spec.notRemotes) {
    return ['rev-list', spec.tip, '--not', '--remotes'];
  }
  throw new TypeError('findBlockedCommits: spec は範囲文字列か { tip, notRemotes: true } のどちらか');
}

/**
 * spec（範囲文字列、または { tip, notRemotes: true }）内の各コミットを検査し、
 * docs を名乗るのに記録以外を含むものを集めて返す。
 * 戻り値: [{ sha, subject, offending }]
 * spec が解決できない（git rev-list が失敗する）ときは RangeResolutionError を投げる
 * （「違反0件」として黙って通さないため。H-2対応）。
 */
export function findBlockedCommits(spec) {
  let shas;
  try {
    shas = execFileSync('git', revListArgsFor(spec), { encoding: 'utf8' })
      .split('\n')
      .filter(Boolean);
  } catch (err) {
    throw new RangeResolutionError(
      `push する範囲を解決できませんでした（${typeof spec === 'string' ? spec : JSON.stringify(spec)}）`,
      err,
    );
  }

  const blocked = [];
  for (const sha of shas) {
    const message = execFileSync('git', ['log', '-1', '--format=%B', sha], { encoding: 'utf8' });
    const files = execFileSync(
      'git',
      ['-c', 'core.quotePath=false', 'show', '--name-only', '--format=', '-z', sha],
      { encoding: 'utf8' },
    )
      .split('\0')
      .filter(Boolean);

    const { isDocsCommit, blocked: isBlocked, offending } = checkDocsCommitScope(message, files);
    if (isDocsCommit && isBlocked) {
      blocked.push({ sha, subject: message.split('\n')[0], offending });
    }
  }
  return blocked;
}

// argv（process.argv.slice(2) 相当）を range文字列 または { tip, notRemotes } に解釈する。
// 形式が分からなければ null を返す。
export function parseArgs(argv) {
  if (argv[0] === '--tip') {
    const tip = argv[1];
    if (tip && argv[2] === '--not-remotes') {
      return { tip, notRemotes: true };
    }
    return null;
  }
  if (argv[0]) {
    return argv[0];
  }
  return null;
}

function main() {
  const spec = parseArgs(process.argv.slice(2));
  if (!spec) {
    console.error('使用方法: node check-pushed-docs-commits.js <range>');
    console.error('      または: node check-pushed-docs-commits.js --tip <sha> --not-remotes');
    process.exitCode = 1;
    return;
  }

  let blocked;
  try {
    blocked = findBlockedCommits(spec);
  } catch (err) {
    if (err instanceof RangeResolutionError) {
      console.error('❌ pre-push: push する範囲を解決できませんでした（違反0件ではありません）');
      console.error(`   ${err.message}`);
      console.error('   直し方: git fetch origin を実行してから push し直してください。');
      process.exitCode = 1;
      return;
    }
    throw err;
  }

  if (blocked.length > 0) {
    console.error('❌ pre-push: docs を名乗るのに記録以外のファイルを含むコミットがあります');
    console.error('   （--amend・rebase・cherry-pick・commit --no-verify 等で commit-msg を経ずに成立した可能性）');
    console.error('');
    for (const b of blocked) {
      console.error(`   ${b.sha.slice(0, 9)} ${b.subject}`);
      for (const f of b.offending) console.error(`     - ${f}`);
    }
    console.error('');
    console.error('   直し方: git rebase -i でコミットの型を docs 以外（fix/feat 等）に変えるか、');
    console.error('   コードのファイルを別コミットに分けてから push し直してください。');
    process.exitCode = 1;
    return;
  }

  process.exitCode = 0;
}

const entryPath = process.argv[1] ? await realpath(resolve(process.argv[1])).catch(() => undefined) : undefined;
if (entryPath && import.meta.url === pathToFileURL(entryPath).href) {
  main();
}
