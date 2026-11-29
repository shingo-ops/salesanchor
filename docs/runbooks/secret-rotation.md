# Secret ローテーション手順

GitHub Actions で使用している Secret の更新手順です。
`monthly-secret-expiry.yml` が 180 日以上未更新の Secret を検出したときに参照してください。

## 対象 Secret 一覧

| Secret 名 | 用途 | 保管場所 |
|-----------|------|---------|
| `PIPELINE_PAT` | CI/CD 用 GitHub Personal Access Token | しんごさんの GitHub アカウント |
| `SSH_PRIVATE_KEY` | VPS デプロイ用 SSH 秘密鍵 | ローカル `~/.ssh/` |
| `META_APP_SECRET` | Meta (Facebook) API シークレット | Meta for Developers ダッシュボード |
| `DISCORD_WEBHOOK_OWNER_PING` | Discord owner-ping 通知 URL | Discord サーバー設定 |
| `DISCORD_WEBHOOK_SCHEDULED_REPORT` | Discord 定期レポート通知 URL | Discord サーバー設定 |
| `DISCORD_WEBHOOK_PR` | Discord PR 通知 URL | Discord サーバー設定 |
| `METADATA_FERNET_KEY` | Meta トークン暗号化キー | 本番環境 `.env` |
| `GHA_APP_KEY_PATH`（GitHub App PEM: gha-exporter） | GitHub Actions メトリクス収集用 GitHub App 秘密鍵 | VPS `/home/ubuntu/salesanchor/secrets/gha-exporter-key.pem` |
| `SECRETARY_DEVICE_TOKEN` | 電話秘書の受付と Android 端末が互いを確かめる鍵（ADR-1094）。配備が VPS の `/home/ubuntu/.config/salesanchor/phone-secretary.env` に書き出す | GitHub Secrets（正本）／端末側の接続設定に同じ値を転記 |
| `SECRETARY_PASSPHRASE` | 電話秘書の認可画面で人が打つ合言葉（ADR-1094）。配備が容器の中でハッシュにして置く（平文は残らない） | GitHub Secrets（正本） |
| `SECRETARY_PREFIX` | 電話秘書の受付の秘密の経路名（ADR-1094）。未登録なら受付が自分で作るが、その値を知るには VPS に入る必要が生じるため登録する運用 | GitHub Secrets（正本）／端末側の接続設定に同じ値を転記 |

## 手順

### 1. GitHub Secrets の更新ページを開く

```
https://github.com/shingo-ops/salesanchor/settings/secrets/actions
```

### 2. 対象 Secret を選択して「Update」

- 該当する Secret 名の行にある **Update** ボタンをクリック
- 新しい値を貼り付けて保存

### 3. 各 Secret の新しい値の取得方法

#### `PIPELINE_PAT`
1. GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. 既存トークンを削除 → **Generate new token (classic)**
3. スコープ: `repo` + `workflow` にチェック
4. 生成されたトークンをコピーして GitHub Secrets に貼り付け

#### `SSH_PRIVATE_KEY`
1. `ssh-keygen -t ed25519 -C "salesanchor-deploy"` で新しいキーを生成
2. 公開鍵を VPS の `~/.ssh/authorized_keys` に追加
3. 秘密鍵（`cat ~/.ssh/id_ed25519`）を GitHub Secrets に貼り付け

#### `META_APP_SECRET`
1. [Meta for Developers](https://developers.facebook.com/apps/) → アプリを選択
2. Settings → Basic → App Secret の「Show」をクリック
3. 値をコピーして GitHub Secrets に貼り付け

#### `DISCORD_WEBHOOK_*`
1. Discord サーバー → チャンネル設定 → 連携サービス → ウェブフック
2. 既存 Webhook の URL をコピー（または新規作成）
3. GitHub Secrets に貼り付け

#### `METADATA_FERNET_KEY`
1. 本番 VPS にログイン
2. `docker compose exec backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` で新しいキーを生成
3. `.env` の `METADATA_FERNET_KEY` を更新 → `docker compose restart backend`
4. 同じ値を GitHub Secrets に貼り付け

#### `GHA_APP_KEY_PATH`（GitHub App PEM: gha-exporter）
1. [GitHub Apps 設定](https://github.com/settings/apps) → `gha-exporter` アプリを選択
2. **Private keys** セクションで **Generate a private key** をクリック
3. ダウンロードされた `.pem` ファイルを VPS の `/home/ubuntu/salesanchor/secrets/gha-exporter-key.pem` に配置
4. 旧鍵は GitHub App の **Private keys** 一覧から削除
5. `GHA_APP_KEY_PATH` は変数値（パス文字列）自体は変わらないため GitHub Secrets の更新は不要。ファイル配置のみ。
6. 詳細手順は `docs/adr/ADR-077-*.md` §VPSデプロイ手順 参照

### 電話秘書の2つを入れ替えるとき（ADR-1094）

- `SECRETARY_DEVICE_TOKEN` を入れ替えたら、**端末側の接続設定も同じ値に直す**（直さないと端末が 401 になり、10分待ちに入って通知が出る）。
- `SECRETARY_PASSPHRASE` は入れ替えるだけでよい（次の配備で設定され、既に発行済みの鍵は切れない）。
- `SECRETARY_PREFIX` を入れ替えたら、**端末側の接続設定と、AI（脳）に登録した URL の両方**を直す（経路が変わるため、直さないと 404 になる）。
- どちらも配備を流すまで反映されない。

### 4. 動作確認

```bash
# GitHub Actions で workflow_dispatch 実行
gh workflow run monthly-secret-expiry.yml --ref main
```

実行結果が「✅ 全 Secret が 180 日以内に更新済み」になれば完了です。
