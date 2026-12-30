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
