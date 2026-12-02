# 開発の依頼口（devreception）を本番に出す — 設計

| 項目 | 内容 |
|---|---|
| 仕事名 | dev-bridge-devreception |
| 状態 | 設計（2026-12-02）。実装はこの PR の差分そのもの |
| 対象ADR | ADR-1094（電話秘書の受付を VPS に置く。入口・置き場・付け足しの作法の正本）／ADR-137（nginx 設定変更時の作り直しと自動の戻し）／ADR-133（変数経由の `proxy_pass` と resolver）／ADR-1052（nginx の設定検査） |
| 設計仕様書 | 対象外（この変更は既存の入口に経路を足すだけで、新しい業務領域の仕様を作らない） |
| 仕組みの正本 | `GEN-RYU-System/phone-secretary` の docs/dev-bridge/design.md（別リポジトリ）（方式の比較・OAuth の方式・実測） |
| 相方 | [recon.md](recon.md)・[review-opus.md](review-opus.md) |

## 1. 決めたこと

**住所は増やさない。`secretary.salesanchor.jp` の「パス」で分ける。**

```
ChatGPT ──HTTPS──► secretary.salesanchor.jp
                     ├─ /<乱数>/mcp ほか            → phone-secretary-mcp:8766   （既存・1文字も変えない）
                     ├─ /.well-known/oauth-*（接尾辞なし） → phone-secretary-mcp:8766   （既存・変えない）
                     └─ /devbridge/...               → phone-secretary-devreception:8866（新設）
                        /.well-known/oauth-*/devbridge…
```

### 1-1. なぜ別ドメイン（`dev.salesanchor.jp`）にしないか

DNS と証明書の新規手配が増える（証明書の初回発行は VPS 上の操作で、PO にしかできない）。
**パスで分けても、分離は保たれる**：権限の区分（`dev:exec`）・鍵・容器・プロジェクト名・記録・
ChatGPT 側のコネクタは全部別。失うのはホスト名が同じという点だけで、
どちらにしても同じ VPS・同じ nginx・同じ証明書に載る。

### 1-2. なぜ `devbridge` という固定の文字列を使うのか

`devreception` も電話秘書も `/<乱数>/...` という**同じ形**の経路を持つので、
nginx は中身（乱数）を知らずには振り分けられない。そこで**秘密でない固定の名前空間**を1つ挟む。

- `devbridge` は秘密ではない（`curl` の例や CI のログに出ても困らない）
- **秘密は乱数の部分だけで、それは nginx の設定には一切現れない**
- `^~`（静的な前置詞一致）なので、一致した時点で確定し、既存の `location /` と競合しない

### 1-3. 検討して採らなかった案

| 案 | 採らない理由 |
|---|---|
| 開発口も `/<乱数>/mcp` にして、nginx が「まず開発口に投げて404なら秘書に回す」 | **秘書の全トラフィックが開発口の生死に引っ張られる**。開発口が落ちていると `/mcp` 宛の**すべて**が開発口への接続失敗を経由する。「開発の口が壊れても電話秘書は止まらない」という大前提を壊す |
| 乱数の経路名を nginx の設定に直接書く | 秘密をバージョン管理に残すことになる。容器を作り直して乱数が変わるたびに nginx も直す必要が生じる |
| 本体の `docker-compose.yml` に容器を足す | **仕組みが違う**（recon.md 2-1）。電話秘書も専用ファイル＋別プロジェクトで動いている。本体に足すと `--remove-orphans` の対象になり、必須変数の書き方では**変数を設定するまで配備が全部止まる** |

## 2. 振り分けの実測（本番に触る前の検算）

`nginx 1.28.3` を作業環境に入れ、**本番の `nginx.conf` の該当ブロック（923〜977行目）をそのまま取り出して**
手元で組み、提案の差分を足して測った。TLS 関係だけ手元用に外し、**location の一致規則は1文字も変えていない**。
片方の上流は秘書の替え玉、もう片方は**本物の `devreception`**。

### 2-1. 両方が起きている状態

| 叩いた経路 | 届いた先 |
|---|---|
| `/<乱数>/mcp` | **秘書** |
| `/<乱数>/device/pull` | **秘書** |
| `/.well-known/oauth-authorization-server`（接尾辞なし） | **秘書** |
| `/.well-known/oauth-protected-resource`（接尾辞なし） | **秘書** |
| `/health` | **404**（既存の規則が生きている） |
| `/devbridge/<乱数>/mcp` | **開発口** |
| `/devbridge/oauth/authorize` | **開発口** |
| `/.well-known/oauth-authorization-server/devbridge` | **開発口** |
| `/.well-known/oauth-protected-resource/devbridge/<乱数>/mcp` | **開発口** |

