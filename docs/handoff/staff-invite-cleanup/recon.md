# 現在地: スタッフの招待リンクの一覧ボタンと、使い終わった招待の記録

調べた元: origin/main `e218a6c06`（2027-01-01）と、本番の DB の読み取り（同日 03:08 JST。数だけ書く）。

## 1. 画面

| 事実 | 根拠 |
|---|---|
| スタッフのページに「招待リンクの一覧」と「招待リンクを作る」の2つのボタンがある | `frontend/src/pages/staff/StaffPage.tsx:223-228` |
| 取り消しと作り直しは一覧の画面からだけできる。作った直後の画面は「閉じる」だけ | `frontend/src/pages/staff/StaffJoinInviteModals.tsx:146-250`・`:111-119` |
| 招待の一覧の API を読む画面は、この一覧だけ | `git grep join-invites -- frontend/src` |

つまり、一覧だけを消すと、送り間違えたリンクを止める手段が画面から無くなる。

## 2. 記録

| 事実 | 根拠 |
|---|---|
| 招待は `public.staff_join_invites` に1件1行。状態は open・submitted・linked・revoked | `migrations/20261107_120000_create_staff_join_invites.sql:13-34` |
| 取り消しは状態を revoked に変えるだけで、行は残る | `backend/app/routers/staff_join.py:196-214` |
| 期限切れを片付ける処理は無い。毎日の片付けにも入っていない | `backend/app/celery_app.py:75-250`・`backend/app/tasks/maintenance.py` |
| 本番は3行。登録に使われた1行と、取り消した2行。全部テスト用の会社 | 本番の読み取り |

つまり、招待の記録は消えずに溜まり続ける。

## 3. 消すときに効く決まり

| 事実 | 根拠 |
|---|---|
| 表は FORCE RLS。会社の番号を設定しないと行が見えない | `migrations/20261107_120000_create_staff_join_invites.sql:41-47` |
| アプリの DB の役に、行を消す権限がもうある | 同 `:70` |
| Discord の個室の掃除は、招待の行が無い個室を「持ち主なし」として消す | `backend/app/discord_gateway/staff_join.py:450-474` |
| 期限切れのリンクも、行の無いリンクも、開いた人には同じ「使えない」の返事になる | `backend/app/routers/staff_join.py:77`・`:220-250` |
| 会社ごとに設定して片付ける手本がある | `backend/app/tasks/maintenance.py:103-145`（`archive_audit_logs`） |

登録に使われた招待の行を消すと、本人の Discord の個室まで消える。submitted と linked は消さない。

## 4. 既存の ADR

`git grep -i "staff_join\|招待リンク" docs/adr` と `docs/adr/FEATURE-INDEX.md` で確かめた。元の決定は ADR-1068。会社の分離は ADR-072、画面の文は ADR-027、部品は ADR-144。消す期間を決めた ADR は無い。

## 5. 同じ場所の作業中の PR

2027-01-01 時点で無い。
