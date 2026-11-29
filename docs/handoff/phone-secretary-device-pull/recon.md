# recon: 電話秘書の端末アプリに「取りに行く」と「許可」を足す（ADR-1094 段4）

調査日: 2026-11-29 / 調査者: Claude（Opus 5）/ 対象の正本: `docs/adr/ADR-1094-phone-secretary-vps-reception.md`

## 1. 受付（VPS 側）が決めている契約

端末向けの3つの経路は受付のコードで決まっており、**本便では1行も変えない**。

- 経路の組み立て: `backend/app/ops/phone_secretary/server.py:294` が `DEVICE_PULL_PATH`、`backend/app/ops/phone_secretary/server.py:295` が `DEVICE_RESULT_PATH`、`backend/app/ops/phone_secretary/server.py:296` が `DEVICE_APPROVE_PATH`（いずれも秘密の経路名 `PREFIX` の下）。
- 鍵の確認: `backend/app/ops/phone_secretary/server.py:927` の `_device_auth_error` が `SECRETARY_DEVICE_TOKEN` と `Authorization: Bearer` を `hmac.compare_digest` で突き合わせる。未設定なら 503、違えば 401。
- 取りに行く: `backend/app/ops/phone_secretary/server.py:1283` の `_do_device_pull` が `_mark_pull()` して最大 `PULL_WAIT` 秒待ち、`{"jobs": [job]}` か `{"jobs": []}` を返す。待ち時間の既定は `backend/app/ops/phone_secretary/server.py:74`（25秒）。
- 答えを返す: `backend/app/ops/phone_secretary/server.py:1293` の `_do_device_result` が `id` 必須で、生きている仕事票なら 200、もう無ければ 404（＝異常ではない）。
- 承認を返す: `backend/app/ops/phone_secretary/server.py:1318` の `_do_device_approve` が `decision` を `allow`/`deny` で受け、期限切れは 410、不明は 404、成功は冪等に 200。
- 仕事票の形: `backend/app/ops/phone_secretary/server.py:480` の `_enqueue_job` と `backend/app/ops/phone_secretary/server.py:495` の `_enqueue_approval_job`（承認は同時に1件だけ。古い票は捨てる）。
- 「端末が取りに来ていない」の判定: `backend/app/ops/phone_secretary/server.py:459` の `_device_stale`（既定60秒・`backend/app/ops/phone_secretary/server.py:78`）。道具は待たずに `backend/app/ops/phone_secretary/server.py:91` の文言で即答する。
- 道具が端末に求める `data` の形: `backend/app/ops/phone_secretary/server.py:660` の `format_missed_calls_text` が `known` / `check` / `ad_likely` / `noise` / `total_calls` / `by_day` を読む＝**アプリの `/missed` の JSON そのまま**。`call_back` は `name` と `masked` だけを読む（`backend/app/ops/phone_secretary/server.py:786`）。
- 承認の期限: `backend/app/ops/phone_secretary/oauth.py:122`（既定120秒）。

## 2. 端末アプリ（本便で手を入れる側）の現状

正本の置き場を本便でリポジトリ内に移した（それまでは開発機の `/root/phone-secretary-app` のみ）。移動後の現物:

- 入口と常駐: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/SecretaryService.java:45`（前景サービス・127.0.0.1:8781 のローカル受付を立てる）。
- ローカル HTTP の振り分け: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/RequestRouter.java:25`（`/health` `/missed` `/callback` `/label`・`X-Secretary-Token` で認証）。
- 道具の中身: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CallLogRepository.java:1`（不在着信の集計と4区分）、`tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CallIdResolver.java:1`（id から番号の逆引き）、`tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/LabelStore.java:1`（札の保存）。
- 秘密の置き場の作法: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/SecretFiles.java:22`（`/sdcard/salesanchor/phone-secretary/` 配下に1行で持つ）。
- 外へ出ていく通信は**本便まで存在しなかった**（`tools/phone-secretary-app/AndroidManifest.xml` の `INTERNET` は 127.0.0.1 の受付を開くためだけ、とコメントされていた）。
- 通知の作り: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/NotificationCompat.java:1`（チャネルの用意と Builder の互換ラッパ）。
- ビルド: `tools/phone-secretary-app/build.sh:1`（aapt → javac(API23) → dex → zipalign → debug 鍵で署名の7段）。`minSdk 23 / targetSdk 24` は `tools/phone-secretary-app/AndroidManifest.xml:12`。

## 3. リポジトリでアプリを管理する先例（踏襲した型）

- `tools/line-auto-export-app/README.md:1` が正本の設計書を指し、`tools/line-auto-export-app/.gitignore:1` が SDK の jar をリポジトリから外し、`tools/line-auto-export-app/out/.gitignore:1` が署名済み APK だけを対象にしている。
- ロック解除だけを行う入口が既にある: `tools/line-auto-export-app/src/java/jp/salesanchor/lineexport/RunReceiver.java:14`（`ACTION_RUN`＝解除のみ）と `tools/line-auto-export-app/src/java/jp/salesanchor/lineexport/RunReceiver.java:36`（`ACTION_RUN_ALL`＝解除してから LINE 操作）。**本便では試験のときだけ使い、秘書アプリからは呼ばない**（理由は design.md の「やらないこと」）。

## 4. 本番の受付の現状（起票時点）

- `secretary.salesanchor.jp` は入口だけ生きていて、容器が未起動のため 503 を返す（2026-11-29 14:14 に外から実測）。起こす条件は `.github/workflows/deploy.yml:805`（`phone-secretary.env` が読めること）。
- 起こす手順と置き場の所有者合わせ: `.github/workflows/deploy.yml:809` 〜 `.github/workflows/deploy.yml:817`。
- 容器の形（frontnet だけ・ports 非公開・read_only・`/data` だけ書ける）: `docker-compose.phone-secretary.yml:1`。
