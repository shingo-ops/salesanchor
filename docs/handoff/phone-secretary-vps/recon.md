# recon: 電話秘書の受付を本番VPSに置く（下調べ）

調査日: 2026-11-29 / 対象: main `5068789c6` / 関連 ADR: ADR-1094

端末内 Termux で動いている電話秘書の受付（ChatGPT のカスタム MCP が叩く窓口）を、本番 VPS の容器と固定の住所 `secretary.salesanchor.jp` に移すための下調べ。推測は書かず、読んだ現物だけを引用する。

## 1. 入口（nginx）の流儀

- 443 を受ける server は**全部** `return 421` の行を持つ。TLS の名前が case-api のときに別の入口へ届かないようにする守り。判定の変数は1か所で定義（`nginx/nginx.conf:15-18`）。
- 既存の入口の一覧（server_name と 443 の行）: `nginx/nginx.conf:21-59`（jarvis-claude.uk）、`nginx/nginx.conf:65-387`（app）、`nginx/nginx.conf:394-686`（api）、`nginx/nginx.conf:694-814`（case-api）、`nginx/nginx.conf:822-869`（monitor）、`nginx/nginx.conf:877-939`（salesanchor.jp / www）。
- 一番小さい先例は monitor（`nginx/nginx.conf:822-869`）。80 のブロックは ACME 用の location と 301 だけ（`nginx/nginx.conf:826-836`）、443 のブロックは 421 の行・証明書・TLS の決まり・セキュリティ見出し・proxy（`nginx/nginx.conf:838-869`）。
- **80 番の既定の入口が ACME の配布をしている**（`nginx/nginx.conf:21-34`、ACME の location は `nginx/nginx.conf:26-28` で `root /var/www/certbot`）。したがって新しいサブドメインの vhost を足す**前**に証明書だけ先に取れる。実測: `http://secretary.salesanchor.jp/` は 301、`https://` は到達不可（証明書が無い＝予定どおり）。
- **容器が落ちていても nginx が起動する書き方**がある: server ブロックに `resolver 127.0.0.11 valid=5s;`（`nginx/nginx.conf:106`・`nginx/nginx.conf:434`・`nginx/nginx.conf:721`）を置き、上流を変数で送る（`set $read_window ai-reader-http;` → `proxy_pass http://$read_window:8080;`＝`nginx/nginx.conf:640-659`）。落ちているときは `error_page 502 504 =503` で 503 を返す（`nginx/nginx.conf:658-668`）。
- レート制限ゾーンはファイル冒頭に並ぶ（`nginx/nginx.conf:5-12`）。AI 読み取り窓口は 2r/s（`nginx/nginx.conf:10`）、case-api は 1r/s（`nginx/nginx.conf:12`）。
- nginx には `/api/health` 系の特別扱いは無い（認証も検査も容器側）。

## 2. 入口の検査（CI）

- `.github/workflows/nginx-config-check.yml` が次を見る: ①443 を受ける server の数 ＝ 421 の行を持つ server の数（case-api を除く）の**数え合わせ**（`.github/workflows/nginx-config-check.yml:42-43`）②本番と同じ image で `nginx -t`（`.github/workflows/nginx-config-check.yml:69-79`）③SNI がそのまま届くことの確認（`.github/workflows/nginx-config-check.yml:81-91`）④421 の守りの実機試験（`.github/workflows/nginx-config-check.yml:93-115`）⑤PR 前との応答の比較（`.github/workflows/nginx-config-check.yml:117-136`）。
- **新しい入口に 421 の1行を書き忘れると①で落ちる。**

## 3. 証明書（certbot）

