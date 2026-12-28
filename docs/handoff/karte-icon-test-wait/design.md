# design: カルテの絵柄の画面検査に、待つ1行を足す

状態: 設計審査済み（Opus 自己審査・[review-opus.md](./review-opus.md)）。実装の承認は PO 2026-12-28 の「不具合とエラー部分を省略せずに確認をして…安全に進めてくれ」と、同日の本番反映まで完走する指示の範囲。実装済み（`cb5c1edc9`）。K1〜K3 は合格（値は recon.md）、K4 は PR の CI で確かめる。
参照: [docs/handoff/karte-icon-test-wait/recon.md](./recon.md)、ADR-067（画面検査の置き場）、ADR-1015（区分）

## 1. 目的（KGI）
この試験が、製品に問題が無いのに落ちることを無くす。**KGI: 直した版を 300 回流して、対象の文での不合格が 0 回。**（直す前は 300 回で 8 回）

## 2. 対象と対象外
- 対象: `frontend/tests-e2e/visual-language/inbox-single-column.spec.ts` の1行の追加だけ。
- 対象外: 製品コード、ほかの試験、`frontend/playwright.config.ts`、CI 設定、DB。

## 3. 変更内容
`frontend/tests-e2e/visual-language/inbox-single-column.spec.ts:1424` の直後に1行を足す。
```ts
await page.setViewportSize({ width: 1280, height: 900 });
await expect(page.locator(".karte-toggle-btn svg")).toBeAttached(); // 描き替えを待つ（1280px では非表示なので toBeVisible は使えない）
const oldIcon = await readIcon(".karte-toggle-btn");
```
試験が見る中身（2つの絵柄が別物であること）は変えない。

## 4. 代替案と選んだ理由
| 案 | 採否 | 理由 |
|---|---|---|
| 絵柄が置かれるまで待つ | 採用 | 実測で 150 回中 0 回。原因（描き替えの前に読む）に直接効く |
| 見えるまで待つ | 不採用 | 1280px では非表示なので必ず落ちる |
| 決まった秒数だけ待つ | 不採用 | 遅い機械で足りず、速い機械で無駄になる |
| やり直しの回数を増やす | 不採用 | 原因が残り、本物の不具合も隠す |

## 5. リスクと対処
| リスク | 対処 |
|---|---|
| 本当にボタンが消えた時に気づけなくなる | 待っても置かれなければ、この行で落ちる。K3 で確かめる |

## 6. 受け入れ基準
| 基準 | 検証方法 |
|---|---|
| K1 変更は試験の1行だけ | `git diff origin/main...HEAD --stat` が試験1ファイル1行と、この文書・台帳だけ |
| K2 直した版で 300 回中、不合格 0 回 | クラウドで `--retries=0 --workers=4` で流した記録 |
| K3 ボタンが無い時は落ちる | クラウドの写しで `frontend/src/pages/inbox/InboxMessageThread.tsx:498` の class 名を一時的に変え、落ちた文を貼る。commit しない |
| K4 必須の CI が全部合格し、この試験がやり直し無しで通る | PR の Checks と画面検査の記録 |

## 7. 外部・過去事例の参照と我々への応用
不要。理由: 原因も効き目も自社の実測で確かめた（recon.md の表）。外部の事例を成功の証明に使わない。

## 8. 維持の仕組み
- 守り手: frontend/tests-e2e/visual-language/inbox-single-column.spec.ts
- 流れる時: `frontend/` などに変更がある PR（`.github/workflows/e2e.yml` の visual-language-run）。原因が戻れば、この試験がまた落ちて分かる。

## 9. 触る場所
[card.md](./card.md)
