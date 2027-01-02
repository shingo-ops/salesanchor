---
mode: handoff
---

# カード 便4a-FIX: 返品の窓の仕入元を、出どころの種類で見分ける

設計: `docs/handoff/order-returns/design.md` D1〜D12・K12・K13。前のカード: `docs/handoff/order-returns/card-bin4a-ui.md`。枝は同じ `release/order-returns-design`。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

受領確認: 読んだ後、返事の1行目に「カード 便4a-FIX を受領」と書く。

見張りに止められた時と、カードに無い判断が要る時は停止し、原文を付けて報告する。

## 1. 直す理由

受注の仕入元名を出さない設定の会社では、返事の `supplier_id` と `supplier_name` が両方とも空になる（`backend/app/routers/orders.py` の `_hide_return_values`）。窓は名前が空なら「自社在庫」と出す。そのため、仕入先から仕入れた品も「自社在庫」と出て、事実と違う。

仕入れ中の窓は、出どころの種類を返事に残し、`sourceName` で「仕入元1」のように出している。返品の窓も同じ決まりにそろえる。

## 2. 直してよいファイル

| ファイル | 直すこと |
|---|---|
| `backend/app/schemas/order_return.py` | `OrderReturnAllocation` に `source_kind: str` を足す。置き場は `supplier_id` の前 |
| `backend/app/services/order_returns.py` | `load_view` の割り当ての辞書に `"source_kind": a["source_kind"]` を足す。読み取りの SQL は既に取っているので変えない |
| `backend/tests/test_order_returns_pg.py` | §3 の s5 |
| `frontend/api-contract/openapi.json` | 型の作り直しだけ。手で書かない |
| `frontend/src/pages/orders/OrderReturnsModal.tsx` | §2-1 |
| `frontend/src/pages/orders/OrderReturnsModal.test.tsx` | §3 の r1〜r4 と、見本への `source_kind` の追加 |
| `frontend/src/pages/orders/orderReturns.test.ts` | 見本への `source_kind` の追加だけ |
| `frontend/src/pages/orders/OrderReturnsModal.stories.tsx` | 見本への `source_kind` の追加だけ |
| `docs/handoff/order-returns/report-bin4a-fix-source.md`（新規） | §5 |

ほかのファイルは直さない。`_hide_return_values` は変えない。`source_kind` は隠さない。

### 2-1. 窓の出し方

- 変更前: `<Fact label={t("orders.sourcing.source")} value={allocation.supplier_name ?? t("inventory.ownInventory")} />`
- 変更後: 値を、`frontend/src/pages/quote-create/LineItemSources.tsx` の `sourceName` で作る。渡す物は `kind` が `source_kind`、`name` が `supplier_name`、`supplier_id` が `supplier_id`。同じ働きの関数を新しく作らない。
- `supplier_name` と `supplier_id` は型の上で省ける形なので、無い時は `null` にして渡す。
- 番号は、同じ `order_item_id` の割り当ての中で、`source_kind` が `A_own` でない物を返事の並び順に1から数える。`OrderSourcingModal.tsx` の `numbers` と同じ数え方。
- `source_kind` の型の合わせ方は `frontend/src/pages/orders/orderSourcing.ts` の57行目と同じにする。
- 新しい文は足さない。「仕入元n」は今ある `itemSources.numbered` を `sourceName` が使う。

## 3. 試験

| 記号 | 見ること | 置き場 |
|---|---|---|
| s5 | 仕入元名を出さない会社で、仕入先の割り当ての `source_kind` は `B_feed`、自社の割り当ては `A_own` のまま返る。名前と番号は空のまま | `test_k12_supplier_names_follow_the_company_setting` に足す |
| r1 | `B_feed` で名前も番号も空の割り当ては「仕入元1」と出る。「自社在庫」は出ない | `OrderReturnsModal.test.tsx` |
| r2 | `A_own` の割り当ては「自社在庫」と出る | 同じ |
| r3 | `B_feed` で名前がある割り当ては、その名前が出る | 同じ |
| r4 | 名前も番号も空の割り当てが、同じ商品行に「自社・仕入先・仕入先」、別の商品行に「仕入先」と並ぶ時、「自社在庫・仕入元1・仕入元2・仕入元1」と出る | 同じ |

- 見本の `source_kind` は、仕入元名がある見本なら `B_feed`、自社在庫の見本なら `A_own` にする。
- r1 は、窓の直しを1度わざと元へ戻し、試験が落ちることを確かめてから直しを戻す。結果を報告に書く。
- 今ある試験は消さない。弱めない。

## 4. 受入条件

| 基準 | 検証方法 |
|---|---|
| 返品のサーバー側の試験が failed 0 | 使い捨ての DB を立て、`backend` で `python -m pytest tests/test_order_returns_pg.py --no-cov` |
| 受け口の型の差分が `source_kind` の追加だけ | `backend` で `python -m tools.export_openapi ../frontend/api-contract/openapi.json` を流し、`git diff` を見る |
| 型の点検が exit 0 | `frontend` で `npm ci`、`npm run generate:api-types`、`npx tsc --noEmit` の順 |
| 受注の画面の試験が failed 0 | `frontend` で `npm run test:unit -- src/pages/orders` |
| 全部の点検が exit 0 | `frontend` で `npm run check:all` と `npm run check:uncalled-api` |
| サーバー側の書き方の点検が exit 0 | `backend` で、直した3ファイルに `ruff check` |
| 直したファイルが §2 の表の中だけ | `git diff --stat` で、始めた時の先頭の commit と比べる |

## 5. 終わり方

`docs/handoff/order-returns/report-bin4a-fix-source.md` に、流した命令、exit code、passed・failed・skipped の数、わざと戻して落ちた記録、直したファイルの一覧、カードに無くて自分で決めた所を書く。

commit して origin の同じ枝へ push する。PR は作らない。最後の行は DONE、BLOCKED: 理由、NEEDS_DECISION: 内容 のどれか。

END OF CARD
