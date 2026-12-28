# recon: カルテの絵柄の画面検査がときどき落ちる

調査日: 2026-12-28 ／ 土台: origin/main `f25960afa` ／ 設計: [design.md](./design.md)

## 事実
- 対象は `frontend/tests-e2e/visual-language/inbox-single-column.spec.ts:1400` の1件。スマホ幅（vl-mobile-390）だけで動く。
- `frontend/tests-e2e/visual-language/inbox-single-column.spec.ts:1424` で画面の幅を 1280 に広げ、次の行（:1425）で PC 側のボタンの絵柄を待たずに読む。無ければ :1410 で null を返し、:1426 で落ちる。
- PC 側のボタンは `frontend/src/pages/inbox/InboxMessageThread.tsx:498` で描く。スマホか PC かの切り替えは、幅の変化の知らせを受けてから起きる（`frontend/src/hooks/useIsMobile.ts:25-27`）。
- ボタンは 1280px では `display: none`（`frontend/src/pages/inbox/InboxPage.css:875`）。「見えるまで待つ」では必ず落ちる。
- CI は1回だけやり直す（`frontend/playwright.config.ts` の `retries`）。PR #6018 の CI では2回、1回目に落ちてやり直しで通った。

## 実測（2026-12-28・クラウド・やり直し無し・4並列）
| 版 | 足した物 | 回数 | 対象の文での不合格 |
|---|---|---|---|
| 変更なし（`2ec755cb9`） | なし | 300 | 8 |
| PR #6018 の版（`bf3218555`） | なし | 300 | 8 |
| PR #6018 の版（`bf3218555`） | 絵柄が置かれるまで待つ1行 | 150 | 0 |
| この PR の版（`cb5c1edc9`） | 絵柄が置かれるまで待つ1行 | 300 | 0 |

別の理由の不合格は 0 件。ブラウザは CI と版が違う（クラウドは 1243、CI は 1217）。

この PR の版で、ほかに測った物:
- ボタンの class 名を写しで変えると、3 回とも足した行（:1425）で `element(s) not found` で落ちた。
- `inbox-single-column` の全部（3つの画面幅・132 本）は、合格 50・不合格 0・飛ばし 82。飛ばしは、画面幅の対象外の分。

## 既存の ADR
`docs/adr/FEATURE-INDEX.md` を見た。画面検査の待ち方の決まりは無い。提出の区分だけ ADR-1015 に従う（テスト・文書の B-3）。

## 未確認
- CI と同じ版のブラウザ（1217）での 300 回の測定。CI では1回ずつ流れる。
