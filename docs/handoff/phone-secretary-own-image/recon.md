# recon: 受付を専用の完成品で起こす（電話秘書 第2段）

調査日: 2026-11-30 / 調査: Claude Opus 5（設計担当が一次情報を直読み）
基準: `origin/main`（便D = PR #5861 マージ後）

## なぜやるか（PO 決定 2026-11-30）

「ここまでの Android の開発と今後の開発は専用のリポジトリで行う。革新的な開発なので
**組織の非公開リポジトリ**で非公開で進める」。第1段（端末アプリと設計文書の移設）は完了。
本便は第2段＝受付（中継点）の中身を非公開側に移し、本体は**完成品を指して起こすだけ**にする（A案）。

## 実測で確かめた前提

| 確かめたこと | 事実 |
|---|---|
| 本体リポジトリの実態 | `shingo-ops/salesanchor` は**個人アカウント（User）の public リポジトリ**（`gh api` で確認） |
| 完成品の倉庫 | 既に**組織の非公開の倉庫**（`ghcr.io/gen-ryu-system`）を使っている（`.github/workflows/build-images.yml:29` と `vars.GHCR_NAMESPACE=gen-ryu-system`） |
| 受付の依存 | **Python の標準部品だけ**で動く（本体のコードを取り込んでいない。`backend/app/ops/phone_secretary/server.py` の取り込み一覧で確認） |
| 本体内で受付に触れている箇所 | 7か所だけ（受付のコード3・試験1・`docker-compose.phone-secretary.yml`・`.github/workflows/deploy.yml`・`nginx/nginx.conf`） |
| 受付を起こす箇所 | `.github/workflows/deploy.yml` の「Start phone-secretary-mcp」の段。完成品は `.env` の `BACKEND_IMAGE` を流用している（同ファイル内の `_ps_img=` の1行） |
| 本体の完成品の作り | 土台 `python:3.12-slim`・利用者 `appuser:appgroup`（`backend/Dockerfile:1,28,31`）。置き場の所有者を配備が `appuser:appgroup` に直すため、専用の完成品も**同じ利用者名**にする必要がある（ADR-1055 の教訓） |
| 倉庫への送り方（本体） | 個人の鍵（classic PAT・`secrets.GHCR_PUSH_TOKEN`）。`GITHUB_TOKEN` に倉庫の権限を与えない方針（`.github/workflows/build-images.yml:27` に明記） |

## 非公開側で用意したもの（実測済み）

`GEN-RYU-System/phone-secretary`（組織・非公開・GitHub 側で確認）に、受付専用の完成品の作り方と
組み立ての仕組みを置いた。組み立ては**送る前に完成品を起動して**次の2点を確かめる関門を持つ。

- 受付が起動して健康状態を答えること
- **鍵なしで端末向けの経路を叩くと 401 を返すこと**（素通しの受付が倉庫に上がらないようにする）

実測（2026-11-30 の実行 46330610617）: 両方を満たして送信に成功。
`main` の札の指紋は `sha256:34ca2ee3…`。倉庫への入り方は `GITHUB_TOKEN`（その場限り・
このリポジトリ限定）で通った＝本体のように個人の鍵を増やす必要がなかった。
