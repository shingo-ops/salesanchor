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
- 場所: `bash scripts/new-worktree.sh release/ci-pytest-shard-trial` で作る。そのあと `git -C <wt> fetch origin` と `git -C <wt> switch -C release/ci-pytest-shard-trial origin/release/ci-pytest-shard-trial` で、Opus が先に push した台帳の札の commit に合わせる（`scripts/new-worktree.sh` は `origin/main` 起点のため・`scripts/new-worktree.sh:107`）。先頭が `origin/release/ci-pytest-shard-trial` と同じことを確かめる。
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

## 39. 試しの1回目の結果（2026-12-31・Opus が手元で GitHub の記録を読んだ・試しの PR 6080）
【事実】比べる元（1台・先頭 db5ec0d0f・run 52862641433）
- 11405 passed・79 skipped・1 xfailed・試験の段 1230.92 秒。カバレッジ 75.45%。`pytest-run-internal` の job は 1277 秒。run 全体（作られてから終わるまで）は 1513 秒。
- CPU は `AMD EPYC 7763 64-Core`・`nproc` 4。

【事実】2台・順番に配る分け方（§35（３））の1回目（先頭 43c8825e4・run 52864083969）
- 一覧 543 個を 272 個と 271 個に分けた。
- 2台目の job が failure。集める段の誤りが1件だけ出て、ほかの試験は走った（`6531 passed, 43 skipped, 1 xfailed, 1151 warnings, 1 error in 963.22s`）。誤りは `ERROR tests/test_lead_country_control.py`・`ModuleNotFoundError: No module named 'scripts.migrate_20260621_020000_backfill_lead_country'`。
- 原因は、別のファイルが先に走ることに頼る試験（§33 の【推測】の3つ目が当たった）。
  - `backend/tests/test_lead_country_control.py:18` が、リポジトリの最上位の `scripts/migrate_20260621_020000_backfill_lead_country.py` を読む。自分では最上位を import の道に足していない。
  - 1台のときは、名前の順で先に読まれる `backend/tests/test_adr119_backfill_source_guard.py:41` が `sys.path.insert(0, str(_REPO_ROOT))` で足していた（一覧の21番目。落ちたファイルは216番目）。
  - 順番に配ると21番目は1台目に行き、2台目には足す試験が無かった。最上位を足すほかの試験（`backend/tests/test_schema_catchup_sync.py:9`・`backend/tests/test_seed_pokemon_dex.py:20`・`backend/tests/test_tenant_schema_integrity.py:39`）は、どれも216番目より後。
- 2台目が落ちて1台目が通ったとき（`pytest-run-internal (2)` が failure・`(1)` が success）、まとめ役の記録は `pytest-run: failure / pytest-combine: skipped`・`FAIL: backend changed but checks did not succeed`。matrix の台が1つでも落ちると `needs.pytest-run.result` は `failure` になる（§33・§38 の【未確認】を実物で確かめた。公式資料は値の種類だけを書き、matrix のまとめ方は書いていない・Context7 で確認）。全部の台が取り消された場合はまだ見ていない。

【事実】直し（試しの枝だけ・先頭 1f46b89f7）
- `backend/tests/test_lead_country_control.py` に、自分で最上位を足す6行を足した（import 2行・説明1行と、`_REPO_ROOT = Path(__file__).resolve().parents[2]` と `sys.path.insert(0, str(_REPO_ROOT))`）。ほかの試験の順番に頼らない。
- 最上位の `scripts/` を読む試験はほかに `backend/tests/test_issue_initial_passwords.py:23` の1つ。これは `backend/scripts/issue_initial_passwords.py` を読む。`scripts/` と `backend/scripts/` はどちらも __init__.py が無い（名前だけのまとまり）ので、道に足された場所の中身が合わさる。この試験は順番に頼らない。
- §36 と §35（８）は「試しの中では試験を直さない」と決めていた。この1件だけ、試しの枝で直すことに変えた。理由: 台の job が1つでも failure になると、まとめる job（`pytest-combine`）が飛ばされ、合計の件数とカバレッジを測れない。§34 の「落ちた試験 0 件」も満たせない。直しは試験の中だけで、試す中身（どの試験が走るか・合否）は1台のときと同じ。
- この6行（commit 00fd3978e と 1f46b89f7）は main にはまだ入っていない。本物の合流の設計で、`.github/workflows/test.yml` の変更より前に、別の PR で main に入れる（台を分けなくても害は無い）。
- 試験ごとの時間を残すため、各台の pytest に `--junitxml` を足し、成果物 `junit-shard-<台の番号>` として上げる段を足した。

【事実】2台・順番に配る分け方・直した後（先頭 1f46b89f7・run 52868586056 のやり直し）
| 回 | 台1 CPU・試験の段 | 台2 CPU・試験の段 | 最初の台の開始→まとめる job の終わり | まとめ役の job |
|---|---|---|---|---|
| 1 | Intel 8573C・452 秒 | AMD 9V45・535 秒 | 609 秒 | 378 秒 |
| 2 | AMD 9V74・467 秒 | Intel 6975P-C・513 秒 | 622 秒 | 179 秒 |
| 3 | AMD 9V45・402 秒 | AMD 9V45・626 秒 | 710 秒 | 377 秒 |
| 4 | AMD 9V45・414 秒 | AMD 9V45・678 秒 | 762 秒 | 253 秒 |
- 4回とも全部の job が success。各回 台1 4873 passed・35 skipped、台2 6532 passed・44 skipped・1 xfailed。合計 11405 passed・79 skipped・1 xfailed で、比べる元と差 0 件。
- まとめたカバレッジは 58092 行のうち外れ 14258・14257・14264・14262 行（75.46%・75.46%・75.45%・75.45%）。比べる元との差は 0.01 点以内。
- 打ち切り 0 回。落ちた試験 0 件。
- 3回目と4回目は2台とも同じ CPU（AMD 9V45）で、402 秒と 626 秒（差 56%）、414 秒と 678 秒（差 64%）。§35（３）の「差が 20% を超えたら試験ごとの時間で配り直す」に当たる。
- run 全体（1回目）は 1032 秒。比べる元の 1513 秒より 481 秒短い。
- まとめ役の job（`pytest (SQLite + PostgreSQL RLS)`）は 179〜378 秒で、比べる元（168 秒）より長い回がある。中身は2つの検査（`scripts/tests/test_check_ci_aggregators.py` と `scripts/ci/check_ci_aggregators.py`）で、1回目は各 185 秒と 184 秒、2回目は各 85 秒と 86 秒、比べる元は 86 秒と 77 秒。検査の組の数は 192 から 768 に増えた（`OK test.yml:pytest 組 768 外れ 0`）。この job には CPU の記録が無いので、長い回の理由は【未確認】。

