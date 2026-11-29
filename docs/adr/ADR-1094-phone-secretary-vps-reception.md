# ADR-1094: 電話秘書の受付は本番VPSの容器に置いて固定の住所で受け、端末は「取りに行く」向きだけにし、鍵は端末で「許可」を押すまで出さない

| 項目 | 内容 |
|---|---|
| ステータス | Accepted（2026-11-29・PO 決定: 内製で作る・固定の住所にする・二段構えの承認を入れる） |
| 起案日 | 2026-11-29 |
| 日付 | 2026-11-29 |
| 方針の決定者 | Shingo（PO） |
| 関連 | ADR-1042（クラウドからの読み取り窓口 ai-reader-http。本体と同じ完成品を別コマンドで起こす型の先例）、ADR-1052（case-api の入口と 421 の守り。443 を受ける入口は全部 421 の行を持つ）、ADR-1056（補助容器を frontnet だけに入れ backnet に入れない型）、ADR-069（monitor.salesanchor.jp。新しいサブドメインの証明書は certbot の一度きり手動取得） |
| 設計の現在地 | 本ファイル（実測の経緯は会話の記録と `/root/phone-secretary-mcp/` の現物） |

---

## What（何を決めたか）

- 電話秘書の「受付」（ChatGPT のカスタム MCP が叩く窓口）を、端末内 Termux の使い捨てトンネルから、**本番 VPS の容器 `phone-secretary-mcp` と固定の住所 `secretary.salesanchor.jp`** に移す。
- 受付は **backend と同じ完成品（`BACKEND_IMAGE`）を流用**し、起動コマンドだけ変える（`python -m app.ops.phone_secretary.server`）。コードは `backend/app/ops/phone_secretary/` に置き、**標準ライブラリだけで動かす**。`app.*` のほかのモジュールは import しない。
- 容器は **frontnet だけ**に入れる（backnet には入れない＝データベースと redis に経路がない）。`ports` は公開せず、nginx からだけ届く。`read_only` ＋ `cap_drop ALL` ＋ `no-new-privileges` ＋ `mem_limit 256m`。状態（鍵・記録）だけ書き込み可の1か所 `/home/ubuntu/.config/salesanchor/phone-secretary/data` → `/data`。容器は appuser で動くので、置き場の所有者は起動ステップが appuser に合わせる（host 側で作ったままだと受付が1文字も書けずに起動を繰り返す）。
- 秘密（端末用の鍵 `SECRETARY_DEVICE_TOKEN`）の正本は VPS の `/home/ubuntu/.config/salesanchor/phone-secretary.env` の1か所。`.env` には書かない（`.env` の全キーは backend に渡るため）。
- **端末に穴は開けない。通信は端末から外へ出る向きだけ**にする。受付は仕事を行列に積み、端末が取りに来て答えを返す（`device/pull` は最大25秒待つ・`device/result` で答える）。端末の認証は ChatGPT 向けの OAuth とは別系統の専用の鍵で行う。
- **二段構えの承認**: 合言葉が合っても鍵（authorization code）は出さない。承認待ちを作って端末に流し、**端末で「許可」を押したときに初めて** code を出す。期限は2分。同時に1件だけ。合言葉の5回失敗で凍結は今のまま維持。
- nginx の入口は既存の流儀を踏襲する: 443 のブロックに `if ($is_case_api_sni) { return 421; }` を必ず置き、上流は**変数で送る**（`resolver 127.0.0.11` ＋ `set $phone_secretary ...`）ので容器が止まっていても nginx は起動し 503 を返す。専用のレート制限ゾーンを持つ。`/health` は外に出さない。
- 証明書は certbot（webroot）で**一度きり手動取得**。更新は既存の certbot 容器が12時間ごとに面倒を見る。**証明書のファイルが無い状態で nginx に住所を書くと nginx が起動せず入口が全部止まる**ため、取得 → 確認 → 設定の反映の順を守る。

## Why（なぜ）

- 使い捨てトンネルは住所が変わるたびに ChatGPT 側の登録をやり直す必要があり、端末が落ちれば受付も消える。固定の住所にすれば登録は1回で済み、受付は本番と同じ監視と再起動の仕組みに乗る。
- 受付を VPS に置くと、受付から端末へは**届かない**。これは欠点ではなく本設計の価値（端末に外から入る口を作らない）。だから向きを逆にして端末が取りに行く。取りに行く道は、道具の呼び出しと承認の両方を運ぶ1本の道にする（2本作らない）。
- 固定の住所は証明書の公開記録（Certificate Transparency）から**必ず発見される**。発見を防げない前提に立つと、守りは「見つかっても入れない」側に置くのが筋。合言葉だけだと漏れた時点で終わりなので、**人が端末のボタンを押す**という、ネットワーク越しには偽装できない一手を最後に挟む。
- 本体と同じ完成品を流用すれば、新しいビルドと配布の仕組みを増やさずに済む（ADR-1042 の実績）。標準ライブラリだけに保てば requirements を触らず、backend の依存と干渉しない。
- frontnet だけに入れ、デプロイのたびに「データベースと redis に届いたら不合格」を機械で測る（ADR-1056 の K4 と同じ考え方）。到達できないことを人の記憶ではなく毎回の検査で担保する。

## リスク（記録）

