# design: CI の pytest の記録に遅い試験30件を毎回出す

状態: 設計案作成済み・設計審査済み（Opus 自己審査）。PO の実装承認 2026-11-26「1」。
参照: docs/handoff/ci-pytest-durations/recon.md、ADR-1015（`.github/` を触るため区分 A。PO 承認 2026-11-26「1」あり）

## 1. 目的（KGI）
CI で本当に遅い試験を、毎回の記録で読めるようにする。今は CI の記録に試験ごとの時間が出ず、遅い試験を直す順番を決められない（recon.md「未確認」）。
**KGI: この PR 自身の CI の段「Run pytest (full suite + PostgreSQL RLS)」の記録に、`slowest 30 durations` の見出しと、その下の30行が出る。**

## 2. 対象と対象外
- 対象: `.github/workflows/test.yml:259` の1行だけ。
- 対象外（触らない）: `backend/pyproject.toml` の addopts（手元やクラウドの実行まで出力が増えるため）、試験そのもの、製品コード、他のワークフロー、必須チェックの名前、`timeout-minutes`。

## 3. 変更内容
`.github/workflows/test.yml:259`
- 前: `          pytest -q --tb=short`
- 後: `          pytest -q --tb=short --durations=30`

字下げ（空白10個）は変えない。行の追加・削除は他に無い。

## 4. 代替案と選んだ理由
- A（採用）test.yml の実行行に足す: CI だけに効く。1行で戻せる。
- B pyproject.toml の addopts に足す: 手元・クラウドの出力まで増える。不採用。
- C junit を成果物として保存して集計: 段と保存の設定が増える。まず A で順位を見て、足りなければ検討。

## 5. リスクと対処
- 記録が約30〜60行増えるだけ。合否・必須チェックの名前は変わらない。
- 時間の増加: 一覧の表示だけで、試験の実行は増えない。CI の段の時間を、前の回の main の実行と比べて記録する（受け入れ基準 K2）。

## 6. 受け入れ基準
| 基準 | 検証方法 |
|---|---|
| K1: この PR の CI の段「Run pytest (full suite + PostgreSQL RLS)」の記録に `slowest 30 durations` が出て、その下に試験の行が30行ある | `gh run view <run> --log` を保存し、見出しの行と続く行を数える（Opus） |
| K2: 同じ段の所要時間が、直近の main の同じ段から +30 秒以内 | 両方の段の開始・終了時刻を `gh run view --json jobs` で読む（Opus） |
| K3: 差分は `.github/workflows/test.yml` の1行と台帳・本書類だけ | `gh pr diff` で確認（審査役） |
| K4: 必須チェックがすべて pass | `gh pr checks`（Opus） |

## 7. 外部・過去事例の参照と我々への応用
- pytest 公式の使い方「Profiling test execution duration」（Context7 /pytest-dev/pytest、how-to/usage.rst）が `--durations=N` を遅い試験の特定手段として案内している。数値の事例は不要（表示を足すだけで、効果の主張をしないため）。

## 8. 維持の仕組み
- 守り手: `.github/workflows/test.yml:259` の `--durations=30`（必須チェック pytest の段で毎回動く）。
- 一覧は毎回の CI 記録に出る。直す順番を決めるときに、PO 報告の前に Opus が直近の main の記録から読む。
- 一覧から直す試験を選ぶのは別テーマ（PO 判断）。

## 9. 実装カード（クラウドの担当へ渡す）
- 作業場所: `bash scripts/new-worktree.sh release/ci-pytest-durations` で作り、`git -C <wt> merge --no-edit origin/release/ci-pytest-durations` で本書類を取り込む。
- 変更: §3 の1行だけ。
- 確かめ: `git -C <wt> diff` が test.yml の1行だけであること。
- commit して push する。PR は作らない（Opus が作る）。

## 審査（Opus 自己審査・2026-11-26）
- 既存 ADR・試験の決まりとの食い違い: なし（recon.md「既存 ADR の検索結果」）。
- 受け入れ基準はすべて記録や差分で ○× を決められる。
- 判定: APPROVE。未解決: なし。

# 追記: 制限時間を15分から20分にする（2026-12-26）

