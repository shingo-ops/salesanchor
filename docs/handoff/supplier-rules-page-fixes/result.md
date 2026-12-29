# 結果: 抽出ルール設定の画面に残る2つの不具合を直す（2026-12-29）

## 受入条件

| 基準 | 判定 | 根拠 |
|---|---|---|
| K1 選択欄が無い・文言4つが無い | ○ | 画面の試験。ja.json・en.json の文言4つの検索は0件。本番の画面は未確認 |
| K2 並びを触らず保存 → 同じ並びを送る | ○ | 画面の試験 |
| K3 保存して戻ると設定済み | ○ | 画面の試験 |
| K4 リンクの追加・削除・新規作成で一覧が変わる | ○ | 画面の試験（3通り） |
| K5 古い返事で上書きされない | ○ | 画面の試験 |
| K6 取り直し中も一覧が残る・失敗は文と一覧 | ○ | 画面の試験（2本） |
| K7 直す前の画面で赤 | ○ | 下の出力 |
| K8 backend・migrations・解析に差が無い | ○ | `git diff --stat origin/main` は画面の5ファイル・この handoff・台帳だけ |

## K7 の出力（直す前の画面のコード）

戻したのは `SupplierExtractionRulesPage.tsx`・`ja.json`・`en.json` の3つ（`origin/main` の版）。文言も戻したのは、K1 が英語の名前を文字で探すため。画面の `.tsx` だけを戻した形は流していない。流した後に `HEAD` へ戻し、`git status` は差なし。

```
× has no price/quantity order select (K1)
× shows configured in the list after saving (K3)
× refreshes the list after deleting a link (K4)
× refreshes the list after adding a link (K4)
× refreshes the list after creating and linking a rule (K4)
Test Files  1 failed (1)
Tests  5 failed | 8 skipped (13)
```

## 流した命令の終わりの行

- vitest（指定の3対象）: `Test Files  12 passed (12)` / `Tests  100 passed (100)`
- `npm run check:all`: 終了コード 0（`npm run lint exited with code 0`・lint は 0 errors, 58 warnings）
- `npm run prebuild` → `npx tsc -b`: 1回目は終了コード 2（試験の `api.delete` の模擬の戻り値の型 TS2345）。1行直して終了コード 0
- 型を直す前に `check:all` を流した。直した後は vitest・tsc と、試験ファイルの eslint（終了コード 0）を流し直した
- 送る前の検査: `落ちた検査 0 件` / `結果: ○ 流した検査は全部通りました（終了コード 0）`
- `check-ui-governance`: `⚠️  新規 ui-allow 1 件（人間レビュー必須）` / `✅ UI governance: 新規ハードコードなし`

## ui-allow

1回目の実装は部品の検査で止まった（`design.md`「部品の検査の例外 1 件」）。今回は試験の1行の直前に `ui-allow` を1件だけ付けた。

## メモ

- `tsc -b` が作った追跡外の4ファイル（tsbuildinfo・`vite.config.js`・`vite.config.d.ts`）は消した。
- commit の文の末尾はカードの指定どおり。