## 40. 試験ファイルごとの時間（2026-12-31）
- 元: 上の1回目の junit（2台分・11485 件）。testcase の time は準備・本体・片付けの合計（pytest の既定 `junit_duration_report = "total"`・Context7 で確認。`backend/pyproject.toml` に junit の設定は無い）。
- ファイルごとに足した表: `docs/handoff/ci-pytest-durations/file-seconds-2026-12-31.tsv`（543 行・合計 3025.2 秒）。一覧の 543 個すべてに値がある。
- 長い順: `backend/tests/test_tcg_product_import_atomicity_pg.py` 339.7 秒・`backend/tests/test_openai_translation_pg.py` 197.4 秒・`backend/tests/test_ai_credentials_pg.py` 155.5 秒・`backend/tests/test_order_flow_pg.py` 130.2 秒・`backend/tests/test_own_inventory_pg.py` 122.7 秒。
- 順番に配った2台の合計は 1284.6 秒と 1740.6 秒。長い順にいちばん軽い台へ配ると、2台で 1512.6 秒ずつ、3台で 1008.4 秒ずつになる（手元で計算）。
- 【推測】台の中は4つの係が同時に走る（`-n auto`・4 CPU）。同じファイルは同じ係で走る（`--dist=loadfile`）ので、3台では 339.7 秒のファイルが1つの係を長く使い、台の時間の下限になる。

## 41. 目標との照らし合わせ（途中）
- §34 の時間の基準（中央値 600 秒以下）に対し、順番に配る分け方は 609・622・710・762 秒。4回とも届いていない。
- 件数・カバレッジ・打ち切り・落ちた試験の基準は、4回とも満たした。

## 42. 2回目の試し: 時間で配る（§35（３）の後半）
（１）分ける台本 scripts/ci/split_test_files.py（新しく作る） を足す。標準ライブラリだけ。クラウドの Sonnet が次の決まりのとおりに書く。
- 引数は「全ファイルの一覧・秒数の表・台の数・台の番号（1 から）」。
- 秒数の表の `#` で始まる行と空の行は飛ばす。表に無いファイルは、表にある値の中央値で数える。
- 秒数の長い順（同じ秒数は道の名前の順）に、合計がいちばん軽い台（同じなら番号の小さい台）へ1つずつ配る。毎回同じ結果になる。
- 全部のファイルがちょうど1台に入ったことを確かめる。抜けや重なりがあれば終了コード 1。
- 選んだ台のファイルを、名前の順で1行1つ出す。`all=`・`unknown=`・各台の合計秒を標準エラーに出す。
- 受け入れの目安: Opus が手元で同じ決まりの計算を 543 個の一覧に流すと、2台は 281・262 個、3台は 174・195・174 個で、全部の台を合わせると一覧と一致した。台の番号が範囲の外なら終了コード 1 だった。クラウドの台本の各台の記録（`shard=` の数）がこの個数と同じなら合格。違えば止まって Opus が理由を調べる。
（２）秒数の表（1列目が秒・2列目が backend から見た道・タブ区切り・`#` の行は見出し）は、この設計の PR が main に入った後に `docs/handoff/ci-pytest-durations/file-seconds-2026-12-31.tsv` を scripts/ci/test_file_durations.tsv（新しく作る） に写す（試しの枝で `git show origin/main:` から写す）。
（３）`.github/workflows/test.yml` の「Pick test files for this shard」の awk の行を、次の1行に替える（下の枠の中の文字そのまま）。

    python3 -I ../scripts/ci/split_test_files.py /tmp/all-tests.txt ../scripts/ci/test_file_durations.tsv "${{ strategy.job-total }}" "${{ matrix.shard }}" > /tmp/shard-tests.txt

この段の作業場所は `backend`。`scripts/ci/check_workflow_script_paths.py` は作業場所からの道を確かめるので、../scripts/ci/split_test_files.py は実在の確認を通る（同ファイル冒頭の説明で確認）。
（４）変えないもの: §35（７）（８）と同じ。台の数は先に2台。
（５）回し方: 2台で10回、そのあと3台に変えて10回。§35（10）と同じく1回ずつ流し直す。
（６）順番に配る分け方のやり直しは、時間で配る版を push するまでに終わった回で止める。この分け方は §41 で基準に届かず、§35（３）の配り直しに当たったため。止めた回数を記録に残す。
（７）秒数の表は古くなる。古くなっても全部のファイルは必ず走る（一覧は毎回 `find` で作る）。ずれるのは台の釣り合いだけ。本物の合流の設計で、表を作り直す手順と時期を決める。

## 43. 弊害と対処（2回目の試し）
- 時間で配ると、どのファイルがどの台に行くかが1回目と変わる。別のファイルに頼る試験がまだあれば、ここで落ちる。落ちたら §39 と同じく原因を記録する。台の job が failure になり、まとめる job が skipped になった場合は、§39 と同じく試しの枝で試験の側を直し（カードを別に出す）、本物の合流の前に別の PR で main へ入れる。
- 3台では同時に走る job が1つ増える。job が機械を待った時間も記録する（§36）。
- 戻し方: 試しの PR を閉じる。本番の元は何も変わらない。

## 44. 実装カード（クラウドの Sonnet へ・2回目の試し）
- 始める時: この設計の PR が main に入った後。
- 場所: §37 と同じ手順で作り、origin/release/ci-pytest-shard-trial に合わせる。先頭が `1f46b89f709d3476a47bdbaded5370fa163b5b30` か確かめる。違えば止まる。
- 触ってよいファイル: scripts/ci/split_test_files.py（新しく作る）・scripts/ci/test_file_durations.tsv（新しく作る）・`.github/workflows/test.yml`（§42（３）の1行だけ）。
- commit は1つ。push の前に `python3 -I scripts/ci/check_workflow_script_paths.py`・`python3 -I scripts/ci/check_ci_aggregators.py`・`bash scripts/dev/check-before-submit.sh` を流し、どれも 0 で終わることを確かめる。試験は手元で流さない。
- 終わりの報告: 先頭の SHA・差分の全文・3つの終了番号。
- 止まる条件: §37 と同じ。

## 45. 審査（Opus 自己審査・2026-12-31）
- §39〜§40 の事実は、GitHub の job の記録・成果物・ファイルの行・pytest の公式資料（Context7）で裏付けた。推測と未確認は分けた。
- 2回目の試しも Draft の PR の中だけで、本番と本番の元は変わらない。
- 分ける台本は、Opus が手元で同じ一覧に流して、抜けと重なりが無いことを確かめた。
- 未解決: まとめ役の job が長い回の理由・全部の台が取り消された場合の結果。どちらも本物の合流の設計で扱う。2回目の試しを始めることは妨げない。
- 判定: APPROVE（試しの設計として）。