状態: 設計案作成済み・設計審査済み（Opus 自己審査）・PO 承認済み（2026-12-26「1」= 20分に延ばす）。担当: 設計 Opus、実装 Sonnet。
参照: docs/handoff/ci-pytest-durations/recon.md の追記（2026-12-26）。対象ADR: ADR-1015（`.github/` を触るため区分 A）。
§2 の「`timeout-minutes` は触らない」は 2026-11-26 の便の範囲を決めた物。この追記は別の便で、PO の承認を別に受けた。

## 10. 目的（KGI）
**KGI: 合流後、試験が走った `pytest-run-internal` を続けて20回数え、制限時間での打ち切りが 0 回。**

## 11. 変更内容
`.github/workflows/test.yml:125`
- 前: `    timeout-minutes: 15`
- 後: `    timeout-minutes: 20`

触らない物: 同じファイルの70行目（別の job の10分）、試験の数と中身、必須チェックの名前、`backend/pyproject.toml`。

## 12. 技術 How・KPI と代替案
- 根拠: 試験が全件合格と出た回のうち、最長の job は 907 秒（recon の追記の表）。20分は 1200 秒なので、293 秒の余りができる。
- 代替案1: 15分のまま流し直す。1回ごとに待ちが増える。不採用（PO）。
- 代替案2: 遅くなる理由を先に調べる。その間も打ち切りが続く。不採用（PO）。

## 13. 弊害・トレードオフ
- 本当に止まった試験に気づくのが最大5分遅れる。
- Checkout の遅れ（347 秒）と遅い pytest（約 870 秒）が重なると、20分でも足りない。その時は T3 の数えで見つかる。
- 戻し方: PR を取り消す。

## 14. 受け入れ基準
| 基準 | 検証方法 |
|---|---|
| T1: 差分は test.yml の125行目の1行と、本書・recon・台帳だけ | `gh pr diff`（審査役） |
| T2: この PR の必須チェックが全部合格 | `gh pr checks`（Opus） |
| T3: 合流後20回で、制限時間の打ち切りが 0 回 | `gh api` で run と job の結果・時間を読む（Opus） |

## 15. 外部・過去事例の参照と我々への応用
- 外部事例は使わない。値は自分たちの記録から決めた。
- 過去事例: `docs/handoff/ci-test-lock-fix-1121/recon.md:28` では、本当に止まった試験を15分の制限が止めた。だから制限は無くさず、延ばす幅を5分にとどめる。

## 16. 計画票・継続・維持の仕組み
- 順番: 実装（Sonnet）→ 審査 → GO → 合流 → 20回の数え。
- 守り手: `.github/workflows/test.yml:125` の制限時間と、test.yml の変更に GO を求める `scripts/guard-files-gate.js:33`。
- T3 で1回でも打ち切りが出たら、さらに延ばさず、遅い理由を調べて PO に伝える。

## 17. 実装カード（クラウドの担当へ渡す）
- 作業場所: `bash scripts/new-worktree.sh release/ci-pytest-timeout-20b --claude --no-launch` で作り、`release/ci-pytest-timeout-20` を早送りで取り込む。
- 変更: §11 の1行だけ。
- 確かめ: 差分が test.yml の1行だけであること。
- 記録して GitHub へ送る。PR は作らない（Opus が作る）。

## 18. 審査（Opus 自己審査・2026-12-26）
- 既存 ADR との食い違い: なし。必須チェックの名前は変わらない。
- 受け入れ基準は記録と差分で ○× を決められる。
- 判定: APPROVE。未解決: 遅くなる理由（この便では直さない）。

# 追記: 制限時間を20分から30分にする（2026-12-30）

状態: 設計案作成済み・設計審査済み（Opus 自己審査）・PO 承認済み（2026-12-30「1」= §16 の「さらに延ばさない」を今回だけ変えて30分に延ばし、あわせて遅い回の原因を調べ始める）。担当: 設計 Opus、実装 Sonnet。
参照: docs/handoff/ci-pytest-durations/recon.md の追記（2026-12-30）。対象ADR: ADR-1015（`.github/` を触るため区分 A）。

