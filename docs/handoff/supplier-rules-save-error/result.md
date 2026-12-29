# 実装結果: 抽出ルール設定の画面で失敗を知らせる

- 親: `docs/handoff/supplier-rules-save-error/card.md`
- コードの commit: `3ff701376`

## 受入の結果

| 基準 | 結果 |
|---|---|
| E1 保存の失敗（409・500・通信切れ・中断・理由コードつき404） | ○ |
| E2 再保存の成功で文が消える | ○ |
| E3 追加・外すの失敗（読み直し成功・失敗） | ○ |
| E4 読み直してできていれば文を出さない | ○ |
| E5 作成は成功・付けるのは失敗 | ○ |
| E6 同じ中身のルールは作り直さない | ○ |
| E7 離れた後の失敗（一覧・別の仕入元・開き直し） | ○ |
| E8 書き込み中はルールのボタンが押せない | ○ |
| E9 直す前の画面で赤 | ○ 足した18件がすべて赤。今ある13件は緑 |
| K10 backend・migrations・CSS に差が無く、ja・en 同じキー | ○ |
| K11 画面のファイルが1000行以下、今ある試験は中身を変えずに緑 | ○ 743行 |

## 流した命令の終わりの行

- vitest（画面の試験2ファイル）: `Test Files  2 passed (2)` / `Tests  37 passed (37)`
- `npm run check:all`: 終了コード 0（`npm run lint exited with code 0`。警告 58 件・エラー 0 件）
- `npm run prebuild`: 終了コード 0
- `npx tsc -b`: 終了コード 0（1回目は試験の型で赤2件 TS2345。1回直して緑）
- `npx eslint`（4ファイル）: 終了コード 0、出力なし
- `wc -l`: `743 src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- E9（直す前の画面）: `Test Files  1 failed (1)` / `Tests  18 failed | 13 passed (31)` / `Errors  9 errors`

`Errors  9 errors` は、直す前のコードで失敗が受け止められずに残った分。

## カードの外で起きたこと

- `npx tsc -b` が `frontend/` に作った4ファイル（`*.tsbuildinfo`・`vite.config.js`・`vite.config.d.ts`）は、commit せず消した。
