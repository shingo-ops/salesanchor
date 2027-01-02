---
mode: handoff
---
# 実装カード 便3: ロール画面の「標準に戻す」と、運営が標準を直す画面

親: `docs/handoff/role-shared-master/design.md`／現状の記録: `docs/handoff/role-shared-master/recon.md`／決定: ADR-1104／前の便: `docs/handoff/role-shared-master/card-2-switch.md`

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2027-01-02。原文は design.md「PO の言葉」の最後）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断・本番の確認。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: B（画面と受け口を足す。データベースの形は変えない。ADR-1015）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（標準と自社用を画面で扱えるようにするだけ。古い表を消すのは便4） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読む節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md・11-lint.md。

## 1. 目的

- 会社の人が、ロールごとに「標準のまま」か「自社用に変更中」かを見て分かる。自社用に変えた物を、ボタンで標準に戻せる。
- 運営（super admin）が、全社共通の標準を画面から直せる。保存の前に、何社に効くかが数で見える。
- 会社が自分で変えた値は、標準を直しても変わらない。

## 2. 触るファイル

| ファイル | 何をする |
|---|---|
| `backend/app/schemas/role.py` | `RoleResponse` に欄を2つ足す（§3-1） |
| `backend/app/services/role_store.py` | 標準を読む・直す・効く会社を数える関数を足す（§3-2） |
| `backend/app/routers/roles.py` | 一覧に2つの欄を入れる。標準に戻す受け口を足す（§3-3） |
| backend/app/routers/super_admin_role_standards.py（新規） | 標準の一覧と保存の受け口（§3-4） |
| `backend/app/main.py` | 新しい受け口の登録（`super_admin_tax_rates` の隣・同じ書き方） |
| `backend/app/cache.py` | 全社の権限の控えを消す関数（§3-5） |
| `backend/app/realtime/topics.py` | 足した受け口2つの登録（§3-5） |
| `frontend/api-contract/openapi.json` | 道具で作り直す（手で書かない） |
| frontend/src/components/RolePermissionTable.tsx・.css・.stories.tsx（新規） | 権限の表を共用の部品にする（§3-6） |
| `frontend/src/pages/roles/RolesPage.tsx`・`frontend/src/pages/roles/RolesPage.css` | 表を部品へ移す。札・案内・「標準に戻す」（§3-7） |
| `frontend/src/pages/roles/rolePermissionRows.ts` と その試験 | 部品から使うために場所を移す必要がある時だけ移す。中身は変えない |
| frontend/src/pages/super-admin/components/RoleStandardsPanel.tsx（新規。見た目の決まりが要る時だけ .css も） | 運営の画面（§3-8） |
| `frontend/src/pages/super-admin/settings/settingsNav.ts`・`frontend/src/pages/super-admin/settings/SettingsMasterPage.tsx` | 「ロールの標準」を1件足す |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`・`frontend/src/lib/apiErrorReason.ts` | 文言（両方の言語に同じ鍵） |
| 試験（§3-9） | 新規と、件数を固定している既存の試験の直し |

触らない: `migrations/`・`.github/`・`scripts/`・`docs/`・`backend/app/auth/system_roles.py` の鍵の組・便2で作った関数の動き。

## 3. 作るものの決まり

### 3-1. ロールの返事の欄

`RoleResponse` に `is_shared: bool = False`（会社の番号が空なら真）と `is_customized: bool = False`（自社の印が `role_permission_customizations` にあれば真）を足す。一覧の2つの道（`scope=role_page` とそれ以外）の両方で入れる。1件ずつ問い合わせず、一覧の SQL の中で求める。

### 3-2. `role_store.py` に足す関数

- 標準を直せるロールの一覧: `tenant_id IS NULL` かつ `is_active` で、`system_key` が `ROLE_PAGE_HIDDEN_KEYS` に無い物。標準の権限（`role_permissions` の `tenant_id IS NULL` の行）の番号も返す。1つの SQL で読む。
- 使っている会社の一覧: `public.tenants` の `is_active = true`。名前や連絡先は読まない。番号だけ。
- 自社用に変えている会社の数: 表の守りで、運営の印があっても他社の印は見えない。だから使っている会社ごとに `set_tenant_context` を張って、その会社の印の `role_id` を読む。終わったら呼び出した人の会社へ必ず戻す（失敗した時も）。移行は足さない。
- 効く会社の数: 使っていて、そのロールを使える会社（`usable_role_sql` と同じ決まり。`role_allowed_tenants` に行が無ければ全社）の数から、自社用に変えている会社の数を引く。自社用の数は、使える会社の中だけで数える。
- 標準を直す関数: 今の標準と比べ、足す分と外す分だけを書く。差が無ければ何も書かず、偽を返す。先にロールの行を `FOR UPDATE` で押さえ、2人が同時に保存しても混ざらないようにする。会社の行（`tenant_id` が空でない行）には触れない。文に必ず `tenant_id IS NULL` を書く。

### 3-3. 標準に戻す受け口 `POST /roles/{role_id}/permissions/reset`

- `require_permission("roles.update")`。断りの順と文は `PUT /roles/{role_id}/permissions` と同じ（無ければ404 `not_found:role`、編集できない人は403 `role_permissions_edit_forbidden`、画面に出さないロールは403 `role_permissions_not_editable_here`）。同じ確かめを2か所に書かず、共用の関数に出して両方から呼ぶ。
- 会社だけのロールは400 `role_has_no_standard`。
- 戻すと増える権限に、自分が持たない物があれば403。PUT と同じ関数・同じ文を使う。`ALL_ROLE_KEYS` は画面で付ける物ではないので、この比べ方から外す。
- `role_store.reset_to_standard` を呼ぶ。監査記録は action `reset_permissions`、old_data に戻す前の権限の番号、new_data に戻した後の番号。もう標準のままなら、何も書かず監査記録も残さず200を返す。
- commit → `reset_tenant_context` → `invalidate_tenant_permissions` の順。

### 3-4. 運営の受け口（prefix `/super-admin/role-standards`・全部 `require_super_admin`）

- `GET ""`: ロールごとに id・name・color・priority・description・system_key・`permission_ids`・`effective_tenant_count`（効く会社の数）・`customized_tenant_count`（自社用に変えている会社の数）。順位の高い順。会社の番号や名前は返さない。
- `PUT "/{role_id}/permissions"`: 本文は `permission_ids` だけ（`extra="forbid"`）。断り: 直せるロールでなければ404 `not_found:role`、無い権限は400 `role_standard.unknown_permission`、`ALL_ROLE_KEYS` を含めば422 `role_page_keys_not_savable`。
- 取引の形は `backend/app/routers/super_admin_translation_terms.py` の `_write` と同じにする（運営の印を付けて書く → 印を外す → 自分の会社へ戻す → 監査記録 → commit。失敗したら rollback）。監査記録は action `update_role_standard`、table_name `role_permissions`、old_data と new_data に権限の番号。差が無ければ監査記録も控えの消去もしない。
- commit の後に、全社の権限の控えを消す。返事は GET の1件と同じ形。

### 3-5. 控えと画面更新の登録

- `cache.py` に `invalidate_all_permissions()` を足す。`perms:*` を `scan_iter` で消す。書き方は `invalidate_tenant_permissions` と同じ（失敗は警告だけ）。
- `topics.py`: 標準に戻す受け口は、`PUT /roles/{role_id}/permissions` と同じ扱いで登録する。運営の PUT は消費税率の行と同じ書き方で、理由を書いて登録する。

### 3-6. 権限の表の部品 `RolePermissionTable`

- `RolesPage.tsx` の `role-perm-legend` と `role-perm-sections` の部分を、そのまま移す。受け取る物: 権限の一覧・今チェックが付いている番号の集合・変わった時に呼ぶ関数・押せるかどうか。自分では通信しない。
- 開いている行の状態は部品の中に持つ。見た目の決まり（CSS）も一緒に移す。class の名前と見た目は変えない。
- 同じ表を2つ作らない。ロール画面と運営の画面の両方がこの部品を使う。
- stories を1つ以上付ける（押せる時・押せない時）。

### 3-7. ロール画面

- 共通ロールには札を出す: 標準のままなら「標準のまま」、変えていれば「自社用に変更中」。会社だけのロールには出さない。札は `Badge`。
- 「自社用に変更中」で、権限を編集できる人には「標準に戻す」ボタンを出す。押すと `ConfirmModal`。文: 「このロールの権限を全社共通の標準に戻します。自社で変えた内容は消えます。」。戻したら一覧と権限を読み直す。未保存の変更がある間は押せない。
- 共通ロールには「編集」「削除」ボタンを出さない（`is_shared` で決める）。代わりに「名前・色・順位は全社共通のため変えられません。できることは自社用に変えられます。」を出す。既存の `role-note` と二重にしない。
- 保存したら一覧も読み直す（札が変わるため）。

### 3-8. 運営の画面「ロールの標準」

- 置き場は全体設定のマスタ管理の組の最後。key は `role-standards`、文言の鍵は `nav.superAdminRoleStandards`。
- 左でロールを選び、右で `RolePermissionTable` を直す。並べ方はロール画面と同じ部品・同じ class を使う。色の直書き・生の `select`・`input` は使わない。
- ロールを選ぶと「N社に効きます。自社用に変えているM社には効きません。」を出す。案内の枠は `Callout`。
- 保存を押すと `ConfirmModal` で、もう一度この数と、増える権限の数・減る権限の数を出す。確かめた後にだけ送る。
- 権限の一覧は既存の `GET /permissions` を使う。未保存のまま別のロールを選ぶ時の確かめは、ロール画面と同じ。
- 読み込み中・読み込めない時・0件の時の表示は、既存の金型（`LoadingBlock`・`EmptyState`）と、隣の画面の書き方にそろえる。

### 3-9. 試験

本物の PostgreSQL の試験（新規 test_role_standards_pg.py。土台は `test_role_store_pg.py` と同じ）:
1. 標準に1つ足すと、印の無い会社の人に効き、印のある会社の人に効かない。会社の行は1行も変わらない。
2. 標準から1つ外す時も同じ。
3. 効く会社の数と自社用の数が、作った会社の形と合う。数えた後、接続の会社の番号が呼び出した人の会社に戻っている。
4. 標準に戻すと印と自社の行が消え、今の標準と同じ権限になる。ほかの会社の印と行は残る。
5. 運営の印なしで標準を書こうとすると、1行も書けない。
6. 便1の6表すべてで `relrowsecurity` と `relforcerowsecurity` が真。

API の試験: 標準に戻す（200・400・403・404、もう標準の時は監査記録0件）、運営の一覧と保存（super admin 以外は403、404・400・422、差が無い時は監査記録0件と控えの消去0回）、一覧の2つの欄。

画面の試験: `RolesPage`（札2種・共通ロールに編集と削除が無い・標準に戻すの確かめと送信）、`RoleStandardsPanel`（数の表示・確かめの前は送らない・送る中身）、`SettingsHubPage.test.tsx` と `SettingsMasterPage.test.tsx` の件数（11→12）。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ちと、入力待ちになる命令は使わない。試験は数ファイルずつ流す。ファイルは Read・Edit・Write だけで書く（openapi.json だけは道具で作る）。
- SQL は試験の中だけで流す。データベースを立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。--no-verify は使わない。
- 試験を通すために、試験の確かめを弱めない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。
- 1つの発言は600文字以内。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/role-shared-master-screens
    cd 作業場所 && git switch -C release/role-shared-master-screens origin/release/role-shared-master-screens
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-5 とその試験を作る。Python の置き場は /tmp/venv-role3 に作る。
    cd 作業場所 && uv venv --python 3.12 /tmp/venv-role3
    cd 作業場所 && uv pip install --python /tmp/venv-role3/bin/python -r backend/requirements.txt -r backend/requirements-dev.txt
    cd 作業場所/backend && ENVIRONMENT=test /tmp/venv-role3/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    期待する出力: openapi.json の差分が、足した受け口3つと `RoleResponse` の2つの欄だけ。

手順4 1つ目の commit と push をする（途中の成果を残すため）。続けて §3-6 から §3-8 と画面の試験を作る。

手順5 試験を流す
    `backend/tests/` のうち名前に role・super_admin・topics・cache・api_error を含む物を、数ファイルずつ `/tmp/venv-role3/bin/python -m pytest` で流す。作業場所の backend から流す。
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/roles src/pages/super-admin/settings src/pages/super-admin/components src/lib src/components
    cd 作業場所/frontend && npm run check:all
    期待する出力: 失敗0件。最初から落ちていた物は、名前と、手を入れる前の commit でも落ちる証拠を書く。

手順6 commit と push
    触ったファイルの名前を1つずつ指定して `git add` する。commit 文は Write でファイルに書く。1行目は `feat: ロールの標準を運営の画面で直し、会社が標準に戻せるようにする`、末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。`git commit -F` で流す。
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/role-shared-master-screens
    期待する出力: 手元の HEAD と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 標準に足した権限が、印の無い全社に効き、印のある会社に効かない（K4） | 本物の PostgreSQL の試験 1・2 |
| 会社の変更が残り、「標準に戻す」で標準と同じになる（K5） | 本物の PostgreSQL の試験 4、画面の試験、反映後にテスト用の会社の画面 |
| 共通ロールに編集・削除のボタンが無い（K6） | 画面の試験 |
| 保存の前に効く会社の数が出る | 本物の PostgreSQL の試験 3、画面の試験 |
| 権限の表の部品が1つだけ | `role-perm-sections` を書いている .tsx が1ファイル |
| 画面の文字が全部 `t()` 経由で、ja と en の鍵が同じ | `npm run check:all` |

PR について（Opus が作る。実装役は作らない）: ready で作る。便2が本番で動いた後にだけ合流する（ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード 便3 を受領」と、目的を1行で書く。
- 次の行に「照合結果: 」と書き、読む節のどれを読み、このカードと食い違いがあったかを1行で書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、決まりと違った点、§2 の表に無いのに直したファイル。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