## 19. 目的（KGI）
**KGI: 合流後、試験が走った `pytest-run-internal` を続けて20回数え、制限時間での打ち切りが 0 回。**

## 20. 変更内容
`.github/workflows/test.yml:125`
- 前: `    timeout-minutes: 20`
- 後: `    timeout-minutes: 30`

触らない物: 同じファイルの70行目（別の job の10分）、試験の数と中身、必須チェックの名前、`backend/pyproject.toml`。

## 21. 技術 How・KPI と代替案
- 根拠: 合格した15回の最長は 1197 秒（recon の 2026-12-30 の追記）。30分は 1800 秒なので、603 秒の余りができる。
- 代替案1: 20分のまま流し直す。30回中11回が打ち切りで、運に任せることになる。不採用（PO）。
- 代替案2: §16 のとおり延ばさず、原因を直してから合流する。直すまで全部の仕事が止まりやすい。不採用（PO）。

## 22. 弊害・トレードオフ
- 本当に止まった試験に気づくのが、さらに最大10分遅れる。
- 遅い回の原因は消えない。CI の待ちは長いまま。→ §24 の調べで別に扱う。
- 戻し方: PR を取り消す。

## 23. 受け入れ基準
| 基準 | 検証方法 |
|---|---|
| T1: 差分は test.yml の125行目の1行と、本書・recon・台帳だけ | `gh pr diff`（審査役） |
| T2: この PR の必須チェックが全部合格 | `gh pr checks`（Opus） |
| T3: 合流後20回で、制限時間の打ち切りが 0 回 | `gh api` で run と job の結果・時間を読む（Opus） |

## 24. 計画票・継続・維持の仕組み
- 順番: 実装（Sonnet）→ 審査 → GO → 合流 → 20回の数え。
- 並行して、遅い回の原因の調べを始める（クラウドの Sonnet・読むだけ）。調べる物: 速い回と遅い回の実行機の情報（job 記録の Runner の段）、`--durations=30` の上位の差、同じ時間に走っていた run の数。結果は本書の次の追記に書き、直す案を PO に出す。
- 守り手: `.github/workflows/test.yml:125` の制限時間と、test.yml の変更に GO を求める `scripts/guard-files-gate.js:33`。
- T3 で1回でも打ち切りが出たら、さらに延ばさず PO に伝える（§16 と同じ。今回の変更は PO の 2026-12-30 の決定による1回限り）。

## 25. 外部・過去事例の参照と我々への応用
- 外部事例は使わない。値は自分たちの記録から決めた。
- 過去事例: §15 と同じ。制限は無くさない。

## 26. 実装カード（クラウドの担当へ渡す）
- 作業場所: `bash scripts/new-worktree.sh release/ci-pytest-timeout-30b --claude --no-launch` で作り、`origin/release/ci-pytest-timeout-30` を早送りで取り込む。
- 変更: §20 の1行だけ。
- 確かめ: 差分が test.yml の1行だけであること。
- 記録して `release/ci-pytest-timeout-30` へ送る。PR は作らない（Opus が作る）。

## 27. 審査（Opus 自己審査・2026-12-30）
- 既存 ADR との食い違い: なし。必須チェックの名前は変わらない。
- §16 の「さらに延ばさない」との食い違いは、PO が 2026-12-30 に今回だけ変えると決めた（選択「1」）。
- 受け入れ基準は記録と差分で ○× を決められる。
- 判定: APPROVE。未解決: 遅い回の原因（§24 の調べで扱う）。

## 28. 遅い回の原因の調べ（§24・2026-12-31・Opus が手元で GitHub の記録を読んだ）
調べた物: `.github/workflows/test.yml` の run のうち 2026-12-28 以降に作られた120件の、`pytest-run-internal` の job 全部（やり直しを含む）。138件（success 47・failure 20・cancelled 25・skipped 46）。

