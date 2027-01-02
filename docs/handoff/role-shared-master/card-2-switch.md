---
mode: handoff
---
# 実装カード 便2: ロールの読み書きを全社1か所の表へ切り替える

親: `docs/handoff/role-shared-master/design.md`／現状の記録: `docs/handoff/role-shared-master/recon.md`／決定: ADR-1104／前の便: `docs/handoff/role-shared-master/card-1-tables.md`

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2027-01-02。原文は design.md「PO の言葉」の最後）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断・本番の写し。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A（`scripts/` を触り、全会社の権限の読み方を変えるため。ADR-1015）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（読み書きの切り替えだけ。画面の新しい操作は便3、古い表を消すのは便4） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読む節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。

## 1. 目的

- 便1で作った `public` の6表だけを、アプリが読み書きする。会社の区画の `roles`・`role_permissions`・`user_roles` は、読まない・書かない（表は便4まで残す）。
- 標準の値を持つ定数と、会社を作る時に写す処理を無くす。正本を1か所にするため。
- 画面の見た目と、誰が何をできるかの決まりは変えない。

## 2. 触るファイル

| ファイル | 何をする |
|---|---|
| backend/app/services/role_store.py（新規） | 新しい表を読み書きする SQL の置き場（§3-1） |
| `backend/app/auth/dependencies.py` | `get_user_system_keys`・`load_user_permissions` を切り替える |
| `backend/app/routers/roles.py` | 全部の読み書きを切り替える |
| `backend/app/services/role_assignment.py` | 同上。会社の番号の引数を足す |
| `backend/app/routers/tenant_admin_inventory_visibility.py` | 同上 |
| `backend/app/routers/staff.py`・`backend/app/routers/staff_join.py`・`backend/app/routers/auth.py` | 役割の名前と最初の役割の読み方 |
| `backend/app/routers/calendar.py`・`backend/app/routers/ai_accounts.py` | 呼び出しに会社の番号を足すだけ |
| `backend/app/routers/discord_own_server.py`・`backend/app/services/discord_own_staff_sync.py`・`backend/app/discord_gateway/staff_join.py` | Discord のつなぎを `role_discord_links` へ |
| `backend/app/services/user_notices.py` | オーナーの引き方 |
| `backend/app/services/tenant.py` | 定数と写す処理を外す（§3-5） |
| `frontend/src/lib/apiErrorReason.ts` と日本語・英語の文言のファイル | 新しい断りの理由1つ（§3-3） |
| `scripts/setup_tenant.py`・`scripts/setup_review_tenant.py`・`scripts/qa/seed-tenant.sql`・`scripts/qa/cleanup-smoke-data.sh` | §3-6 |
| `backend/tests/` の、切り替えで落ちる試験と `conftest.py` | §3-7 |
| backend/tests/test_role_store_pg.py・backend/tests/test_role_tables_single_source.py（新規） | §3-7 |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 新しい試験の登録（この試験が求めた時だけ） |
| `docs/specs/auth-roles/kgi.md` | K6 の行を「共通の行は7件で、会社の番号付きの写しが0件」に直し、ADR-1104 を指す |

表に無いファイルでも、呼び出しの引数が変わって直しが要る物は直してよい。名前と理由を報告に書く。

触らないもの: `migrations/` 全部・`.github/` 全部・`docs/handoff/role-shared-master/` の中・`scripts/db/seed_shared_roles.sql`・ロール画面などの `.tsx`・`scripts/migrate_*.py`（自動で流れない古い道具。`seed_system_roles` を読み込めず動かなくなるのは想定どおり。便4で片付ける）・会社の区画の3表を作る文。

## 3. 作るものの決まり

### 3-1. 共用の1か所 `role_store.py`

表の守り（RLS）に頼らず、SQL に会社の番号の条件も必ず書く。表の名前には必ず `public.` を付ける。次の物をここに集め、ほかのファイルで同じ SQL を書き直さない。

