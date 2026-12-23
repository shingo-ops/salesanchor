# recon — own-inventory-stale-edit（自社在庫の同時編集で数がずれる件）

**仕事名**: own-inventory-stale-edit
**日付**: 2026-12-24
**対象ADR**: ADR-099、ADR-072、ADR-1071、ADR-027
**基準**: origin/main 3f14ba10a
**担当**: Opus（設計担当。同一AIによる調査）

## 目次

- file:line 引用表
- 起きること
- 不明点リスト

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|---|---|
| `backend/app/routers/own_inventory.py:313` | 直す受け口。行は押さえるが、開いた時の数とは比べない |
| `backend/app/routers/own_inventory.py:59` | 保存する列の一覧。ここに無い項目は書かれず、監査にも入らない |
| `backend/app/services/own_inventory_svc.py:100` | 行を押さえる処理（FOR UPDATE）。今の在庫数と引当済みを返す |
| `backend/app/services/inventory_reservation.py:39` | 引当は在庫数を変えず、引当済みと更新日時だけを変える。発送は在庫数を引き算で減らす |
| `backend/app/schemas/own_inventory.py:41` | 直す受け口の入力の型 |
| `frontend/src/pages/inventory/OwnInventoryPage.tsx:220` | 変えた項目だけを送る。失敗すると文を出すが、一覧は取り直さない |
| `frontend/src/hooks/useRecordDrawer.ts:49` | 行を開いた時の値（baseForm）は、編集しても一覧を取り直しても変わらない |
| `frontend/src/lib/apiErrorReason.ts:45` | 失敗の理由コードから画面の文を引く表 |
| `backend/tests/test_api_error_reason_sync.py:76` | 上の表とサーバーのコードの突き合わせ |
| `backend/tests/test_own_inventory_pg.py:531` | 本物の PostgreSQL で同時の操作を確かめる試験の型 |

- 在庫数を PATCH で送る画面は OwnInventoryPage の1か所だけ（frontend/src を検索）。
- 開いた時の版を比べて上書きを防ぐ既存の型は、アプリに無い（If-Match・version_conflict・row_version・xmin・updated_at_conflict の検索で0件）。
- 自社在庫の設計は [own-inventory-menu](../own-inventory-menu/design.md)。CSV の数は「置き換え」と PO が決めている。

## 起きること

1. A が在庫数10の行を開く。
2. B が3個発送する。在庫数は7になる。
3. A が在庫数を12にして保存する。12がそのまま書かれ、B の3個分の減りが消える。

単価だけを直す保存では在庫数を送らないので、この問題は起きない。

## 不明点リスト

- なし。
