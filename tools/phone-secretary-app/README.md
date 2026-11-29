# SA Phone Secretary（不在着信の見張りとかけ直しの準備・端末アプリ）

正本: [../../docs/handoff/phone-secretary-device-pull/design.md](../../docs/handoff/phone-secretary-device-pull/design.md)、
[recon.md](../../docs/handoff/phone-secretary-device-pull/recon.md)、
決定は [ADR-1094](../../docs/adr/ADR-1094-phone-secretary-vps-reception.md)。

このアプリがやること（3つだけ）:

1. **不在着信を読んで4区分に分ける**（心当たり／要確認／広告の可能性／いつもの番号）。生の電話番号は返さない（マスク表記と id のみ）。
2. **かけ直しの準備**: 番号入りで電話アプリを開く。発信はしない（`ACTION_DIAL` のみ・`CALL_PHONE` は宣言しない）。
3. **受付（`secretary.salesanchor.jp`）へ取りに行く**（ADR-1094 段4）: 外から端末へ入る口は作らず、端末から外へ出る向きだけで道具の呼び出しと**承認**を運ぶ。

## ビルド

```bash
bash tools/phone-secretary-app/build.sh
```

成功すると `tools/phone-secretary-app/out/app-debug.apk` ができる（再実行可能）。
aapt のリソース解決に API34 の jar を参照のみで使う（リポジトリには入れない＝`.gitignore` の `sdk/`）。

## インストールと、そのあとに必要な操作

ADB で完結する（PO の手作業なし）。詳細と理由は design.md「インストール後に必要な操作」。

```bash
adb install -r tools/phone-secretary-app/out/app-debug.apk
adb shell pm grant jp.salesanchor.phonesecretary android.permission.POST_NOTIFICATIONS
adb shell appops set jp.salesanchor.phonesecretary SYSTEM_ALERT_WINDOW allow
adb shell dumpsys deviceidle whitelist +jp.salesanchor.phonesecretary
adb shell am start -n jp.salesanchor.phonesecretary/.MainActivity
```

`POST_NOTIFICATIONS` の付与を忘れると**承認の通知が出ない**（新規インストールの既定が `importance=NONE`）。

承認画面の残り時間は受付から届く秒数（`expires_in_seconds`）をそのまま表示するだけで、端末は期限を自分で決め打ちしない（正本は受付の `SECRETARY_APPROVAL_TTL`）。

### 便B: 危ない操作だけ人が端末で許可を押すまで実行しない（ADR-1094）

新しい道具（便C）を足すとき、元に戻せない操作（送信・発信・購入・削除・設定変更）なら
`Tool` のコンストラクタで `requiresHuman` を **true** にすること。

- 強制するのは端末（`CloudLinkWorker#handleJob`）。道具を実行する直前に
  `Tool#requiresHuman()` を見て、立っていれば実行せずに `ToolApprovalActivity`
  の承認待ちにする（受付が写しの印を落としても端末が止まる＝二重の防壁）。
- 「何をしようとしているか」の日本語1行は道具自身が持つ
  （`Tool#approvalSummary(JSONObject)`。既定は title をそのまま使うので、
  具体的な説明にしたい道具は override する。電話番号など秘密は絶対に含めないこと）。
- OAuth の承認（`ApprovalActivity`・鍵を出す）とは別の画面（`ToolApprovalActivity`）
  を使う。見た目（背景色・チャネル・アイコン・文言）をわざと分けてあるので、
  新しい道具を足しても両者を混在させないこと。
- 受付側の待ち時間は `SECRETARY_HUMAN_WAIT`（`SECRETARY_TOOL_WAIT` とは別の設定。
  既定値はコードに埋め込まない＝未設定なら requires_human な道具はエラーで答える）。

## 受付への接続設定

/sdcard/salesanchor/phone-secretary/cloud.json に1つだけ置く。

```json
{"base":"https://secretary.salesanchor.jp","prefix":"<秘密の経路名>","device_token":"<端末の鍵>"}
```

- `base` は `https://` のみ（試験用に `http://127.0.0.1` だけ例外）。
- 経路名と鍵の正本は VPS 側（`phone-secretary.env` と受付の `/data/path.txt`）。このファイルを書き換えると、アプリを開き直さずに次の周回から効く。

## 記録

- `/sdcard/salesanchor/phone-secretary/cloud.jsonl`: 取りに行った結果（時刻・事象・HTTP status・所要時間・待ち秒数）。鍵・経路名・生の電話番号は書かない。
- `/sdcard/salesanchor/phone-secretary/access.log`: ローカル窓口へのアクセス。