- 固定の住所は必ず見つかる。守りは「秘密の経路名＋鍵＋合言葉＋5回で凍結＋端末での許可」の積み重ねで、どれ1つも単独では十分でない。
- 二段構えは、鍵を取り直す操作が**端末を触れる場所にいる時だけ**に限られる（PO 了承済み）。端末が手元に無いときは ChatGPT の再接続ができない。
- 端末が取りに来ていない間、道具は答えられない（「端末が取りに来ていません」と返す）。端末アプリが落ちていれば電話秘書は止まる。端末アプリの落ちにくさは ADR-1090 の対処に依存する。
- 受付は frontnet のほかの容器から呼べる。受付はデータベースを持たず、端末への行列しか持たないが、鍵の確認は受付自身が行うので経路名と鍵が漏れない限り仕事は積めない。
- 記録（通話の相手の番号など個人に関わる情報）が `/data` の jsonl に残る。VPS 上の1か所に集約され、容器からは読み書きできるが外には出さない。保存期間の方針は未決（やり残し）。

## Scope

- Included: 受付のコード（`backend/app/ops/phone_secretary/`）、`docker-compose.phone-secretary.yml`、nginx の vhost とレート制限ゾーン、deploy.yml の起動ステップ（DB・redis 不達の検査込み）、端末が取りに行く経路と二段構えの承認、pytest の試験
- Excluded: 端末アプリ側の「取りに行く」実装（段4・別便）、ChatGPT 側の登録し直し（段5・PO の手作業）、Termux からの撤退（段6）、記録の保存期間の方針、着信の自動応答や外部への問い合わせ（着信そのものの選別（「先に通して、後から調べる」）は別テーマ）

## 段取り

| 段 | 内容 | 誰が | 状態 |
|---|---|---|---|
| 0 | さくらで `secretary.salesanchor.jp` の A レコードを追加 | PO | 完了（2026-11-29・現物で解決を確認） |
| 1 | 受付のコード・容器・取りに行く経路・二段構え | Claude | 完了（PR #5836・2026-11-29） |
| 2 | 証明書の取得（`certbot certonly --webroot -w /var/www/certbot -d secretary.salesanchor.jp`） | PO | 完了（2026-11-29・期限 2027-02-27） |
| 3 | nginx の入口と deploy の起動ステップを本番に入れる（証明書の存在を確認してからマージ） | Claude | 完了（PR #5836・本番で K2 と K3 を実測） |
| 4 | 端末アプリに「取りに行く」と「許可」を実装 | Claude | 完了（`docs/handoff/phone-secretary-device-pull/design.md`・実機で D1〜D9 を実測） |
| 4.5 | 受付の容器を起こす（`phone-secretary.env` に `SECRETARY_DEVICE_TOKEN` を置く・合言葉を設定する・経路名を端末に渡す） | PO | 未（これが無いと端末向け経路は 503） |
| 5 | ChatGPT を固定の住所で登録し直す（これが最後の1回） | PO | 段4.5のあと |
| 6 | Termux の受付とトンネルを撤去 | Claude | 段5のあと |

## 合格の基準（機械で測る）

- K1: 受付の容器から `postgres:5432` と `redis:6379` に**届かない**（デプロイのたびに測る。届いたら不合格の警告）
- K2: 容器が止まっていても nginx は起動し、入口は 503 を返す（上流を変数で送っていることの確認）
- K3: 443 を受ける入口の数 ＝ `return 421` の行の数（既存の `nginx-config-check.yml` の数え合わせ）
- K4: 端末が取りに来ていないとき、道具は待たずに「端末が取りに来ていません」と答える
- K5: 合言葉が合っても、端末で「許可」が押されるまで code が出ない（拒否・期限切れは `access_denied`）
- K6: 端末用の鍵が違う取りに行く要求は 401、鍵が未設定なら 503
- K7: 証明書が `/etc/letsencrypt/live/secretary.salesanchor.jp/` に存在することを、nginx の設定を反映する前に確認する

## 段4 の結果（2026-11-29・実機 SC-51G / Android 16）

- 端末アプリ `tools/phone-secretary-app/` に「取りに行く」（`device/pull` → 道具の実行 → `device/result`）と承認の画面（通知 → 名乗り・権限・要求時刻＋残り時間 → 許可/拒否 → `device/approve`）を実装し、本番と同じ受付のコードを手元に立てて D1〜D9 を実測した（`docs/handoff/phone-secretary-device-pull/design.md` の表）。
- K4（端末が取りに来ていないときは待たずに答える）と K5（人が押すまで code が出ない）と K6（鍵違いは401・未設定は503）を**端末込みで**実測できた。K5 は「誰も押さず122.8秒で `expired`」と「通知→許可で `allowed`」の両方を確認。
- **かけ直しの不具合を1件直した**: 前景サービスからの `startActivity` は Android が黙って止める（`Background activity launch blocked!`）ため、「電話アプリを開きました」が嘘になっていた。常に通知を出し、直接開けなかったときは正直に答える形にした。
- 自動のロック解除（LINE取込アプリの既存の仕組み）は**試験でのみ使い、秘書アプリからは呼ばない**。繋ぐと「人が押す」という最後の守りが消えるため（この ADR の Why）。

## 戻し方

- 受付を止める: `docker stop phone-secretary-mcp`（入口は 503 になる。本番サイトとアプリは影響を受けない）
- 入口を閉じる: nginx.conf の `secretary.salesanchor.jp` の2つの server ブロックとレート制限ゾーンの1行を削って反映（証明書はそのまま残して構わない）
- 鍵を全部無効にする: `/home/ubuntu/.config/salesanchor/phone-secretary/data/tokens.json` を消して受付を再起動（ChatGPT は接続できなくなる）。置き場は容器の実行利用者（appuser）の所有・`chmod 700` なので、VPS 側から触るときは `sudo` が必要
- 端末用の鍵を変える: `phone-secretary.env` の `SECRETARY_DEVICE_TOKEN` を書き換えて再起動（端末アプリ側も合わせる）