| 物 | 中身 |
|---|---|
| 使えるロールの条件 | 会社の番号が空か自社。かつ `role_allowed_tenants` にそのロールの行が無いか、自社の行がある |
| 付けられるロールの条件 | 上に加えて `is_active`。一覧と、付ける時に使う。既に付いている人の権限は `is_active` で変えない |
| 人の権限の鍵 | `docs/handoff/role-shared-master/proof/03-effective.sql` と同じ決まり方 |
| 1つのロールの今の権限 | 会社だけのロールか印のある共通ロールは自社の行、印の無い共通ロールは標準の行 |
| 人の system_key の組・人の最大の順位 | 会社と人の組で引く |
| 初めての自社化 | 印を `INSERT … ON CONFLICT DO NOTHING` で足し、足せた時だけ標準の行を自社の行へ写す。会社だけのロールでは何もしない |
| 権限の置き換え | 今の権限と比べ、差が0なら印も行も書かない。差があれば自社化してから、自社の行だけを置き換える |
| 標準に戻す | 自社の行と印を消す。会社だけのロールでは断る。受け口は便3で作るので、ここでは関数だけ |

`role_store.py` は `routers` を読み込まない（循環を避ける）。commit と控えの消去は、今と同じく呼ぶ側がする。

### 3-2. 会社の番号

`get_user_system_keys`・`_get_role`・`_role_system_key`・`_max_priority_for_user`・`ensure_target_below_me`・`ensure_roles_grantable`・`_write_back_app_roles` は会社の番号を受け取らない。`tenant_id` を必須の引数で足し、呼ぶ所を全部直す。既定値は付けない（付け忘れを見つけるため）。

`set_tenant_context` の順番は今のまま変えない。読む道は全部、先に会社の番号を付けていると確かめ済み（2027-01-02）。

### 3-3. ロールの受け口

- 一覧・詳細・権限の読み: 使えるロールだけを返す。隠す決まり（`TENANT_HIDDEN_SYSTEM_KEYS`・`SUPER_ADMIN_ONLY_KEYS`・`ROLE_PAGE_HIDDEN_KEYS`）は今のまま。並び順と返す項目も今のまま。
- 作る: `tenant_id` は自社。共通ロールと同じ名前は409（文は今の「同じ名前のロールが既に存在します」）。`code` は書かない。
- 名前・色・順位・説明を直す、消す: 会社の番号が空のロールは403、`detail` は `shared_role_not_editable`。今の決まり（`is_system`・`role_not_editable_here`・`role_not_deletable`）が先に当たる時は今の返事のまま。会社だけのロールの名前を共通と同じにする要求も409。
- 直す文と消す文の条件に、必ず `tenant_id = :tid` を入れる。
- `shared_role_not_editable` は `frontend/src/lib/apiErrorReason.ts` に足し、文言は日本語「全社共通のロールの名前・色・順位・説明は変えられません。権限だけを変えられます。」と、同じ意味の英語を両方に足す。
- 権限の保存: 断りの順と理由は今のまま。「今の権限」は §3-1 の関数で読む。
- 在庫の見え方の受け口は、権限の一部（3つの鍵）だけを直す。初めての時は自社化してから、3つの鍵の行だけを直す。今と同じ内容なら印を付けない。
- 人の割当: 消すのも入れるのも自社の行だけ。見えないロールを残す今の決まりは変えない。
- 監査記録・commit・`reset_tenant_context`・控えの消去・Discord の同期の予約は、今の場所と順番のまま。

### 3-4. ほかの読み方

- `auth.py` の最初の役割: `code = 'cs'` の共通ロールを付ける。無ければ今と同じく付けない。
- 招待の一覧と名前: 共通と自社の両方から引く。隠す決まりは今のまま。
- Discord のつなぎ: ロールの番号は `role_discord_links` の自社の行から読む。返す項目の名前 `discord_role_id` は今のまま。書く時は、自社の行が既にあれば変えず（`ON CONFLICT DO NOTHING`）、書いた数を返す。ロールを消す時は、自社の行の番号を `discord_retired_roles` へ移してから消す。
- Discord の登録の確かめ（`_ADMIN_ROLES_SQL`）: 自社のつなぎのうち、system_key がオーナーかシステム管理者、または今の権限に `staff.create` を持つロール。権限の見方は §3-1 と同じ決まり（印の有無）。
- `user_notices.py` のオーナー: `tenant_table_ref` でなく `public.` の表を会社の番号で引く。

