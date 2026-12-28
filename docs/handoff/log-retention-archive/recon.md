# recon: 記録（ログ）の保管期間 90 日と、古い記録の別保管（2026-12-28）

- 状態: 設計の前の現在地調べ。Opus（設計役）が手元で実物を読み、数を測った。
- きっかけ: PR #5979（celery の記録から Discord の鍵を伏せる）の K5 確認の中で、Loki に鍵入りの行が残っていて、しかも消えない設定だと分かった（PR #5979 のコメント 8137014046）。
- PO の願い（原文の要約。原文は会話記録）: すぐ見られる場所は 90 日だけにする。90 日より古い記録は別の場所に分けて、簡単には見られないようにする。90 日以内の記録も、鍵やパスワードを平文で残さない。同じ VPS の中でも、ログインを破られただけでは中身を読めないようにする。

## 1. 既存 ADR の検索結果

| ADR | 関係する所 | 本件との関係 |
|---|---|---|
| ADR-080 | `docs/adr/ADR-080-monitoring-vps-separation.md:154` 「Loki retention: `retention_period: 14d`（4GB VPS の場合）を明示的に設定すること」 | 保管期間を決めた正本。実物は 14d でも 30d でもなく「無期限」（§3）。ADR と実物が食い違っている。 |
| ADR-080 | 同 `:170` prod2 の `monitoring-tunnel.service` が `-R 0.0.0.0:13100:127.0.0.1:3100` で Loki へ転送 | 記録の通り道。変えない。 |
| ADR-081 | `docs/adr/ADR-081-monitoring-vps-final-operational-design.md:35` Loki は promtail から受信 | 構成の正本。変えない。 |
| ADR-1024 | `docs/adr/ADR-1024-ai-readonly-db-path.md:34`・`:102` AI の読み取り専用 DB の記録（AUDIT 行・postgres の SQL 本文）が auth.log → promtail → Loki に残る | **監査の記録が Loki にある**。90 日で消すと、それより古い監査記録は別保管の方にしか無くなる。別保管に欠けが出てはいけない理由になる。 |
| ADR-1024 | 同 `:103` 「DB のエラー文に値が載り、postgres のログから Loki に入る道は範囲外。別件とする」 | 伏せ字の対象に関係する残りの危険。 |
| tokens | `monitoring/tokens.yml:56-58` retention loki "30d"・prometheus "30d" | 数の正本の写し。実物とずれている。 |

`docs/adr/FEATURE-INDEX.md` の「監視」行: ADR-069／070／077／079／080／081／124。保管期間・別保管・伏せ字を決めた ADR は無い（`git grep -il loki -- docs/adr` は ADR-012・080・081・1024・1037 の 5 件。どれも保管期間の実装を決めていない）。

## 2. 記録の通り道（実物）

| 段 | 場所 | 根拠 |
|---|---|---|
| 集める | prod1 の Promtail 3.6.11 | `docker-compose.exporters.yml:85-108` |
| 集める設定 | 4 つの係: docker、nginx_error、ssh_auth（`/var/log/auth.log`、job sshd）、containers（job containerlogs、`/var/lib/docker/containers/*/*log`） | `monitoring/promtail/promtail.yml`（87 行） |
| containers の加工 | json（output・stream・attrs）→ json（tag）→ regex（container_name）→ labels → match（discord-gateway）→ output | 同上。**伏せ字の段は無い** |
| 送る | SSH 逆トンネルで `http://host-gateway:13100/loki/api/v1/push` | 同上・docs/adr/ADR-080-monitoring-vps-separation.md:170 |
| ためる | prod2 の Loki 3.7.2（1 台で全部を兼ねる形・ファイル保存 `/loki/chunks`・tsdb v13・索引 24h） | `docker-compose.monitoring.yml:226-249`、`monitoring/loki/loki-config.yaml:1-44` |
| 見る | Grafana（`https://app.salesanchor.jp/grafana`）のデータ元経由 | 読み取り専用の鍵で実際に問い合わせて確かめた |

- Loki の口は `docker-compose.monitoring.yml:238-239` で `"3100:3100"`（全部の宛先で開く書き方）。ただし Mac から `http://49.212.160.98:3100/ready` に 8 秒で応答なし（curl rc=28、2026-12-28）。外からは届かない（壁で止まっている）。中の設定は `auth_enabled: false`（`monitoring/loki/loki-config.yaml:2`）で、届けば誰でも読める作り。
- Loki のメモリ上限は 256MB・CPU 0.5（`docker-compose.monitoring.yml:243-247`）。

## 3. 今の保管期間の設定（本番で動いている値）

Grafana 経由で本番の Loki の `/config` を読んだ（全文: scratchpad の loki_config.txt。鍵は含まない）。

| 項目 | 本番の値 | 意味 |
|---|---|---|
| `compactor.retention_enabled` | `false` | **消す係が止まっている** |
| `limits_config.retention_period` | `30d` | 書いてあるが効いていない |
| `compactor.delete_request_store` | `""`（空） | 消す依頼の置き場が無い |
| `compactor.working_directory` | `/loki/compactor` | |
| `compactor.retention_delete_delay` | `2h0m0s` | |
| `limits_config.max_query_length` | `30d1h` | 1 回で問い合わせられる幅 |
| `limits_config.max_query_lookback` | `0s` | 遡りの制限なし |
| `limits_config.reject_old_samples_max_age` | `1w` | |

