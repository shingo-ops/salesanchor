# 実装カード 便1a 直し2: 確かめ (a) を最大 3 回まで試し、毎回の数を記録に出す

- 親: `docs/handoff/log-retention-archive/design.md`（正）の §1-3「第 10 版で直したこと」と 5. の 3. (a)、K19
- 状態: 便1a は PO 実装承認済み（2026-12-28「1」）。本カードは便1a の初回の本番反映で見つかった止まりの直しで、承認済みの K19 の範囲（合格の条件は変えない）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージ・本番の確かめは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1a 直し2」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1a 直し2 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的。`.github/workflows/` と `monitoring/promtail/promtail.yml` は触らない。

## カード発行前チェック（design-partner.md §5.5）

| 項目 | 結果 |
|---|---|
| 1 記号をバッククォートで囲む | ○ |
| 2 PR は作らせない（Opus が作る） | ○ |
| 3 報告の宛先（完了報告の本文に生出力を全文） | ○ |
| 4 1便1目的（確かめ (a) の試し直しと数の記録だけ） | ○ |
| 5 枝は Opus が作った `release/log-archive-check-a-retry` を使う | ○ |
| 6 書式は実例で示す（入れ替える行の全文） | ○ |
| 7 合格基準を出力まで縛る | ○ |
| 8 数だけで止めない | ○ |
| 9 出力量に上限 | ○ |
| 10 報告様式 3 点 | ○ |
| 11 期待値は実測から（prod1 の実物を Opus が 2026-12-28 18:47〜18:50 JST に流した） | ○ |
| 12 止めるのは push の前だけ | ○ |
| 13 委任文の定型 4 点 | ○ |

## 根拠（Opus が実物で確かめた事実。2026-12-28）

- 反映の記録（実行 52266941210、「Apply promtail」の段）: `確かめ(a): 番号=0 結果の行=0` → `失敗: 確かめ(a)が不合格。作り直しません` → `PROMTAIL_APPLY_RESULT=failed recreated=0 migrated=0 restored=0`。
- prod1 で同じ命令を手で流すと 10 回とも `rc=0 lines=1`。台本の 91 行目までを 3 通りの動かし方で流しても 3 回とも `結果の行=1`。原因は未確認。
- 今の台本 `monitoring/scripts/promtail_apply.sh` の 78〜83 行が確かめ (a) の本体。84〜91 行は伏せ字の確かめで、`${WORK}/a.out` を読む。
- 試験 `monitoring/scripts/tests/test_promtail_apply.py` の偽の docker は `-stdin` のとき 1 行を返す（74〜78 行）。偽の `sleep` は呼ばれたことを `calls.log` に書く（181 行から）。

## 触るファイル（これ以外は 1 文字も変えない）

- `monitoring/scripts/promtail_apply.sh`
- `monitoring/scripts/tests/test_promtail_apply.py`

## やること

### 0. 場所

`git -C /home/user/salesanchor fetch origin release/log-archive-check-a-retry` の後、`bash scripts/new-worktree.sh release/log-archive-check-a-retry --claude --no-launch` で場所を作り、その中で作業する（枝は Opus が作り、設計書とこのカードを commit 済み。その上に積む）。作れないときは `BLOCKED:` で止まる。

### 1. `monitoring/scripts/promtail_apply.sh`

8 行目 `RETRY_SECONDS=...` の次に 2 行を足す:

```bash
A_TRIES="${PROMTAIL_APPLY_A_TRIES:-3}"
A_GAP_SECONDS="${PROMTAIL_APPLY_A_GAP_SECONDS:-10}"
```

78〜83 行（`rc=0` から `|| fail "確かめ(a)が不合格。作り直しません"` まで）を、次の全文に入れ替える。84 行目からの伏せ字の確かめは変えない（最後の回の `${WORK}/a.out` を読む）。

```bash
a_ok=0
a_try=1
while [ "${a_try}" -le "${A_TRIES}" ]; do
  rc=0
  printf 'promtail-apply-check password=%s\n' "${FAKE_VALUE}" |
    docker run --rm -i "${VERIFY_ARGS[@]}" -stdin -dry-run >"${WORK}/a.out" 2>"${WORK}/a.err" || rc=$?
  tab_lines="$(grep -c $'}\t' "${WORK}/a.out" || true)"
  out_lines="$(wc -l <"${WORK}/a.out" | tr -d ' ')"
  err_lines="$(wc -l <"${WORK}/a.err" | tr -d ' ')"
  client_lines="$(grep -c '^Clients configured:' "${WORK}/a.out" || true)"
  echo "確かめ(a) ${a_try}回目: 番号=${rc} 結果の行=${tab_lines} 出力の行=${out_lines} 誤りの行=${err_lines} 送り先の表示=${client_lines}"
  if [ "${rc}" -eq 0 ] && [ "${tab_lines}" -eq 1 ]; then
    a_ok=1
    break
  fi
  if [ "${a_try}" -lt "${A_TRIES}" ]; then
    sleep "${A_GAP_SECONDS}"
  fi
  a_try=$((a_try + 1))
done
if [ "${a_ok}" != "1" ]; then
  fail "確かめ(a)が${A_TRIES}回とも不合格。作り直しません"
fi
```

