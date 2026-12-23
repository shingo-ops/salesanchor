# design: 在庫表の会社共通表示設定とカスタム条件

> この文書は何か（専門用語なしの1行）: 在庫表の見せ方を会社で1つに決め、データを増やしたり他社へ漏らしたりせずに実装する設計図。

- 親仕様書: [在庫管理](../../specs/inventory-management/README.md)
- 現在地: [recon.md](./recon.md)
- 子: [設定画面の作り直し（見た目と操作）](./settings-ui-redesign/design.md)
- 既存決定: [ADR-099](../../adr/ADR-099-sa-inventory-model.md)、[ADR-093](../../adr/ADR-093-inventory-table-product-master-redesign.md)（在庫表再設計）、[ADR-1014](../../adr/ADR-1014-inventory-view-shows-distribution-rows.md)、[ADR-1007](../../adr/ADR-1007-migration-structure-only-run-once.md)、[ADR-144](../../adr/ADR-144-ui-component-governance.md)

## 1. 完了条件

| ID | 条件 | 確かめ方 |
|---|---|---|
| K1 | migrationは `tenant_settings` の列・制約・COMMENTだけを変更し、INSERT/UPDATE/DELETEを含まない | migration guardとSQL静的検査 |
| K2 | 権限キーは一回限りのdata-changeで、事前確認・dry-run・本実行・事後確認をすべて通してから追加される | `data-change-1-permission` の記録 |
| K3 | 個人設定は旧書込み配線が本番から外れた後、一回限りのdata-changeで全行が0になる | `data-change-2-delete-user-inventory-filters` の記録 |
| K4 | 共有設定は `tenant_settings` の自テナント行だけにあり、RLSを弱めない | PostgreSQL API/RLS試験 |
| K5 | 管理権限保持者だけがDrawerで共有表示列と最大6条件を保存・編集・削除でき、他ユーザーは保存条件を選択だけできる | API・frontend試験 |
| K6 | PCでは提供者の右にカスタム条件があり詳細フィルタが無い。モバイルの見た目・配置は維持する | frontend/Playwright回帰試験 |
| K7 | 条件選択は保存済み項目だけを反映し、未保存項目を変えない | frontend単体試験 |

## 2. SSOTと権限

`public.tenant_settings` の既存1行に `inventory_hidden_columns` と `inventory_custom_conditions` を置く。設定結果や在庫の集計結果を別表へ保存しない。保存条件は既存在庫APIのクエリを組み立てる画面状態にだけ適用する。

GET `/api/v1/inventory/shared-settings` は `products.view`、PUTは `inventory.settings.manage` を必要とする。PUTのserver-side dependencyを正本とし、画面の非表示は補助防御に留める。owner/adminはpermission masterへの新規行が追加された後に既存計算で権限を得る。一般ロールへの一括付与はしない。

`tenant_settings` のFORCE RLS、既存SELECT/UPDATE policy、認証からのtenant ID取得は変更しない。クライアント入力にtenant IDを追加しない。

## 3. migrationと一回限りデータ変更の分離

### 3-1. deployで実行する構造migration

`migrations/20261216_100000_add_inventory_shared_settings.sql` は以下だけにする。

1. `inventory_hidden_columns` と `inventory_custom_conditions` のJSONB列を `ADD COLUMN IF NOT EXISTS` で追加する。
2. `inventory_custom_conditions` がarrayかつ最大6件であるCHECKを、既存名をDROPせず存在確認してから追加する。
3. 2列のCOMMENTを追加する。

次を含めない: `public.permissions` のINSERT、`public.user_inventory_filters` のDELETE、既存行のUPDATE、RLS policy変更、ロールへの権限付与。`scripts/run_all_migrations.sh` にはこの構造migrationだけを登録する。

### 3-2. 権限masterの一回限り変更

[data-change-1-permission](./data-change-1-permission/README.md) が `inventory.settings.manage` の1行だけを追加する。手順は必ず次の順にする。

1. 構造migrationと新API/画面を含むPRをmainへGO付きでマージし、deploy成功を確認する。
2. 読み取り専用precheckで対象キーが0行であることを確認する。不一致なら停止する。
3. POのその回限りの書込み承認後にdry-runを実行し、1行増えることをトランザクション内で確認してROLLBACKする。
4. 別の承認後にapplyを実行し、transaction内で直前件数+1と正確なキー内容を確認してCOMMITする。
5. 読み取り専用verifyでキーが1行であることを確認する。

DB全体の件数やIDを固定値として仮定しない。SQLが実行開始時に数え、そのトランザクション内の増分だけをguardする。

