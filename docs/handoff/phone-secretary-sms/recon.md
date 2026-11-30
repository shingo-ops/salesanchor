# recon: SMS の確認と返信（電話秘書 便D）

調査日: 2026-11-30 / 調査: Claude Opus 5（設計担当が端末を実測＋リポジトリを直読み）
基準: `origin/main`（便B = PR #5852 マージ後）

## 端末の実測（中身は見ず、件数と傾向だけ数えた）

| 測ったこと | 結果 |
|---|---|
| 受信 SMS の総数 | **173件** |
| 直近30日の受信 | **117件**（1日あたり約4件） |
| 送信した SMS の総数 | **5件**（これまでの全期間） |
| 差出人の数（重複なし） | **55か所** |
| 本文に4〜8桁の数字を含むもの | **116件（67%）** |
| 「認証・ワンタイム・確認コード・パスワード」の語を含むもの | **15件** |

測り方: `adb shell content query --uri content://sms/inbox --projection <列>` の結果を端末側で
`sort -u | wc -l` や `grep -c` に通し、**本文そのものは手元に出さずに件数だけ**取った。

→ 読み取れる事実: **返信は稀**（全期間で5件）。受信の大半は通知・広告・認証コードで、
**機能の本体は「どれが人からの用件かを選ぶこと」**。そして**認証コードが日常的に届く**ので、
そのまま AI に渡すと二要素認証の突破に使える情報が外に出る。

## PO 決定（2026-11-30）

- **読み取り**: 差出人・時刻・本文は見せるが、**ワンタイム認証コードらしき数字列だけ伏せる**。
  全文がどうしても必要なときは別の道具にして、そのときだけ端末で人が許可を押す。
- **返信**: **AI が送信までやる。ただし送信のたびに端末で人が「許可」を押す**（便Bの強制を使う）。

## 便A・便Bで入っている土台（そのまま使う）

| 何 | どこ |
|---|---|
| 道具1本の形（名乗り9項目＋`execute`） | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/Tool.java:31`（コンストラクタ）・同 `:73`（`execute`）・同 `:54`（`declaration`） |
| 道具の登録（実装そのものを数えて一覧にする） | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/ToolCatalog.java:27-37` |
| 危ない道具を人の許可まで止める強制（端末側） | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CloudLinkWorker.java:211`（実行直前に自分の印を見る） |
| 人を待つ時間の設定と残り秒数の受け渡し | `backend/app/ops/phone_secretary/server.py`（`SECRETARY_HUMAN_WAIT`・仕事票に残り秒数） |
| 承認画面（操作用） | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/ToolApprovalActivity.java` |

## 読み取りの手本（通話履歴の実装）

- クエリの形: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CallLogRepository.java:200-213`
  （projection で列を絞り、`selection` で種別と期間を絞り、`DATE DESC` で並べる）
- 番号の伏せ方: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/PhoneNumberUtil.java:44`
  （先頭3桁＋末尾4桁だけ残す。8桁未満は全部伏せる）
- id の作り方: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/IdCodec.java:16`
  （`SHA-256(正規化番号 + 端末のソルト)` の先頭8文字に `c_` を付ける＝同じ番号なら必ず同じ id）
- 連絡先の名前: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/ContactNameResolver.java:17`

## 返信の手本（電話アプリを開く実装）

- `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CallBackTool.java:126-129`
  （`ACTION_DIAL` の Intent ＋ `FLAG_ACTIVITY_NEW_TASK`）
- **前景サービスからの `startActivity` は Android が黙って止める**ので、通知は必ず出し、直接開くのは
  「できるときだけの近道」にしている（同 `:92-97` の実測の記録）。
- 通知の作り方: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CallbackNotifier.java:39-72`

## いまの権限（SMS 関係は無い）

宣言済み: `READ_CALL_LOG`・`READ_CONTACTS`・`INTERNET`・`RECEIVE_BOOT_COMPLETED`・
`FOREGROUND_SERVICE`・`WRITE_EXTERNAL_STORAGE`・`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`・
`SYSTEM_ALERT_WINDOW`（`tools/phone-secretary-app/AndroidManifest.xml:16-47`）。
`CALL_PHONE` は**意図的に宣言していない**（同 `:49-50`）。
**`READ_SMS` と `SEND_SMS` はどちらも宣言が無い**（grep で0件）。実行時に求めているのは
`READ_CALL_LOG` と `READ_CONTACTS` の2つだけ（`MainActivity.java:37-39`）。

## ローカルの窓口（端末内の HTTP）

いまの経路は `/health`・`/missed`・`/callback`・`/label`
（`tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/RequestRouter.java:27-44`）。
道具を足しても受付（VPS）経路は `ToolCatalog` 経由で自動的に通るが、
**手元から試すためにはローカルの窓口にも経路を足す必要がある**（同ファイルの流儀）。
