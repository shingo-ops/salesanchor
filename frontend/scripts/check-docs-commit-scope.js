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
 * 独立審査での指摘（H-3・L-11・M-4）への対応・その後の2回の訂正（経緯は長いが、
 * 最終的な判定は単純な3行に戻っている。詳細: docs/handoff/agent-mistake-guards/
 * measurement.md）:
 * - L-11: 型の判定が大文字小文字・`!`（breaking change）・空白のゆらぎを見ておらず、
 *   `Docs(x):`・`DOCS:`・`docs(x)!:`・`docs (x):` 等がすり抜けていた。→ 直した（維持）。
 * - M-4: git が既定で非ASCIIパスを8進エスケープ付きで出すため、日本語ファイル名だけの
 *   記録コミットが誤って止まっていた。`core.quotePath=false` と `-z` 区切りで直した（維持）。
 * - H-3: `docs/` 配下にも CI が実行する拡張子（.sql/.sh/.py/.js 等）のファイルが実在し
 *   （例: .github/workflows/schema-check.yml が docs/ 配下の .sql を実DBに流す）ことを受け、
 *   一度は「実行される拡張子は docs/ 配下であっても記録から外す」実装にしたが、**これは
 *   Planner の実測で撤回**された。直近3000件の docs 型コミット1170件のうち35件（3.0%）が
 *   実行拡張子のファイルを含んでいたが、中身を見ると「止めるのが正しい」のは7件だけで
 *   （本番に出るコードを docs 名義にしていたもの。例: 82f6f579a の frontend/src/hooks/
 *   useSSE.ts）、残り約25件は `docs/handoff/**` にその便の測定台本・データ修正SQLを
 *   置くという**この repo の確立した運用**であり、止めるのは誤判定だった
 *   （design.md §4「誤判定の多い検査は、無いより危険」）。
 *   **H-3 の「docs/配下のSQLを無検査で変えられる」懸念は、承知のうえで追わない**
 *   （この関所が守るのはコミットの名乗りの正直さであって SQL の実行そのものではなく、
 *   どんな型で commit しても schema-check.yml はその SQL を流す。schema-check.yml は
 *   必須チェックなので SQL が壊れれば CI が赤になる）。
 *   → `docs/` 配下は拡張子を問わず記録とし、実行拡張子の除外は docs/ の外だけに効かせる
 *   （= 当初の単純な3行の規則に戻った）。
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

// 記録の判定（3行だけ。H-3の実行拡張子除外は撤回済み。経緯は上のコメント参照）:
//   1. docs/ 配下なら記録（拡張子を問わない。docs/handoff/** に測定台本・データ修正SQLを
//      置くのがこの repo の確立した運用のため）
//   2. *.md ならどこにあっても記録（*.md が実行される経路は無い）
//   3. それ以外は記録ではない（docs(...) 名義で混ぜたら止まる）
function isRecordFile(path) {
  if (path.startsWith('docs/')) return true;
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
 *   offending: 記録（docs/ 配下、または *.md）でないファイルの一覧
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
    console.error('   （docs/ 配下、または *.md 以外）:');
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
