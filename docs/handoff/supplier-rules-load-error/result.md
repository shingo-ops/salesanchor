# 結果: 抽出ルール設定の画面で、読み込みの失敗を知らせる

- 親: `design.md`・`card.md`
- コードの commit: `641ed8568`

## 受入条件

| 項目 | 結果 | 根拠 |
|---|---|---|
| L1 付いているルールの読み込み失敗（500・通信切れ・時間切れ） | ○ | 画面の試験。直す前は赤 |
| L2 一覧の片方だけ失敗、新規作成で文が消える | ○ | 画面の試験。直す前は赤 |
| L3 原文の読み込み失敗 | ○ | 画面の試験。直す前は赤 |
| L4 読み込み中の印 | ○ | 画面の試験。直す前は赤 |
| L5 読めて0件 | ○ | 画面の試験 |
| L6 前に開いた仕入元の遅い返事（成功・失敗） | ○ | 画面の試験。直す前は赤 |
| L7 開き直すと文が消える | ○ | 画面の試験 |
| L8 直す前のコードで赤 | ○ | 下の出力 |
| K9 backend・migrations・CSS に差なし、ja・en 同じキー、1000行以下、今ある試験は変えずに緑 | ○ | `git diff --stat origin/main...HEAD`、下の命令 |

## 流した命令の終わりの行

- `npx vitest run … SupplierExtractionRulesPage.test.tsx AnalysisRulesPage.test.tsx`: `Test Files  2 passed (2)` / `Tests  47 passed (47)`
- `npm run check:all`: exit 0（lint は `0 errors, 58 warnings`）
- `npm run prebuild`: exit 0、`npx tsc -b`: exit 0
- `npx eslint`（4ファイル）: exit 0
- `wc -l`: `755 src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- L8（画面・フック・節を `origin/main` に戻し、`-t '\(L[0-9]\)'`）: `Tests  9 failed | 1 passed | 31 skipped (41)`。緑の1件は L5。戻した後の `git status` は `nothing to commit, working tree clean`

## カードと違った点

- `git merge --ff-only` は失敗した（枝が main より前の点から分かれている）。クラウド実行の決まりの手順 `git switch -C release/supplier-rules-load-error origin/release/supplier-rules-load-error` で、push 済みの先頭に合わせた。main は取り込んでいない。
- このため `git diff --stat origin/main`（2点の差）には main 側の backend・docs の差も出る。分岐点からの差（`origin/main...HEAD`）はカードのファイルと docs・台帳だけ。
- 試験の追記を一度 Bash の heredoc で行った。指示に合わないので戻し、Edit の道具で書き直した。
- L6 の「読み込みエラーが出ない」は、文言ではなく「見出しの直後が本体の枠」で確かめた。`t("common.errorLoading")` を足すと画面部品の検査の件数が増え、例外コメントはカードが禁じているため。
- commit の `Co-Authored-By` はカードの指定のとおり。実装した担当はクラウドの Sonnet。
