# 審査記録（設計担当・Opus）— dev-bridge-devreception

| 項目 | 内容 |
|---|---|
| 審査日 | 2026-12-02 |
| 対象 | この PR の差分（`nginx/nginx.conf`・`docker-compose.devreception.yml`・`scripts/deploy/pull-images.sh`・`.github/workflows/deploy.yml`・この handoff 3本） |
| 区分 | **A**（ADR-1015 の「新機能＝今は無い状態を作るもの」に当たる。加えて危険パス `scripts/`・`deploy.yml` を含む） |
| 判定 | **APPROVE**（ただし**マージは PO の「GO #PR番号」を待つ**。ADR-135・ADR-136） |

## 1. 審査で確かめたこと（推測ではなく実測・一次情報）

| # | 確かめたこと | 方法 | 結果 |
|---|---|---|---|
| 1 | 既存の配備の仕組みを取り違えていないか | `pull-images.sh:66-92`・`deploy.yml:826-950`・`docker-compose.phone-secretary.yml` を読んだ | **当初案は取り違えていた**。本体の `docker-compose.yml` に足す案だったが、実体は**専用ファイル＋別プロジェクト＋ deploy.yml の専用の段**。直した（design.md 1-3） |
| 2 | 直した `nginx.conf` が文法として正しいか | `scripts/tests/nginx-case-api-guard.sh prepare` で偽の証明書を作り、`nginx 1.28.3` で `nginx -t` | **成功** |
| 3 | 421 の書き忘れ等の数え合わせ | `backend/tests/ops/test_nginx_case_api_guard.py` | **11件緑** |
| 4 | 振り分けが意図どおりか | 本番の 443 ブロックを手元に組み、上流を替え玉と本物にして9通り実測 | **全部一致**（design.md 2-1） |
| 5 | **開発口が落ちても秘書が無事か** | 開発口の容器を止めて実測 | **無事**（秘書は 200、開発口だけ 503。design.md 2-2） |
| 6 | `deploy.yml` が YAML として妥当か・段が増えているか | `yaml.safe_load` で読み、段の名前を確認 | **38段。足した2段を確認** |
| 7 | `pull-images.sh` の文法 | `bash -n` | **OK** |
| 8 | CI 設定の整合性（`deploy.yml` に `pull_request` を足していないこと等） | `workflow-lint.yml` の検査本体を抜き出して実行 | **全て正常** |
| 9 | 完成品（容器）が実際に作れるか | `GEN-RYU-System/phone-secretary` の CI | **成功**（倉庫へ送付済み） |
| 10 | 作業場所が最新起点か | `git rev-parse` で `origin/main` と一致を確認。`executor-preflight.sh` も `PREFLIGHT OK` | **一致**（本店の作業ツリーは12,588コミット遅れていたので**触っていない**） |

## 2. 設計として認めた理由

1. **既存を1文字も変えない形になっている。** `nginx.conf` は `location` を3つ**足すだけ**で、
   既存の `location /`・`location = /health`・`location = /__ps_unavailable` は無変更。
   電話秘書の compose・env・置き場・合言葉には一切触れない。
2. **未設定のときに何も起きない。** GitHub の変数・`devreception.env`・秘密のいずれかが無ければ、
   受け取りも起動も合言葉も**何もしない**（警告だけ）。
   → **この PR がマージされただけでは本番の振る舞いは変わらない**（`/devbridge/` が 503 を返すだけで、
   そこを叩くものは今は存在しない）。これが A 区分の変更としての安全性の核。
3. **失敗がアプリに波及しない作りを、既存の段からそのまま写している。**
   `continue-on-error` ＋ 警告だけ出して `exit 0`。
4. **2026-11-30 の本番停止の教訓を踏んでいる。**
   「意図」ではなく**現物**（`docker inspect` で実際に起きた容器の完成品）をログに残す。
   当時の真因は、意図の計算と `docker compose up` が見ているものが噛み合っていなかったこと。
5. **戻し方が3段ある**（容器を止める／PR を revert／端末側の設定だけ変える。design.md 5）。

## 3. 指摘して直させた点

| # | 指摘 | 直し |
|---|---|---|
| 1 | 本体の `docker-compose.yml` に容器を足す案だった。必須変数の書き方（`${VAR:?}`）のため、**変数を設定するまで配備が全部止まる**恐れがあった | 専用ファイル `docker-compose.devreception.yml` ＋ 別プロジェクト名 ＋ `deploy.yml` の専用の段（既存の作法）に直した |
| 2 | 完成品の受け取りを「起こす段」で `docker pull` する想定だった | `pull-images.sh` に移した（倉庫の鍵は受け取りの段にしか置かれない。`pull-images.sh:70-73` に明記されている既知の罠） |
| 3 | 置き場の所有者を直す手順が無かった | 既存の段と同じ `chown` を入れた（直さないと受付が `path.txt` を書けず起動を繰り返す） |

## 4. 残る弱さ（申告）

| # | 弱さ | 扱い |
|---|---|---|
| 1 | **開発口の認可は合言葉だけ**（電話秘書は「合言葉＋端末で人が許可」の二段構え）。**秘書より1段弱い** | 仕組みの正本側の設計で明記済み。後から足せる位置も記録済み |
| 2 | 操作の承認は**声でも通る**（PO 決定 2026-12-02） | 許可リストの天井（書き込みとテストまで。push・PR・デプロイは**作っていない**）・行ける場所の固定・上限・記録が残りの歯止め |
| 3 | **容器を本番の取り付けで起こすことは未実測** | `devreception.env` と置き場が PO の手配待ち。未設定なら起こさない作りなので、未手配のまま配備されても害はない |
| 4 | TLS・HTTP/2・SNI の判定は手元の検査では外した | **既存ブロックの中身で、足した差分は触っていない**。PR の `nginx-config-check.yml` が本番と同じイメージで通す |

## 5. マージの条件

- `nginx-config-check.yml` を含む必須チェックが緑であること
- **PO の「GO #PR番号」**（`deploy.yml` と `scripts/` を含むため。ADR-135・ADR-136）
- マージ後、`/devbridge/` が 503 を返し、**秘書の経路が 200 のままである**ことを外から確認する
