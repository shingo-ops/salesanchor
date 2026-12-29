# カード 便2-UI-b: 計算できない時の文を直す

設計: `docs/handoff/invoice-order-link/design.md` D13。元のカード: `card-bin2-ui.md` §2-3。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

受領確認: 読んだ後、返事の1行目に「カード 便2-UI-b を受領」と書く。

見張りに止められた時と、カードに無い判断が要る時は停止し、原文を付けて報告する。

## 1. 直してよいファイル

| ファイル | 直すこと |
|---|---|
| `frontend/src/locales/ja.json` | `orders.sourcing.cannotCalculate` の値だけ |
| `frontend/src/locales/en.json` | 同じキーの値だけ |
| `docs/handoff/invoice-order-link/report-bin2-ui.md` | 末尾に「便2-UI-b」の節を足し、冒頭の結果の行を直す |

ほかのファイルは直さない。`frontend/scripts/error-text-next-action-baseline.json` も直さない。

## 2. 変更前と変更後

| ファイル | 変更前 | 変更後 |
|---|---|---|
| ja.json | 計算できません | 請求書に円の為替が無いため計算できません。請求書の「為替 JPY」を確認してください。 |
| en.json | Cannot be calculated | Cannot be calculated because the invoice has no JPY exchange rate. Check "Exchange Rate JPY" on the invoice. |

JSON の中の二重引用符は正しく逃がす。

## 3. 受入条件

| 基準 | 検証方法 |
|---|---|
| 失敗の文の点検が exit 0 | `frontend` で `npm run check:error-text-next-action` |
| 全部の点検が exit 0 | `frontend` で `npm run check:all` |
| 型の点検が exit 0 | `frontend` で `npx tsc --noEmit` |
| 仕入れ中ページの試験が failed 0 | `frontend` で `npm run test:unit -- src/pages/orders` |

## 4. 終わり方

commit して origin の同じ枝へ push する。PR は作らない。最後の行は DONE、BLOCKED: 理由、NEEDS_DECISION: 内容 のどれか。

END OF CARD