### 2. `monitoring/scripts/tests/test_promtail_apply.py`

- 偽の docker の `if "-stdin" in args:` の枝の先頭で、`state["a_runs"]` を 1 増やし、増やす前の値が `state.get("a_empty_runs", 0)` より小さいときは、何も出さずに `done(0)` で終える（標準入力は読んで捨てる）。それ以外は今と同じ。
- `VerifyTests` に試験を 3 つ足す:
  - `test_a_empty_once_then_passes`: `a_empty_runs=1` で終わりの番号 0。`-stdin` を含む呼び出しが 2 回。記録に `確かめ(a) 1回目: 番号=0 結果の行=0` と `確かめ(a) 2回目: 番号=0 結果の行=1` がある。`sleep 10` が 1 回呼ばれている。
  - `test_a_empty_three_times_fails_before_touching`: 未移行の入れ物（`self.unmigrated()`）と `a_empty_runs=5` で、番号 0 でない。`-stdin` を含む呼び出しが 3 回。記録に `確かめ(a)が3回とも不合格` がある。`docker stop` と `up` の呼び出しが 0 回。最後の行が `PROMTAIL_APPLY_RESULT=failed recreated=0 migrated=0 restored=0`。
  - `test_a_tries_env_is_used`: `PROMTAIL_APPLY_A_TRIES=1` を渡し `a_empty_runs=5` で、`-stdin` を含む呼び出しが 1 回、`sleep` の呼び出しに `10` が無い。環境変数を渡すため、`run_script` に `env_extra=None` の引数を足し、渡されたら `env.update(env_extra)` する（ほかの試験は変えない）。
- 記録に `FAKEVALUE` が出ないことを、足した 3 つの試験すべてで `assertNotIn` で確かめる。
- 今ある試験は変えない（`test_docker_run_has_loki_url` の 2 回もそのまま通るはず）。

## 確かめること（出力を全部、完了報告の本文に貼る。1 つの出力が 300 行を超えたら先頭 150 行と末尾 150 行）

1. `git diff --stat origin/release/log-archive-check-a-retry` に出るのが「触るファイル」の 2 本だけ。
2. `git diff origin/release/log-archive-check-a-retry -- monitoring/scripts/promtail_apply.sh` の全文。
3. `python3 monitoring/scripts/tests/test_promtail_apply.py -v` の全文（クラウドに docker が無ければ本物の像の試験は skip と出る。それ以外は全部 ok。数は今の 49 に 3 を足した 52）。
4. `bash -n monitoring/scripts/promtail_apply.sh && echo SYNTAX_OK`。`shellcheck` があれば `shellcheck monitoring/scripts/promtail_apply.sh` の全文（無ければ「shellcheck なし」）。
5. `grep -c "set -x" monitoring/scripts/promtail_apply.sh` の出力が 0。

1〜5 のどれかが合わない時は push しないで `NEEDS_DECISION:` と生の出力を返す。

## 想定される分岐

停止するときは、どの分岐でも完了報告の本文に理由と生の出力を書いて終える（停止の報告の宛先は Opus）。

- `new-worktree.sh` の最後に Claude Code 起動のエラーが出る → 無視して `git worktree list` で場所の実在を確かめて続ける。
- 78〜83 行が上の「根拠」と違う（main で書き換わっている）→ 変えずに `NEEDS_DECISION:` と `sed -n '70,95p'` の出力を返す。
- 試験が通らず、台本を直しても 3 回で通らない → push せずに `NEEDS_DECISION:` と最後の試験の出力を返す。
- 見張りに止められる → 言い換えずに止まり、止まった手順の番号・最後のコマンド・理由の原文を書いて `BLOCKED:` で終える。

## 提出

commit の文はファイルに Write で書き、`git commit -F` で渡す。commit は 1 つ。push は `git -C` の後に場所の絶対パスを付けた形で、`push -u origin release/log-archive-check-a-retry` を単独で流す。

```
fix(monitoring): retry promtail check (a) up to 3 times and log counts each time (bin 1a fix 2)

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
```

END OF CARD