## 46. 3台の試しの結果と、待っていた試験の直し（2027-01-01・Opus）

状態: 設計案作成済み・自己審査済み（同一AIの自己審査。独立した第二者審査ではない）。PO の「確立したなら進める」（2027-01-01）と GO 委任（ADR-1003）にもとづき進める。

### （１）測った結果（試しの PR 6080・最初の pytest の job の始まり〜まとめる job の終わり）
| 流し方 | 中央値 | 600秒以内の回 |
|---|---|---|
| main（1台） | 944秒 | 0/11 |
| 時間で配る2台 | 838秒 | 0/10 |
| 時間で配る3台 | 637秒 | 2/10 |
3台の10回は毎回すべて合格（11520 passed・79 skipped・1 xfailed）。KGI（600秒以下）には中央値で届かなかった。
- 出どころ: `docs/handoff/ci-pytest-durations/ci-span-runs-2027-01-01.md`（run ID・回ごとの時刻と秒・件数）。

### （２）原因（観測事実）
- 記録1: origin/release/ci-wait-cause-report 26a247c7338e7f218caeaf0d5a62b7230bc8f1c2 `docs/handoff/ci-pytest-durations/wait-cause-2027-01-01.md`
- 記録2: origin/release/ci-wait-cause-detail 1dab07273658411decfb139147a252b78472fa8e `docs/handoff/ci-pytest-durations/wait-cause-detail-2027-01-01.md`
- `backend/tests/test_real_redis_lockout.py` が読み込み時に `CELERY_BROKER_URL`・`CELERY_RESULT_BACKEND` を REDIS_URL の値で setdefault する（戻さない）。1台ではどの worker もこのファイルを読むので、Celery は CI の Redis に向く。
- 台に分けると、このファイルの無い台では `backend/app/celery_app.py` の既定 `redis://redis:6379/1`・`/2`（CI では引けない名前）に向く。`.delay()` 1回ごとに結果の置き場へのつなぎ直しが1秒おき20回（約19秒）続く（記録2）。
- 待っていた呼び出し: `backend/app/routers/webhook.py` の `fetch_avatar_for_lead.delay(`・`backend/app/services/inbound_translation.py` の `translate_inbound_message.delay(`・`backend/app/services/tcg_line_import_svc.py` の `extract_source_message_task.delay(`。38秒の試験は2回呼ぶ（記録2）。
- CI の記録10回: 台2で Instagram の試験12件が毎回19秒か38秒、台1で `backend/tests/test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate` が毎回約38秒。出どころは同じ記録の最後の節。
- 直しの効き目（記録2・同じ2ファイル60件・全部合格）: 直しなし 382.94秒 → 直しあり・REDIS_URL なし 0.92秒 → 直しあり・使い捨て Redis 0.90秒。

### （３）変更（`backend/tests/conftest.py` だけ）
`os.environ.setdefault("ADMIN_DATABASE_URL", os.environ["DATABASE_URL"])` の直後（origin/main e218a6c06 の20行目）に4行を足す。
```python
# 試験を台に分けても Celery の送り先を同じにする（docs/handoff/ci-pytest-durations/wait-cause-detail-2027-01-01.md）。
# CI は REDIS_URL があるので今の1台の流し方と同じ値、無い場所では memory を使う。
os.environ.setdefault("CELERY_BROKER_URL", os.environ.get("REDIS_URL") or "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", os.environ.get("REDIS_URL") or "cache+memory://")
```
- conftest は試験ファイルより先に読まれるので、どの台でも同じ値になる。
- 触らない: `backend/tests/test_real_redis_lockout.py`（CI では同じ値なので setdefault は何もしなくなる）・`.github/workflows/test.yml`・製品コード。危険なパス（migrations/deploy.yml/本番 scripts）は含まない。

### （４）代替案と選ばない理由
- memory:// に固定: 今の合格条件（CI の Redis）から変わり、全件への影響が未確認。
- test.yml の env に足す: CI だけで、手元・クラウドの待ちが残る。test.yml は別の GO が要る。
- lockout ファイルの setdefault を外すだけ: 1台でも待つようになる（記録1）。

### （５）影響範囲
- `CELERY_BROKER_URL` を読む所: `backend/app/celery_app.py`・`backend/app/celery_health.py`（試験は差し替え）・`backend/app/routers/health.py`（`backend/tests/test_p1_fixes.py` は patch.dict で空にする）・`backend/app/main.py`（未設定の警告だけ）。
- CI: 値は今と同じ（REDIS_URL の値）。K1 で実測する。本番: 試験のファイルだけなので変わらない。

### （６）受入条件
| 基準 | 検証方法 |
|---|---|
| K1 1台の CI で passed・skipped・xfailed の数が直前の main と同じで failed 0 | 直しの PR の pytest の最後の行と main の最新の行を比べる |
| K2 Instagram の12件と line_source の1件が台に分けても各2秒未満 | 試しの枝に直しを入れ、台ごとの `--durations` の行を読む |
| K3 3台の全体の時間の中央値が637秒より短い（KGI は600秒以下） | 試しの枝で10回流し、§46（１）と同じ測り方で数える |
| K4 Redis の無いクラウドで関係する7ファイル（`backend/tests/test_webhook_instagram.py`・`backend/tests/test_line_source_names.py`・`backend/tests/test_real_redis_lockout.py`・`backend/tests/test_celery_health.py`・`backend/tests/test_celery.py`・`backend/tests/test_p1_fixes.py`・`backend/tests/test_cache_mask_url.py`）が直しの前と同じ件数で合格し、待ちが消える | クラウドで直しの前後を1回ずつ流し、生の出力を記録 |

### （７）戻し方と維持
- 戻し方: conftest の4行を消す PR を出す（試験だけなので本番への影響なし）。
- 維持: conftest の中の説明の行が記録2を指す。新しい試験が Celery を呼んでも、conftest が先に送り先を決めるので台の分け方に左右されない。

### （８）審査（Opus 自己審査）
- 根拠: 記録1・記録2・CI の時間の記録（`docs/handoff/ci-pytest-durations/ci-span-runs-2027-01-01.md`）・ファイルの行で裏付けた。
- 未確認: 全件を直しありで流した結果（K1 で確かめる）・3台の時間（K3）。どちらも実測で決まり、設計の可否は変えない。K1 が合わなければ止めて PO へ。
- 判定: APPROVE。

