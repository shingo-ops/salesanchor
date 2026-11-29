# 設計: 端末が受付へ「取りに行く」・承認は人が端末で押す（ADR-1094 段4）

| 項目 | 内容 |
|---|---|
| 正本の決定 | `docs/adr/ADR-1094-phone-secretary-vps-reception.md`（段4の行） |
| 下調べ | `docs/handoff/phone-secretary-device-pull/recon.md` |
| 関連 ADR | ADR-1094（受付を VPS に置く・端末は取りに行く向きだけ・二段構えの承認）、ADR-1090（端末アプリが省電力で後回しにされる問題と対処）、ADR-1092（無線デバッグの保守口） |
| 実装日 | 2026-11-29 |
| 対象 | `tools/phone-secretary-app/`（本便でリポジトリ管理に移した。それまでは開発機のみ） |

## 何を作ったか

受付（VPS）からは端末に届かないので、**端末から外へ出る向きだけ**で成り立たせる。常駐している前景サービスが専用スレッド1本で受付へ取りに行き、仕事票を1件ずつ片付ける。

| 追加したもの | 役割 |
|---|---|
| `CloudConfig` | /sdcard/salesanchor/phone-secretary/cloud.json（`base` / `prefix` / `device_token`）を読んで検査する。`https://` 必須（試験用の `http://127.0.0.1` のみ例外）。ファイルの更新時刻を見て読み直す |
| `CloudClient` | 受付への POST（`Authorization: Bearer`・転送追従なし・接続10秒/読み取り60秒・応答は256KiBで打ち切り・`Connection: close`） |
| `CloudLinkWorker` | `device/pull` →（道具なら実行して `device/result`／承認なら通知を出して即座に次の pull）の見張り。401は10分待ち・503は5分待ち・通信失敗は5→10→20→40→60秒 |
| `CloudLinkLogger` | `cloud.jsonl` に1行ずつ記録（時刻・事象・kind・name・HTTP status・所要ミリ秒・待ち秒数）。鍵・経路名・生の電話番号は書かない。1MiBで `.1` へ |
| `ToolExecutor` ＋ `ToolException` | 道具の実行本体。ローカル HTTP（`/missed` `/callback` `/label`）と受付からの仕事票が**同じコードを通る** |
| `ApprovalManager` ＋ `ApprovalActivity` | 承認の通知（専用チャネル・重要度HIGH）と承認画面（名乗り＋注意書き・求めている権限・要求時刻＋残り時間・許可/拒否） |
| `CallbackNotifier` | かけ直しの通知。タップで電話アプリを番号入りで開く（人のタップなので Android の背景起動の制限にかからない） |

## 決めごと（なぜこの形か）

- **道は1本**: 道具の呼び出しと承認を同じ行列（`device/pull`）で運ぶ。2本作ると鍵と記録が二重になる。
- **人を待つ間 pull を止めない**: 承認は通知に渡して即座に次の pull へ戻る。止めると「承認待ちの2分間、道具が全部無反応」になる。
- **承認画面に出すのは3点**: 相手の名乗り（＋「自分で名乗った名前です」の注意書き）・求めている権限・要求時刻と残り時間。`client_name` は相手の自称なので、それだけでは判断材料にならない。
- **秘密は画面にも記録にも出さない**: 経路名（prefix）と端末の鍵は記録しない。例外の記録も**例外クラス名だけ**（`HttpURLConnection` の例外メッセージに URL が混ざる経路があるため）。
- **鍵を直したらすぐ効く**: 401で10分待っている間も cloud.json の更新を10秒ごとに見て、書き換わっていたら待つのを打ち切る（アプリを開き直させない）。

## 直した不具合（実測して見つけたもの）

`call_back` が「電話アプリを番号入りで開きました」と答えるのに、**実際には開いていなかった**。端末のログに原因が出ていた（2026-11-29 14:35:59・SC-51G / Android 16）:

```
E ActivityTaskManager: Background activity launch blocked! goo.gle/android-bal
  [callingPackage: jp.salesanchor.phonesecretary; callingUidProcState: FOREGROUND_SERVICE;
   intent: Intent { act=android.intent.action.DIAL ... }]
```

前景サービスからの `startActivity` は Android が黙って止める（例外が飛ばないのでアプリは成功と思い込む）。11-28 に開いたのは直前に人がアプリを触っていた猶予のおかげで、**置いてある端末に頼む本番では毎回この道に入る**。直し方は3点:

