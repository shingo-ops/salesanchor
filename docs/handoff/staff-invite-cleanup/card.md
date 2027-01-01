# 実装カード: 招待リンクの一覧をなくし、使い終わった招待の記録を毎日消す

- 親: `docs/handoff/staff-invite-cleanup/design.md`（正）。現在地は同じ場所の `recon.md`。
- 状態: PO 実装承認済み（2027-01-01）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 招待リンクの片付け」と報告する。
- リポジトリは公開。試験の値は全部架空にする。

## 触るファイル（これ以外は触らない）

- `frontend/src/pages/staff/StaffPage.tsx`・`StaffJoinInviteModals.tsx`・`StaffJoinInvite.test.tsx`（同じフォルダ）
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `backend/app/tasks/maintenance.py`・`backend/app/celery_app.py`
- `backend/tests/test_staff_join_invite_purge.py`（新規）
- `docs/handoff/staff-invite-cleanup/result.md`（新規）

## やること: 画面

1. `StaffPage.tsx`: 一覧のボタン（:223-225）、`showInviteList`（:125）、`StaffJoinInviteListModal` の行（:239）と import を消す。「招待リンクを作る」は変えない。
2. `StaffJoinInviteModals.tsx`
   - `StaffJoinInviteListModal` と、それだけが使う型・import を消す。`useInvalidateApi` と作成後の `invalidate` も消す（読む画面が無くなるため）。冒頭の説明を今の形に直す。
   - `StaffJoinInviteCreateModal` に、消した一覧の取り消しと同じ形を移す。state は `confirmRevoke`・`revoked` を足す。
   - リンクが出ている時の `form-actions` は「取り消す」（`variant="danger"`・`size="md"`、`busy` の間は loading と disabled）と「閉じる」（`busy` の間は disabled）。
   - 「取り消す」で `ConfirmModal` を開く（文は `revokeTitle`・`revokeMessage`・`revoke`）。確認したら `POST /staff/join-invites/{id}/revoke` を `{}` で1回だけ送る。`busy` の間は2回目を送らない。
   - 成功: `result` を空にし、`revoked` を立てる。画面は `t("staff.join.revoked")` の文と「閉じる」だけ。役割の選択には戻さない。
   - 失敗: リンクは残し、エラーの文を出す（今の作成の失敗と同じ形）。
   - 取り消しを送っている間は、画面の × や外側を押しても閉じない（`close` の先頭で、取り消しの送信中なら何もしない）。途中で閉じると、次に開いた時に前の結果が出るため。作成中の動きは変えない。
   - 確認の画面は、確認を押した時に閉じてから送る。
   - `close` で足した state も元に戻す。`ConfirmModal` は `Modal` の外（兄弟）に置く。
3. 文: `staff.join` に `revoked` を足す。ja「この招待リンクを取り消しました。もう使えません。」、en「This invite link has been revoked and can no longer be used.」。
   消すキー: `listButton`・`listTitle`・`colStatus`・`colRole`・`colExpires`・`colCreatedBy`・`status_open`・`status_submitted`・`reissue`・`empty`。ほかの `staff.join` のキーは残す。

## やること: 片付け

1. `maintenance.py` に `purge_staff_join_invites` を足す。`@shared_task` の設定は `archive_audit_logs` と同じ。名前は `app.tasks.maintenance.purge_staff_join_invites`。
   - 会社の番号は `SELECT id FROM tenants ORDER BY id`（停止中も含む）。
   - 会社ごとに新しい Session を開き、`set_tenant_context_sync(session, tenant_id)` の後、`public.staff_join_invites` から次を全部満たす行を消して commit する。会社の番号は値として渡す（`:tid`）。
     - `tenant_id = :tid`
     - `user_id IS NULL AND discord_channel_id IS NULL`
     - `status = 'revoked' OR (status = 'open' AND expires_at < NOW())`（かっこで1つにまとめる）
   - 1社の失敗は `logger.exception` で会社の番号だけ残して続ける。全社の後、失敗が1社でもあれば `RuntimeError`（失敗した会社の数だけを書く）を上げる。
   - 返事は `{"deleted": 合計, "tenants_processed": 会社の数}`。ログは件数だけ。
   - docstring に「submitted・linked は消さない。行が無いと Discord の個室の掃除が個室を消すため」と書く。