## 47. 直しを入れた3台の10回の結果（2027-01-01・Opus）

状態: 測定済み・記録のみ。KGI（600秒以下）に届かないので、3台の流し方を本番の CI に入れる PR は出さない。次の進め方は PO が決める。

### （１）測ったもの
- 試しの PR 6080 の枝 release/ci-pytest-shard-trial、head 7fb664026b4bbc3f09d0c70ff8591520a38e6183（§46（３）の4行入り）。
- 実行 run ID 53017985996 の attempt 1〜10（2026-12-31 18:34 UTC 〜 21:13 UTC）。測り方は §46（１）と同じ（最初の pytest の job の始まり〜まとめる job の終わり）。
- 直しの前の比べる相手: §46（１）の「時間で配る3台」の10回（run 52913633562・`docs/handoff/ci-pytest-durations/ci-span-runs-2027-01-01.md`）。

### （２）全体の時間（秒）
| 回 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 中央値 | 600秒以内 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 直しの前 | 586 | 578 | 636 | 689 | 737 | 638 | 824 | 642 | 617 | 603 | 637 | 2/10 |
| 直しあり | 624 | 767 | 736 | 454 | 655 | 746 | 592 | 633 | 606 | 640 | 636.5 | 2/10 |

### （３）受入条件の判定（§46（６））
| 基準 | 結果 | 根拠 |
|---|---|---|
| K1 1台の件数が main と同じ・failed 0 | ○ | 直しの PR 6110 の最初の CI（run 53017796127・head 5c02dbc）と main の run 53012222103（52a06f4）がどちらも 11581 passed・79 skipped・1 xfailed。3台の10回の合計も同じ（台ごと 3132/3885/4564） |
| K2 Instagram の12件と line_source の1件が各2秒未満 | △（待ちは消えた・2秒未満は未確認） | `--durations` は台ごとに遅い30件だけを出す。直しの前は毎回19秒か38秒で一覧に出ていたこの13件が、10回30台すべてで一覧から消えた。一覧の最短は 2.06〜8.05秒なので、分かるのは「その台の最短より短い」まで。2秒未満かは全件の時間を出していないので確かめていない |
| K3 中央値が637秒より短い | 書いた基準では ○（636.5秒・0.5秒短い）。ただし効き目とは読まない | 同じ流し方の10回の中で 454〜767秒と300秒以上ずれるので、0.5秒の差は回ごとのずれの中に収まる |
| KGI 600秒以下 | × | 上の表 |

### （４）pytest 自身の時間（3台の合計・秒）
出どころ: 各 job の記録の最後の行（`N passed ... in X s`）。直しの前は run 52913633562、直しありは run 53017985996。

| | 中央値 | 最小 | 最大 |
|---|---|---|---|
| 直しの前 | 1387 | 1096 | 1624 |
| 直しあり | 1446 | 1096 | 1688 |
- 直しありで、同じ台の回ごとの幅は 台1 328〜657秒・台2 304〜649秒・台3 299〜547秒（1.8〜2.1倍）。30 job はすべて別の機械（runner 名が30通り）。
- 観測事実: 待ちの約19秒×十数件は消えたが、合計も全体も短くならなかった。
- 未確認: 短くならない理由。候補は機械ごとの速さのずれと、直しで台の中身が変わったこと（前 2908/3910/4702 → 後 3132/3885/4564）。どちらも確かめていない。
- 直しあり10回で遅い試験の上位（10回の最小〜最大）: `test_larger_result_set_public_pages_and_read_only_delivery`（24.15〜49.21秒）・`test_viewer_token_gets_401_on_every_app_route`（7.71〜48.92秒・48.92秒は1回目だけ）・`test_f_two_products_in_reverse_order_do_not_deadlock`（17.71〜33.77秒）。

### （５）次の候補（PO が選ぶ）
- 機械ごとの速さのずれを調べる（同じ中身を同じ回に何度も流し、ずれの大きさを数える）。
- 直しの後の時間で台の配り方を作り直す。
- 4台で試す。

### （６）審査（Opus 自己審査）
- 根拠: run 53017985996 の job の時刻（`gh api .../attempts/N/jobs`）と、各 job の記録の最後の行と `--durations` 行。
- 審査役（Opus）の指摘で K2・K3 の書き方、遅い試験の秒、出どころを直した。
- 判定: 記録として APPROVE。3台の本採用は KGI 未達のため出さない。

## 48. 機械ごとの速さのずれ（2027-01-02・Opus）
PO が §47（５）の「機械ごとの速さのずれを調べる」を選んだ（2027-01-02「1」）。新しく流さず、すでに取った記録で数えた。

### （１）出どころ
- 直しの前 run 52913633562 と直しあり run 53017985996 の pytest の job 60件の記録（各10回×3台）。
- 各 job の記録にある `lscpu` の `Model name`（CPU の型）と `CPU(s)`、最後の行 `N passed ... in X s`（pytest 自身の秒）。
- 集計の台本は作業メモ（リポジトリ外）。型ごとの表と10回の内訳はその出力を書き写した。

### （２）CPU の型ごとの pytest の秒（同じ台の中身で比べる）
`CPU(s)` は60件すべて 4。比は「同じ中身の台の中央値」に対する倍率。

| CPU の型 | job 数 | 比の中央値 | 比の幅 |
|---|---|---|---|
| Intel Xeon 6975P-C | 14 | 0.71 | 0.57〜1.00 |
| AMD EPYC 9V45 | 9 | 0.71 | 0.67〜1.01 |
| Intel Xeon 6973P-C | 1 | 0.77 | 0.77 |
| Intel Xeon Platinum 8573C | 7 | 0.99 | 0.94〜1.16 |
| AMD EPYC 7763 | 19 | 1.05 | 1.00〜1.24 |
| AMD EPYC 9V74 | 10 | 1.10 | 0.81〜1.41 |

- 例（直しあり・同じ 3885 件の台）: 6975P-C 328秒・9V45 354〜376秒・7763 548〜554秒・9V74 513〜657秒。
- 比が 1.00 付近まで上がる 6975P-C と 9V45 の job は、直しの前の 2908 件の台（19秒の待ちが入っていた台・495〜504秒）だけ。
- 速い型（6975P-C・9V45・6973P-C）は 60件中24件（40%）。残り36件（60%）は遅い型。

### （３）直しあり10回の全体の時間の内訳
全体 = いちばん遅い台の pytest の秒 ＋ 準備など（機械の準備・まとめ役・台の開始のずれ）。