1. いつでも必ず「かけ直す」通知を出す（タップで番号入りの電話アプリが開く。人のタップは制限の対象外）。
2. 画面が点いていて鍵が外れているときだけ直接起動も試す（`SYSTEM_ALERT_WINDOW` を宣言して背景起動の除外を得る）。
3. 直接開けなかったときは**正直に**「ロック中なので通知をタップしてください」と答える（`ok:false`。受付の文言は本番のコードなので変えられないため、端末側が嘘をつかない形にした）。

**承認の期限（2分）の正本が二重管理になっていた。** 受付側は `SECRETARY_APPROVAL_TTL` で変えられる設定値（`backend/app/ops/phone_secretary/oauth.py`）なのに、端末側（`ApprovalActivity.java`）には同じ2分が別の定数としてそのまま書き込まれ、端末が `created_at + 120秒` を自前で計算していた。受付の設定を変えても端末の残り時間表示は追従せず、嘘の表示になる（PO の決まり「データの正本を分散させるのは禁止」「ハードコード禁止」に反する）。直し方: 正本を受付の `expires_at`（承認待ちの絶対期限）だけにする。受付は端末に渡す仕事票を作る直前に残り秒数（`expires_in_seconds`）へ変換して渡し、受付の絶対時刻そのものは線に出さない（時計のずれを比較する作りを設計から消すため）。端末は受け取った残り秒数から、受け取ったその時刻を起点に絶対時刻へ変換して表示するだけにし、端末側の決め打ち（既定値・フォールバックの数値も含めて）を完全に撤去した。残り秒数が届かない場合は数字を出さず「残り時間は受付から届いていません」とだけ案内し、ボタンは押せるままにする（本当の期限判定は受付の `_maybe_expire` が行うため）。

## 合格の基準（機械で測る）と検証方法・実測

| 基準 | 検証方法 | 実測（2026-11-29） |
|---|---|---|
| D1: 端末が受付へ取りに行けている | 受付の `/health` の `device_last_pull_at` が更新され続ける | 更新を確認。画面ON時は所要 25.00秒＝受付の待ち時間どおり |
| D2: 道具3本が端末の実データで通る | `tools/call` の結果を、端末のローカル窓口 `/missed` の値と突き合わせる | 合計55件・心当たり3/要確認6/広告5/いつも39件（13番号）で**完全一致**。往復 0.03〜0.28秒 |
| D3: 合言葉が合っても人が押すまで鍵が出ない | 承認を作って誰も押さずに放置し、`authorize/status` の遷移を見る | 122.8秒で `expired`・code は出ず |
| D4: 人が通知→許可を押すと鍵が出る | 通知をタップ→承認画面→「許可」を押し、code と access token を確認 | 画面に3点（名乗り・権限・要求時刻＋残り55秒）が出て、押下で 67.6秒時点に `allowed`→token 発行 |
| D5: 端末が取りに来ていないとき道具は待たない | アプリを止めて60秒以上置き、道具を呼ぶ | 0.03秒で `isError` ＋「端末が取りに来ていません」 |
| D6: 鍵が違うとき連打しない | 誤った `device_token` を置き、`cloud.jsonl` の401の数と次の試行間隔を見る | 401は**1回だけ**記録し10分待ちに入った。通知「端末の鍵が違います」も出た |
| D7: 鍵を直したらアプリを開き直さずに復帰する | 10分待ちの最中に cloud.json を正しい値へ戻し、次の pull 成功までを測る | 戻してから**27秒**で pull 成功 |
| D8: ローカル窓口の振る舞いを変えていない | 旧版(0.1.0)と新版で `/health` `/missed` `/callback` `/label` の応答を突き合わせる | 誤 id・誤ラベル・鍵なしの応答は**完全同一**（`{"error":"id not found"}` 404 等）。`/missed` もキーと件数が一致 |
| D9: かけ直しが嘘をつかない | ロック中と解除後で `call_back` を呼び、画面の焦点を確認 | ロック中=「通知をタップしてください」＋通知を出す／解除後=電話アプリ（`com.samsung.android.dialer`）が前面に出た |
| D10: 承認の期限の正本が受付に一本化された | `SECRETARY_APPROVAL_TTL=45` の受付に端末を向けて承認を起こし、承認画面の残り時間の起点と、誰も押さずに置いたときの `authorize/status` の遷移を見る | 通知タップ直後（経過8秒）で画面は「残り 38 秒」（120 秒からの起点ではないことを確認）。45秒経過後は画面が「期限切れです」＋許可/拒否ボタンとも `enabled="false"`、`authorize/status` も `expired`・`redirect` に `code` は含まれず `error=access_denied` のみ。既定の120秒でも同様に D3'（122秒で `expired`・code なし）・D4'（通知→許可で `allowed`→`access_token` 発行）を確認 |

