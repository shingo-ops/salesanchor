# 設計: 抽出ルール設定の「解析結果数」に正しい件数を出す

- 状態: PO 承認済み（2026-12-28。「正しい件数が出るように直し、本番に出す」で進めてよいかの問いへの返事「1」）。設計審査 APPROVE（同じAIによる自己審査。下の「設計審査」）。
- 調査記録: `docs/handoff/supplier-overview-total-items/recon.md`
- 実装カード: `docs/handoff/supplier-overview-total-items/card.md`
- 守る決定: ADR-027、ADR-144。

## 目的

仕入元ごとの解析の件数が見える。API と画面のずれを、組み立ての時に機械で止める。

## 直し方

1. 問い合わせ（`backend/app/routers/super_admin_suppliers.py`）は、チャンネル→投稿→仕事→項目→解析結果を仕入元ごとに1回でまとめて数え、仕入元の表に左外部結合でつなぐ。数えるのは `COUNT(ar.id)` と `COUNT(ar.id) FILTER (WHERE ar.unit_resolved = FALSE)`。
2. 並び順は `COALESCE(c.unit_ng_count, 0) DESC, s.name ASC`。まとめて数えると、チャンネルの無い仕入元は値が無い（NULL）。`COALESCE` が無いと PostgreSQL の降順で先頭に出てしまう。
3. API の形（`backend/app/schemas/central_masters.py`）に必須の `total_items: int` を足し、`frontend/api-contract/openapi.json` を道具で作り直す。
4. 画面の手書きの型 `SupplierOverviewItem` をやめ、API の形から作る型を使う。名前の違いは `tsc` が赤にする。見た目と文言は変えない。

選んだ理由: 今の書き方に数を足すだけだと、測った値で 8.8 秒かかる。まとめて数えると 0.1 秒で、数は同じ。

## 対象外

- 一覧の列・見出し・並び・見た目、DB の表と索引、ほかの API。
- 「ルール有無」の判定に新しい列（配置の規則など）が入っていない点。今回の依頼と別なので変えない。

## リスクと対処

- 「単位が分からない件数」が変わる: 本番の読み取りで全299件が一致。試験でも確かめる。
- 戻し方: この PR を戻す PR。データは変わらない。

## 受入条件

| 基準 | 検証方法 |
|---|---|
| 本番の一覧に「undefined」が0件で、全部の行に数字が出る | 本番の画面を見る |
| 画面の「解析結果数」が DB の数え直しと同じ | 本番の画面の数件と、読むだけの鍵の結果を比べる |
| 「単位が分からない件数」が前と同じ数え方 | 試験と、本番の全件の突き合わせ（違い0件） |
| 問い合わせの時間が1秒未満（前は7.8秒） | 読むだけの鍵で、合流したコードの問い合わせを流す |
| チャンネルの無い仕入元が 0・0 で返り、先頭に来ない | PostgreSQL の試験 |
| 無効な投稿を数えず、複数のチャンネルは足し合わせる | PostgreSQL の試験 |
| 画面が API に無い名前を読むと赤になる | 名前を1つ変えて `npx tsc --noEmit` が赤、戻すと緑 |

## 外部・過去事例の参照と我々への応用

- 外部事例は使わない。理由: 本番での実測（7.8秒→0.1秒・数の一致）で足りる。
- 過去事例: `frontend/src/pages/super-admin/saProductsForm.ts:5` の、API の形から作る型を使うやり方をそのまま使う。

## 維持の仕組み

- 守り手: `.github/workflows/api-contract-check.yml`（API の形のずれ）と `tsc`（画面が読む名前のずれ）。PR ごとに動く。
- 数え方の守り手: 新しい PostgreSQL の試験 `backend/tests/test_supplier_extraction_overview_pg.py`。
- 担当は、この API か画面を直す人。

## 設計審査

- 判定: APPROVE（2026-12-28・Claude Opus。設計した同じAIによる自己審査で、独立した第二者の審査ではない）。
- 見た点: 数の範囲は隣の列と同じ。NULL の並び順を手当てした。DB の書き込みは無い。受入条件は全部、出力か画面で○×が出る。
- 未決: なし。
