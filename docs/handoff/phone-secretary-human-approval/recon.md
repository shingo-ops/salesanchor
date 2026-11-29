# recon: 危ない操作の強制がまだ無い（電話秘書 便B）

調査日: 2026-11-30 / 調査: Claude Opus 5（設計担当が一次情報を直読み）
基準: `origin/main`（便A = PR #5842 マージ後）

## 便Aで入っているもの（便Bの土台）

| 何 | どこ |
|---|---|
| 道具1本ごとの名乗りに「危ない操作かどうか」の印を持つ仕組み | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/Tool.java:68`（`requires_human` を名乗りに入れる） |
| 道具の一覧の正本は端末。受付は申告の写しを持つだけ | `backend/app/ops/phone_secretary/server.py:145`（説明）・写しの保存と読み出し |
| 脳に見せる一覧からは内部の印を外す（標準の項目だけ渡す） | `backend/app/ops/phone_secretary/server.py:407`（`_tool_for_protocol`） |
| 写しに無い名前の呼び出しは端末に投げずに拒否 | 同ファイルの `tools/call` の分岐 |

→ **印の「定義」と「運び」はできているが、「強制」が無い**。いま `requires_human: true` の道具を
呼んでも、そのまま端末で実行される（止める処理がどこにも無い）。

## 道具が実行されるまでの道（いまの形）

1. 脳が `tools/call` を呼ぶ → `backend/app/ops/phone_secretary/server.py:854`（`handle_tool_call`）
2. 受付が仕事票を行列に積み、端末の答えを待つ（待ち時間は `SECRETARY_TOOL_WAIT`・既定30秒＝
   `backend/app/ops/phone_secretary/server.py:85`。待ちは同 `:583`）
3. 端末が `device/pull` で取りに行く（受付側の待ちは `SECRETARY_PULL_WAIT`・既定25秒＝同 `:84`）
4. 端末が仕事票を処理する → `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CloudLinkWorker.java:174`（`handleJob`）
5. 端末が道具を探して実行する → 同 `:250`（`ToolCatalog.find`）・同 `:254`（`tool.execute`）
6. 結果を `device/result` で返す

## 二段構えの承認（OAuth 用）の仕組み＝便Bで流用できるもの

| 何 | どこ |
|---|---|
| 承認待ちを作る | `backend/app/ops/phone_secretary/oauth.py:769`（`create_pending_approval`） |
| 承認の絶対期限を外から取る | 同 `:814`（`approval_expires_at`） |
| 承認の判断を受ける | 同 `:845`（`decide_approval`） |
| 期限の既定値（環境変数で可変） | 同 `:127`（`APPROVAL_TTL`・既定120秒） |
| 承認の仕事票を端末に積む | `backend/app/ops/phone_secretary/server.py:497`（`_enqueue_approval_job`） |
| 端末が承認を通知にする | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/ApprovalManager.java`（`show`） |
| 端末の承認画面（名乗り・権限・残り時間・許可/拒否） | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/ApprovalActivity.java` |
| 残り秒数は受付が渡す（端末に決め打ちを持たない） | `backend/app/ops/phone_secretary/server.py:531` 付近（`_prepare_job_for_device`） |

## 待ち時間の噛み合わせ（便Bで必ず効いてくる事実）

- 受付が脳を待たせられるのは `SECRETARY_TOOL_WAIT`（既定30秒）。人が通知に気づいて押すには短い。
- OAuth の承認の期限は既定120秒（`SECRETARY_APPROVAL_TTL`）。
- 端末の取りに行きは1回最大25秒で、処理後はすぐ次の取りに行きへ戻る（人を待つ間も止めない作りは便A以前に入済み）。

→ 便Bでは「脳を待たせる時間」と「人が押せる時間」を別の環境変数で持ち、既定値を決め打ちで埋め込まない。

## 端末のユーザー補助（便Cで使う画面操作の下調べ・便Bの範囲外）

同じリポジトリの LINE 取込アプリに、画面を読んで押す仕組みが既にある
（`tools/line-auto-export-app/src/java/jp/salesanchor/lineexport/UnlockAccessibilityService.java`・
`NodeOps.java`・`GestureCompat.java`）。別パッケージのため秘書アプリからは直接使えず、
便Cで秘書アプリ側に同等のサービスを作る必要がある（事実のみ・便Bでは触らない）。
