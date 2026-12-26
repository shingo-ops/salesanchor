# 設計 — gha-exporter のメモリ上限を 64M → 128M（2026-12-03 Opus・PO 承認 12/3「1」・反映は 12/4 の7日目の確認の後）

状態: 設計案作成済み・同一AIの自己審査済み・PO 承認済み（12/3「1」）・クラウドの担当が実装済み（447a8f3f）・prod2 への反映は未実施。根拠は docs/handoff/gha-exporter-memory/recon.md。実装カードは docs/handoff/gha-exporter-memory/card.md。

## 0. 発端
- 監視サーバー担当の毎日の確認 4日目（12/1）が、gha-exporter の再起動回数 +1 で × になった。原因はこの部品が自分の箱のメモリ上限 64MiB に当たって止められたこと（recon.md「止まった事実」）
- PO 12/3「1」: この止まりは loki と同じく合否に数えない。そのうえで上限を 128MB に上げる設計を作り、反映前に PO に見せる

## 1. KGI（PO 承認済み 12/3 の方針を数で表したもの・数値は本書で提案）
- G1: 反映後 14 日間の gha-exporter のメモリ上限停止が 2 回以下（反映前の直近 30 日は 9 回 = 14 日あたり約 4.2 回）

## 2. 対象と対象外
- 対象: docker-compose.monitoring.yml の2行。128 行の `memory: 64M` を `memory: 128M` にする。environment に `GOMEMLIMIT=120586240` を足す（PO 12/3「1」で同時に入れると決定）。リポジトリと prod2 の写しの両方
- 対象外（別テーマ。recon.md 追加調査 F1〜F5）: 11/01 の落ちの連続（部品の不具合・作り手に直し無し）、再起動ごとの二重計上、prod1 に残る同じ部品（ADR-080 と食い違い）、prod2 の記録の大きさの上限、cpus、部品の版

## 3. 変更前後
```
変更前  docker-compose.monitoring.yml:108-111  environment: GHA_APP_ID / GHA_APP_KEY_FILE / GHA_OWNER
変更後  同上に1行追加                         - GOMEMLIMIT=120586240
変更前  docker-compose.monitoring.yml:128          memory: 64M
変更後  docker-compose.monitoring.yml:129          memory: 128M（1行足すため行番号が1つ下がる）
```
120586240（=115MiB）の根拠: 128MiB の約 10% 下（Go 公式 https://go.dev/doc/gc-guide「5〜10% の余裕」）。単位付きの書き方は Context7 で確かめられなかったため、単位なしのバイト数で書く。
注意: Go 1.19 の公開文書は「数十MB以下の上限は守られにくい」と書く（https://go.dev/doc/go1.19）。115MiB は効き目が保証されない。効き目は K4 の停止回数で測る
prod2 の空き: 12/1 時点 available 2337MB（daily-04.txt:7）。増える分は最大 64MiB で、下限 500MB に対して十分。

## 4. 反映の手順（順番どおり。1つでも想定と違えば止めて PO へ）
前提（前例 docs/handoff/outage-recovery-watch/card-bin2.md §8 と同じ形）:
- prod2 の /opt/salesanchor-monitoring は制限付きの鍵では書けない。書き込みは無制限鍵（ssh の接続名 prod2・利用者 ubuntu）を使う。
- 無制限鍵は、PO の同意票（ADR-1033）に「1」を受けた Opus だけが使う。自動の許可判定に止められたら言い換えず、PO に `!` での実行を頼む。
- 反映前に、prod2 で gha-exporter 以外の箱の名前と再起動回数を `docker ps -a --format '{{.Names}}'` と `docker inspect --format '{{.RestartCount}}'` で控える（K3 の比べる元）。

1. PR を main へ合流する。合流は手順2〜6と同じ時間帯に続けて行い、09:23 の設定ずれの見回りより前に手順6まで終える（マージから反映までに見回りを挟むと MonitoringConfigDrift の warning が1件鳴る。鳴ったら反映後に monitoring-config-drift.yml を workflow_dispatch で流し直し、0 に戻ったことを確かめる）
2. prod2 で控え: `mkdir -p /opt/salesanchor-monitoring/backups/gha-exporter-128m && cp -p /opt/salesanchor-monitoring/docker-compose.monitoring.yml /opt/salesanchor-monitoring/backups/gha-exporter-128m/docker-compose.monitoring.yml.bak-20261204` の後、元と控えの sha256 を出し、マージ commit の1つ前（`git show <マージcommit>^1:docker-compose.monitoring.yml | shasum -a 256`）と一致することを確かめる
3. 写す: 手元で `git show <マージcommit>:docker-compose.monitoring.yml > /tmp/CC報告ファイル/gha-128m/docker-compose.monitoring.yml` → `scp` で prod2 の `/opt/salesanchor-monitoring/tmp-gha-128m/` に送る → prod2 で `install -m 644` で本番の場所に置く → 置いたファイルの sha256 が手元の版と一致することを出す → `docker compose -f docker-compose.monitoring.yml config -q`（書式の検査。落ちたら §6 で戻す）
4. 試し: `cd /opt/salesanchor-monitoring && docker compose -f docker-compose.monitoring.yml --dry-run up -d --no-deps --no-build gha-exporter` → gha-exporter だけが作り直しになること
5. 本番: 同じ命令から `--dry-run` を外して流す
6. 確認（§5 の K1〜K3）