公式資料（Context7 `/grafana/loki`、2026-12-28 照会）:
- `retention_period` は「compactor の `retention_enabled` が true のときだけ効く」（shared/configuration.md の limits_config）。
- 消す設定を入れるときは `delete_request_store` も要る（operations/storage/logs-deletion.md、upgrade-3.x.md）。
- 記録の一部を消す API（`/loki/api/v1/delete`）も retention を有効にしたときだけ使える（logs-deletion.md）。
- 設定例（operations/storage/retention.md）: `compactor: {working_directory, delete_request_store, retention_enabled: true}` と `limits_config: {retention_period, max_query_lookback}`。

**結論（事実）: いまの記録は消えずに残り続けている。**

## 4. 記録の量と古さ（測った値）

Loki の索引の統計（`/loki/api/v1/index/stats`、Grafana 経由、2026-12-28）:

| 期間 | 量（圧縮前） | 行数 |
|---|---|---|
| 07-20〜08-19 | 197MB | 172 万行 |
| 08-19〜09-18 | 344MB | — |
| 09-18〜10-18 | 474MB | — |
| 10-18〜11-17 | 662MB | — |
| 11-17〜12-17 | 669MB | 494 万行 |
| 12-17〜12-28 | 251MB | — |
| 合計 | 約 2.6GB | |

- 一番古い記録: 2026-07-25 ごろ（07-01・07-15 は 0 行、07-25 は 1 日 64,987 行）。
- 直近 25 日にある係の名前: containerlogs、sshd。
- 90 日にすると、今あるうち 2026-09-29 より前（約 1.0GB 分）が別保管へ回る対象になる。

## 5. 置き場所の余裕（測った値）

| 機械 | 空き | 根拠 |
|---|---|---|
| prod2（監視用） | 197G 中 34G 使用・154G 空き。RAM 3.8Gi・使える 2.2Gi。起動 162 日 | 読み取り専用の鍵の `df`・`free`・`uptime`（2026-12-28） |
| prod2 の減り方 | 11/28 168.2GB → 12/28 165.0GB（月 約 3GB） | Prometheus の空き容量の値 |
| prod1（アプリ用） | 52.7GB 中 15.3GB 空き | Prometheus の空き容量の値 |
| Loki の入れ物 | メモリ 176MB／256MB（68.8%） | `docker stats`（2026-12-28） |

→ 置き場所の広さは足りる。危ないのは Loki のメモリ（消す係を動かすと仕事が増える）。

## 6. 鍵の形の行が今どれだけあるか（測った値）

- 鍵入りの行は prod2 の Loki にだけ見つかった（GitHub の PR の文: 0 件、手元の作業メモ: 0 件）。prod1 の docker の記録ファイル（json-file、`docker-compose.yml` の logging で 20MB×5 など）は **まだ確かめていない**。
- Discord の送り先の鍵の形（`discord(app)?.com/api/webhooks/<数字>/<20 字以上>`）: 12/28 12:00 から 1 日ずつ遡った行数 = 0, 0, 0, 1, 1, 9, 1（合計 12）。直近 3 日（12/25 12:00〜12/28 12:00）は 0 行。12 行はすべて 12/21 12:00〜12/25 12:00 の間で、PR #5979 の本番反映（12/25）の前後にあたる。
- ほかの形の結果は §8。
- 26 週を 1 週ずつ数える方法は、16/26 回が空の応答（問い合わせが時間切れ）で使えなかった。Loki のメモリを守るため止め、1 日ずつ 7 日に切り替えた。

## 7. Promtail の寿命（公式資料）

- Promtail は Loki 3.0 から非推奨、2026-03-02 で保守終了、Loki 3.7.3 で取り除かれた。後継は Grafana Alloy（移行の道具あり）。いま使っている 3.6.11 は保守の外。
- Promtail には記録の文字を置き換える `replace` 段がある（正規表現でつかんだ部分を置き換える）。公式の実装（`clients/pkg/logentry/stages/replace.go`）では **かっこでつかんだ部分だけ** を置き換える。かっこの無い式では何も変わらない。
- Alloy への移行は本件と別のテーマにする（本件で同時に変えると、変えたものが 2 つになり効き目を分けて測れない）。

## 8. 鍵の形の行数（2026-12-28 測定・行数だけ。中身は出さない）

12/28 12:00 から 1 日ずつ 7 日遡った行数（左が新しい日）。問い合わせの失敗は全部 0 回。数え方は scratchpad の secretscan1d.py（Grafana 経由の `count_over_time`）。