| 回 | 全体 | 3台の型 | いちばん遅い台 | 準備など |
|---|---|---|---|---|
| 1 | 624 | 遅・遅・遅 | 544 | 80 |
| 2 | 767 | 遅・遅・遅 | 657 | 110 |
| 3 | 736 | 速・遅・遅 | 512 | 224 |
| 4 | 454 | 速・速・速 | 376 | 78 |
| 5 | 655 | 速・速・遅 | 570 | 85 |
| 6 | 746 | 遅・遅・遅 | 649 | 97 |
| 7 | 592 | 速・速・遅 | 517 | 75 |
| 8 | 633 | 遅・遅・遅 | 553 | 80 |
| 9 | 606 | 速・遅・遅 | 526 | 80 |
| 10 | 640 | 遅・遅・遅 | 549 | 91 |

- 3台とも速い型だった回は10回中1回（回4・454秒）。残り9回は遅い型が1台以上あり、592〜767秒。
- 「準備など」の中央値は 82.5秒。回3の 224秒は台の開始のずれが大きかった回（原因は確かめていない）。

### （４）分かったこと
- 観測事実: 直しありの30件では、速い型の job は最長 376秒、遅い型の job は最短 417秒で、2つの組は重ならない。
- 解釈（観測から読んだこと）: §47 の「同じ台で約2倍ずれる」の大部分は、GitHub が割り当てる CPU の型の違いで説明できる。ただし同じ AMD EPYC 9V74 の中でも比が 0.81〜1.41（約1.7倍）ずれ、型だけでは説明しきれない。
- 観測事実: 3台では、いちばん遅い台が遅い型に当たる回がほとんどで、その台の秒で全体が決まる。
- 未確認: CPU の型を選べるか（今の `ubuntu-latest` の機械では選ぶ設定を確かめていない）。
- 計算（測っていない）: 4台に分けると1台の中身は3台のときの約3/4。遅い型の台の 417〜657秒（最短は回3の台3・AMD EPYC 9V74 の 417.35秒、最長は回2の 657.45秒）が 313〜493秒になり、準備などの 82.5秒を足すと 396〜576秒（小数のまま足して丸めた）。これは中身が均等に減る仮定の計算で、確かめるには4台で10回流す必要がある。

### （５）次の候補（PO が選ぶ）
- 4台で10回流して確かめる（§43 の試しの枝で台の数だけ変える）。
- 遅い型に当たっても間に合うよう、試験の中の遅い所を減らす（遅い試験の上位から）。
- ここで止める（今の1台のまま）。

### （６）審査（Opus 自己審査）
- 根拠は60件の job の記録の `lscpu` と最後の行。型ごとの件数と秒は集計の台本の出力どおり。
- 4台の見込みは計算で、測った値ではないと書き分けた。
- 判定: 記録として APPROVE。

## 49. 4台の10回の結果（2027-01-02・Opus）
PO が §48（５）の「4台で10回流して確かめる」を選び、そのあと遅い試験を減らす順にした（2027-01-02「1」）。§43 の試しの枝（Draft PR #6080・マージしない）で、`.github/workflows/test.yml` の台の数の行だけを `shard: [1, 2, 3]` から `shard: [1, 2, 3, 4]` に変えた（commit 885178b8・変更はその1行だけと diff で確かめた）。

### （１）出どころ
- run 53172138585（Backend Tests・commit 885178b8）の attempt 1〜10。attempt 2〜10 は1回ずつ順に rerun した。
- 各 job の開始・終了の時刻（GitHub の記録）、記録にある `lscpu` の `Model name`、pytest の最後の行 `N passed ... in X s`。
- 集計の台本と生の記録は作業メモ（リポジトリ外）。下の表はその出力を書き写した。
- 全体 = 最初の pytest の台の開始から、まとめ役（pytest-combine-internal）の終了まで（§46 と同じ数え方）。

### （２）10回の内訳（秒）
「最後の台」は最後に終わった台。型は台1〜4の順で、速い型（6975P-C・9V45・6973P-C）を速、それ以外を遅と書いた。

| 回 | 全体 | 台の開始のずれ | 最後の台の pytest | 準備など | 4台の型 | 結果 |
|---|---|---|---|---|---|---|
| 1 | 441 | 41 | 365 | 76 | 速・遅・遅・遅 | 成功 |
| 2 | 501 | 0 | 418 | 83 | 遅・速・遅・遅 | 成功 |
| 3 | — | 24 | 351 | — | 速・遅・速・遅 | 失敗（下の（４）） |
| 4 | 614 | 96 | 445 | 169 | 遅・速・遅・遅 | 成功 |
| 5 | 720 | 160 | 482 | 238 | 遅・速・速・遅 | 成功 |
| 6 | 1090 | 446 | 629 | 461 | 遅・遅・速・速 | 成功 |
| 7 | 542 | 1 | 469 | 73 | 遅・遅・遅・遅 | 成功 |
| 8 | 491 | 19 | 408 | 83 | 速・速・遅・遅 | 成功 |
| 9 | 504 | 18 | 417 | 87 | 速・遅・遅・遅 | 成功 |
| 10 | 526 | 58 | 425 | 101 | 速・速・遅・遅 | 成功 |

- 成功した9回: 全体の中央値 526秒・最小 441秒・最大 1090秒。600秒以下は9回中6回。
- 比べる値: 3台（直しあり・§47）の中央値 636.5秒、600秒以下は10回中2回（454秒・592秒）。
- 成功した9回はどれも、4台の合計で 11636 件が通った（回ごとに件数は同じ）。
- 準備など（全体 − 最後の台の pytest）の中央値は 87秒。3台のときの 82.5秒とほぼ同じ。

### （３）600秒を超えた3回の中身
- 回4（614秒）と回5（720秒）: 最後の台の pytest は 445秒・482秒で、600秒より十分短い。超えた分は台の開始のずれ（96秒・160秒）と、台が終わってからまとめ役が始まるまでの待ち（65秒・99秒）。
- 回6（1090秒）: 台3だけ 18:52:24（UTC）に始まり、残り3台は 18:58:06〜18:59:50（UTC）に始まった（約6分のずれ）。さらに台1（AMD EPYC 9V74）の pytest が 629秒かかった。同じ台1・同じ型の回2は 411秒、回4は 445秒で、回6は回4の約1.41倍・回2の約1.53倍遅い。
- 解釈（観測から読んだこと）: 3回とも、超えた分の大部分は試験の中身ではなく、機械が空くまでの待ちとその機械の遅さ。どちらも GitHub 側で決まり、こちらの設定では変えられない。
- 未確認: 台の開始がずれた理由（GitHub の待ち行列の記録は見ていない）。