### 3-5. `tenant.py` から外す物

`DEFAULT_ROLES`・`DEFAULT_NEW_USER_ROLE`・`seed_system_roles`・`_assign_permissions_to_role` と、`create_tenant_schema` の中の呼び出し。使われなくなった読み込みも外す。3表を作る文・守りの文・`staff.role_id` の列は残す。

### 3-6. 道具

- `setup_tenant.py`: `seed_system_roles` の呼び出しを外し、代わりに共通ロールの有無を見る。0件なら `scripts/db/seed_shared_roles.sql` を流す（新しい環境のため）。ファイルは1回の実行で流せる。CI の `schema-check.yml` がこの道具を流すので、表が無い環境では「表が無いので標準のロールは入れない」と記録して続ける。
- `setup_review_tenant.py`: 同じ形。`_resolve_role_id` は `code = 'owner'` の共通ロールを引き、`public.user_roles` に会社の番号付きで入れる。`staff.role_id` には値を入れない。この道具の試験も直す。同じ処理を2つのファイルに書かない（`setup_tenant.py` の側に1つ置いて読み込むか、共用の関数にする）。
- `seed-tenant.sql`: `staff.role_id` は入れない。人の割当は `public.user_roles` へ、`code`（owner・sales・cs）で引いて直接入れる。共通ロールが3つそろわなければ止める。取引の中で `app.tenant_id` を `6` にする。消す文も `public.user_roles` の会社6の行だけにする。
- `cleanup-smoke-data.sh`: 割当の片付けを `public.user_roles` の会社6の行に直す。

### 3-7. 試験

SQLite の試験の土台（`conftest.py`）:

- 表の書き換えの並び（`public.xxx` を `xxx` に直す所）に6表を足す。
- `roles`（`tenant_id` は空でもよい・`code`・`is_active`）・`role_permissions`（`tenant_id`）・`user_roles`（`tenant_id` と3列の一意）を新しい形にし、`role_allowed_tenants`・`role_permission_customizations`・`role_discord_links` を足す。片付けの並びにも足す。
- `NULLS NOT DISTINCT` は SQLite に無いので使わない。
- 試験の見本の形だけを新しくする。確かめている中身（誰が何をできるか）を弱めない。弱めないと通らない試験があれば、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- `test_system_roles.py` の定数と写す処理の試験は消し、標準の値は便1の試験で守る。`test_shared_role_tables_pg.py` の試験8は定数を読み込んでいる。ファイルの値（7ロールの名前・色・順位・説明・is_system・system_key）を試験の中に書いて比べ、権限は「オーナーは全部」「システム管理者は `system.manage` 以外の全部」と、ほかの5つの鍵の一覧で比べる。

新しい試験 `test_role_store_pg.py`（手本は `backend/tests/test_shared_role_tables_pg.py`。本物の移行と標準の値の元を流し、`salesanchor_app` でつなぐ）:

1. 標準に権限を1件足すと、印の無い会社の人に効き、印のある会社の人に効かない（K4）。
2. 共通ロールの権限を保存すると印が付き、ほかの会社は変わらない。0件で保存しても標準に戻らない。標準に戻す関数で標準と同じになる（K5）。
3. 今と同じ内容の保存では、印も行も増えない。
4. 在庫の見え方で1つの鍵だけを変えても、ほかの権限が減らない。
5. `create_tenant_schema` で会社を作っても `public.roles` の行が増えず、共通の6ロールが見え、システム管理者は見えない（K7・K8）。会社1では、運営の人にだけ見える。
6. 他社のロール・他社の割当・他社の権限が0件見える。他社のロールの番号を付ける要求は断られる（K9）。
7. `load_user_permissions`・`get_user_system_keys`・オーナーの通知の引き方・Discord の登録の確かめが、会社の番号を付けた `salesanchor_app` の接続で正しい人を返す。会社の区画の古い3表は空のままで通る。