2. `celery_app.py`: `purge-staff-join-invites` を `crontab(hour=5, minute=15)` で足す。置き場所は `purge-data-access-events` の後。

## 試験

`StaffJoinInvite.test.tsx`: 一覧を使う試験2本を外し、次に替える。使わなくなった mock も外す。

- K1: 「招待リンクを作る」はある。この試験の表示は英語なので、消した一覧のボタンの英語名 `Invite links`（定数1つ）と同じ名前のボタンが無いことを見る。日本語は試験に書かない（検査が止める）。検査に例外の印は付けない。
- K2: 作る→「取り消す」→確認の前は revoke の POST が0回→確認で1回→URL が消え、`staff.join.revoked` の文が出る。
- K3: revoke の POST が失敗→URL は残り、失敗の文が出る。
- 閉じて開き直すと、役割の選択から始まる。
- 取り消しを送っている間（POST を未完のままにする）に × を押しても閉じない。終わると `staff.join.revoked` の文が出る。

`test_staff_join_invite_purge.py`

- 本物の PostgreSQL の試験（K4・K5）: `test_staff_join_invites_rls.py` の用意と後片付けと skip の条件を import して使い、書き写さない。import できない形なら同じ書き方にする。アプリの DB の役の接続（非同期の URL を psycopg2 用に直す）で engine を作り、`patch.object(maintenance, "_get_sync_engine", return_value=engine)` で差し替えてタスクを直接呼ぶ。
  - 会社の番号は 959・960 にする（984・985 は元の試験が使い、並列で動くとぶつかる）。用意と後片付けの番号だけ差し替える。
  - 2つの会社に、取り消し済み、期限切れの受付中、期限内の受付中、期限の過ぎた申込済み、期限の過ぎた登録済み（個室の番号あり）を1行ずつ置く。1社は停止中にする。
  - 残った行は、2社とも期限内の受付中・申込済み・登録済みの3行。
  - `deleted` はほかの試験の行に左右されうるので、4以上とだけ見る。
- K6: engine と `set_tenant_context_sync` を差し替え、最初の会社だけ失敗させる。2社目が処理され、`RuntimeError` が上がる。
- K7: `test_viewer_purge.py` の `test_task_is_registered_and_scheduled` と同じ形。時刻も見る。

## 確かめ（A・B・C は同時に流す）

- A（`backend/`）: 先に `uv venv --python 3.12 /tmp/inviteenv` と `uv pip install --python /tmp/inviteenv/bin/python -r requirements.txt -r requirements-dev.txt`。`python -m pytest tests/test_staff_join_invite_purge.py tests/test_viewer_purge.py tests/test_celery.py tests/test_staff_join_invites_rls.py -q` と、触ったファイルの `ruff check`。
- B（`frontend/`）: `npm ci` の後、`npx vitest run src/pages/staff`。
- C（`frontend/`）: B の `npm ci` の後、`npm run generate:api-types` と `npx tsc --noEmit`、触ったファイルの `npx eslint --max-warnings=0`。生成物は commit しない。
- 本物の DB の試験は skip でよい（GitHub の自動確認が流す）。PostgreSQL を自分で立てない。`GITHUB_ACTIONS` などの印を手で付けて skip を外さない。
- 消したキーが `frontend/src` に残っていないことを `git grep` で見る。
- `git diff --stat origin/main...HEAD` に、上のファイルと設計の文書・台帳のほかが無い。

## 終わったら

`result.md` に、commit の番号、流した命令の終わりの行、skip の数を書く。PR は作らない。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