時期: 12/4 04:30 の 7日目の確認が終わってから、09:23 の見回りの前（確認の数字を動かさないため・見回りの警報を出さないため）。

## 5. 受け入れ基準
| 基準 | 検証方法 |
|---|---|
| K1 箱の上限が 134217728、かつ環境に GOMEMLIMIT=120586240 がある | `docker inspect … --format '{{.HostConfig.Memory}}'` と `{{range .Config.Env}}` で GOMEMLIMIT の行だけ表示 |
| K2 prod2 の compose が main と同じ | sha256 一致、翌 09:23 のずれ確認が 0 |
| K3 作り直し後 5 分以内に healthy・Prometheus で up{job="gha-exporter"}=1・gha-exporter 以外の全部の箱（前提で控えた名前の一覧）の再起動回数が反映前と同じ | docker inspect と Prometheus の照会 |
| K4 = G1 反映後 14 日で上限停止 2 回以下 | カーネル日誌の CONSTRAINT_MEMCG かつ Killed process gha-exporter の行数 |

## 6. 戻し方
控えを /opt/salesanchor-monitoring/docker-compose.monitoring.yml に戻し、§4 手順5 と同じ命令を流す。リポジトリは revert の PR。

## 7. 弊害・トレードオフ
- 本数は ref ごとに増え続けて消えないため、128MiB でも止まりは無くならない。間隔が延びるだけ（recon.md「なぜ増えるか」）
- 止まっても 10 秒ほどで自動で戻る。ただし戻った直後に直近2時間の走り（11/29 は 150 件）を数え直すため、CI の件数グラフが再起動1回ごとに多く出る（recon.md F4。前の版のここの「崩れない」は誤りだったので直した）。止まる回数が減ればこの多く出る回数も減る
- GOMEMLIMIT の弊害: 上限に近づくと GC が CPU を最大約 50% 使う（同ガイド）。cpus 0.25 の箱では1分ごとの集めが遅れる場合がある。見るもの: 「Finished collecting」と次の「Started」の間隔が60秒前後のままか
- 反映のとき約 10 秒数字が取れない

## 8. PO に聞くこと
決定済み（PO 12/3「1」）: GOMEMLIMIT を同時に入れる。以下は決定前の説明の記録。
Go 公式（https://go.dev/doc/gc-guide）は箱の上限の 5〜10% 下に置くことを勧める。入れると上限近くで GC が早めに動き、止まるまでの間隔がさらに延びる見込み。弊害は上限に近づくと GC が CPU を最大約 50% 使う（同ガイド）。cpus 0.25 の箱では数字の取り込みが遅れる場合がある。

## 外部・過去事例
- 過去事例: loki が同じく自分の上限で止まる件は合否から外して運用（PO 12/3）
- 外部の実測事例は使っていない。理由: 必要なのは自分の部品の本数と メモリの実測で、それは recon.md にある

## 維持の仕組み
- 守り手: .github/workflows/monitoring-config-drift.yml（リポジトリと prod2 の設定の食い違いを毎日 09:23 に見つける）
- 毎日の確認（ops-trial 05-daily-read.sh）が再起動回数を数え続ける
- ずれの見張り（monitoring-config-drift.yml）がリポジトリと prod2 の食い違いを毎日見つける

## 自己審査（同一AIによる自己審査）
判定: APPROVE（設計として）。PO の反映承認は別。12/3 追加調査で §7 の誤り1件を直した。
- 本書で直るのは止まりの原因のうちメモリ上限の分だけ。11/01 の落ちの連続と回数制限切れは直らない（対象外に明記）
- 既存の決定記録との矛盾なし（64M を決めた記録が無いことを recon で確認）
- 反映命令は試しの形で触る範囲を確かめ済み
- 受け入れ基準はすべて命令で数えられる
