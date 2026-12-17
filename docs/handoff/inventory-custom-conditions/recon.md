# recon: 在庫表の会社共通表示設定とカスタム条件

> この文書は何か（専門用語なしの1行）: 在庫表の会社共通設定を安全に入れるため、設定の置き場・権限・個人設定の消去手順を実物で確かめた記録。

- 親仕様書: [在庫管理](../../specs/inventory-management/README.md)
- 設計: [design.md](./design.md)
- 区分: 既存の在庫管理テーマの延長・修正。

## 1. 確定要件

- 表示列と保存条件の有効な正本は、テナントごとの `public.tenant_settings` の1行だけとする。
- `inventory.settings.manage` を持つ人だけが共有設定を保存・編集・削除できる。全利用者は保存済み条件を選べる。
- PC は詳細フィルタを廃止し、提供者の右にカスタム条件を置く。モバイルの見た目・操作配置は維持する。
- 保存条件の選択は、保存済みの項目だけを現在の一時的な絞り込みへ重ね、保存していない項目を戻さない。
- 個人設定 `public.user_inventory_filters` の全行は、PO承認済みの1回限りデータ変更で削除する。表は残し、旧API・クライアント配線を外して再作成できなくする。

## 2. 現在地の実証

| 観点 | [実績] |
|---|---|
| 個人設定の場所 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/migrations/20260602_190000_create_user_inventory_filters.sql:17-22` は `public.user_inventory_filters` を作成する。`/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/backend/app/routers/me_inventory_filters.py:113-153` は同表へ upsert する。 |
| 個人設定の画面配線 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/frontend/src/pages/inventory/InventoryPage.tsx:301-383` は旧GET/PATCHを呼ぶ。行削除だけでは画面操作で復活するため、APIと呼出しの両方を外す必要がある。 |
| 会社設定の場所 | 現在のコミット `806765620` の `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/migrations/20261216_100000_add_inventory_shared_settings.sql:1-8` は列追加に加えて `public.permissions` INSERT と個人設定全DELETEを含む。これはADR-1007の構造専用原則に反するため、後2者をmigrationから外す必要がある。 |
| RLS | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/migrations/20261107_160000_add_tenant_budget_settings_rls.sql:23-40` は `tenant_settings` を ENABLE/FORCE RLSにし、更新を自テナントまたは運営者文脈に限定する。今回変更・弱体化しない。 |
| 会社設定API | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/backend/app/routers/inventory_settings.py:28-40` はGETを `products.view`、PUTを `inventory.settings.manage` で保護し、クライアントからtenant IDを受け取らない。 |
| 権限到達 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/backend/app/auth/system_roles.py:37-40` はownerに全権限、adminに `system.manage` 以外の全権限をDB masterから計算する。新キーのデータ投入後、owner/adminにはrole_permissionsの一括変更なしで届く。 |
| deployの実行経路 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-custom-conditions/.github/workflows/deploy.yml:42-44,273-282` は `scripts/run_all_migrations.sh` を呼ぶ。したがってmigrationは本番で繰返し実行され得る。 |
| 構造とデータの境界 | `docs/adr/ADR-1007-migration-structure-only-run-once.md:29-38` は、migrationからINSERT/UPDATE/DELETEを除き、値の変更をPO合意済みのDRY-RUN→COMMITを伴う1回だけの手順に置くと決めている。 |
| 既存の手本 | `docs/handoff/permission-keys-conditions-categories/data-change-1/README.md` とSQL群は、権限追加をmigrationでなく事前確認・dry-run・apply・verify・rollbackに分けて記録する手本である。 |

## 3. データを分散させない設計上の結論

1. migrationは `tenant_settings` のJSONB列、最大6件のCHECK、COMMENTという**構造だけ**を追加する。permission row と個人設定 row は扱わない。
2. `inventory.settings.manage` の1行は [data-change-1-permission](./data-change-1-permission/README.md) の1回だけの手順で追加する。権限の正本は引き続き `public.permissions` だけであり、migration・アプリ・別表に写しを置かない。
3. `user_inventory_filters` の行削除は [data-change-2-delete-user-inventory-filters](./data-change-2-delete-user-inventory-filters/README.md) の1回だけの手順で行う。削除後、設定の正本をコピーするのではなく、旧書込み配線そのものを除去する。
4. 条件選択は既存 `/inventory` のクエリだけを変更する。結果行・集計・条件の別テーブルを作らないため、ADR-099の動的ビューの不変条件を守る。

## 4. リスクと受入れ前提

| リスク | スコア | 回避 |
|---|---:|---|
| deployでデータが繰返し変更される | 5 [実績] | migrationに値操作を置かず、手動の一回限り手順を別管理する。 |
| 個人行を消しても旧PATCHが復活させる | 5 [実績] | 削除の前に旧routerとフロントGET/PATCHを本番から外したことを手順のprecheckにする。 |
| 権限キーが無くPUTが常に403になる | 5 [実績] | 構造deployのあとにpermission data-changeのprecheck/dry-run/apply/verifyを実行する。 |
| 他テナントの設定を更新する | 5 [実績] | tenant IDは認証文脈だけから取得し、既存FORCE RLSとポリシーを変更しない。 |
| 個人設定削除を元に戻せない | 5 [実績] | 本実行前に承認済みバックアップの識別子を記録し、実行後の戻しはそのバックアップ復元だけと明示する。復元SQLを創作しない。 |

## 維持の仕組み

- 守り手: `docs/adr/ADR-1007-migration-structure-only-run-once.md`、`scripts/check-migration-value-writes.py`、`backend/tests/test_inventory_shared_settings.py`、`frontend/src/pages/inventory/InventoryPage.settings.test.tsx`。
- 対象: migrationへの値操作の再混入、設定SSOTの分散、RLS弱体化、権限なし更新、旧個人設定配線の復活。
