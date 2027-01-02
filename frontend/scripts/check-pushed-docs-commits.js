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
 * `origin/main..HEAD` という「範囲」を渡していたが、局所の origin/main が古いと、
 * すでに main に入っている他人のコミットまで走査対象に入り、直しようのない理由で
 * push が止まっていた。→ 範囲（A..B）指定に加え、「この sha から、リモート追跡 refに
 * 無いものだけ」を渡す --tip <sha> --not-remotes 形式を足した。
 *
 * 独立審査 H-2 対応（1回目）: `git rev-list` が失敗（未知のrevision等）したとき、黙って
 * 「違反0件」を返すと、`refs/remotes/origin/main` が無い作業ツリー（まだ fetch していない
 * 枝・初回 push）で悪いコミットがそのままリモートに到達してしまう
 * （審査が本物の push で実証）。design.md §4「逃げ道を作らない。作れば必ず使われる」。
 * → `git rev-list` の失敗は `RangeResolutionError` として投げ、「違反0件」とは区別する。
 *
 * 独立審査 H-1(3回目)・H-2(2回目) 対応: --tip --not-remotes は `--not --remotes` で
 * 「いずれかのリモート追跡ref」を丸ごと除外していたが、これは過剰だった（Planner実測:
 * リモート追跡refが4936本ある本物のrepoで `rev-list HEAD --not --remotes` は0件、
 * `--not origin/main` は38件＝一度どこかのリモート枝に乗ったコミットは、以後すべての
 * 新しい枝のpushで永久に無検査になる。審査実測: --no-verifyでfeatXに通した違反が、
 * featYのpushでは無検査で通ってしまう）。
 * → 除外を「統合枝」（origin/main・origin/develop）だけに絞った。
 *   実在するものだけを `--not` に並べる（`git rev-list <tip> --not origin/main origin/develop`）。
 *   **なぜこれで H-1(2回目) の誤判定も起きないか**: 自分の新しい枝に他人のコミットが
 *   混ざるのは、自分がその時点の origin/main を fetch して merge/rebase したときだけ
 *   （通常運用で main 以外の他人の枝を直接 merge することは想定していない）。
 *   fetch は常に「それまでの位置より前には戻らない」ため、一度 merge できた時点の
 *   origin/main の位置は、その後 fetch しなくても局所の origin/main 参照に残り続ける
 *   （半日 fetch しなくても、merge した時点までの内容は消えない。Planner実測で確認）。
 *   よって「局所 origin/main が古い」こと自体は誤判定を起こさない。
 *   origin/main・origin/develop のどちらも存在しないとき（新規 clone 直後等）だけ
 *   `--not --remotes` に落とす（H-2(1回目)と同じ、逃げ道にはしない方針を維持）。
 *   このとき `--remotes=origin/main` のような「パターン」指定は使わない
 *   （審査実測: グロブ文字の無いパターンに git が `/*` を補うため何も除外しない。
 *   `git rev-list HEAD --not --remotes=origin/main` は除外0件になることを確認済み）。
 *   `--not --remotes` も含め、リモート追跡 ref が1本も無いとき（`git init` 直後等）は
 *   全履歴を走査してしまう。走査件数の上限（1000件）を設け、超えたら
 *   `ScanTooLargeError` として「範囲が広すぎる」と明示し、黙って通さない。
 *   独立審査(4回目)L-1対応【訂正】: 上限(MAX_SCAN)は「統合枝もremotesも無く全履歴走査に
 *   なったケース」だけに効くのではなく、`--tip --not-remotes`（spec.notRemotesが真）を
 *   使う呼び出し全てに効く（統合枝で絞り込めた場合も含め、毎回 shas.length と比較する。
 *   実装: findBlockedCommits() の `spec?.notRemotes && shas.length > MAX_SCAN` を参照）。
 *   通常は統合枝で絞り込めて件数が小さいため上限に当たらないが、仕様としては
 *   「全履歴走査のときだけ」ではない。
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

// H-2(1回目)対応: 範囲が解決できないことを「違反0件」と区別して示す専用のエラー型。
export class RangeResolutionError extends Error {
  constructor(message, cause) {
    super(message);
    this.name = 'RangeResolutionError';
    this.cause = cause;
  }
}

// H-1(3回目)対応: 走査対象が広すぎる（統合枝が1本も無く、リモート追跡refも無いため
// 全履歴を走査することになった）ことを示す専用のエラー型。黙って全件通さない。
export class ScanTooLargeError extends Error {
  constructor(count, limit) {
    super(`走査対象が${count}件で、上限(${limit}件)を超えました。範囲が広すぎます。`);
    this.name = 'ScanTooLargeError';
    this.count = count;
    this.limit = limit;
  }
}