### 2-2. 開発口を止めた状態（大前提の検算）

| 叩いた経路 | 結果 |
|---|---|
| 秘書の `/mcp` | **200（無事）** |
| 端末の `/device/pull` | **200（無事）** |
| 秘書の鍵の案内 | **200（無事）** |
| 開発口の経路 | **503 unavailable** |

→ **「開発の口が壊れても電話秘書は止まらない」が実測で成立した。**

## 3. 配備の形（既存の作法をそのまま踏む）

| 段 | 足すもの | 失敗したときの振る舞い |
|---|---|---|
| 完成品の受け取り | `scripts/deploy/pull-images.sh` に開発口のひとかたまり | 警告を出して**本体の反映は続ける** |
| 起こす | `.github/workflows/deploy.yml` の段 `Start phone-secretary-devreception` | `continue-on-error`＋`exit 0`。**アプリも電話秘書も止めない** |
| 合言葉 | `.github/workflows/deploy.yml` の段 `Setup devreception passphrase from secret` | 秘密が未登録なら何もしない（認可画面は拒否のまま） |

**未設定のときに何も起きないこと**を設計の要にした。

- GitHub の変数 `PHONE_SECRETARY_DEVRECEPTION_IMAGE` が未設定 → 受け取りも起動も**何もしない**
- `devreception.env` が無い → 起こさない（警告のみ）
- 秘密 `SECRETARY_DEV_PASSPHRASE` が未登録 → 合言葉を設定しない

→ **この PR がマージされただけでは、本番の振る舞いは変わらない**
（`/devbridge/` が 503 を返すようになるだけ。そこを叩くものは今は存在しない）。

## 4. 安全の決め事

| # | 決め事 | 実装 |
|---|---|---|
| 1 | 開発口から DB・redis に届かない | `frontnet` だけに入れる（`backnet` に入れない）。起こす段で probe して届いたら警告（K4 と同じ） |
| 2 | 開発口の鍵の置き場が秘書のものと混ざらない | 容器の `SECRETARY_DATA_DIR=/data/oauth`。開発口側が**起動時に検査して、開発口の置き場の外を指していたら起動を中止**する |
| 3 | 合言葉は別 | 秘密も置き場も別（秘書の `SECRETARY_PASSPHRASE` は触らない） |
| 4 | 固定トークンの退避路は本番で使わない | `SECRETARY_DEV_ALLOW_STATIC_TOKEN` を設定しない（未設定なら一切受け付けない作り） |
| 5 | 容器の守り | `read_only`・`cap_drop ALL`・`no-new-privileges`・`mem_limit 256m`・ポートは公開しない |
| 6 | 置き場の所有者 | 起こす段で `appuser` に直す（既存の段と同じ。直さないと起動を繰り返す） |
| 7 | **流量の枠を分ける** | 開発口は専用の `limit_req` の枠（`zone=devreception`）を使う。電話秘書の枠（`zone=phone_secretary`）と共有しない | `/security-review` の指摘を受けて直した。枠は送り元ごとで、開発口と秘書は**どちらも ChatGPT から来るので同じ鍵になる**。共有すると開発の依頼が立て込んだときに**秘書の呼び出しが 429 になる**＝開発の都合で本番の電話が止まる |
| 7 | 現物をログに残す | `docker inspect` で**実際に起きた容器の完成品**を出す（2026-11-30 の停止の教訓） |

## 5. 戻し方

| 戻したいもの | 手順 |
|---|---|
| 開発口だけ止める | `docker stop phone-secretary-devreception`（電話秘書・本体に影響なし） |
| 入口も戻す | この PR を revert して配備（`nginx/**` の変更なので ADR-137 の作り直しと自動の戻しが効く） |
| 承認を厳しくする | 端末側の設定を `device` に変えるだけ（コードの変更不要。仕組みの正本側の設定） |

## 6. この PR の後に必要な手配（PO）

1. GitHub の変数 `PHONE_SECRETARY_DEVRECEPTION_IMAGE` に完成品の居場所を登録
2. GitHub の秘密 `SECRETARY_DEV_PASSPHRASE` に開発口専用の合言葉を登録
3. VPS に `/home/ubuntu/.config/salesanchor/devreception.env` と
   `/home/ubuntu/.config/salesanchor/devreception/data` を用意