### （４）回3の失敗
- 台1で `tests/test_customer_conversion_pg.py::test_does_not_see_other_tenant_tables` が PostgreSQL の deadlock detected で1件失敗した（3884 passed・1 failed）。ほかの3台は成功した。
- 同じ種類の失敗（deadlock detected・pytest の表示は FAILED でなく ERROR）は、台が1つの run にもある。main の run 52425220640（2026-12-29）と、release の枝の run 52252791138（2026-12-28）で、どちらも `tests/test_tenant_user_ref_guard_pg.py::test_create_lead_rejects_other_tenant_user`。確かめた範囲は、最近の失敗した Backend Tests 40件の記録。
- 解釈: 4台に分けたことで新しく出た失敗ではなく、前からある時々の失敗と同じ種類。ただしこの1件だけでは、4台で出やすくなったかは言えない。
- 未確認: この deadlock の元の原因。

### （５）分かったこと
- 観測事実: 4台では、最後の台の pytest は 351〜629秒で、10回中9回は 482秒以下だった。3台のときの 376〜657秒（§48（３）・中央値 546.5秒）より短い。
- 観測事実: 全体の中央値は 636.5秒から 526秒に下がり、600秒以下の回は10回中2回から9回中6回に増えた。
- 観測事実: 600秒を超えた3回は、どれも台の開始のずれかまとめ役までの待ちが 96秒以上あった回。
- §48（４）の計算の見込み 396〜576秒に対し、待ちの小さかった6回（441〜542秒）はその範囲に入った。

### （６）次の候補（PO が選ぶ）
- 4台を main の設定に入れる（実装の変更。設計・カード・クラウドの担当・審査が要る。必須の確かめの名前が変わらないかを先に調べる）。
- 遅い試験を減らす（PO が先に選んだ次の手）。
- ここで止める（今の1台のまま）。

### （７）審査（Opus 自己審査）
- 根拠は run 53172138585 の10回の job の時刻・`lscpu`・最後の行。表は集計の台本の出力どおり。
- 回3の失敗は1件の観測で、原因も出やすさも確かめていないと書き分けた。
- 判定: 記録として APPROVE。

## 50. 4台を main の設定に入れる（2027-01-02・Opus）
PO の返事「1」（2027-01-02・4台をふだんの確かめに入れ、そのあと遅い試験を減らす）を受けた設計。試しの枝で10回確かめた形（§49）を、そのまま main に入れる。

### （１）目的と成功条件
| 基準 | 検証方法 |
|---|---|
| 合流後、main への push で走った Backend Tests を続けて10回数え、全体の時間（最初の `pytest-run-internal (N)` の始まり〜`pytest-combine-internal` の終わり）の中央値が 600 秒以下 | job の開始・終了の時刻から数える（§49 と同じ数え方）。今の1台は、main の push で成功した直近10回の `pytest-run-internal` の job だけで中央値 1087.5 秒（最小 798・最大 1364。run 53208085701〜53020690366・Opus が 2027-01-02 に数えた） |
| この PR の CI で、4台・まとめる job・まとめ役 `pytest (SQLite + PostgreSQL RLS)` がすべて success | `gh pr view --json statusCheckRollup` |
| 試験の件数が分ける前と同じ | この PR の4台の passed・skipped・xfailed の合計が、main の先頭 0fec58691 の1台の回（run 53208085701: 11739 passed・75 skipped・1 xfailed）と一致する。PR が main を取り込み直して試験が増減した場合は、取り込んだ先の main の回と比べる |
| カバレッジがまとめて 60% 以上で、分ける前との差が 1 点以内 | まとめる job の `TOTAL` を、同じ回の1台の `TOTAL`（run 53208085701 は 76%）と比べる |
| 必須チェックの名前が変わらない | `docs/specs/rule-enforcement/required-checks.txt` を変えない。まとめ役の名前 `pytest (SQLite + PostgreSQL RLS)` を変えない |
| 台の配り忘れ 0 件 | 各台の記録の `all=<全体> shard=<台の数>` で、4台の shard の合計が all と一致する |

### （２）現在地（観測事実）
- 試しの枝 `origin/release/ci-pytest-shard-trial` の先頭は 885178b834222089bdbf3ab51c5c77787a91872f。main との違いは次の5つ（`git diff origin/main...origin/release/ci-pytest-shard-trial --stat`）。
  - `.github/workflows/test.yml`（+70 −7: 4台の matrix・CPU の記録・台ごとのファイルの選び方・カバレッジの付け替えと上げ下ろし・まとめる job・まとめ役の needs と判定）
  - `scripts/ci/split_test_files.py`（新規 75 行: 秒数の表で台へ配る）
  - `scripts/ci/test_file_durations.tsv`（新規 544 行: run 52868586056 のファイルごとの秒）
  - `backend/tests/test_lead_country_control.py`（+6: scripts を読む道を自分で足す。§39）
  - `backend/tests/conftest.py`（Celery の送り先。同じ直しは既に main にある: `backend/tests/conftest.py:23-24`）
- 試しの枝が分かれた点 bb8ffd565 から main 0fec58691 までに、`.github/workflows/test.yml`・`backend/tests/test_lead_country_control.py`・`scripts/ci/` は変わっていない（`git diff --stat` が空）。変わったのは `backend/tests/conftest.py` だけ。
- main の試験ファイルは 554 個（`backend/tests` の test_ で始まる .py・`tests/sandbox/` を除く）。秒数の表に無いのは 12 個で、台本は表の中央値で数える（`scripts/ci/split_test_files.py` の `split`）。表にあって今は無いのは 1 個で、配る対象にならないだけ。
- リポジトリは公開（`gh api repos/shingo-ops/salesanchor` の `private: false`）。公開のリポジトリの標準の機械は無料で、使う量の上限も無い。同時に動かせる job は無料の契約で 20 個（GitHub の公式資料・Context7 `/websites/github_en_actions` で確認）。
- 持ち主の契約の種類は、shingo-cc の名義では読めない（`gh api user` の plan が null）。未確認。

### （３）変更（触ってよいファイルは4つだけ）
（１）`.github/workflows/test.yml`・`scripts/ci/split_test_files.py`・`scripts/ci/test_file_durations.tsv`・`backend/tests/test_lead_country_control.py` を、試しの枝の先頭 885178b83 のものと同じにする（`git checkout 885178b834222089bdbf3ab51c5c77787a91872f -- <4つ>`）。10回確かめた形をそのまま使う。
（２）`backend/tests/conftest.py` は持ってこない。main のほうが新しく、同じ直しが入り済み。
（３）足すのは1つだけ。まとめる job `pytest-combine` に `timeout-minutes: 10` を足す（今は書いていないので既定の 360 分。止まったときに長く待たないため）。

