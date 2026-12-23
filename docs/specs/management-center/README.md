# 管理センター（management-center）— 設計仕様書（表紙）

> この文書は何か（専門用語なしの1行）:
> 全データの基盤管理に特化したページ。チーム管理・データ管理・外部連携の3分類でデータをCRUD・CSV入出力する「データセンター」の役割を持つ正本。

- あるべき姿（POの言葉のみ・正本）: [ideal-state.md](./ideal-state.md)
- KGIと運用: [kgi.md](./kgi.md)
- 理想の設計図（To-Be）: [to-be.md](./to-be.md)
- 親: 索引 [docs/specs/README.md](../README.md)
- ステータス: あるべき姿・KGI・理想設計図（To-Be）確定（PO自筆・2026-07-15）。recon以降は未着手。

## 境界（他テーマとの取り決め）

- 管理センター＝全データの基盤管理（CRUD＋CSVインポート/エクスポート）に特化。「データセンター」の役割。
- 顧客管理（customer-management）等の分析・優先度づけ機能（CRM）とは意図的に役割を分ける。「顧客」項目はデータ管理に含むが、基盤のCRUD＋CSVのみを扱い、分析機能は顧客管理テーマが担う（PO 2026-07-15確認）。
- 外部連携（Google/メッセージ/配送/決済）はデータテーブル形式ではなく、接続設定がこのメニュー内で完結する別形式。

## 子テーマ

| 子テーマ | 状態 |
|---|---|
| [スタッフ](./staff/README.md) | あるべき姿・KGI・To-Be確定 2026-07-15 |
| [ロール](./role/README.md) | あるべき姿・KGI・To-Be確定 2026-07-15 |
| [シフト](./shift/README.md) | あるべき姿・KGI・To-Be確定 2026-07-15 |
| [レポート](./report/README.md) | あるべき姿・KGI・To-Be確定 2026-07-15 |
| [報酬管理](./compensation/README.md) | あるべき姿・KGI・To-Be確定 2026-07-15 |
| [請求書発行情報](./invoice-info/README.md) | あるべき姿・KGI・To-Be確定 2026-07-15 |
| [外部連携](./external-integrations/README.md) | あるべき姿・KGI確定 2026-07-19 |
| [リード](./lead/README.md) | あるべき姿・KGI確定 2026-07-19 |
| 顧客 | 未着手（CSV機能あり・CRM機能は顧客管理テーマと別） |
| 商品マスタ | 未着手（CSV機能あり） |
| 仕入先 | 未着手（CSV機能あり） |
| 在庫（自社在庫） | 成功条件7つを PO 承認 2026-12-23（CSV機能あり・設計は [own-inventory-menu](../../handoff/own-inventory-menu/design.md)、同時編集の守りは [own-inventory-stale-edit](../../handoff/own-inventory-stale-edit/design.md)） |
| Google | 未着手（接続設定型） |
| メッセージ（Meta・Discord） | 未着手（接続設定型） |
| 配送（FedEx・DHL） | 未着手（接続設定型） |
| 決済（PayPal） | 未着手（接続設定型） |

## 維持の仕組み

- 本テーマのファイル変更はPR＋PO承認のみ。process-artifacts gate が通過を管理。
- ideal-state.md はPOの言葉のみで構成し、Planner・Generatorは書き換えない。