【事実】
- 合格した47回の時間は 664〜1419 秒。中央値は 970 秒。
- 遅さは試験の段そのもの。合格した47回で、試験の段（`Run pytest`）は 617〜1363 秒。入れ物の用意（`Initialize containers`）は 22〜31 秒で、ほぼ一定。
- 試験の数では説明できない。11367 件の回が 709 秒、11360 件の回が 1139 秒だった（job 163151748805 と 162845800370）。
- 実行機の土台は同じ。比べた8回すべてで `Image: ubuntu-26.04`・版 20261214.36.1。
- 遅さは特定の試験に偏っていない。速い回（709 秒）と遅い回（1139 秒）で、遅い試験の上位30件の合計は 247.9 秒と 323.1 秒（1.30倍）。全体の倍率は 1.61 倍。同じ試験がまんべんなく遅くなっている（例: `test_ai_credentials_pg.py::test_openapi_has_the_routes` は 11.05 秒と 14.80 秒）。
- 自分たちの同時の実行とは関係がない。合格した回が走っている間に重なった、ほかの `pytest-run-internal` の本数と時間の相関は 0.03。重なりの平均は、速い回（900 秒未満・18回）で 1.33、遅い回（1000 秒以上・22回）で 1.41。
- 時刻とも、はっきりした関係はない。日本時間 0〜6 時は平均 946 秒（8回）、6〜12 時は 992 秒（22回）、18〜24 時は 954 秒（16回）。
- job の記録には CPU の種類や数が出ていない。そのため、実行機ごとの性能の違いは確かめられていない。

【推測】GitHub が毎回割り当てる実行機の性能の差で、試験全体が一様に遅くなっている。根拠は、遅さが段・試験の数・特定の試験・同時実行・時刻のどれにも寄らず、全体に均等に出ていること。直接の証拠（CPU の情報）はまだ無い。

生の記録: Opus の手元の作業場所（jobs.tsv・steps.tsv・split.txt・overlap.txt・速い回と遅い回8件の job 記録）。PR には載せない。

## 29. T3 の途中経過（2026-12-31 時点）
- 30分に変えた PR 6066 の合流（2026-12-30 12:25:09Z）より後に始まった `pytest-run-internal` は4回（766・1419・923・1331 秒）。打ち切りは 0 回。20回まで続けて数える。

## 30. 直す案（PO に出す・未決定）
1. 試験の始めに CPU の種類と数を記録に出す1行を足す（`.github/workflows/test.yml`・GO が要る）。§28 の推測を直接の証拠で確かめる。試験の時間は変わらない。
2. 試験を複数の実行機に分けて同時に走らせる。時間はおよそ半分になる見込み。ただし共有 DB を使う試験のぶつかりの直しが要り、設計が大きい。
3. 性能の高い有料の実行機に変える。費用が増える。値段はまだ確かめていない。

## 31. 審査（Opus 自己審査・2026-12-31）
- §28 の事実は GitHub の記録の数え直しで再現できる。推測は推測として分けた。
- 直す案はどれも未決定。PO の選択を待つ。調べは読むだけで、製品・CI の変更は無い。
- 判定: APPROVE（記録として）。未解決: 実行機の性能の差の直接の証拠。

## 32. PO の選択（2026-12-31）
- §30 の問いに PO が「2」と返事した。原文:「試験を複数の機械に分けて、同時に走らせる→現状把握した後に試験同士がぶつからないように調整をして同時に走らせてCIの時間を短縮できるかエビデンスを確立して進める」
- その直前の「1」（CPU の情報を出す1行）は、この返事で「2」に置き換わったと読んだ。CPU の情報は §35 の試しの中で一緒に記録する（足す変更は試しの PR の中だけ）。

