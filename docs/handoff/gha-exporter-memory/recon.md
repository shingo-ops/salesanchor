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
