# 現在地把握 — gha-exporter のメモリ上限で止まる件（2026-12-03 Opus・読み取りのみ）

生出力は Mac の /tmp/CC報告ファイル/workresv/ に置いた（daily-04.txt、gha-04*.txt、gha-design-recon1〜9.txt）。prod2 には何も書いていない。

## 既存の決定記録・仕様の検索
- `git grep -i gha-exporter origin/main -- docs/adr/` → ADR-077（gha-exporter の導入。メモリ上限の記載なし: docs/adr/ADR-077-github-actions-metrics.md:44,72,85-86,106-107）
- docs/adr/FEATURE-INDEX.md:108 監視の行 → ADR-069/070/077/079/080/081/124。ADR-080 のメモリ記載は prod1 の空きの話のみ（docs/adr/ADR-080-monitoring-vps-separation.md:48,50,104,129）。gha-exporter の上限 64M を決めた記録は見つからない
- docs/ai-agents/lessons.d/20260721-server-resource-lessons.md: 「リポジトリ正本と prod2 実物（/opt/salesanchor-monitoring）は手動コピーでしか同期されない。マージ後は prod2 実物への反映＋読込実測までがスコープ」

## 設定の実物
- 正本: docker-compose.monitoring.yml（origin/main 31942f198）の gha-exporter 節 103-131 行。上限は 127-128 行 `memory: 64M` / `cpus: "0.25"`
- prod2 実物: /opt/salesanchor-monitoring/docker-compose.monitoring.yml。sha256 cd284efa…59db で main と一致（gha-design-recon2.txt:2）。git ではない手動の写し（recon1.txt:3-4）
- 起動中の箱の上限: Memory=67108864（64MiB）。再起動の決まり unless-stopped（gha-04b.txt:13）
- compose の箱の札: project=salesanchor-monitoring、working_dir=/opt/salesanchor-monitoring、config_files=上の1本（recon8.txt）
- ずれの見張り: .github/workflows/monitoring-config-drift.yml（毎日 09:23 JST）が monitoring/scripts/check_config_drift.sh で main と prod2 を比べる。compose を片方だけ変えると警報になる
- 部品: gravitational/gha-exporter v0.0.15、Go go1.25.4、GOGC=100、GOMEMLIMIT 未設定（recon3/4.txt）。設定できる項目は --sleep / --initial-window(既定2h) / --backfill だけで、ラベルを減らす項目は無い（gha-help.txt）

## 止まった事実
- 起動 2026-05-29 以後の再起動回数 161。うち日誌が残る 7/18 以後でカーネルのメモリ上限停止（CONSTRAINT_MEMCG・Killed process gha-exporter）が 24 回（gha-04c.txt:4-27）。残り 137 回の理由は日誌が無く未確認
- 直近 30 日の再起動は 9 回（Prometheus changes(process_start_time_seconds[30d])=9、recon4.txt）。11 月の停止日 11/3,5,7,10,12,14,19,25,30
- 11/30 06:53 の停止行: anon-rss 61468kB + file-rss 6528kB（gha-04b.txt:4）= 上限 64MiB に到達

## なぜ増えるか（実測）
- 出す数字の本数（scrape_samples_scraped）は再起動直後 1.6k〜6.6k → 約5日で 16〜18k → 停止で戻る（11/19 17969、11/25 16796、11/30 16190、12/3 12844。recon5.txt）
- 数字の札の種類（12/3 時点、recon6.txt）: ref 87 種、workflow 58、job 97、step 347、合計 12811 本。ref=main 2832 本、release ブランチ1本あたり最大約 870 本
- つまり新しいブランチで CI が走るたびに本数が足され、部品はそれを消さない。本数に比例して生きているメモリ（heap_alloc）が増える。30 日の最大 heap_alloc 53,318,232 バイト（recon4.txt）
- GOGC=100 では GC が次に動くまで生きている量の約2倍まで膨らむ（Go GC ガイド https://go.dev/doc/gc-guide 「Target heap memory = Live heap + (Live heap + GC roots) * GOGC / 100」）。生きている量が約30MBを超えると 64MiB に当たる
- 30 日の RSS 最大 74,784,768 バイトは上限 64MiB より大きい。測り方の違いと思われるが未確認

