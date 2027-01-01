#!/usr/bin/env node
/**
 * check-docs-commit-scope.js
 *
 * 「docs」を名乗るコミットに、記録（docs/ 配下または *.md）以外のファイルが
 * 混ざっていないかを確認する。
 *
 * 経緯: コミット 82f6f579a が `docs(sse-jitter-and-guard): …` と名乗りながら
 * frontend/src の2ファイルを含んでいた。当時の守り手16件はこの壊れ方でも全部緑で、
 * 気づけたのは審査役の警告という偶然に近い経路だった（recon.md §2）。
 * 本検査はその再発防止（docs/handoff/agent-mistake-guards/design.md 判断1）。
 *
 * 独立審査での指摘（H-3・L-11・M-4）への対応:
 * - H-3: `docs/` 配下にも CI が実行する拡張子（.sql/.sh/.py/.js 等）のファイルが実在し
 *   （例: .github/workflows/schema-check.yml が docs/ 配下の .sql を実DBに流す）、
 *   「docs/ 配下なら無条件で記録」では無検査の変更を許してしまう。→ 実行される拡張子は
 *   docs/ 配下であっても記録から外す。
 * - L-11: 型の判定が大文字小文字・`!`（breaking change）・空白のゆらぎを見ておらず、
 *   `Docs(x):`・`DOCS:`・`docs(x)!:`・`docs (x):` 等がすり抜けていた。
 * - M-4: git が既定で非ASCIIパスを8進エスケープ付きで出すため、日本語ファイル名だけの
 *   記録コミットが誤って止まっていた。`core.quotePath=false` と `-z` 区切りで直す。
 *
 * 【訂正・2回目の実測】当初は H-3 の副次的な懸念として「`*.md` を名乗るコードファイル
 * （例: frontend/src/evil.md）が通る」も塞ぎ、`docs/` 外の `*.md` はリポジトリ直下のみ
 * 記録として認める実装にしたが、これは実測で誤りだった。直近200件の docs 型コミットの
 * 19.5%（39件）が `.claude-pipeline/active-work.d/*.md`（台帳。docs型で触るのが通常運用）
 * を含み、`frontend/AGENTS.md`・`frontend/CLAUDE.md` 等も同様に誤って止まってしまう
 * （design.md §4「誤判定の多い検査は、無いより危険」に反する）。一方 `*.md` が実行される
 * 経路は存在しない（`frontend/src` に `.md` の import なし・`vite.config.ts` に markdown
 * ローダーなし）ため、`evil.md` は理論上の懸念であって `docs/` 配下の `.sql` のような実在の
 * 露出ではない。よって `*.md` は「どこにあっても記録」に戻し、実害のある実行拡張子の
 * 除外と `docs/` 配下の扱いだけを維持する（測定: docs/handoff/agent-mistake-guards/
 * measurement.md）。
 *
 * 使用方法（frontend/.husky/commit-msg から呼ばれる。単独実行も可）:
 *   node frontend/scripts/check-docs-commit-scope.js <コミットメッセージファイル>
 */

import { readFileSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { realpath } from 'node:fs/promises';
import { resolve } from 'node:path';

// docs コミットの型判定（L-11対応）。大文字小文字を無視し、`!`（breaking change 記法）・
// 空白のゆらぎ（`docs (x):` 等）を許容する。これ1か所だけに置き、commit-msg 側の
// シェル実装（node 不在時のフォールバック）もこれと同じ正規表現を踏襲する（二重管理回避のため
// 正規表現の文字列はこのファイルのコメントと frontend/.husky/commit-msg の両方に明記し、
// 変更時は両方を合わせる）。
const DOCS_TYPE_PATTERN = /^\s*docs\s*(\([^)]*\))?\s*!?\s*:/i;

// 記録とはみなさない（＝docs名義でも自由に変更できてはいけない）実行される拡張子（H-3対応）。
// 二重管理にしないため、この配列1か所だけに置く。
export const EXECUTABLE_EXTENSIONS = [
  '.sql', '.sh', '.bash', '.zsh', '.py', '.js', '.cjs', '.mjs', '.ts', '.tsx', '.jsx',
];

function isExecutableExtension(path) {
  const lower = path.toLowerCase();
  return EXECUTABLE_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

function isRecordFile(path) {
  if (isExecutableExtension(path)) return false;
  if (path.startsWith('docs/')) return true;
  // *.md はどこにあっても記録として認める（リポジトリ直下限定はしない）。
  // 理由: *.md が実行される経路は存在せず、限定すると .claude-pipeline/active-work.d/*.md
  // （台帳）・frontend/AGENTS.md・frontend/CLAUDE.md 等の通常運用が誤って止まる
  // （実測: 直近200件のdocs型コミットの19.5%が該当。measurement.md参照）。
  if (path.toLowerCase().endsWith('.md')) return true;
  return false;
}

/**
 * message: コミットメッセージ全文（先頭行だけを見る。以降の本文は見ない）
 * files: ステージされたファイルパスの配列（git diff --cached --name-only 相当）
 *
 * 戻り値: { isDocsCommit, blocked, offending }
 *   isDocsCommit: 先頭行の型が docs(...) / docs: か（大文字小文字・!・空白のゆらぎを許容）
 *   blocked: 止めるべきか（isDocsCommit かつ offending が1件以上）
 *   offending: 記録（docs/ 配下の非実行拡張子、または *.md）でないファイルの一覧
 */
export function checkDocsCommitScope(message, files) {
  const firstLine = (message ?? '').split('\n', 1)[0].trim();
  const isDocsCommit = DOCS_TYPE_PATTERN.test(firstLine);
  if (!isDocsCommit) {
    return { isDocsCommit: false, blocked: false, offending: [] };
  }
  const offending = (files ?? []).filter((f) => f && !isRecordFile(f));
  return { isDocsCommit: true, blocked: offending.length > 0, offending };
}

function main() {
  const msgFile = process.argv[2];
  if (!msgFile) {
    console.error('使用方法: node check-docs-commit-scope.js <コミットメッセージファイル>');
    process.exitCode = 1;
    return;
  }
  const message = readFileSync(msgFile, 'utf8');
  // M-4対応: core.quotePath=false + -z で、非ASCIIパス（日本語ファイル名等）が
  // 8進エスケープされずに、NUL区切りでそのまま取れる（空白入りファイル名にも強い）。
  const files = execSync('git -c core.quotePath=false diff --cached --name-only -z', { encoding: 'utf8' })
    .split('\0')
    .filter(Boolean);

  const { blocked, offending } = checkDocsCommitScope(message, files);

  if (blocked) {
    console.error('❌ commit-msg: docs を名乗るコミットに記録以外のファイルが含まれています');
    console.error('   （docs/ 配下の非実行ファイル、または *.md 以外）:');
    for (const f of offending) console.error(`   - ${f}`);
    console.error('');
    console.error('   直し方のどちらか:');
    console.error('   ① コードを含めるなら、コミットの型を docs 以外（fix/feat 等）に変える');
    console.error('   ② 記録だけのコミットにするなら、コードのファイルを外す: git restore --staged <path>');
    process.exitCode = 1;
    return;
  }

  process.exitCode = 0;
}

const entryPath = process.argv[1] ? await realpath(resolve(process.argv[1])).catch(() => undefined) : undefined;
if (entryPath && import.meta.url === pathToFileURL(entryPath).href) {
  main();
}
