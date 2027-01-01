# 実装カード: オーナーとシステム管理者を付けられるのは super admin だけにする

- 親: `docs/handoff/staff-privileged-roles/design.md`（正）。現在地は同じ場所の `recon.md`。
- 状態: PO 実装承認済み（2027-01-02）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 役割を付ける決まり」と報告する。
- リポジトリは公開。試験の値は全部架空にする。

## 触るファイル（これ以外は触らない）

- `backend/app/auth/system_roles.py`・`backend/app/services/role_assignment.py`
- `backend/app/routers/roles.py`・`backend/app/routers/staff_join.py`
- `frontend/src/pages/staff/StaffPage.tsx`・`StaffEditPage.tsx`・`StaffFormFields.tsx`（同じフォルダ）
- `frontend/src/lib/apiErrorReason.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- 試験: `backend/tests/` の `test_roles_hidden_system_admin.py`・`test_roles_edit_hierarchy.py`・`test_role_assignment.py`・`test_staff_join_api.py`・`test_api_error_reason_sync.py`、`frontend/src/pages/staff/StaffJoinInvite.test.tsx`、`frontend/src/lib/apiErrorReason.test.ts`
- 新規の試験: `frontend/src/pages/staff/StaffRoleChoices.test.tsx`
- `frontend/src/lib/query/batch3ePages.test.tsx` は、読む道が増えて落ちた時だけ直す
- `docs/handoff/staff-privileged-roles/result.md`（新規）

## やること: サーバー

1. `system_roles.py`: `SUPER_ADMIN_ONLY_KEYS = frozenset({ROLE_KEY_OWNER, ROLE_KEY_ADMIN})` を足す。説明に「付けられるのは super admin だけ。見えるかどうか（TENANT_HIDDEN_SYSTEM_KEYS）とは別」と書く。`TENANT_HIDDEN_SYSTEM_KEYS` は変えない。
2. `role_assignment.py`
   - `ensure_roles_grantable(db, granter, rows) -> int` を足す。`rows` は id・priority・system_key を持つ行の並び。返すのは granter の最大 priority。
     - granter が super admin なら、何も比べずに返す。
     - それ以外は行ごとに、この順で見る。`SUPER_ADMIN_ONLY_KEYS` にある → 403 `role_super_admin_only`。`OWNER_ADMIN_ONLY_KEYS` にあり、granter が owner/admin でない → 403 `role_not_assignable`（今と同じ）。priority が自分以上 → 403（今の文のまま）。
   - `check_assignable_role` は、行を取って 400 を見た後、この関数を呼ぶ。戻り値は今と同じ。
   - `check_invitable_role(db, tenant_id, granter, role_id)` を足す。`check_assignable_role` を呼んだ後、役割の system_key が `ROLE_PAGE_HIDDEN_KEYS` にあれば super admin でも 403 `role_not_invitable`。
   - `ensure_target_below_me(db, granter, target_user_id, my_max)` に引数を足す。granter が super admin で、相手が自分自身でなければ比べずに返す。自分自身なら今までどおり比べる。ただし super admin がどの順位の役割も持たない場合も、自分自身は必ず 403 にする。
   - docstring を今の決まりに直す。super admin の見分けは `roles.py` の `_is_super_admin` を使う。
3. `roles.py`
   - `PUT /users/{user_id}/roles`: 書き写してある検査の繰り返しを消し、`ensure_roles_grantable` と新しい `ensure_target_below_me` を呼ぶ（今と同じ関数内 import）。`role_ids` が空でも動きを変えない。使わなくなった import を消す。
   - `GET /roles`（scope なし）: super admin 以外には `SUPER_ADMIN_ONLY_KEYS` を出さない。この一覧だけで変え、`_visible_role_sql`・`_hidden_role_params` の中身は変えない（ほかの画面の役割名に使うため）。
4. `staff_join.py`: 3か所の `check_assignable_role` を `check_invitable_role` に替える。申込の側の 403 の包み方は変えない。

## やること: 画面

1. `StaffPage.tsx`: `/roles?scope=role_page` を読む行を足し、`StaffJoinInviteCreateModal` にはその一覧を渡す。読み込みの失敗の扱い（`readError`）と読み直し中の扱い（`refetching`）に、今の `rolesQ` と同じ形で入れる。全体の読み込み待ち（`LoadingBlock`）の条件には入れない。新規登録と編集は今の一覧のまま。
2. 編集で今の役割を見せる: `StaffFormFields.tsx` に、選択肢を作る関数を1つ置いて export する。今の役割の番号と名前が両方あり、一覧にその番号が無いとき、先頭に足す。引き出しと `StaffEditPage.tsx` の両方がこれを使う。`StaffEditPage.tsx` の `Staff` 型に `role_name: string | null` を足す（API は今も返している）。新規登録には足さない。
3. 文（ja・en の `apiError` に足す。表 `apiErrorReason.ts` にも `role_not_assignable` の次に2行足す）
   - `role_super_admin_only` → `roleSuperAdminOnly`。ja「オーナーとシステム管理者を付けられるのは、アプリの管理者だけです。」、en「Only an app administrator can give the owner or system admin role.」
   - `role_not_invitable` → `roleNotInvitable`。ja「この役割は招待リンクでは選べません。ロールのページに出ている役割を選んでください。」、en「This role can't be used in an invite link. Choose a role shown on the roles page.」
   - 今の `roleNotAssignable` の文は変えない。

## 試験

今ある試験で、新しい決まりと食い違う物だけを直す。試験を消して通さない。

- `test_roles_hidden_system_admin.py`
  - 一覧の試験: super admin 以外には、オーナーも出ないことを見る。super admin には両方出る（K6）。
  - `test_put_user_roles_normal_role_still_works`・`test_update_staff_to_normal_role_and_other_fields_still_work`: 付ける役割を、オーナーでない普通の役割に替える。
  - 足す: super admin 以外がオーナーを `POST /staff`・`PATCH /staff`・`PUT` で付けると、3つとも 403 `role_super_admin_only` で、user_roles は変わらない（K3）。
  - 足す: 今オーナーの人を、同じ role_id のまま名前だけ直すと200で、役割は変わらない。スタッフ一覧の `role_name` はオーナーの名前のまま（K7・K9）。操作する人は super admin 以外。
- `test_role_assignment.py`（操作する人の順位は 800）
  - 足す: super admin は、順位 1000 のオーナーを登録・編集・`PUT` で付けられる。同じ順位以上の人の役割も変えられる（K4）。
  - 足す: super admin でも、自分自身の役割の変更は 403。役割を1つも持たない super admin でも同じ（関数を直接呼ぶ形でよい）（K5）。
- `test_roles_edit_hierarchy.py`
  - `test_unscoped_list_is_unchanged`: オーナーも出ない形に直す。点検用とスモーク専用は出る。名前と説明も今の中身に合わせる。
  - `test_manager_check_assignable_role_blocks_owner_admin_only`: オーナーの理由は `role_super_admin_only`、残りは今のまま。
- `test_staff_join_api.py`（K2）
  - owner・admin・inspector・smoke の招待を super admin が作ると、4つとも 403 `role_not_invitable` で、招待は0行。
  - 受付中の招待の役割が後からロールのページに出ない役割になった場合（試験では役割の system_key を書き換える）、作り直しは403、申込も403 で、staff は0行。
- `test_api_error_reason_sync.py`・`apiErrorReason.test.ts`: 2つのコードを足す。
- `StaffJoinInvite.test.tsx`: mock の `/roles` に、招待の一覧に無い役割を1つ混ぜる。`/roles?scope=role_page` には普通の役割だけを返す。招待の選択肢に混ぜた役割が出ないことを見る（K1）。
- `StaffRoleChoices.test.tsx`（新規）: 一覧に無い役割を持つ人を開くと、引き出しとページの両方で、その役割の名前が選ばれて見える（K7）。新規登録の選択肢には出ない。日本語は試験に書かない。

## 確かめ（A・B は同時に流す）

- A（`backend/`）: 先に `uv venv --python 3.12 /tmp/rolesenv` と `uv pip install --python /tmp/rolesenv/bin/python -r requirements.txt -r requirements-dev.txt`。`/tmp/rolesenv/bin/python -m pytest` に、触った5つの試験と `tests/test_roles.py`・`tests/test_staff*.py` を渡す。`ruff check` を触ったファイルに流す。
- B（`frontend/`）: `npm ci` の後、`npx vitest run src/pages/staff src/lib`。続けて `npm run generate:api-types`・`npx tsc --noEmit`・触ったファイルの `npx eslint --max-warnings=0`。生成物は commit しない。
- 本物の DB が要る試験は skip でよい。PostgreSQL を自分で立てない。`GITHUB_ACTIONS` などの印を手で付けて skip を外さない。
- `git grep -n "check_assignable_role\|ensure_target_below_me" -- backend` で、古い呼び方が残っていないことを見る。
- `git diff --stat origin/main...HEAD` に、上のファイルと設計の文書・台帳のほかが無い。

## 終わったら

`result.md` に、commit の番号、流した命令の終わりの行、skip の数を書く。PR は作らない。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