## 反映の命令の確かめ
- Docker Compose 公式（docs/reference/compose_up.md、Context7 /docker/compose）: 設定が変わった箱は `up` で止めて作り直す。deploy.resources.limits.memory は作るときに箱の Memory へ入る（pkg/compose/create.go setLimits）
- prod2 で `docker compose -f docker-compose.monitoring.yml --dry-run up -d --no-deps --no-build gha-exporter`（試しの形・変更なし）→ `Container salesanchor-monitoring-gha-exporter-1 Running`、exit 0（recon9.txt）。設定未変更なら作り直さない
- 箱の元の像 salesanchor-monitoring-gha-exporter:latest 0244a23f4a84 が prod2 にある（recon7.txt）。--no-build で作り直せる
- 控えの置き場 /opt/salesanchor-monitoring/backups/ がある（recon8.txt）
- Docker Compose v5.1.4（recon7.txt）

## 未確認
- 137 回の再起動の理由（日誌の期間外）
- 128MiB で何日もつか（本数の増え方はブランチの数で変わり、決まった割合ではない）

## 追加調査（2026-12-03 PO「不具合とエラーを省略せず確認」を受けて・読み取りのみ）
生出力: Mac の /tmp/CC報告ファイル/workresv/gha-v2/

### F1 部品の記録は 7/18 から先頭からは読めない
- `docker logs`（先頭から）は 2026-07-18T05:56:45Z で止まる（logs-full.txt 末尾）。`--since` も 0 行（logcheck2.txt）。`--tail` では 12/3 まで読める（logcheck3.txt）
- 7/18 14:52〜14:56 JST に機械が3回起動し直している（journalctl --list-boots、logcfg.txt）。壊れた行そのものは権限不足で未確認
- prod2 の箱は記録の大きさの上限が無い（LogConfig json-file・Config {}、logcfg.txt）。prod1 側は max-size 5m×2（docker-compose.yml:574-578）

### F2 再起動 161 回の内訳（`--tail 3000000` の 9/14 以降、starts-by-day.txt）
- 11/01 09:01〜11:52 UTC に 137 回。すべて `panic: counter cannot decrease in value`、collector.go:262（gha_workflow_elapsed_seconds に「更新時刻−作成時刻」を足す所。負の値で落ちる）。other-lines.txt
- 落ちるたびに直近2時間を集め直し、GitHub の回数制限（1時間5000回）を使い切った。403 の行 117 件、10:15〜12:41 UTC。その間 CI の数字は集まっていない
- どの走りが負の値だったかは未確認（今 GitHub で調べると更新<作成は 0 件。negative-runs.txt）
- 作り手側に同じ報告は 0 件。最新版は v0.0.15 のまま（upstream-issues.txt）
- 残りの再起動はカーネルのメモリ上限停止と日付が一致（9/20〜11/29）
- 9/30・10/30 の「giving up after 5 attempt(s)」3 件は再起動なしで次の回に続いた

### F3 数字が消えない仕組み（v0.0.15 のプログラムを読んだ事実）
- collector.go:19-60 の7種の数字はすべて ref（ブランチ名）を札に持つ。削除の処理は 0 件
- collector.go:68,179 走りの番号の表 seenRuns も消さない
- 設定項目に札を減らすものは無い（gha-help.txt）

### F4 再起動のたびに数字が二重になる
- 起動直後は直近2時間に終わった走りを全部数え直す（collector.go:117-126、--backfill）
- 11/29 21:53:48 の再起動直後に数えた 150 件は、150 件とも停止前に数え済み（after.txt と before.txt の重なり 150）
- 画面は increase() で数える（github-actions-ci.json:95,146 ほか、monitoring-main.json:1269）。0 に戻った後の増加は足されるため、再起動1回ごとに約150件が多く数えられる

### F5 本番アプリ側（prod1）にも同じ部品が動いている
- astro-webapp-gha-exporter-1、2026-09-27 作成、11/09 から再起動 0 回、上限 128MiB、今 108.9MiB（prod1-gha2.txt）
- GitHub の鍵（App ID）は prod2 と同じ（指紋一致、appid-compare.txt）。回数制限を両方で分け合う
- これを集めている所は無い（prod1 に Prometheus 無し、prod1-ps.txt。prod2 の集め先は gha-exporter:8080 だけ）
- ADR-080（docs/adr/ADR-080-monitoring-vps-separation.md:34）は gha-exporter を監視サーバーへ「移動するもの」と定める。prod1 に残っているのはこれと食い違う。main の docker-compose.yml:552-580 に定義が残る
- 同じ部品が上限 128MiB で 24 日止まらずに動いている。ただし今 109/128MiB で上限に近い

### F6 prod2 の箱の今のメモリ（cgroup-now.txt、12/3）
- memory.max 67108864、current 61194240、peak 67194880（上限に到達済み）
- memory.events: max 69（上限で押し戻された回数）、oom_kill 0（今回の起動では未停止）
- 内訳: anon 42.5MB、file 17.5MB（押し戻せる分）