- certbot は容器で常駐し、12時間ごとに `certbot renew` を回す（`docker-compose.yml:45-64`）。webroot は `./certbot/www` → `/var/www/certbot`、保管は `./certbot/conf` → `/etc/letsencrypt`。
- 新しいサブドメインの初回取得は**一度きりの手動**。先例の手順は入口のコメントに残っている（`nginx/nginx.conf:818-820`）: `certbot certonly --webroot -w /var/www/certbot -d monitor.salesanchor.jp`。本番では `docker compose run --rm certbot certonly ...` の形（`docs/PHASE5_DOMAIN_CUTOVER_RUNBOOK.md:73`・`docs/PHASE5_DOMAIN_CUTOVER_RUNBOOK.md:77`）。
- **証明書のファイルが無いのに nginx に参照を書くと nginx が起動できず入口が全部止まる**ことが明記されている（`nginx/nginx.conf:689-692`）。順番（取得→確認→反映）は守りの要。

## 4. 補助の容器の型（先例）

- 本体と**同じ完成品を別コマンドで起こす**型がある: `docker-compose.ai-reader-http.yml:1-59`（`image: ${BACKEND_IMAGE}`・`command` で別モジュールを起こす・`read_only`・`tmpfs /tmp`・`cap_drop ALL`・`no-new-privileges`・`mem_limit 128m`・`ports` 無し・別プロジェクト名）。
- データベースを持たない容器は **frontnet だけ**に入れる型がある: `docker-compose.secretary-agent.yml:1-40`（`networks: [frontnet]` のみ・healthcheck あり・秘密は VPS の専用ファイル）。
- ネットワークは本体の compose で定義（`docker-compose.yml:585-587`）。postgres・redis は backnet 側。
- 秘密の正本は VPS の `/home/ubuntu/.config/salesanchor/<サービス名>.env` の1か所（`docker-compose.ai-reader-http.yml:28`・`docker-compose.secretary-agent.yml:18`）。`.env` には書かない（`.env` の全キーが backend に渡るため＝`docker-compose.secretary-agent.yml:8` のコメント）。
- プロジェクト名を本体と分けるのは、デプロイの `--remove-orphans` に消されないため（`docker-compose.secretary-agent.yml:10-11`）。

## 5. 完成品（image）の中身

- backend の image は `python:3.12-slim` に requirements を入れ、`COPY . .` で backend/ 配下を丸ごと入れている（`backend/Dockerfile:1-33`）。**`backend/app/` に置いた標準ライブラリだけのコードは、新しいビルドの仕組みを足さずにそのまま image に乗る。**
- 起動は uvicorn が既定（`backend/Dockerfile:33`）だが、compose の `command` で差し替えられる（先例＝`docker-compose.ai-reader-http.yml:15-25`）。

## 6. デプロイ（起動ステップ）

- 補助サービスを起こすステップの型（`.github/workflows/deploy.yml:677-693` ai-reader-http、`.github/workflows/deploy.yml:695-711` ai-reader-cloud-http、`.github/workflows/deploy.yml:735-765` secretary-agent）。いずれも `continue-on-error: true` で、秘密のファイルが読めなければ warning で `exit 0`（アプリの反映は止めない）。
- **「データベースと redis に届いたら不合格」の検査が既に組み込まれている**: 完成品を使い捨てで起こして probe を流し、戻り値 1 なら K4 不合格の warning（`.github/workflows/deploy.yml:753-757`）。同じ考え方を流用できる（先例は node の probe なので、python の1行に置き換える）。
- VPS 側のリポジトリは git で更新される（`.github/workflows/deploy.yml:319`）ので、compose と nginx の設定は git 経由で届く。

## 7. ADR の流儀

- 索引は自動生成（`docs/adr/README.md:1-5`）。ADR を足したら `scripts/generate-adr-index.js` を実行する。
- 空いている番号: ADR-1094（1000番台の最大は ADR-1093＝`docs/adr/ADR-1093-ai-dev-tenant001-writer.md`）。

## 8. 移植元（リポジトリ外）

端末内 Termux の現物 /root/phone-secretary-mcp/ にある server.py と oauth.py。標準ライブラリだけで動き、ThreadingHTTPServer・MCP の道具3本（missed_calls・call_back・label_caller）・OAuth 一式（登録・承認・鍵の発行・失効）・合言葉と5回失敗での凍結を実装済み。端末アプリへは `http://127.0.0.1:8781` へ直接 HTTP で問い合わせている（**VPS では届かないので、ここを行列方式に作り替える必要がある**＝本便の中心）。
