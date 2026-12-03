# 開発の依頼口（devreception）を本番に出す — 現状調査

| 項目 | 内容 |
|---|---|
| 仕事名 | dev-bridge-devreception |
| 状態 | 調査（2026-12-02）。この文書は**本体リポジトリ側に足すもの**だけを扱う |
| 仕組みの正本 | 非公開リポジトリ `GEN-RYU-System/phone-secretary` の `devreception/`・`devlink/`・`docs/dev-bridge/` |
| 相方 | [design.md](design.md)・[review-opus.md](review-opus.md) |

## 1. これは何のための変更か

PO 指示（2026-12-02）：「スマートフォンに向かって話すだけで、開発・調査・修正・テストを進められる環境」。
ChatGPT から話しかけた開発の依頼を受け取り、端末（Termux の proot）で動く Claude Code に渡す受付を本番に置く。

**本体のアプリ・電話秘書の機能は1つも変えない。** 足すのは次の4点だけ。

## 2. 既存の仕組みの調べ（一次情報）

### 2-1. 電話秘書の受付はどう本番に出ているか

**本体の `docker-compose.yml` には入っていない**（`grep PHONE_SECRETARY_IMAGE docker-compose.yml` は空）。

| 層 | 実体 | 根拠 |
|---|---|---|
| 容器の定義 | **専用ファイル** `docker-compose.phone-secretary.yml`（別プロジェクト名 `astro-webapp-phonesecretary`） | 同ファイル冒頭 |
| 完成品の受け取り | `scripts/deploy/pull-images.sh` の専用のひとかたまり（`PHONE_SECRETARY_IMAGE`） | `scripts/deploy/pull-images.sh:66-92` |
| 起こす | `.github/workflows/deploy.yml` の段 `Start phone-secretary-mcp (ADR-1094)`（`docker compose -p ... -f ... up -d`） | `.github/workflows/deploy.yml:826-915` |
| 合言葉 | `.github/workflows/deploy.yml` の段 `Setup phone-secretary passphrase from secret (ADR-1094)` | `.github/workflows/deploy.yml:917-950` |
| 入口 | `nginx/nginx.conf` の `secretary.salesanchor.jp` の 443 ブロック（`location /` が `phone-secretary-mcp:8766` へ） | `nginx.conf:923-977` |

**作法として共通しているもの**（開発口でもそのまま踏む）:
- 付け足しの機能なので、**どの手順が失敗してもアプリの反映は止めない**（`continue-on-error` ＋ 警告だけ出して `exit 0`）
- 完成品の居場所は**決め打ちしない**（GitHub の変数で渡す。未設定なら何もしない）
- 完成品の受け取りは**「Deploy to VPS」の段でまとめて行う**。
  理由が明記されている：倉庫の鍵は「受け取りの間だけ」置く作法なので、
  起こす段で `docker pull` しても**ログインしておらず必ず失敗する**（`scripts/deploy/pull-images.sh:70-73`、#5863 の実測）
- 置き場の所有者を `appuser` に直す（host 側の `mkdir` は ssh 利用者の所有になるため、
  そのままだと受付が `path.txt` を書けずに起動を繰り返す。`.github/workflows/deploy.yml:896-902`）
- 「意図」ではなく「現物」をログに残す（`docker inspect` で**実際に起きた容器の完成品**を出す。
  2026-11-30 の本番停止の真因が「意図と現物の噛み合わせのズレ」だったため。`.github/workflows/deploy.yml:905-914`）

### 2-2. nginx の振り分けの既存の形

`secretary.salesanchor.jp` の 443 ブロックは
`location = /health { return 404; }` と `location / { … phone-secretary-mcp:8766 … }` と
`location = /__ps_unavailable`（503 を返す内部用）の3つだけ。
`resolver 127.0.0.11` と変数経由の `proxy_pass` で、**容器が無くても nginx は起動する**作り（ADR-133）。
`proxy_read_timeout 75s`（端末の long-poll 25秒に耐えるため。ADR-1094）。

### 2-3. 設定を変えたときの守り

`.github/workflows/deploy.yml` は `nginx/**` の変更を検知し（`paths` フィルタ）、
**本番と同じ取り付けで `nginx -t` を通してから容器を作り直し、443 がダメなら自動で元に戻す**（ADR-137・ADR-1052）。
さらに `.github/workflows/nginx-config-check.yml` が PR ごとに
①421 の数え合わせ ②偽の証明書で `nginx -t` ③SNI の届き方 ④守りの台本 ⑤前後の応答比較 を回す。

## 3. 足すもの（4点）

| # | ファイル | 内容 | 危険パスか |
|---|---|---|---|
| 1 | `nginx/nginx.conf` | `secretary.salesanchor.jp` の 443 ブロックに `location` を3つ足す（`/devbridge/` と well-known 2本） | いいえ（ただし本番の入口） |
| 2 | `docker-compose.devreception.yml` | **新規**。開発口の容器の定義（別プロジェクト名 `astro-webapp-devreception`） | いいえ（新規・参照されるまで無害） |
| 3 | `scripts/deploy/pull-images.sh` | 開発口の完成品を受け取るひとかたまりを足す | **はい（`scripts/`）** |
| 4 | `.github/workflows/deploy.yml` | 起こす段と合言葉の段を足す＋受け取りの段に変数を渡す | **はい（`.github/workflows/deploy.yml`）** |

## 4. 測ったこと（この変更について）

| # | 測ったこと | 結果 |
|---|---|---|
| 1 | 直した `nginx.conf` の文法（偽の証明書を用意して `nginx -t`） | **成功**（`scripts/tests/nginx-case-api-guard.sh prepare` で7つの名前の証明書を作り、`nginx 1.28.3` で検査） |
| 2 | 421 の数え合わせ（`backend/tests/ops/test_nginx_case_api_guard.py`） | **11件緑** |
| 3 | 振り分け（本番の 443 ブロックを手元に組んで実測。9通り） | **全部一致**（詳細は design.md） |
| 4 | **開発口が落ちたとき**に秘書が無事か | **無事**（秘書の経路は 200 のまま、開発口だけ 503） |
| 5 | `.github/workflows/deploy.yml` の YAML としての妥当性と段の数 | **読めた**（38段。足した2段を確認） |
| 6 | `scripts/deploy/pull-images.sh` の文法（`bash -n`） | **OK** |
| 7 | CI 設定の整合性検査（`.github/workflows/workflow-lint.yml` の本体を抜き出して実行） | **全て正常** |
| 8 | 完成品（容器）が作れるか | **作れた**（`GEN-RYU-System/phone-secretary` の `build-devreception` が成功し倉庫へ送付済み） |

## 5. 測っていないこと（正直に）

- **本番の nginx・本番の配備そのもの**（この PR がマージされるまで測れない）
- TLS・HTTP/2・SNI の判定（手元の検査では外した。ただし**既存ブロックの中身で、足した差分は触っていない**）
- 開発口の容器を**本番の取り付けで**起こすこと（`devreception.env` と置き場は PO が用意する）
- ChatGPT の実物からの接続（配備とコネクタ登録の後）
