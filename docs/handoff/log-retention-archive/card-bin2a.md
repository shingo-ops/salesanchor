# 実装カード 便2a: 古い記録を 1 日ずつ伏せ直して暗号化し、prod2 の別の置き場にしまう道具

- 親: `docs/handoff/log-retention-archive/design.md`（正）§3・§3-1・§3-2・K5・K6・K7・K16・K17・§11（K17）。計画の表の「便2a」の行。
- 状態: PO 実装承認済み（2026-12-28「1」記録の保管を作る・2026-12-29「3年分行ける？いけるなら3年分で進める」）。便P（鍵 2 本）は 2026-12-31 に済み。担当はクラウドの Sonnet。PR・審査・GO 記録・マージ・作業の起動と測定は Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便2a」と報告する。報告の冒頭に「本報告はカード 記録の保管 便2a の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（古い記録を書き出す道具と、手で流す作業を作る）。**作業は流さない**（流すのは Opus）。

## なぜ（2026-12-31）

- Loki の記録は 90 日で消す（便3）。消す前に、1 日ずつ伏せ直してから暗号化し、prod2 の別の置き場に 3 年しまう（design.md §3）。
- 便0 の実物で、design.md の置き場 `/var/lib/...` は作業係が書けないと分かった。置き場は `/home/ubuntu/salesanchor-log-archive` に直した（第 8.6 版）。

## 根拠（Opus が確かめた事実。2026-12-31）

- 作業係（prod2、`runs-on: [self-hosted, salesanchor-vps]`）: 利用者 `ubuntu`・`docker` の組・Ubuntu 24.04.4・x86_64・Python 3.12.3。`age`・`logcli` は無い。`gzip`・`sha256sum`・`curl`・`jq` はある。`sudo` はパスワードが要る。`/home/ubuntu` は書ける。Loki 3.7.2 は `127.0.0.1:3100` で `/ready` が 200（便0 の実行 52256222000）。PyYAML・`tar`・`unzip` の有無は調べていない。
- age 1.4.0 と logcli 3.7.2 の取ってくる先と SHA-256 は design.md §3 の値（GitHub の配布物の記録の値。logcli は Grafana の `SHA256SUMS` とも一致）。
- logcli 3.7.2 の `-o jsonl` の 1 行は `{"labels":{…},"line":"…","timestamp":"…"}`。`--from`・`--to` は `2026-07-25T00:00:00Z` の形。`--from` は含み `--to` は含まない。`--limit=0` で全部。
- 公開鍵 2 本は `monitoring/log-archive/recipients.txt`（2 行、どちらも `age1pq1` で始まる）。
- `monitoring/log-archive/rx.py` の `load_replace_patterns`・`redact` と、`monitoring/log-archive/count_suspects.py` の `classify_line`・`load_allowlist` はそのまま使える。
- 手元の Mac では docker も prod2 も無いので、試験は偽の `logcli`・`curl`・`age` で行い、CI（`.github/workflows/monitoring-check.yml`）で流す。

## 触るファイル（この 7 本だけ）

1. monitoring/log-archive/redact_jsonl.py（新規）
2. `monitoring/log-archive/count_suspects.py`（数える部分を関数に分ける。出力は 1 字も変えない）
3. monitoring/log-archive/export_day.sh（新規）
4. .github/workflows/log-archive-export.yml（新規）
5. monitoring/log-archive/test_export_day.py（新規）
6. monitoring/scripts/tests/test_log_archive_workflow.py（新規）
7. `.github/workflows/monitoring-check.yml`（試験の行 2 行と、変更の検出の式に 1 語）

## やること