4. ChatGPT に**別のコネクタ**として登録（住所は開発口の MCP の URL。鍵の取り方は ChatGPT が自分で見つける）

**1〜3 が済むまで、この PR は本番の振る舞いを変えない。**

## 7. 外部・過去事例の参照と我々への応用

| 出どころ | 何を学んだか | この設計への応用 |
|---|---|---|
| **自リポジトリ ADR-1094（電話秘書の受付を VPS へ）** | 付け足しの機能は「専用の compose ファイル＋別プロジェクト名＋`.github/workflows/deploy.yml` の専用の段」で起こし、**失敗してもアプリの反映を止めない**（`continue-on-error`＋警告だけ出して `exit 0`） | その形をそのまま写した。本体の `docker-compose.yml` に足す当初案は捨てた |
| **自リポジトリ 2026-11-30 の本番停止（受付が503を返し続けた）** | 真因は「意図（どの完成品を使うつもりか）」と「現物（`docker compose up` が実際に見た image）」が噛み合っていなかったこと | 起こす段で `docker inspect` して**実際に起きた容器の完成品**をログに残す |
| **自リポジトリ #5863 の実測** | 倉庫の鍵は「受け取りの間だけ」置く作法なので、容器を起こす段で `docker pull` しても**ログインしておらず必ず失敗する** | 完成品の受け取りは `scripts/deploy/pull-images.sh`（鍵がある段）に置いた |
| **自リポジトリ ADR-137・ADR-1052（nginx の設定配備）** | `nginx/**` の変更は、本番と同じ取り付けで `nginx -t` を通してから作り直し、443 がダメなら自動で元に戻す | 入口の追加はこの仕組みに乗せる。手元でも同じ検査（偽の証明書＋`nginx -t`＋421の数え合わせ）を先に通した |
| **自リポジトリ ADR-1055（置き場の所有者）** | 容器は `appuser` で動くので、host 側の `mkdir` のままだと受付が `path.txt` を書けず起動を繰り返す | 起こす段に `chown` を入れた |
| **RFC 9728 / RFC 8414（OAuth のメタデータ）** | 保護対象リソースは「resource のパスに well-known を挿入する」書式を許す。認可サーバーの情報も同様にパス挿入形が使える | 接尾辞つき（`.../devbridge/...`）の2経路だけを開発口へ振り、**接尾辞なしの素のパスは今までどおり秘書だけが答える**ので曖昧さが残らない |
| **外部（OpenAI 公式 "custom MCP server" ドキュメント）** | ChatGPT のコネクタで選べる認証は「OAuth」「認証なし」「OAuthまたは認証なし」の3つだけで、**静的トークンの入力欄が無い** | 固定トークンで繋ぐ案は成立しないと判明。開発口が自分で OAuth 2.1 を発行する形にした（認証の実装は電話秘書と同じ1つのファイルを使い回す） |

## 8. 維持の仕組み（壊れたら気づける形）

守り手: 設計担当（Opus）。入口と配備の段を変えるときは、下の表の仕組みが全部生きていることを確かめてから出す。

| 守りたいこと | 気づく仕組み | 壊すと何が起きるか |
|---|---|---|
| 入口の設定が壊れていない | `.github/workflows/nginx-config-check.yml`（PR ごと）＋ `.github/workflows/deploy.yml` の作り直し時の `nginx -t` と自動の戻し（ADR-137・ADR-1052） | PR が赤になる。配備時なら自動で元の設定に戻る |
| 421 の書き忘れが無い | `backend/tests/ops/test_nginx_case_api_guard.py`（11件） | PR が赤になる |
| `.github/workflows/deploy.yml` に `pull_request` を足していない | `.github/workflows/workflow-lint.yml` の整合性検査 | PR が赤になる |
| 開発口の鍵の置き場が秘書のものと混ざらない | **開発口が起動時に検査**し、開発口の置き場の外を指していたら起動を中止する（仕組みの正本側の実装） | 容器が起きず、警告が残る（秘書は無事） |
| 開発口から DB・redis に届かない | 起こす段の probe（届いたら警告。K4 と同じ） | 配備のログに警告が出る |
| 「意図」と「現物」がずれていない | 起こす段の `docker inspect`（実際に起きた容器の完成品をログに出す） | ログで食い違いが見える |
| 未手配のまま配備されても害が無い | 変数・`devreception.env`・秘密のいずれかが無ければ**何もしない**作り | 何も起きない（警告のみ） |
