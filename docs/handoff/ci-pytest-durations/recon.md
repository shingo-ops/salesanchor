# recon: CI の pytest で「遅い試験の一覧」が出ていない件

調査日: 2026-11-26（Opus）。根拠は `git show origin/main:<path>`（origin/main f11b1dc3b 以降）とクラウドでの実測。

## 背景（PO 2026-11-26）
- CI の必須チェック「pytest (SQLite + PostgreSQL RLS)」の実体 `pytest-run-internal` は `timeout-minutes: 15`（`.github/workflows/test.yml:125`）。PO への前回報告で、時間が上限に近づいていると伝えた。
- 遅い試験を探すため、クラウドで測った（下記）。その結果が CI と同じかは分からない。PO は「1」= CI の記録に遅い試験30件を毎回出す、を選んだ。

## 既存 ADR の検索結果
- `git grep -i "durations" origin/main -- docs/adr .github backend/pyproject.toml` → 0件。遅い試験の一覧を出す決まりは無い。
- 試験の流し方の設定の正本は `backend/pyproject.toml:45-` の `[tool.pytest.ini_options]`。`backend/pyproject.toml:65` が `addopts = "-n auto --dist=loadfile --cov=app --cov-report=term-missing --cov-fail-under=60"`。

## 現在の CI（事実）
- `.github/workflows/test.yml:224` の段「Run pytest (full suite + PostgreSQL RLS)」の実行行は `.github/workflows/test.yml:259` の `pytest -q --tb=short` の1行だけ。`--durations` は無い。
- この行を参照している箇所は `git grep -n "pytest -q --tb=short" origin/main -- .github scripts docs/specs` で test.yml:259 の1件だけ。
- `.github/workflows/test.yml` の変更は、それ自体で pytest を流す（`detect-changes` の filter に `.github/workflows/test.yml` がある: `.github/workflows/test.yml:54`）。push の paths にも入っている（同 :27）。
- CI は Redis を横で動かし `REDIS_URL: redis://localhost:6379/0` を渡している（`.github/workflows/test.yml:251`）。

## クラウドでの実測（2026-11-26・Sonnet・SQLite のみ・nproc 4・HEAD 295bc608a）
- 全体 real 7m41s（coverage あり）/ 6m54s（なし）。2 failed・652 errors が出た。errors は _pg・integration 系の試験に集中（PostgreSQL が無いためかは未確認）。
- ファイル別の合計: `test_webhook_instagram` 381.3 秒（38件・合計712.4秒の約54%）、`test_line_source_names` 38.2 秒、`test_conversation_unify_bin1` 19.2 秒。
- 1件ずつは 38.1 秒・19.0 秒にそろう。どこかへの接続待ちの形。
- 生の書き写し: /tmp/CC報告ファイル/pytest-durations-cloud-20261126.md（リポジトリ外）

## 推測（確かめていない）
- 補助の仕組み Redis の既定の住所は `redis://redis:6379/0`（`backend/app/cache.py:12`）。クラウドでは REDIS_URL を渡していないので、`redis` という名前を引きに行って待った可能性がある。CI では localhost の Redis があるので、この待ちは出ない可能性がある。

## 未確認
- CI で本当に遅い試験の順位。CI の記録には試験ごとの時間が出ていない（このため本件を行う）。

## pytest の仕様（Context7: /pytest-dev/pytest）
- `--durations=N` は遅い setup/試験を N 件出す。`--durations-min` の既定は 0.005 秒（reference.rst）。
- pytest-xdist（`-n auto`）と一緒でも一覧が出ることは、上のクラウド実測（`--durations=60` を付けて上位が出た）で確認済み。

## 追記（2026-12-26・制限時間15分での打ち切り。Opus が origin/main c20467db3 と GitHub の記録で確かめた）

対象ADR: ADR-1015（`.github/` を触るため区分 A）。`docs/adr/` に `timeout-minutes` と書いた ADR は 0 件で、制限時間を決めた ADR は無い。

### file:line 引用表
| 場所 | 中身 |
|---|---|
| `.github/workflows/test.yml:125` | `timeout-minutes: 15`（job `pytest-run-internal` 全体の制限） |
| `.github/workflows/test.yml:70` | `timeout-minutes: 10`（別の job。今回は触らない） |
| `scripts/guard-files-gate.js:33` | test.yml は組B。GO のコメントを書けるのは shingo-ops か shingo-cc |