測り方の再現: 受付を手元に1つ立て（`SECRETARY_DATA_DIR` を試験用にして `python -m app.ops.phone_secretary.server`）、端末の cloud.json をその受付に向けると、VPS を使わずに D1〜D9 を測れる。**手元の受付は端末の中なので、画面が消えている間は待ち時間が伸びる（25秒の待ちが41〜70秒になる実測）**。VPS では伸びない。

## やらないこと（意図的に繋がない）

- **自動のロック解除と自動タップは繋がない**。LINE取込アプリに解除だけを行う入口があり（`tools/line-auto-export-app/src/java/jp/salesanchor/lineexport/RunReceiver.java:14`）、試験では使ったが、秘書アプリからは呼ばない。繋ぐと「人が端末で押す」というネット越しに偽装できない一手が消え、固定の住所に対する最後の守りが無くなる（ADR-1094 の Why）。
- `CALL_PHONE` は宣言しない（発信は人がダイヤラの発信ボタンを押す）。
- ユーザー補助（画面の全文読み取りと任意のタップ）は秘書アプリに持たせない。

## インストール後に必要な操作（ADB で完結する）

1. `adb install -r tools/phone-secretary-app/out/app-debug.apk`
2. `adb shell pm grant jp.salesanchor.phonesecretary android.permission.POST_NOTIFICATIONS`
   — **これを忘れると承認の通知が出ない**（新規インストールの既定は `importance=NONE`・`appops` では直らず、この付与で `DEFAULT` になることを実測）。
3. `adb shell appops set jp.salesanchor.phonesecretary SYSTEM_ALERT_WINDOW allow`（背景からの電話アプリ起動の除外）
4. `adb shell dumpsys deviceidle whitelist +jp.salesanchor.phonesecretary`（省電力で間引かれないように）
5. cloud.json を置く（`base` / `prefix` / `device_token`。経路名と鍵は VPS 側の正本から取る）
6. アプリを開く（`am start -n jp.salesanchor.phonesecretary/.MainActivity`）＝ここで見張りが始まる

## 外部・過去事例

- Android の公式: 背景からの activity 起動は制限される（`goo.gle/android-bal`）。例外の一つが「通知の PendingIntent を人がタップした場合」。本便はこれに乗せた。前景サービスであること自体は例外にならない。
- 自社の過去事例 ADR-1090: 端末アプリのアラームが省電力区分で最大30分後回しにされ、取りこぼしが起きた（2026-11-26 実機）。だから本便でも省電力の除外を手順に明記している。
- 自社の過去事例（ARC MCP の調査・2026-11-28）: ユーザー補助を持つ常駐に外部から届く経路を与えると、画面の全文読み取りと入力が全部通り、**効く防御はユーザー補助を切ることだけ**だった。この実測が「秘書アプリにユーザー補助を持たせない」判断の根拠。
- MCP の公開に関する監査統計（ADR-1094 の記録）: 事故原因の1位は認証の欠如・無効（92%）。固定の住所は証明書の公開記録（Certificate Transparency）から必ず見つかる。だから鍵のほかに「人が押す」を積む。

## やり残し（PO 判断待ち）

- ポート・置き場・待ち時間・分類のしきい値・番号の種別の決まりが直接書き込まれたまま（PO 判断待ち）。
- 札（「いつもの」「広告」の印）の正本が端末の中だけにあり、DB には無い（PO 判断待ち）。受付は frontnet だけに居て DB に経路が無いため、DB を正本にするには ADR-1094 の隔離の決定を変える必要がある。

## 維持の仕組み

- **守り手: `backend/tests/ops/test_phone_secretary.py`**（受付側の契約。端末役を演じて pull/result/approve と二段構えを検査する。端末アプリの変更で契約を破ると、ここが落ちる）。
- **守り手: `tools/phone-secretary-app/build.sh`**（ビルドが通ることと署名の一致。APK は `out/app-debug.apk` だけをリポジトリに置く）。
- **守り手: `.github/workflows/deploy.yml` の K1 検査**（受付の容器から postgres・redis に届かないことを毎デプロイ測る）。
- **守り手: 端末の `cloud.jsonl`**（取りに行けているか・401が出ていないかを人が1行で読める記録。鍵と経路名は含まない）。
- 記録の保存期間の方針は未決（ADR-1094 のやり残しのまま）。