## 33. 分ける前の現状（2026-12-31・Opus が手元で読んだ・基点 origin/main 014d9b09b）
【事実】
- 試験は1台の中ですでに並列で走っている。`backend/pyproject.toml:65` の `addopts = "-n auto --dist=loadfile --cov=app --cov-report=term-missing --cov-fail-under=60"`。`backend/requirements-dev.txt:12` に `pytest-xdist==3.6.1`。同じファイルの試験は同じ係（worker）で走る。
- 合格の線（カバレッジ 60%）は1回の実行の全体で数えている。合格した8回の記録では 75.43〜75.49%。機械を分けると、1台ぶんだけでは 60% を下回る見込みがある（【推測】）。分けるなら、全台の結果を1つにまとめてから 60% を確かめる段が要る。
- 試験ファイルは `backend/tests` に 544 個。共通の準備は `backend/tests/conftest.py`（2571 行）。基本の DB は係ごとの SQLite（メモリ上・`backend/tests/conftest.py:295`）。PostgreSQL を使う試験は、job の中の1つの PostgreSQL を全部の係で共有し、ぶつかりを `pg_advisory` の札で防いでいる（札を使うファイルは9個。例 `backend/tests/role_catalog_lock.py`・`backend/tests/ops_control_lock.py`・`backend/tests/rls_bootstrap.py`）。
- GitHub は job ごとに新しい PostgreSQL と redis の入れ物を作り、job が終わると消す（GitHub Actions の公式資料「Communicating with Docker service containers」・Context7 で確認）。機械を分けると、各台が自分専用の DB を持つ。台どうしで DB を取り合うことは無い。
- このリポジトリは公開（`gh repo view` の `visibility: PUBLIC`）。公開リポジトリの `ubuntu-latest` は 4 CPU・16 GB で、無料・回数の上限なし（公式資料「GitHub-hosted runners」・Context7 で確認）。分けても費用は増えない。
- 同時に走れる job の数には上限がある（Free で 20・Pro で 40。公式資料「Limits」）。持ち主のプランはまだ確かめていない。合格した47回で、job が機械を待った時間は中央値 17 秒・最大 165 秒・60 秒超えが7回。
- 試験の前の準備（入れ物・取り込み・依存の入れ）は1台あたり 39〜56 秒（平均 48 秒）。試験の段は 617〜1363 秒。
- まとめ役 `pytest (SQLite + PostgreSQL RLS)`（`.github/workflows/test.yml:268`）は `needs.pytest-run.result` を見ている。まとめ役の形は `scripts/ci/check_ci_aggregators.py` が検査する（needs に挙げた job の結果を run が全部見ていること等）。

【推測】
- 準備が1台 48 秒なので、2台なら試験全体が約 8〜9 分、3台なら約 6 分になる見込み。機械の速さの差（§28）は各台に残る。
- 台に分けると、同じ DB を取り合う係が減るので、ぶつかりは今より減る。
- 別のファイルが DB に残した行に頼る試験があると、台を分けたときだけ落ちる。今は同じ job の中なので見えていない可能性がある。

【未確認】
- 持ち主のプランと同時に走れる数の上限。
- matrix の job の結果（`needs.pytest-run.result`）が、1台でも落ちたら failure になること（公式資料での確認が残る。試しで実際に1台を落とさずに確かめる方法は無いので、資料の確認を合流の前の条件にする）。

## 34. 目標（KGI・試しで確かめる）
| 基準 | 検証方法 |
|---|---|
| 試験全体の時間（最初の台が始まってから、まとめる job が終わるまで）の中央値が 600 秒以下 | 試しの PR で10回走らせ、job の開始・終了の時刻から数える。今は中央値 970 秒（§28。1台の job の中でカバレッジの集計もしているので、まとめる job の時間も含めて比べる） |
| 打ち切り 0 回 | 同じ10回で、どの台も timeout で終わっていない |
| 試験の件数が分ける前と同じ | 同じ先頭で、全台の passed・skipped の合計が1台で流した回と一致（差 0 件） |
| カバレッジがまとめて 60% 以上で、分ける前との差が 0.1 点以内 | 全台の結果をまとめた段の `TOTAL` の値を、1台で流した回と比べる |
| 落ちた試験 0 件 | 10回すべてで failed 0 |