1. `count_suspects.py`: `main` の中の「行を数えて表と 4 行を出す」部分を、`summarize(lines_iter, allowed)` に移す。`summarize` は `(rows, lines, per_rule, request_line_hits, not_allowlisted)` を返す（`rows` は今の表の 1 行ずつの組）。`main` は `summarize` を呼んで今と同じ文字を出す。`test_count_suspects.py` は触らず、全部 ok のまま。
2. `redact_jsonl.py`（標準の部品と `rx.py`・`count_suspects.py` だけ）: 引数 `--promtail 道 --allowlist 道 入力 出力 数の出力`。入力の 1 行ずつを `json.loads` し、`line` の値だけに `rx.redact` を当て、`json.dumps(obj, ensure_ascii=False, separators=(",", ":"))` で 1 行に書く。`labels`・`timestamp` と鍵の並びは変えない。JSON として読めない行が 1 行でもあれば rc=2 で止める（中身は出さない。何行目かだけ出す）。伏せた後の `line` の値を `summarize` に渡し、数の出力に `lines=N`・`hits C1=… C9=…`・`not_allowlisted=N` の 3 行だけを書く（表の行は書かない）。
3. `export_day.sh`（bash・`set -euo pipefail`・`set -x` は使わない）: 引数 `YYYY-MM-DD`。置き場は環境の `ARCHIVE_DIR`（既定 `/home/ubuntu/salesanchor-log-archive`）、道具は `LOGCLI`・`AGE`・`CURL`（既定は名前そのまま）、Loki は `LOKI_ADDR`（既定 `http://127.0.0.1:3100`）、公開鍵は `RECIPIENTS`、伏せ字の式は `PROMTAIL_YML`、許可一覧は `ALLOWLIST`（どれも既定はリポジトリの中の道）。手順は design.md §3 の 1.〜8. のとおり:
   - 一覧 `ARCHIVE_DIR/manifest.tsv` に同じ日の行があれば `skip date=日付` と出して rc=0（何も書かない）。
   - `umask 077`、`mktemp -d` の一時置き場、`trap` で必ず消す。`ARCHIVE_DIR` は無ければ `mkdir -p` して `chmod 700`。
   - 期待の数: `CURL -fsS -G LOKI_ADDR/loki/api/v1/query --data-urlencode 'query=sum(count_over_time({job=~".+"}[1d]))' --data-urlencode time=翌日0時のナノ秒−1` の返事を一時置き場に置き、`python3` で `data.result` が空なら 0、あれば `value[1]` を整数で読む。
   - 書き出し: 0 時〜24 時を 1 時間ずつ、`LOGCLI query '{job=~".+"}' --addr=LOKI_ADDR --from=…Z --to=…Z --limit=0 --batch=5000 --forward --timezone=UTC --include-common-labels --quiet -o jsonl > 一時置き場/時.jsonl 2> 一時置き場/時.err`。rc が 0 でなければ `logcli_failed hour=時 rc=値` と出して止める（.err の中身は出さない）。24 本を順につなぐ。
   - つないだ行数が期待の数と違えば `count_mismatch date=日付 expected=期待 exported=実際` と出して止める。
   - `python3 redact_jsonl.py` で伏せ直し → `gzip -n -c` → `AGE -R RECIPIENTS -o ARCHIVE_DIR/YYYY/MM/.YYYY-MM-DD.jsonl.gz.age.tmp` → `mv` で `YYYY-MM-DD.jsonl.gz.age` にする。
   - 順番は決めておく: `mkdir -p ARCHIVE_DIR/YYYY/MM`（`chmod 700`）→ 一時の名前に書く → 正しい名前のファイルがすでにあれば `exists_without_manifest date=日付` と出して止める（上書きしない）→ `mv` → 一覧に 1 行足す。一覧への追記が失敗したら止める（次の回は上の「すでにあれば止める」で止まり、Opus が見る）。
   - 一覧に 1 行足す（無ければ見出し行から作る）: `date expected exported hits_C1 … hits_C9 not_allowlisted sha256 written_at rewrites`（タブ区切り・`written_at` は UTC の ISO・`rewrites` は 0）。
   - 標準出力には `ok date=… expected=… exported=… not_allowlisted=… sha256=… bytes=…` の 1 行だけ。行の中身・ラベルの値は一切出さない。
4. `log-archive-export.yml`: `on:` は `workflow_dispatch`（入力 `from_date`・`to_date`、どちらも必須の文字）だけ。`permissions: contents: read`。`concurrency: group: log-archive, cancel-in-progress: false`。`runs-on: [self-hosted, salesanchor-vps]`・`timeout-minutes: 360`。checkout は `ref: main`・`persist-credentials: false`。段:
   - (1) 日付の確かめ: 2 つとも `^[0-9]{4}-[0-9]{2}-[0-9]{2}$`、from ≤ to、to ≤ 今日（UTC）−80 日、日数 ≤ 31。どれか外れたら止める。入力は `env:` で渡し、`run:` に `${{ inputs.* }}` を直接書かない。
   - (2) `python3 -c "import yaml"` が失敗したら `pyyaml_missing` と出して止める（入れない）。
   - (3) 道具: `mktemp -d` の一時置き場に、design.md §3 の 2 つの URL から `curl -fsSL` で取り、`sha256sum -c` で design.md の 2 つの値と比べ、違えば止める。`python3 -m tarfile -e`・`python3 -m zipfile -e` で開き、logcli には `chmod +x` を付ける（zip の開き方では実行の権限が付かない。`.github/workflows/monitoring-check.yml:107` の lokitool と同じ）。`age --version` が `v1.4.0`、`logcli --version` の出力に `3.7.2` を含むこと。
   - (4) from から to まで 1 日ずつ `export_day.sh` を流す。1 日でも rc が 0 でなければ止める。
   - (5) K7: この回でできた日のファイル 1 つ（全部 skip でできた日が無ければ、置き場の中の一番新しいファイル 1 つ。置き場が空なら `k7_no_file` と出して止める）に鍵を渡さずに `age -d` して失敗すること（成功したら止める）。`ARCHIVE_DIR`・作業係の家（`$HOME` 全体。`timeout 600`）・リポジトリの中の 3 か所それぞれで、`AGE-SECRET-KEY-(PQ-)?1[0-9A-Z]{50,}` に当たるファイルの数だけを出す（ファイル名・中身は出さない。design.md K7 と同じ範囲）。数え方: `timeout 600 grep -rlIE 式 場所 > 一時置き場/k7_名前.txt 2>/dev/null` を `set +e` の中で流して rc を受け、rc=0 は当たりあり・rc=1 は当たり 0・rc=2 は読めないファイルがあった（当たりの数はそのまま数える）・rc=124 は打ち切り、と読む。数は `wc -l < 一時置き場/k7_名前.txt` で出す。パイプで rc を消さない。数が 1 以上なら rc に関係なく止める。1 か所でも数が 0 でなければ、または rc=124 なら `k7_failed place=名前 reason=…` と出して止める。rc=2 は `k7_unreadable place=名前` を出して続ける。
   - `upload-artifact`・`set -x`・`secrets.` は使わない。