### 所要時間（秒）
| run | 枝 | 結果 | pytest の段 | job 全体 |
|---|---|---|---|---|
| 51814344651 | main | 合格 | 582 | 625 |
| 51819159793 | main | 合格 | 612 | 655 |
| 51828184458 | PR 5992 | 合格 | 565 | 613 |
| 51846103654 | PR 5993 | 合格 | 810 | 857 |
| 51838552689 | main | 打ち切り | 869 | 917 |
| 51851236664 | main | 打ち切り | 870 | 907 |
| 51851873889（1回目） | PR 5994 | 打ち切り | 872 | 916 |

- run 51851236664 は `10927 passed, 79 skipped, 1 xfailed` を 865 秒で出した直後に打ち切られた。試験の失敗ではない。
- run 51851873889 は同じ先頭を流し直すと、pytest が 551 秒で合格した。コードが同じでも時間が変わる。
- run 51849506852（PR 5994 の前の先頭）は、Checkout の段だけで 347 秒かかって打ち切られた。
- 速い回（51828184458）と遅い回（51851236664）を10%ごとに比べると、遅い回は最初から最後まで遅い。1つの試験で止まった形ではない。

### 推測（確かめていない）
- 遅くなる理由は、GitHub が貸し出す機械の速さの差。

### 不明点リスト
- 遅い回が何回に1回出るか。

## 追記（2026-12-30・制限時間20分での打ち切り。Opus が origin/main 2884036db と GitHub の記録で確かめた）

### file:line 引用表
| 場所 | 中身 |
|---|---|
| `.github/workflows/test.yml:125` | `    timeout-minutes: 20`（job `pytest-run-internal`） |
| `.github/workflows/test.yml:70` | `    timeout-minutes: 10`（別の job `lint-backend-internal`。触らない） |
| `.github/workflows/test.yml:224-266` | 試験の段。`pytest -q --tb=short --durations=30` |
| `docs/handoff/ci-pytest-durations/design.md:97` | 「T3 で1回でも打ち切りが出たら、さらに延ばさず、遅い理由を調べて PO に伝える。」 |

### 所要時間（秒）
`gh run list --workflow test.yml --limit 40` と各 run の jobs API で、`pytest-run-internal` の started_at〜completed_at を数えた（2026-12-29 17:54Z〜2026-12-30 09:15Z）。一覧は各 run の最後の試行だけを返す。

- 試験が走った run: 28（success 15・cancelled 9・failure 4）。ほかに PR 6062 の run 52642418305 の流し直し2回がどちらも打ち切り（20m17s）。試行で数えると30回中11回が打ち切り。
- 合格した回の秒数（小さい順）: 728 754 761 763 768 959 1026 1072 1081 1140 1146 1168 1188 1192 1197
- 最長は 1197 秒。20分（1200 秒）との差は3秒。
- PR 6062 は中身が同じ版で、1140 秒の合格と、98%・97%・93% の地点での打ち切り3回があった。打ち切りの回も、途中経過の行に F・E は0件。

### 推測（確かめていない）
- 合格の秒数が約 730〜770 秒と約 960〜1200 秒の2つに分かれている。試験の中身が同じでも7分ほど差がある。GitHub の実行機の差か、同じ時間に走る仕事の数の差か、試験どうしの待ちかは確かめていない。

### 不明点リスト
- 遅い回の原因（実行機・同時に走る数・試験の待ちのどれか）。→ 別の調べ（§19〜の追記の後半）で確かめる。

## 追記（2026-12-31・遅い回の原因の調べ）
- 調べ方: `gh run list --workflow test.yml --created '>=2026-12-28'` の120件について、`gh api repos/shingo-ops/salesanchor/actions/runs/<id>/jobs?filter=all` で `pytest-run-internal` の job を全部（138件）集め、合格した47回は `actions/jobs/<id>` で段ごとの時間を読んだ。速い回4件と遅い回4件は `actions/jobs/<id>/logs` で記録を読んだ。
- 試験の命令: `.github/workflows/test.yml` の `pytest -q --tb=short --durations=30`（`runs-on: ubuntu-latest`）。
- 結果と推測は design.md §28 に書いた。
- 不明点の更新: 「同時に走る数」は相関 0.03 で関係なし。「試験の待ち」は特定の試験に偏りなし。「実行機」は記録に CPU の情報が無く、未確認のまま。