## 35. 試しのやり方（本番の元には入れない）
（１）クラウドの Sonnet が、`origin/main` から試し専用の枝を作り、Draft の PR を出す。この PR は合流しない。試しが終わったら閉じる。
（２）`.github/workflows/test.yml` の `pytest-run` を `strategy.matrix`（台の番号）で2台と3台に分ける。台の数は変えて2回試す。`fail-fast: false` にして、1台が落ちても他の台の結果を残す。
（３）分け方: `backend/` で `find tests -name 'test_*.py' -not -path 'tests/sandbox/*' | sort` の一覧（下の階層の `tests/ops/` を含み、`tests/sandbox/` を除く）を、台の数で順番に配る（決まった分け方で毎回同じ）。`tests/sandbox/` は `backend/pyproject.toml:55` の `norecursedirs` で今も外れているが、ファイル名を直接渡すとこの除外は効かないので、一覧の段で外す。一覧の数（2026-12-31 の基点で 529+14=543 個）と、各台の数を記録に出す。各台は自分のファイルの一覧だけを pytest に渡す。台ごとの時間の差が 20% を超えたら、§28 で集めた試験ごとの時間で配り直す2回目の試しを設計する。
（４）カバレッジ: 各台は `--cov-fail-under=0` で走る（addopts の後ろに書くので後勝ちの見込み【推測】。記録に「Required test coverage」の文が出ないことで確かめる）。
- 各台は `backend/.coverage` を `backend/.coverage.shard-<台の番号>` に付け替えてから上げる。全台が同じ名前だと、まとめて下ろしたときに1台分しか残らない（審査で指摘・actions/upload-artifact の資料）。
- 成果物の名前に台の番号を入れる（例 `coverage-shard-1`）。upload-artifact v4 は同じ名前を複数の job から上げられない。
- 上げる段には `include-hidden-files: true` と `if-no-files-found: error` を書く。`.coverage.shard-<N>` は点で始まる隠しファイルで、v4.4.0 から既定では上がらない。既定の `warn` のままだと、空でも緑になる（審査で指摘・actions/upload-artifact の資料）。
- 下ろす段は `pattern: coverage-shard-*` で全台分を選ぶ。
- まとめる job は、チェックアウト・Python 3.12・`backend/requirements-dev.txt` の入れのあと、全台の成果物を `backend/` の1か所に下ろし（download-artifact の、複数の成果物を1か所に下ろす設定を使う）、`coverage combine` → `coverage report -m --fail-under=60` を流す。
（５）まとめ役 `pytest (SQLite + PostgreSQL RLS)` の needs に、まとめる job を足す。必須チェックの名前は変えない。`scripts/ci/check_ci_aggregators.py` を通すために次の3つを守る（審査で指摘・Opus が :105-163 を読んで確認）。
- まとめる job の needs は `[detect-changes, pytest-run]`。`if` は `needs.detect-changes.outputs.backend == 'true'` の1式だけにする（`always()` などを足すと「分けられない if」で落ちる）。
- まとめ役の Report results の run に、まとめる job の `needs.<job>.result` を読む行を足す。
- 同じ run の case 文で、`true` のときは success、`false` のときは skipped を求める条件に、まとめる job を足す（`.github/workflows/test.yml:304-320`）。
- この形では、台が1つでも落ちるとまとめる job は飛ばされ、まとめ役は FAIL になる。
（６）各台の始めに、CPU の種類と数（`nproc`・`lscpu`）を記録に出す1段を足す（§32）。
（７）`pyproject.toml` の `addopts` は変えない。台の中の並列（`-n auto`）はそのまま。
（８）変えないもの: 試験の中身・backend/tests/conftest.py・製品のコード・他の job・制限時間 30 分。
（９）比べる元: main の先頭では試験が走っていないことがある（基点 014d9b09b は画面だけの合流で、実行 0 件・審査で指摘）。そこで試しの PR の1つ目の commit は、1台のまま CPU の記録の段（（６））だけを足す。この回の passed・skipped・カバレッジを比べる元にする。2つ目の commit で matrix に変える。1つ目の push の前に Draft の PR を開いておく（§37 の順番）。分けた後の各台の名前は `pytest-run-internal (1, 2)` の形になる。
（10）10回の回し方: Opus が `gh run rerun` で1回ずつ流し直し、終わってから次を流す。2台で10回のあと、3台の版をクラウドに頼み、また10回流す。
（11）古い注記: `backend/pyproject.toml:62` の「ubuntu-latest = 2 vCPU」は今の 4 CPU（§33）と食い違う。試しでは直さず、本物の合流の設計で扱う。

