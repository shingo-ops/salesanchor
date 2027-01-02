# 現在地: ロールの置き場所

- 調べた元: origin/main `0fec58691`（2027-01-02）。本番の数は同日、読み取り専用の道で数えた。
- 先に探した設計: ADR-147（共通ロール）・ADR-1007（system_key・データ変更の道）・ADR-1008（正本は user_roles）・ADR-1068（招待）・ADR-106（会社ごとの区画）・ADR-145（共用の表の守り）・ADR-1076（全社1か所の表の先例）。
- 草案 PR #5155（2026-11-20 から更新なし・Draft）にある設計書 docs/handoff/master-shared-tenant-rule/design.md の §13 に、ロールの作りへの PO の決定が残っている。main には入っていない。草案の番号 ADR-1061 は、main では別の決定（`docs/adr/ADR-1061-viewer-contract-stage-and-invoicing.md`）が使っている。

## 今の置き場所

| 物 | 置き場所 | 根拠 |
|---|---|---|
| 権限の一覧（128件） | 全社1か所 `public.permissions` | `migrations/002_add_permissions_master.sql:9` |
| 共通ロール7つの初期値 | プログラムの定数 `DEFAULT_ROLES` | `backend/app/services/tenant.py:49` |
| ロール・ロールの権限・人の割当 | 会社ごとの区画に1組ずつ（5社で5組） | `backend/app/services/tenant.py:510-542` |
| 招待が指すロール | 会社のロールの番号（外部キーなし） | `migrations/20261107_120000_create_staff_join_invites.sql:16` |
| Discord のロールとのつなぎ | 会社のロールの行の列 | `backend/app/services/tenant.py:518` |
| スタッフの未使用の列 | `staff.role_id`（読まない・書かない。外部キーは残る） | `backend/app/services/tenant.py:627` |

- `public` に `roles`・`role_permissions`・`user_roles` という名前の表は無い（backend・migrations・scripts・.github の検索0件）。
- 名前を書かずに `roles` と書いた文は、会社の区画の表を読む（`backend/app/auth/dependencies.py:523-572`）。

## 会社ごとにずれた理由

- 会社を作る時に初期値を写す（`backend/app/services/tenant.py:3461`）。写した後、初期値を変えても既存の会社には届かない。既にあるロールの権限は上書きしない作りのため（`backend/app/services/tenant.py:3253-3350`）。
- 本番の監査記録で、ロールと権限の変更は会社1の「点検用」の6件だけ。ほかの4社は0件。人が画面で営業・CSを変えた記録は無い。

## 本番5社の違い（2027-01-02）

オーナー128・システム管理者127・マネージャー43・仕入れ16・発送11は5社とも同じ。マネージャー・仕入れ・発送は、中身も今の初期値と一致する。違うのは次の2つ。

| ロール | 会社1・3 | 会社4・5 | 会社6 | 今の初期値 |
|---|---|---|---|---|
| 営業（全部） | 29 | 42 | 31 | 31 |
| 営業（`menu.` を除く） | 18 | 31 | 31 | 31 |
| CS（全部） | 15 | 21 | 15 | 15 |
| CS（`menu.` を除く） | 9 | 15 | 15 | 15 |

- `menu.` で始まる権限は、画面にもサーバーにも判定に使う所が無い。ロール画面は行に出さず残すだけ（`frontend/src/pages/roles/rolePermissionRows.ts:37-40`）。
- 実際に効く差は、会社1・3に足りない分だけ。初期値に無くて会社にだけある権限は0件。
  - 営業の13件: invoices.create / invoices.view / products.view / purchase_orders.create / purchase_orders.view / quotes.create / quotes.update / quotes.view / shipping.calculate / shipping.view / staff_reports.create / staff_reports.view_own / suppliers.view
  - CSの6件: invoices.view / products.view / quotes.view / shipping.view / staff_reports.create / staff_reports.view_own
- オーナー128・システム管理者127は、標準（139・138）より表の行が11件少ない。ただし実際の権限は今も全部ある。アプリが権限の一覧から計算して足すため（`backend/app/auth/system_roles.py` の `compute_permission_keys`）。切り替えで変わる権限は0件。足りない11件: conditions の4件 / product_categories の3件 / orders.confirm_purchase / orders.view_cost / inventory.settings.manage / translation.terms.manage（2027-01-02 の本番の試しで分かり、追記）。
- 影響する人: 会社1の営業1人、会社3のCS1人。会社1は「テスト株式会社」、会社3は「権限確認用」。
- 会社だけのロール: 会社1「点検用（見るだけ）」（inspector）、会社4「スモーク専用」（smoke）。会社が画面から作ったロールは0件。
- システム管理者を持つ人は0人。Discord とつないだロールは会社1だけ。終わっていない分も含め招待の行は会社1の1件。
- 初回の一括比較で会社4・5のマネージャーが0件と出たが、同時接続の取り損ねだった。1本ずつ取り直して2社とも43件、差0件を確かめた。

## ロールの表を使う所

- アプリ本体15ファイル: `backend/app/auth/dependencies.py` `backend/app/auth/system_roles.py` `backend/app/discord_gateway/staff_join.py` `backend/app/routers/auth.py` `backend/app/routers/discord_own_server.py` `backend/app/routers/roles.py` `backend/app/routers/staff.py` `backend/app/routers/staff_join.py` `backend/app/routers/tenant_admin_inventory_visibility.py` `backend/app/schemas/role.py` `backend/app/services/discord_own_staff_sync.py` `backend/app/services/role_assignment.py` `backend/app/services/staff_create.py` `backend/app/services/tenant.py` `backend/app/services/user_notices.py`
- 新しい利用者に付ける「CS」だけ、名前で引いている（`backend/app/routers/auth.py:152-156`）。
- 試験・点検・CI は34ファイル。会社作成と点検の道具: `scripts/setup_tenant.py:186` `scripts/setup_review_tenant.py:177` `scripts/qa/seed-tenant.sql:124` `scripts/qa/cleanup-smoke-data.sh:123` `scripts/db/sync_tenant_schema.py:148` `scripts/lint_tenant_schema.py:65`
- 読み取り専用の道の窓: `migrations/20261017_130100_create_ai_ro_views.sql` `migrations/20261024_100300_create_ai_cloud_views.sql:610`
- 権限の控えは300秒（`backend/app/cache.py:19`）。会社単位で消す関数がある（`backend/app/cache.py:227`）。

## アプリの更新がロールの値を変えるか（2027-01-02 確認・26baabc51）

- 更新で流れる438件に、`roles`・`role_permissions`・`user_roles` へ値を書く物は0件。同じ調べ方で、流れない古い道具の書き込み（`scripts/migrate_phase1.py:143` ほか）は見つかるので、調べ方は働いている。
- 記録済みの移行は2度流れない: `scripts/run_all_migrations.sh:180-191`。自動の配備はいつもこの形: `scripts/run_all_migrations.sh:49-51`。
- 標準ロールを毎回入れ直す処理は 2026-06-28 に止めてある: `scripts/run_all_migrations.sh:518-531`。
- 値の書き込みを止める点検の一覧に、ロールの3表は無い: `scripts/migration-guard/protected-tables.txt`（`permissions` だけある）。
- 本番の `public` に `%role%` の名前の表は0件（読み取り専用の道で確認）。

## 未確認

- 便2の入れ替えの所要時間。試験用の複製で測る。