### （４）代替案と選ばない理由
- 3台: 中央値 636.5 秒で、600 秒以下は10回中2回（§47）。届かない。
- 5台以上: 試していない。まとめる job までの待ちと台の開始のずれが、台が増えるほど大きくなる見込み【推測】。確かめずに入れない。
- 遅い試験を先に減らす: 効き目が出るまで日数がかかる。PO は4台を先に選んだ。

### （５）影響範囲と弊害
- 変わるのは CI の Backend Tests の中の job の数だけ。製品のコード・本番・データは変わらない。
- 1回の確かめで同時に動く job が 1→4 に増え、まとめる job が1つ増える。同時に多くの PR が動くと、上限の 20 個に当たって待ちが増え、短くなった分が減ることがある。合流後の10回で待ちも数える。
- 台の名前が `pytest-run-internal` から `pytest-run-internal (1)`〜`(4)` になる。必須チェックではない（`docs/specs/rule-enforcement/required-checks.txt`）。`docs/specs/client-ip/kgi.md:35` の記述は過去の記録なので直さない。
- 秒数の表は古くなる。古くなっても全部のファイルは必ず走る（一覧は毎回 `find` で作り、台本が全部を1回ずつ配ったかを確かめて、違えば止まる）。ずれるのは台の釣り合いだけ。
- 前からある時々の deadlock（§49（４））は、分けても分けなくても出る。この変更では直さない。
- `backend/pyproject.toml:62` の「2 vCPU」の注記は古い（§35（11））。この変更では直さない。

### （６）戻し方
- この PR を取り消す（revert の PR）。1台の形に戻る。

### （７）維持
- 秒数の表の作り直しは、次の「遅い試験を減らす」で、その時点の main の4台の記録（junit の成果物 `junit-shard-<N>`）から作り直す。
- 合流後の10回の数えは Opus が行い、この文書に §51 として残す。中央値が 600 秒を超えたら、原因（待ち・遅い機械・試験）を分けて PO に伝える。

### （８）実装カード（クラウドの Sonnet へ）
- 場所: `bash scripts/new-worktree.sh release/ci-pytest-four-shard-main` で作る。そのあと `git -C <wt> fetch origin` と `git -C <wt> switch -C release/ci-pytest-four-shard-main origin/release/ci-pytest-four-shard-main` で、Opus が先に push したこの設計の commit に合わせる。先頭が `origin/release/ci-pytest-four-shard-main` と同じことを確かめる。
- 触ってよいファイル: （３）の4つだけ。設計・台帳は触らない。
- 手順:
  （１）`git -C <wt> checkout 885178b834222089bdbf3ab51c5c77787a91872f -- .github/workflows/test.yml scripts/ci/split_test_files.py scripts/ci/test_file_durations.tsv backend/tests/test_lead_country_control.py`
  （２）`git -C <wt> diff --cached --stat` が4ファイルで、`.github/workflows/test.yml` の差分が §50（２）のとおりか見る。
  （３）`.github/workflows/test.yml` の `pytest-combine:` の `runs-on: ubuntu-latest` の次の行に `    timeout-minutes: 10` を足す（字下げは空白4つ）。
  （４）commit は1つ。文は `ci: run backend tests on 4 machines (design §50)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
  （５）commit の後で `python3 -I scripts/ci/check_workflow_script_paths.py`・`python3 -I scripts/ci/check_ci_aggregators.py`・`bash scripts/dev/check-before-submit.sh` を流し、どれも 0 で終わることを確かめる。0 でなければ push せずに止まる。試験は手元で流さない。
  （６）`git -C <wt> push -u origin release/ci-pytest-four-shard-main`（力ずくの push はしない）。
- 順番の理由: 1つ目の検査は実在の一覧を `git ls-tree -r --name-only HEAD` で作る（`scripts/ci/check_workflow_script_paths.py:44`）。3つ目は commit していない変更があると止まる（`scripts/dev/check-before-submit.sh:129`）。どちらも commit の後でないと 0 にならない。
- 終わりの報告: 先頭の SHA・`git diff origin/main --stat` の全文・（３）の足した行の前後5行・3つの検査の終了番号。CI の結果は待たない。
- 止まる条件: 先頭が合わない・（２）で4ファイル以外が出た・守られたファイルの見張りに止められた・検査が 0 で終わらない・push を断られた。止まって理由と出力を報告する。

### （９）審査（Opus 自己審査）
- 根拠: 試しの10回（§49）・今の1台の10回（（１））・`git diff` の結果・Context7 の公式資料。
- 危ない場所: `scripts/` と `.github/workflows/` を含むので、合流の前に GO 記録が要る（`scripts/check-process-artifacts.js` の `DANGEROUS_PATTERNS`）。GO は「POの委任に基づくClaude Opus発行」で、PO の返事「1」の範囲。
- 未確認: 持ち主の契約の種類（同時の上限が 20 より多いかどうか）。上限が 20 でも成り立つ前提で設計した。
- 判定: APPROVE（実装に進めてよい）。
- 直し（2027-01-02）: クラウドの1回目と2回目は BLOCKED。カードが検査を commit の前に流す順だったため、1つ目と3つ目の検査が 0 にならなかった（担当の報告を PO が画面から写した・上の2つの行で Opus が裏付けた）。（８）の順を「commit → 検査 → push」に直した。直す前の順を書いたのは Opus の設計漏れ。

## 51. 読み込む順で中身が変わる試験を直す（2027-01-02・Opus）
### （１）起きたこと（観測事実）
- 先頭 251dc184d（main 144953acb を取り込んだ後）の CI で、台2だけが落ちた。run 53257809199 job 164929762957。
- 落ちたのは `backend/tests/test_staff_join_discord.py` の集め込み（collection）で、`AttributeError: module 'discord' has no attribute 'ui'`。結果は `2459 passed, 9 skipped, 1 xfailed, 4 errors`。
- 原因: `backend/tests/test_discord_ticket_channel.py:10-42` は、そのときまだ `discord` が読み込まれていなければ、中身の少ない作り物を `sys.modules["discord"]` に入れる。`backend/tests/test_staff_join_discord.py:18` は本物の `discord` が要る。
- 試験はファイルの一覧の順に集め込まれる。台2の一覧（`scripts/ci/split_test_files.py` の出力）では、作り物を入れるファイルが22番目、壊れたファイルが93番目だった。その前の21個に、本物の `discord` を読むファイルが無かった。
- 1つ前の先頭 f8be05141 の台2では、作り物を入れるファイルの前に `backend/tests/test_discord_outside_ticket_notice.py`（`import discord` が7行目）があった。だから本物が先に入り、通っていた。main で `backend/tests/test_order_costs_pg.py` が1つ増え、秒数の表に無いので中央値で数えたため、配り方がずれた（審査役の配る台本の出力 s8-2 と s9-2 の比べ）。
- 1台の main では、名前の順で `backend/tests/test_conversation_unify_bin15.py:31` と `backend/tests/test_discord_bot_texts.py:22` の `import discord` が先に来る。だから作り物は一度も入らず、いつも本物で通っている。

### （２）同じ形の試験（全部）
`git grep -n 'sys.modules\[' -- backend/tests` と `git grep -n 'ModuleType(' -- backend/tests` で探した。読み込む順で本物と作り物が入れ替わるのは次の3つだけ。
- `backend/tests/test_discord_ticket_channel.py:10`（`discord`）
- `backend/tests/test_real_redis_lockout.py:56-57`（`reportlab` とその下の14個）
- `backend/tests/test_security_hardening.py:45-46`（同じ）

`discord.py==2.4.0`（`backend/requirements.txt:24`）と `reportlab`（`backend/requirements.txt:39`）は CI に入っている。今の4台では、reportlab の2つはどちらも本物を読むファイル（`backend/tests/test_invoice_pdf_payment.py` は台1、`backend/tests/test_invoice_pdf_address.py` は台4）の後ろにある。だから今は落ちない。ただ、表やファイルが増えると、同じ形で落ちうる。

### （３）直し方（試験のファイル3つ・どれも「本物があれば本物を使う」）
- `backend/tests/test_discord_ticket_channel.py:10` の `if "discord" not in sys.modules:` を、次の3行にする。下の作り物の中身（11〜42行目）は字下げも含めてそのまま残す。
```
try:
    import discord  # noqa: F401  本物があれば本物を使う（読み込む順で作り物に入れ替わらないように。設計 §51）