5. `test_export_day.py`（unittest）: 一時置き場に偽の `logcli`（決まった jsonl を出す。環境で rc や行数を変えられる）・偽の `curl`（決まった数の返事を書く）・偽の `age`（`-R` を確かめ、入力をそのまま書く）を作り、`export_day.sh` を流す。確かめる: (a) 数が合えば rc=0 で、ファイルが 1 つ・一覧に 1 行・中を gunzip すると `line` の鍵が `***` になり `labels` は同じ (b) 数が違えば rc≠0 でファイルも一覧の行も無い (c) logcli の rc≠0 で止まる (d) 同じ日を 2 回流すと 2 回目は `skip` でファイルの更新時刻が変わらない (e) どの場合も一時置き場が残らない (f) 標準出力に偽の行の中身（見本の鍵の文字）が出ない。見本の鍵は `"ghp_" + "a" * 36` のように文字のつなぎで書く。
6. `test_log_archive_workflow.py`（unittest・PyYAML）: `log-archive-export.yml` を読んで確かめる（K16）: 引き金は `workflow_dispatch` だけ（`pull_request`・`push`・`schedule` が無い）・`runs-on` が上のとおり・`permissions` が `contents: read` だけ・checkout が `ref: main` と `persist-credentials: false`・全文に `set -x`・`upload-artifact`・`secrets.` が無い・`monitoring/log-archive/export_day.sh` の全文にも `set -x` と `set -o xtrace` が無い・`run:` に `${{ inputs.` が無い・design.md §3 の 2 つの SHA-256 がそのまま入っている・`export_day.sh` の logcli の行が `> ` で一時置き場へ向いている。
7. `monitoring-check.yml`: `python3 monitoring/scripts/tests/test_promtail_redact.py -v` の次の行に、同じ字下げで `python3 monitoring/log-archive/test_export_day.py -v` と `python3 monitoring/scripts/tests/test_log_archive_workflow.py -v` を足す。30 行目の式の `\.github/workflows/deploy\.yml|` の後に `\.github/workflows/log-archive-export\.yml|` を足す。

## 確かめること（生の出力を全部貼る）

1. `git diff --stat origin/main...HEAD` と `git status --short` で、変わったのが「触るファイル」の 7 本と design.md・このカードだけ（design.md とカードは Opus の commit。このカードの PR が先に main に入っていれば、2 本は差分に出なくてよい）。
2. `python3 monitoring/log-archive/test_count_suspects.py -v`・`python3 monitoring/log-archive/test_export_day.py -v`・`python3 monitoring/scripts/tests/test_log_archive_workflow.py -v`・`python3 monitoring/scripts/tests/test_promtail_redact.py -v` がすべて ok（docker の要る段は今までどおりの skip。skip の数も貼る）。
3. `bash -n monitoring/log-archive/export_day.sh` と `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/log-archive-export.yml'))"` が rc=0。
4. `gitleaks detect --no-git --source monitoring/log-archive --config .gitleaks.toml --no-banner` と、同じく `--source monitoring/scripts/tests/test_log_archive_workflow.py` が漏れ 0。

## 想定される分岐

- `count_suspects.py` を分けた後に `test_count_suspects.py` が 1 件でも落ちたら、分け方を直す。試験は直さない。2 回直して落ちたら NEEDS_DECISION:。
- 確かめ 4 で漏れが出たら、card-bin1b.md「想定される分岐」の 5 つ目と同じ手順（規則の名前と行番号だけ出す・自分で作った行を 1 回だけ作り直す）。`.gitleaks.toml` は触らない。
- design.md §3 と食い違う書き方が要ると分かったら（例: logcli の指定が足りない）、作らずに食い違いを書いて NEEDS_DECISION:。
- 作業（`log-archive-export.yml`）を GitHub で流さない。`gh workflow run` は使わない。

## 提出

- 「触るファイル」の 7 本だけを `git add` し、1 つの commit にする。文: `feat(monitoring): export old Loki logs per day, redacted and age-encrypted (ADR-1097 bin 2a)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
- `git -C 作業場所のフルパス push -u origin release/log-archive-bin2a` を単独で流す。PR は作らない。force push はしない。
- 報告の最後の行を DONE・BLOCKED:・NEEDS_DECISION: のどれかにする。

## 停止したとき

- フックや自動判定に止められたら、言い換えて再試行せず、その場で停止する。止まった手順・最後のコマンド・理由の原文を報告し、BLOCKED: で終える。

END OF CARD