## 36. 弊害と対処
- 本物の合流に使うときは `.github/workflows/test.yml` を変えるので GO が要る（守られたファイル）。試しの PR は合流しないので GO は要らない。
- 同時に走る job が台の数だけ増える。上限に当たると機械を待つ時間が増え、短くなった分が消える。試しで待ち時間も数える。
- 別のファイルに頼る試験が見つかったら、その試験を直す設計を別に出す。試しの中では直さない。
- 戻し方: 試しの PR を閉じる。本番の元は何も変わらない。

## 37. 実装カード（クラウドの Sonnet へ・試し）
- 場所: `bash scripts/new-worktree.sh release/ci-pytest-shard-trial` で作る。そのあと `git -C <wt> fetch origin` と `git -C <wt> switch -C release/ci-pytest-shard-trial origin/release/ci-pytest-shard-trial` で、Opus が先に push した台帳の札の commit に合わせる（`new-worktree.sh` は `origin/main` 起点のため・`scripts/new-worktree.sh:107`）。先頭が `origin/release/ci-pytest-shard-trial` と同じことを確かめる。
- 触ってよいファイル: `.github/workflows/test.yml` だけ（§35 の（２）〜（６））。台帳の札は Opus が作り済みなので触らない。
- 順番（比べる元の回を確実に走らせるため）:
  （１）Opus が台帳の札を push し、すぐ Draft の PR を作る。PR が開いてからクラウドに渡す。main 以外の枝は PR があるときだけ試験が走るため。
  （２）クラウドは1つ目の commit（1台のまま CPU の記録の段だけ）を push して止まり、報告する。
  （３）Opus がその回の `pytest-run-internal` が始まったことを確かめてから、2つ目（matrix）を頼む。
- 台の数は matrix の値（例 `shard: [1, 2]` と `total: [2]`）で決め、2台の版で push する。3台の版は Opus が結果を読んでから指示する。
- クラウドの仕事は push まで。Draft の PR は Opus が `gh pr create --draft --base main` で作り、題に「試し・合流しない」と書く（前の便と同じ分け方）。枝と台帳の札は Opus が先に作って push しておく。
- 終わりの報告: 先頭の SHA・PR 番号・変えた行の差分の全文。CI の結果は待たない。
- 守ること: §35（３）の一覧の作り方、（４）の付け替え・成果物の名前・`include-hidden-files: true`・`if-no-files-found: error`、（５）の3つ。
- 止まる条件: 守られたファイルの見張りに止められた・`scripts/ci/check_ci_aggregators.py` の検査の直し方が分からない・指示に無いファイルを変える必要が出た・push を断られた（力ずくの push や新しい枝は作らない）。止まって理由を報告する。

## 38. 審査（Opus 自己審査・2026-12-31）
- §33 の事実は、ファイルの行・`gh` の数え直し・GitHub の公式資料（Context7）で裏付けた。推測と未確認は分けた。
- 試しは Draft のまま合流しないので、本番と本番の元は変わらない。
- 未解決: 持ち主のプラン、matrix の結果の扱いの資料での確認。どちらも本物の合流の前の条件にした。試しを始めることは妨げない。
- 判定: APPROVE（試しの設計として）。
- 審査役（Opus・新しく起動）の1回目は REQUEST_CHANGES（先頭 7687c7b1b）。直す点1件: 試験ファイルの一覧が `tests/ops/` を落とすか `tests/sandbox/` を拾う。§35（３）を直した。軽い点（まとめ役の検査との両立・成果物の名前とファイル名・比べる元・10回の回し方・時間の範囲・古い注記）は §34・§35（４）（５）（９）〜（11）・§37 に足した。
- 審査役の2回目は REQUEST_CHANGES（先頭 a3c6ebd7a）。直す点2件: 隠しファイルが成果物に上がらない・比べる元の main の実行が無いことがある。§35（４）（９）・§37 を直した。行番号 :61→:62 も直した。
- 審査役の3回目は REQUEST_CHANGES（先頭 a996cec98）。直す点2件: 作業場所が `origin/main` 起点で先に push した台帳の札と食い違う・PR を作る時と1つ目の push の順番が決まっていない。§35（９）・§37 を直した。
