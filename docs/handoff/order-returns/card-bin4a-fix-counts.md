---
mode: handoff
---

# カード 便4a-FIX2: 失敗の文の件数の試験と、取り消し済みの文を直す

設計: `docs/handoff/order-returns/design.md` D10・K13。前のカード: `docs/handoff/order-returns/card-bin4a-api.md`。枝は同じ `release/order-returns-design`。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

受領確認: 読んだ後、返事の1行目に「カード 便4a-FIX2 を受領」と書く。

見張りに止められた時と、カードに無い判断が要る時は停止し、原文を付けて報告する。

## 1. 直す理由

- 便4a で失敗の種類を10個、見つからない物の種類を2個足した。サーバー側の試験は件数を直したが、画面側の試験 `frontend/src/lib/apiErrorReason.test.ts` の件数が古いままで、CI が赤になった（run 53295301224。121 と 111、70 と 68 の2件）。前のカードの表にこの試験が無かったのが原因。
- `order_return_already_voided` は、ほかの人が先に取り消した時に出る。今は「先に検品を記録しました」と出て、事実と違う。前のカードの「同じ文の鍵を使う」は、このカードで取り消す。

## 2. 直してよいファイル

| ファイル | 変更前 | 変更後 |
|---|---|---|
| `frontend/src/lib/apiErrorReason.test.ts` 78行目 | `toBe(111)` | `toBe(121)` |
| `frontend/src/lib/apiErrorReason.test.ts` 90行目 | `has 68 targets` | `has 70 targets` |
| `frontend/src/lib/apiErrorReason.test.ts` 91行目 | `toBe(68)` | `toBe(70)` |
| `frontend/src/lib/apiErrorReason.ts` 79行目 | `order_return_already_voided: "apiError.orderReturnStale"` | `order_return_already_voided: "apiError.orderReturnAlreadyVoided"` |
| `frontend/src/locales/ja.json` `orderReturnStale` の次の行 | 無し | `"orderReturnAlreadyVoided": "ほかの人が先に検品を取り消しました。画面を開き直してください。"` |
| `frontend/src/locales/en.json` `orderReturnStale` の次の行 | 無し | `"orderReturnAlreadyVoided": "Someone else already canceled this inspection. Reopen the screen."` |
| `frontend/src/lib/apiErrorReason.test.ts` 40行目の次の行 | 無し | `expect(apiErrorReasonKey("order_return_already_voided")).toBe("apiError.orderReturnAlreadyVoided");` |
| `docs/handoff/order-returns/report-bin4a-fix-counts.md`（新規） | 無し | §4 |

- ほかのファイルは直さない。件数はこの表の数だけを変える。
- 試験は消さない。弱めない。
- 流した試験で、ほかにも落ちる物が出た時は、直さずに停止して名前と原文を報告する。

## 3. 受入条件

| 基準 | 検証方法 |
|---|---|
| 型の点検が exit 0 | `frontend` で `npm ci`、`npm run generate:api-types`、`npx tsc --noEmit` の順 |
| 画面の試験が全部で failed 0 | `frontend` で `npm run test:unit`（場所を絞らず全部） |
| 全部の点検が exit 0 | `frontend` で `npm run check:all` と `npm run check:uncalled-api` |
| 直したファイルが §2 の表の中だけ | `git diff --stat` で、始めた時の先頭の commit と比べる |

## 4. 終わり方

`docs/handoff/order-returns/report-bin4a-fix-counts.md` に、流した命令、exit code、passed・failed・skipped の数、直したファイルの一覧、カードに無くて自分で決めた所を書く。

commit して origin の同じ枝へ push する。PR は作らない。最後の行は DONE、BLOCKED: 理由、NEEDS_DECISION: 内容 のどれか。

END OF CARD