新しい試験 `test_role_tables_single_source.py`（データベース不要）:

- `backend/app` の SQL に、`public.` の付かない `roles`・`role_permissions`・`user_roles`（`FROM`・`JOIN`・`INTO`・`UPDATE` の後）が0件。会社の区画の名前（波かっこの埋め込み）を前に付けた形と `tenant_table_ref` で3表を引く形も0件。`tenant.py` の、表を作る文と守りの文だけは理由を書いて除く。
- わざと悪い例を渡すと落ちることも確かめる。
- `backend/app` に `DEFAULT_ROLES`・`seed_system_roles` の文字が0件。

API の試験（SQLite）に足す: 共通ロールの名前の変更と削除は403 `shared_role_not_editable`（K6）、共通と同じ名前で作ると409。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ちと、入力待ちになる命令は使わない。試験は数ファイルずつ流す。ファイルは Read・Edit・Write だけで書く。
- SQL は試験の中だけで流す。データベースを立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。--no-verify は使わない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。
- 1つの発言は600文字以内。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/role-shared-master-switch
    cd 作業場所 && git merge --no-edit origin/release/role-shared-master-switch
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-5 を作り、1つ目の commit と push をする（途中の成果を残すため）。

手順4 §3-6 と §3-7 を作る。Python の置き場は /tmp/venv-role2 に作る。
    cd 作業場所 && uv venv --python 3.12 /tmp/venv-role2
    cd 作業場所 && uv pip install --python /tmp/venv-role2/bin/python -r backend/requirements.txt -r backend/requirements-dev.txt
    cd 作業場所 && git grep -lE "user_roles|role_permissions|INTO roles|FROM roles|seed_system_roles|DEFAULT_ROLES" -- backend/tests scripts/tests
    期待する出力: 直す候補の試験の一覧。全部を流し、落ちた物を直す。

手順5 試験を流す
    手順4 の一覧の全部と、`backend/tests/` のうち名前に auth・staff・role・discord・calendar・notice・invoice・order・tenant を含む物を、数ファイルずつ `/tmp/venv-role2/bin/python -m pytest` で流す。作業場所の backend から流す。
    cd 作業場所 && /tmp/venv-role2/bin/python scripts/check_test_schema_dup.py
    cd 作業場所 && /tmp/venv-role2/bin/python scripts/lint_tenant_schema.py
    期待する出力: 失敗0件。最初から落ちていた試験は、名前と、手を入れる前の commit でも落ちる証拠を書く。

手順6 commit と push
    触ったファイルの名前を1つずつ指定して `git add` する。commit 文は Write でファイルに書く。1行目は `feat: ロールの読み書きを全社1か所の表へ切り替える`、末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。`git commit -F` で流す。
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/role-shared-master-switch
    期待する出力: 手元の HEAD と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 標準の変更が印の無い会社だけに届く（K4）。会社の変更が残り、標準に戻せる（K5） | 本物の PostgreSQL の試験 1〜4 |
| 共通ロールの名前の変更と削除は403（K6） | API の試験 |
| 会社を作っても行が増えない（K7）。システム管理者は会社1と4だけ（K8） | 本物の PostgreSQL の試験 5 |
| 他社の物が0件見える（K9） | 本物の PostgreSQL の試験 6 |
| 招待・登録・Discord・通知が通る（K10） | 本物の PostgreSQL の試験 7 と既存の試験 |
| 古い3表を読み書きする SQL が0件 | `test_role_tables_single_source.py` |

PR について（Opus が作る。実装役は作らない）: ready で作る。本番の写しの後でしか合流しないので、GO の記録まで待つ（ADR-136・ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード 便2 を受領」と、目的を1行で書く。
- 次の行に「照合結果: 」と書き、読む節のどれを読み、このカードと食い違いがあったかを1行で書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、決まりと違った点、§2 の表に無いのに直したファイル。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
