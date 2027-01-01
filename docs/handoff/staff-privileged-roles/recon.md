# 現在地: オーナーとシステム管理者を付けられる人

- 調べた元: origin/main `fce2e1e5f`（2027-01-02）。本番の数は同日、読み取り専用の道で数えた。
- 先に探した設計: ADR-147（ロールの決まり）・ADR-1068（招待）・ADR-1008（ロールの正本は user_roles）・ADR-1071（失敗の文）・`docs/specs/auth-roles/kgi.md`

## 役割を付ける道（全部で4つ）

| 道 | 検査する場所 | 今の決まり |
|---|---|---|
| スタッフの新規登録 | `backend/app/services/staff_create.py:185` → `backend/app/services/role_assignment.py:80` | 下の「今の検査」 |
| スタッフの編集 | `backend/app/routers/staff.py:623` → 同上 | 同上。役割が今と同じなら何もしない |
| 招待リンク（作成・作り直し・申込） | `backend/app/routers/staff_join.py:92`・`:181`・`:300` → `backend/app/services/role_assignment.py:38` | 同上 |
| `PUT /users/{user_id}/roles` | `backend/app/routers/roles.py:584` | 同じ検査を書き写したもの。画面からは使わない |

`backend/app/routers/auth.py:162` は新しい利用者に CS を付けるだけで、役割は選べない。

## 今の検査

1. `admin`（システム管理者）は、super admin 以外には「無い」として断る（400）。`backend/app/auth/system_roles.py:14`
2. `owner`・`manager`・`inspector`・`smoke` は、オーナーかシステム管理者の役割を持つ人だけが付けられる（403 `role_not_assignable`）。
3. 付ける役割の順位が、自分の一番高い順位と同じか上なら断る（403）。
4. 相手の一番高い順位が、自分と同じか上なら断る（403）。

3 に super admin の例外が無い。オーナーの順位は 1000 で一番高いため、**オーナーは今、super admin を含めて誰も付けられない**。画面の選択肢には出るが、選ぶと断られる。

## 選択肢の出どころ

- `GET /roles`（`backend/app/routers/roles.py:201`）は、super admin 以外には `admin` だけを隠す。オーナー・点検用・スモーク専用は出る。
- `GET /roles?scope=role_page` は、`owner`・`admin`・`inspector`・`smoke` を誰にも出さない。ロールのページが使う。
- `frontend/src/pages/staff/StaffPage.tsx:118` は scope なしの一覧を、招待・新規登録・編集の3か所に渡す。`frontend/src/pages/staff/StaffEditPage.tsx:107` も同じ。
- scope なしの `/roles` を読む画面は、この2つだけ。

## 本番の数（2027-01-02）

- super admin は2人。会社1と会社4に1人ずつで、どちらもその会社のオーナーの役割を持つ。
- オーナーの役割は、会社1に2人、会社4・5・6に1人ずつ。会社3は0人。
- システム管理者の役割を持つ人は0人。
- 点検用の役割は会社1だけ、スモーク専用は会社4だけにある。
- 利用者は自分の会社の中だけを操作する（`backend/app/auth/dependencies.py:239`）。super admin のいない会社3・5・6では、画面からオーナーを足せない。今も足せないので、この点は変わらない。

## 役割の保存のされ方（PO の質問 2027-01-02 への答え）

- 共有と独自を1つにまとめた形ではない。会社ごとに `tenant_NNN.roles` があり（`backend/app/services/tenant.py:503`）、共通の役割も会社ごとに1行ずつ写している。元はコードの `DEFAULT_ROLES`（同 `:49`）。
- 1か所だけにあるのは、権限の一覧 `public.permissions`（`migrations/002_add_permissions_master.sql:9`）。
- 本番5社の名前と順位はそろっている。「営業」と「CS」は、付いた権限の数が会社で違う（営業 29・29・42・42・31、CS 15・15・21・21・15）。会社独自の役割は0件。
- この便の検査は `system_key` で見分ける。5社とも `owner`・`admin`・`manager` の印がある。保存の形を変えるかは別の便とする。