except ImportError:  # discord.py が入っていない所だけ作り物を使う
```
- `backend/tests/test_real_redis_lockout.py:56-57` と `backend/tests/test_security_hardening.py:45-46` の2行を、次の4行にする（ループの中・字下げは空白4つ）。
```
    try:
        importlib.import_module(_mod)  # 本物があれば本物を使う（設計 §51）
    except ImportError:
        sys.modules[_mod] = MagicMock()
```
  さらに、両方のファイルの `import hashlib` の次の行に `import importlib` を足す。
- 1台の main では、3つとも今でも本物を読んで通っている（（１）の最後の行と、reportlab は `backend/tests/test_invoice_pdf_address.py`・`backend/tests/test_invoice_pdf_payment.py` が名前の順で先に来るため）。だから直した後の中身は、main で今走っているものと同じになる。

### （４）代替案と選ばない理由
- `backend/tests/conftest.py` の先頭で本物を読む: 全部の試験に効く。ただ、作り物を入れる側の書き方が残り、別の場所で同じ形が増える。直すのは入れる側にする。
- 台への配り方を固定する: 表やファイルが増えるたびにずれる。根本にならない。

### （５）基準と検証方法
| 基準 | 検証方法 |
|---|---|
| 3つのファイルだけが変わる | `git diff origin/main...HEAD --stat` で、§50 の6つに `backend/tests/test_discord_ticket_channel.py`・`backend/tests/test_real_redis_lockout.py`・`backend/tests/test_security_hardening.py` が足されるだけ |
| 集め込みの失敗が 0 件 | 直した先頭の CI で、4台すべてが success。`errors` の行が無い |
| 試験の件数が main と同じ | 4台の passed・skipped・xfailed の合計が、同じ main の1台の回と一致する |
| 作り物の行は残る | `backend/tests/test_discord_ticket_channel.py` の `types.ModuleType("discord")` と、2つのファイルの `sys.modules[_mod] = MagicMock()` が残っている |

### （６）実装カード（クラウドの Sonnet へ）
- 場所: `bash scripts/new-worktree.sh release/ci-pytest-four-shard-main` で作る。そのあと `git -C <wt> fetch origin` と `git -C <wt> switch -C release/ci-pytest-four-shard-main origin/release/ci-pytest-four-shard-main`。先頭が `origin/release/ci-pytest-four-shard-main` と同じことを確かめる。
- 触ってよいファイル: （３）の3つだけ。設計・台帳・workflow・scripts は触らない。
- 手順:
  （１）（３）のとおり3つのファイルを直す。
  （２）`git -C <wt> diff --stat` が3ファイルで、足した行と消した行が（３）のとおりか見る。
  （３）`python3 -I -c "import ast,sys; [ast.parse(open(p).read()) for p in sys.argv[1:]]" backend/tests/test_discord_ticket_channel.py backend/tests/test_real_redis_lockout.py backend/tests/test_security_hardening.py` が 0 で終わることを確かめる（書き方の誤りが無いことだけを見る。試験は手元で流さない）。
  （４）commit は1つ。文は `test: use the real discord/reportlab when installed so shard order cannot swap in stubs (design §51)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
  （５）commit の後で `bash scripts/dev/check-before-submit.sh` を流し、0 で終わることを確かめる。0 でなければ push せずに止まる。
  （６）`git -C <wt> push -u origin release/ci-pytest-four-shard-main`（力ずくの push はしない）。
- 終わりの報告: 先頭の SHA・`git diff HEAD~1 --stat` の全文・3つのファイルの直した所の前後5行・（３）と（５）の終了番号。CI の結果は待たない。
- 止まる条件: 先頭が合わない・3ファイル以外が変わった・見張りに止められた・検査が 0 で終わらない・push を断られた。止まって理由と出力を報告する。
- 注意: `backend/tests/test_real_redis_lockout.py` の中の接続先の既定値と合言葉の行は、報告に書き写さない。直す所（56-57行目と import の所）の前後だけを示す。

### （７）審査（Opus 自己審査）
- 根拠: 落ちた job の記録・審査役の配る台本の出力・`git grep` の結果・1台の main の名前の順。
- 危ない場所: 変えるのは試験のファイルだけ。製品のコード・本番・データは変わらない。workflow と scripts は変えないので、GO 記録の「test.yml が GO の後で変わっていない」は保たれる。
- 未確認: 4台で3つのファイルが本物を読んで通るかは、直した先頭の CI で確かめる。1台の main では毎回本物で通っている（（３）の最後）。
- 判定: APPROVE（実装に進めてよい）。§50 の PO の返事「1」の範囲（4台を入れるのに要る直し）。
- 設計漏れ: §50 の審査では、読み込む順で中身が変わる試験を探していなかった。§39（test_lead_country_control）で同じ種類の失敗を一度見ていたのに、全部を探す手順を入れ忘れたのが原因です。