| 形 | 7 日の行数 | 日ごと | 出た係 |
|---|---|---|---|
| Discord の送り先の鍵 | 12 | 0,0,0,1,1,9,1 | containerlogs |
| `password=` などの値 | 2 | 0,0,0,2,0,0,0 | containerlogs |
| URL の `?token=`・`?code=`（16 字以上） | 19 | 0,0,14,0,3,0,2 | containerlogs |
| redis の URL のパスワード欄 | 273 | 8,8,92,4,44,72,45 | containerlogs |
| うち、redis のパスワード欄が `*` 以外で始まる（平文） | 0 | — | — |
| Bearer・JWT・Google／OpenAI／GitHub の鍵・`secret=` など・postgres の URL のパスワード | 0 | すべて 0 | — |

- redis の 273 行は、全部がすでに伏せ字（PR の redis-log-mask の `***`）。平文は 0 行。
- URL の 19 行の場所の内訳（値は出さない）: 登録の招待の札 `/api/v1/public/register` 8・`/register` 2・`//app.salesanchor.jp/register` 4（計 14、`token=`）、データ削除の状況確認 `/deletion-status` 系 5（`code=`）。
- **数えたのは直近 7 日だけ**。2026-09-29〜12-21 の 90 日以内の残りの日は、まだ数えていない（26 週まとめての数えは時間切れで使えなかった。§6）。

## 8b. 設定が本番にどう届くか（実物）

| 対象 | 届き方 | 根拠 |
|---|---|---|
| prod1 の Promtail の設定 | リポジトリのファイルを 1 本だけ差し込む形 `./monitoring/promtail/promtail.yml:/etc/promtail/config.yml:ro` | `docker-compose.exporters.yml:85-89` |
| prod1 の Promtail の入れ替え | 本番反映のたびに `docker compose up -d --no-build --no-deps node-exporter promtail`（入れ物の設定が変わらなければ作り直さない） | `.github/workflows/deploy.yml:569-570`、COMPOSE_FILE は `.github/workflows/deploy.yml:466` |
| Promtail の読んだ位置の控え | 入れ物の中の /tmp/positions.yaml（作り直すと消える） | `monitoring/promtail/promtail.yml:8-9` |
| prod2 の Loki の設定 | `.github/workflows/deploy.yml` では届かない。`/opt/salesanchor-monitoring` に人が置く | `.github/workflows/deploy.yml` に prod2 の監視設定の配置なし（grep 0 件） |
| prod2 の置き忘れの見張り | 毎日 00:23Z、prod2 で動く GitHub の作業係（`self-hosted, salesanchor-vps`）が 6 本を比べる。Loki の設定も入る | `.github/workflows/monitoring-config-drift.yml:6-8,21,35`、`monitoring/scripts/check_config_drift.sh:16-23` |
| prod2 で動く GitHub の作業係 | `/opt/salesanchor-monitoring` を読み、`127.0.0.1:9091` に送れる＝**prod2 の中で動いている** | `monitoring/scripts/check_config_drift.sh:10,13` |
| SSH で 1 回だけ動かす前例 | `appleboy/ssh-action@v1` で 49.212.160.98 へ | `.github/workflows/setup-pgw.yml:15-18` |

- 【未確認】1 本だけ差し込んだファイルは、git が書き換えると入れ物の中は古いままになることがある（差し込みは元の実体を指すため）。Promtail の設定を変えたら、入れ物を作り直さないと効かない前提で設計する。
- 【未確認】prod2 の作業係の利用者名・docker を使えるか・age や logcli が入っているか。

## 8c. Loki の消す API の決まり（公式資料。Context7 `/grafana/loki`、2026-12-28）

- `POST /loki/api/v1/delete`（`query` に行の絞り込みも書ける、`start`・`end`）。retention を有効にしたときだけ使える。
- `limits_config.deletion_mode`: `disabled`（消す API は 403）、`filter-only`、`filter-and-delete`（既定）。**retention を有効にすると、既定では消す API が開く**。
- `delete_request_cancel_period` 既定 24h（その間は取り消せる）。消したものは戻せない。

## 8d. 関係しないと分かったもの

- `scripts/archive_audit_logs.sh` は DB の監査表（audit_logs）を 90 日で CSV に移す道具。Loki とは関係ない。
- prod1 の docker の記録ファイルは大きさで回る（`docker-compose.yml:38,61,194,225,330,371,422,477,504,539,578` に max-size 5m〜20m、計 11 か所）。元の平文は長くは残らない。全部のサービスに付いているかは未確認。
- prod1 では逆トンネルの口が `0.0.0.0:13100` で開く（docs/adr/ADR-080-monitoring-vps-separation.md:170）。外から届くかは未確認（本件の範囲外の危険として記す）。

## 9. 分かっていないこと

| 項目 | 状態 |
|---|---|
| prod1 の docker の記録ファイルに鍵の行があるか | まだ確かめていない |
| prod2 の root 権限で使える道具（age が入れられるか、cron の有無） | まだ確かめていない（読み取り専用の鍵では見られない） |
| 既存の外への控え（`scripts/backup_to_s3.sh`、s3://salesanchor-backups）が動いているか | まだ確かめていない |
| 2026-09-29〜12-21 の鍵の形の行数 | まだ数えていない（便3の前に数える） |
| 1 日分を書き出すときの Loki のメモリと時間 | まだ測っていない（便2の試しで測る） |
| prod1 の `13100` の口に外から届くか | まだ確かめていない（範囲外） |
