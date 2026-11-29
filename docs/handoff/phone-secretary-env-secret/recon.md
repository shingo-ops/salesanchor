# recon: 受付の鍵が VPS の手作業でしか置けない（電話秘書）

調査日: 2026-11-29 / 調査: Claude Opus 5（設計担当が一次情報を直読み）
基準: `origin/main`（PR #5837 マージ後）

## 事実（外からの実測と配備のログ）

- `secretary.salesanchor.jp` は HTTPS で **503**（暗号化の握手は成立＝証明書は存在。中身の容器が無い）。
  証明書は 2026-11-29 02:40 UTC 発行・2027-02-27 まで有効（`openssl s_client` で実測）。
- 本番のアプリ（app.salesanchor.jp）は 200 で正常。入口（nginx）には受付の住所が既に入っている
  （`nginx/nginx.conf:874-934`）。
- 配備は成功しているが、受付の容器を起こす段が**自分で飛ばしている**。配備のログに
  `##[warning]phone-secretary.env が読めないため phone-secretary-mcp を起こしません`（run 46248822456）。
- その判定箇所: `.github/workflows/deploy.yml:805-808`（`[ ! -r /home/ubuntu/.config/salesanchor/phone-secretary.env ]`）。
- 容器は `env_file` でこのファイルを読む（`docker-compose.phone-secretary.yml:28-29`）。
  つまり**このファイルが無いと受付は起動できない**。

## 配備が VPS 側に秘密のファイルを作っている先例

- `.github/workflows/deploy.yml:137-157`「Setup design-site htpasswd (idempotent)」。
  `appleboy/ssh-action@v1` に `env:` で GitHub の秘密を渡し、`envs:` に名前を列挙して
  script の中で使い、VPS 側のファイルに書き出している（`sudo` を使わない・`ubuntu` の権限で書く）。
- 受付を起こす段の作法: `.github/workflows/deploy.yml:771-779`（`if: success()`・`continue-on-error: true`・
  `command_timeout: 10m`）。付け足しの機能なので、失敗してもアプリの反映は止めない。

## 誰がこのファイルを読むか（権限の落とし穴）

- 配備の `-r` 判定と `docker compose` は **ssh の利用者（`ubuntu`）**として走る。
  したがって root 所有で 600 にすると**読めずに同じ警告が出る**。`ubuntu` の持ち物で 600 が正解。

## いま手で作る場合に必要なこと（比較用）

VPS に入って `umask 077; printf 'SECRETARY_DEVICE_TOKEN=%s\n' "$(openssl rand -hex 16)" > /home/ubuntu/.config/salesanchor/phone-secretary.env`。
再現性が無く（VPS を作り直すと消える）、所有者の間違いを踏みやすく、値が端末の画面に出る。