### 3-3. 個人設定の一回限り削除

[data-change-2-delete-user-inventory-filters](./data-change-2-delete-user-inventory-filters/README.md) が `public.user_inventory_filters` の全行を削除する。順番は以下に固定する。

1. 新版が本番にdeploy済みで、旧 `GET/PATCH /me/inventory-filters` がroute登録・クライアント呼出しの両方から外れたことを確認する。
2. DBバックアップの成功識別子を記録してから、読み取り専用precheckで行数を記録する。件数を事前に決めない。
3. POのその回限りの書込み承認後にdry-runを実行する。全行削除後の件数0と、削除件数=開始時件数をtransaction内で確かめ、ROLLBACKする。
4. 別の承認後にapplyを実行する。同じguardでCOMMITする。
5. 読み取り専用verifyで0行を確認する。

削除後の正確な行内容を復元するSQLは作らない。戻しが必要なら、適用前に記録したDBバックアップからの復旧だけをPO承認の別作業として行う。復旧を自動化して設定の第2コピーを作らない。

## 4. 実装境界

- backend: schema/routerの入力検査、audit、`reset_tenant_context`、server-side permissionを維持する。最大6件、空名/空条件、価格・数量の範囲逆転、未知の列/並び替えを拒否する。
- frontend: 既存Drawer/SelectControl/MultiSelect/TextFieldControl/Checkbox/Buttonだけを使う。PCだけ提供者の右にカスタム条件を置く。権限なしに編集部品を描かない。モバイルのJSX/CSS配置を変えず、個人保存effectだけを除去する。
- legacy: 旧router登録・フロントGET/PATCH・個人のmerge settingを除去し、一覧は既定 `merge_same_post=false` とする。
- prohibited: 新しい設定表、在庫結果の保存、RLS変更、migrationでの値操作、生input/select、直値の色・寸法、UI文言のハードコード。

スマホの絞り込みパネル（`InventoryFilterPanel.tsx`）の列の切り替え欄も外した。個人用の保存APIを消したため。列の表示は会社共有の設定だけで変える（置き場を1つにするため）。

## 5. テストとリリース順

| 段 | 合格条件 |
|---|---|
| PR前 | backend schema/router、frontend Drawer/部分適用/権限、旧API呼出し0件、migrationの構造専用検査、RLS回帰、モバイル回帰が緑 |
| main deploy | 構造migrationだけがrunnerで実行され、backup・deploy・health checkが緑。ここではpermission追加・個人行削除は起きない |
| data-change 1 | `docs/handoff/inventory-custom-conditions/data-change-1-permission/00_precheck_read.sql` → `docs/handoff/inventory-custom-conditions/data-change-1-permission/01_dryrun.sql` → `docs/handoff/inventory-custom-conditions/data-change-1-permission/01_apply.sql` → `docs/handoff/inventory-custom-conditions/data-change-1-permission/02_verify_read.sql` を記録。途中不一致ならapplyしない |
| data-change 2 | 旧配線不在とbackupを確認後、同じ順で全行削除を記録。途中不一致ならapplyしない |
| 人の確認 | tenant_001で、管理者の保存/編集/削除、権限なしの選択だけ、PC配置、モバイル回帰、個人設定未復活を確認してevidence registryへ記録 |

## 6. リスクとトレードオフ

| リスク | 対策 |
|---|---|
| 旧データ削除は不可逆 | バックアップ識別子、dry-run、POごとの書込み承認、verifyを必須にする。 |
| キー投入前は管理PUTが使えない | これは最小権限の安全側の停止。deploy後にdata-change 1を実行して解消する。 |
| 旧テーブルを残す | 構造DROPを避ける。route/画面/行を外すことで有効なSSOTにはしない。 |
| 手順が2つ増える | 値操作をdeployから切離し、再実行による書戻し・全件削除の再発を防ぐ。 |

## 7. 外部・過去事例の参照と我々への応用

この便は新しい外部ライブラリやサービスを導入しない。ADR-1007と既存のpermission data-change-1を内部の一次根拠として採用し、deployが繰返しmigrationを呼ぶ環境で値操作を分離する。

## 維持の仕組み

- 守り手: `docs/adr/ADR-1007-migration-structure-only-run-once.md`、migration structure-only gate、`backend/tests/test_inventory_shared_settings.py`、`frontend/src/pages/inventory/InventoryPage.settings.test.tsx`。
- 対象: 構造/データ変更の混在、SSOT分散、RLS弱体化、権限なし更新、旧個人設定の再作成。