// 除外の対象とする統合枝（実在するものだけを使う。H-1(3回目)・H-2(2回目)対応）。
// 独立審査(4回目)M-3対応: 完全修飾(refs/remotes/...)にする理由。
// `git rev-parse --verify origin/main` は同名のタグ(refs/tags/origin/main)を
// リモート追跡ref(refs/remotes/origin/main)より先に解決する(gitのref解決順)ため、
// `origin/main`という名のタグが存在すると、refExists()は「統合枝が実在する」と
// 誤判定し、`--not origin/main`がそのタグの指すコミット(=違反そのもの)を除外してしまい、
// 関所が無力化される(Planner実測: タグ作成前はrc=1・作成後はrc=0)。
// `refs/remotes/...`と完全修飾すれば、同名のタグ・ローカル枝がどう存在しても
// 解決先が一意になり曖昧さが無い(`git rev-list <tip> --not refs/remotes/origin/main`は
// タグの有無に関係なく常にリモート追跡refを指す)。
const INTEGRATION_REFS = ['refs/remotes/origin/main', 'refs/remotes/origin/develop'];
// 統合枝も remotes も無いときの走査件数の上限（これを超えたら黙って通さずrc≠0にする）。
const MAX_SCAN = 1000;

function refExists(ref) {
  try {
    execFileSync('git', ['rev-parse', '--verify', '-q', ref], { encoding: 'utf8' });
    return true;
  } catch {
    return false;
  }
}

// spec が文字列なら旧形式の範囲（A..B）、{ tip, notRemotes: true } 形のオブジェクトなら
// 新形式（--tip <sha> --not-remotes）として rev-list の引数を組み立てる。
function revListArgsFor(spec) {
  if (typeof spec === 'string') {
    // Planner 実測(2027-01-02)対応: 旧形式(A..B)でも統合枝を除外する。
    // 既存の枝を更新する push では範囲が remote_sha..local_sha になるが、
    // 途中で main を取り込むと「取り込んだ main のコミット」が範囲に入る。
    // main の履歴には docs を名乗るのにコードを含むコミットが実在する
    // （実測: HEAD~150..HEAD の480コミットで 82f6f579a を理由に rc=1 になった）ため、
    // そのままでは押す本人に直せない理由で push が止まる
    // （docs/handoff/agent-mistake-guards/design.md §4「誤判定の多い検査は、無いより危険」）。
    // 統合枝に既に入っているコミットは、この関所が止めても取り消せないので見ても意味が無い。
    const existingIntegrationRefs = INTEGRATION_REFS.filter(refExists);
    if (existingIntegrationRefs.length > 0) {
      return ['rev-list', spec, '--not', ...existingIntegrationRefs];
    }
    return ['rev-list', spec];
  }
  if (spec && typeof spec === 'object' && spec.tip && spec.notRemotes) {
    const existingIntegrationRefs = INTEGRATION_REFS.filter(refExists);
    if (existingIntegrationRefs.length > 0) {
      return ['rev-list', spec.tip, '--not', ...existingIntegrationRefs];
    }
    // origin/main・origin/developのどちらも無いときだけ --not --remotes に落とす
    // （新規cloneで統合枝をまだ見たことが無い場合等。H-2(1回目)と同じく逃げ道にはしない）。
    return ['rev-list', spec.tip, '--not', '--remotes'];
  }
  throw new TypeError('findBlockedCommits: spec は範囲文字列か { tip, notRemotes: true } のどちらか');
}

/**
 * spec（範囲文字列、または { tip, notRemotes: true }）内の各コミットを検査し、
 * docs を名乗るのに記録以外を含むものを集めて返す。
 * 戻り値: [{ sha, subject, offending }]
 * spec が解決できない（git rev-list が失敗する）ときは RangeResolutionError を投げる
 * （「違反0件」として黙って通さないため。H-2(1回目)対応）。
 * spec が { tip, notRemotes: true } で、走査対象がMAX_SCANを超えるときは
 * ScanTooLargeError を投げる（統合枝もremotesも無く全履歴走査になったケースを主眼に置いた
 * 上限だが、独立審査(4回目)L-1対応【訂正】: 実装は spec.notRemotes が真である限り毎回
 * 比較するため、統合枝で絞り込めた場合も含め notRemotes経路の全呼び出しに効く。H-1(3回目)対応）。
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

  if (typeof spec === 'object' && spec?.notRemotes && shas.length > MAX_SCAN) {
    throw new ScanTooLargeError(shas.length, MAX_SCAN);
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
    if (err instanceof ScanTooLargeError) {
      console.error('❌ pre-push: push する範囲が広すぎます（違反0件ではありません）');
      console.error(`   ${err.message}`);
      // 独立審査(4回目)L-1対応: 「git fetch origin main してから」は、統合枝が既に
      // 存在するのにこの件数になったケース(絞り込んでも多すぎる)では fetch しても
      // 解決しない(恒久的にpush不能になる)ため、実態に合う案内に直した。
      console.error('   直し方: 統合枝（main）に無いコミットが多すぎます。main を取り込んでから push し直してください。');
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
