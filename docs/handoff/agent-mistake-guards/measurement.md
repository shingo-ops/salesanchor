# 測定記録 — エージェントの作業ミスを機械で止める

設計: docs/handoff/agent-mistake-guards/design.md §5。すべて生の出力（コピペ）。
実測日: 2027-01-02。実測場所: /root/worktrees/sa-main-ro/release-agent-mistake-guards
（`release/agent-mistake-guards`、実測開始時 HEAD `388634cc2`）。

---

## §1 直す前（実装前）の赤の実測

### 1-1. 守り手 #1（`docs` を名乗り `frontend/src` を含むコミット → 止まるはず）

まだ `frontend/.husky/commit-msg` が無い状態を、使い捨ての検証用リポジトリ
（`mktemp -d`）で再現。本物の repo には一切触れていない。

```
$ mkdir -p frontend/src docs && echo "console.log(1)" > frontend/src/b.ts && echo "record" > docs/a.md
$ git add docs/a.md frontend/src/b.ts
$ git commit -q -m "docs(x): 記録だけのはず"
$ git log --oneline
19ba3ec docs(x): 記録だけのはず
RESULT: 通った（＝止められない）＝ before is red
```

→ **赤（期待どおり）**: `docs(x):` と名乗りながら `frontend/src/b.ts` を含むコミットが、
何の抵抗もなく成立した。

### 1-2. 守り手 #5（作業開始前の点検が遅れのコミット数を必ず表示する）

直す前の `scripts/dev/executor-preflight.sh`（変更前の内容）をそのまま実行。

```
$ bash /tmp/.../before-check/executor-preflight.sh
== executor preflight (identity=shingo-cc, mode=fix) ==
[1/3] network -> api.github.com
  [OK]   GitHub API 到達
[2/3] gh auth = shingo-cc
  [OK]   gh は shingo-cc
[3/3] git config user.name = shingo-cc
  [OK]   git user.name は shingo-cc
[4/4] long-lived branch -> origin/main
  [OK]   origin/main は存在
==============================================
PREFLIGHT OK — 作業続行可
```

→ **赤（期待どおり）**: 「いま居る作業ツリーが origin/main から何コミット遅れているか」を
示す行が**どこにも無い**（本店 `/root/projects/salesanchor` 向けの G2.2 警告は、
閾値30コミット以下だと何も出さないうえ、今回のworktree自身の遅れではない）。

### 1-3. 守り手 #6（`--for-recon` で1コミットでも遅れていたら赤になる）

同じ変更前のスクリプトに `--for-recon` を渡す。

```
$ bash /tmp/.../before-check/executor-preflight.sh --for-recon
== executor preflight (identity=shingo-cc, mode=fix) ==
...(1-2と同じ4項目)...
==============================================
PREFLIGHT OK — 作業続行可
$ echo $?
0
```

→ **赤（期待どおり）**: `--for-recon` という引数自体が存在しないため、
遅れがあっても exit 0 のまま（機能そのものが無い）。

### 1-4. 守り手 #5・#6・#7 まとめて（新しい試験を変更前のスクリプトに当てた結果）

新設する `scripts/dev/test_executor_preflight_freshness.sh` を、変更前の
`executor-preflight.sh`（`git show HEAD:scripts/dev/executor-preflight.sh` から復元した版）
に対して実行。

```
$ bash /tmp/.../before-check/test_before.sh
FAIL T1 既定でも遅れ0のINFO行が出る
PASS T1 既定は exit 0
FAIL T2 遅れ3件を表示する(#5)
PASS T2 既定では止めない(exit 0)
PASS T2 PREFLIGHT OK のまま
FAIL T3 --for-recon で遅れ1件を表示する
FAIL T3 --for-recon は exit 1(#6)
FAIL T3 PREFLIGHT FAIL
FAIL T3 FAIL行に理由が出る
FAIL T4 --for-recon で遅れ0を表示する
PASS T4 --for-recon かつ最新は exit 0(#7)
PASS T4 PREFLIGHT OK
FAIL T4 OK行が出る
FAIL T5 --check --for-recon でも遅れを検出して exit 1
FAIL T5 --check --for-recon の遅れ表示
PASS 5/15
(exit code 1)
```

→ **10/15 が赤**（#5・#6 に対応する項目が軒並み失敗。#7 はたまたま一部通るが、
「遅れ0のINFO行」を出す要件は満たしていない）。

---

## §2 実装後（直した後）の緑の実測

### 2-1. 守り手 #1〜#4（`test-docs-commit-scope.js`、node:test 単体試験）

```
$ node --test frontend/scripts/test-docs-commit-scope.js
TAP version 13
# Subtest: \#1 docs(x): … commit containing frontend/src/useSSE.ts is blocked
ok 1 - \#1 docs(x): … commit containing frontend/src/useSSE.ts is blocked
# Subtest: \#2 docs(x): … commit with only docs/a.md passes
ok 2 - \#2 docs(x): … commit with only docs/a.md passes
# Subtest: \#3 docs: … commit with docs/a.md and README.md (*.md outside docs/) passes
ok 3 - \#3 docs: … commit with docs/a.md and README.md (*.md outside docs/) passes
# Subtest: \#4 fix(x): … commit containing frontend/src/useSSE.ts passes (not a docs commit)
ok 4 - \#4 fix(x): … commit containing frontend/src/useSSE.ts passes (not a docs commit)
# Subtest: regression: the actual incident file list (docs + 2 code files) is blocked
ok 5 - regression: the actual incident file list (docs + 2 code files) is blocked
# Subtest: only the first line decides the type; later lines are ignored
ok 6 - only the first line decides the type; later lines are ignored
# Subtest: a type that merely starts with "docs" but is not docs(...)/docs: is not treated as a docs commit
ok 7 - a type that merely starts with "docs" but is not docs(...)/docs: is not treated as a docs commit
# Subtest: a docs commit with zero staged files is not blocked
ok 8 - a docs commit with zero staged files is not blocked
1..8
# tests 8
# pass 8
# fail 0
```

→ **緑（8/8）**。

### 2-2. 守り手 #5〜#7（`test_executor_preflight_freshness.sh`、実装後のスクリプトに対して）

```
$ bash scripts/dev/test_executor_preflight_freshness.sh
PASS T1 既定でも遅れ0のINFO行が出る
PASS T1 既定は exit 0
PASS T2 遅れ3件を表示する(#5)
PASS T2 既定では止めない(exit 0)
PASS T2 PREFLIGHT OK のまま
PASS T3 --for-recon で遅れ1件を表示する
PASS T3 --for-recon は exit 1(#6)
PASS T3 PREFLIGHT FAIL
PASS T3 FAIL行に理由が出る
PASS T4 --for-recon で遅れ0を表示する
PASS T4 --for-recon かつ最新は exit 0(#7)
PASS T4 PREFLIGHT OK
PASS T4 OK行が出る
PASS T5 --check --for-recon でも遅れを検出して exit 1
PASS T5 --check --for-recon の遅れ表示
PASS 15/15
```

→ **緑（15/15）**。

### 2-3. 守り手 #2・#3・#4（記録だけ／コードだけ／`docs:`+`docs/`外の`.md` → 通る）

使い捨ての検証用リポジトリで、本物の `frontend/.husky/commit-msg` と
`frontend/scripts/check-docs-commit-scope.js` をそのまま配置して実行（本物の repo には触れていない）。

```
=== #4: docs: (no scope) + docs/a.md + README.md (*.md outside docs/) -> should PASS ===
$ git commit -m "docs: 記録だけのはず（scopeなし）"
[main (root-commit) b84a11f] docs: 記録だけのはず（scopeなし）
 2 files changed, 2 insertions(+)
 create mode 100644 README.md
 create mode 100644 docs/a.md
RC=0
COMMIT_COUNT=1
```

→ **緑**: `docs:`（スコップなし）＋`docs/a.md`＋`README.md`（`docs/` 配下でない `*.md`）は通った。

守り手 #2・#3 は、後述§3の本物の作業ツリーでの実測（§3-2・§3-3）でも実地確認済み。

---

## §3 本物の作業ツリーでの実測（実際にコミットを作って試す）

### 3-1. 守り手 #1: `docs(...)` を名乗り `frontend/src` のファイルを含むコミット → 止まること

```
$ BEFORE_COUNT=$(git log --oneline | wc -l); echo "BEFORE_COUNT=$BEFORE_COUNT"
BEFORE_COUNT=20518
$ echo "// guard-test-temporary-line (will be reverted)" >> frontend/src/hooks/useSSE.ts
$ git add frontend/src/hooks/useSSE.ts
$ git commit -m "docs(agent-mistake-guards): 記録のはずが誤ってコードを含む試験用コミット"
🔍 ADR-067: ダークモード色規約チェック中...
⚠️  frontend/node_modules が無いため、書き方の検査（lint-staged）を飛ばしました。CI の Lint & Dark Mode Check で検査されます
✅ ADR-067チェック完了
✅ CLAUDE.md サイズチェック PASSED
❌ commit-msg: docs を名乗るコミットに記録以外のファイルが含まれています
   （docs/ 配下でも *.md でもないファイル）:
   - frontend/src/hooks/useSSE.ts

   直し方のどちらか:
   ① コードを含めるなら、コミットの型を docs 以外（fix/feat 等）に変える
   ② 記録だけのコミットにするなら、コードのファイルを外す: git restore --staged <path>
COMMIT_RC=1
$ AFTER_COUNT=$(git log --oneline | wc -l); echo "AFTER_COUNT=$AFTER_COUNT"
AFTER_COUNT=20518
```

→ **止まった（COMMIT_RC=1）。コミットは増えていない（20518 → 20518）。**
後片付け: `git restore --staged frontend/src/hooks/useSSE.ts && git checkout -- frontend/src/hooks/useSSE.ts`
で復元済み（`git status --short` で差分なしを確認。`git reset --hard` は使っていない）。

### 3-2. 守り手 #2: `docs(...)` を名乗り記録（`docs/*.md`）だけのコミット → 通ること（実コミット）

```
$ git add docs/ai-agents/lessons.d/20270102-agent-mistake-guards-recap.md AGENTS.md
$ git commit -m "docs(agent-mistake-guards): 機械で守れない誤り6件をlessons.dに記録しAGENTS.mdから導線を足す"
...
✅ CLAUDE.md サイズチェック PASSED
[release/agent-mistake-guards 747e4c650] docs(agent-mistake-guards): ...
 2 files changed, 47 insertions(+)
 create mode 100644 docs/ai-agents/lessons.d/20270102-agent-mistake-guards-recap.md
```

→ **通った（実コミット成立。AGENTS.md は `*.md` として記録扱い）。**

### 3-3. 守り手 #3: コードを含むが `docs` を名乗らないコミット → 通ること（実コミット）

```
$ git commit -m "feat(agent-mistake-guards): docsコミットに記録以外が混ざったら止めるcommit-msgフックを追加"
[release/agent-mistake-guards 006054970] feat(agent-mistake-guards): ...
 3 files changed, 187 insertions(+)

$ git commit -m "feat(agent-mistake-guards): executor-preflightに作業ツリーの鮮度表示と--for-reconを追加"
[release/agent-mistake-guards 15942dc26] feat(agent-mistake-guards): ...
 3 files changed, 157 insertions(+), 3 deletions(-)
```

→ **どちらも通った**（`feat(...)` はコードを含んでも commit-msg の対象外）。

---

## §4 `npm run check:all` の代替確認（`frontend/node_modules` が無いため個別実行）

この端末には `frontend/node_modules` が無いため `npm run check:all` 全体は回せない
（task の前提どおり）。個々のスクリプトを node 単体で実行して確認した。

### 4-1. `node --test scripts/test-*.js`（`test:scripts` が拾う形そのもの）

```
$ cd frontend && node --test scripts/test-*.js
...
1..20
# tests 20
# pass 19
# fail 1
```

→ 新規追加の `test-docs-commit-scope.js` を含む20ファイルが対象になり、
新規分はすべて合格（8/8）。唯一の失敗 `test-generate-icon-sizes.js` は
本便と無関係の既存の失敗（`frontend/node_modules` が無く `postcss` を import できないため。
エラー: `Cannot find package 'postcss'`）で、本便の変更前から存在する環境制約。

### 4-2. `node frontend/scripts/check-claude-size.js`（AGENTS.md の行数確認）

```
$ node frontend/scripts/check-claude-size.js
⚠️  tools/claude-channels/intake/CLAUDE.md: LIMITS 未登録 — check-claude-size.js の LIMITS 配列に追加してください（ADR-076・ADR-1040）
✅ CLAUDE.md サイズチェック PASSED
$ echo $?
0
```

→ **PASSED（exit 0）**。警告1件は本便と無関係の既存ファイル（本便では触っていない）。
`wc -l AGENTS.md` = **48行**（上限80行に対し余白32行。足したのは2行＋見出し無しの
地続き2行で計3行増）。

---

## §5 `docs/ai-agents/lessons.d/` の表示確認

`bash scripts/lessons-view.sh` は `git rev-parse --git-common-dir` から
**本店**（このworktreeとは別の `/root/projects/salesanchor`）を算出して読む作りのため、
この作業ツリー単体では本物の本店を書き換えずに実行結果を得られない
（本店は別リポジトリであり、本タスクの指示「この作業ツリーの中だけで作業する」に反するため触っていない）。

代わりに、スクリプトが使っているのと同じ照合（`^分類: 6-3` への前方一致）を
このworktreeの `docs/ai-agents/lessons.d/` に対して直接実行し、新設ファイルが
正しく拾われることを確認した。

```
$ for tag in 6-1 6-2 6-3 6-4 6-5; do
    for f in docs/ai-agents/lessons.d/*.md; do
      grep -q "^分類: ${tag}" "$f" && echo "[tag=$tag] $(basename "$f")"
    done
  done | grep agent-mistake
[tag=6-3] 20270102-agent-mistake-guards-recap.md
```

→ 新設ファイルは `分類: 6-3` として正しく拾われる（`lessons-view.sh` の
「未清書ポスト」節に表示される書式要件を満たす）。

---

## §6 `scripts/lessons-view.sh` の読み先の欠陥と修正（追加作業。Planner実測の続き）

design.md §3 は「機械で守れない6件は `docs/ai-agents/lessons.d/` に記録し、`bash scripts/lessons-view.sh`
で読める」としていたが、**この束ね表示自体が本店（`git rev-parse --git-common-dir` の親）固定で読んでおり、
本店が大きく遅れている環境ではこの作業ツリーで足した記録が一切見えない**欠陥が見つかった
（Planner実測。本店 `/root/projects/salesanchor` は origin/main から13,881コミット遅れ・
`docs/ai-agents/lessons.d/` が20件 vs このworktreeの22件で不一致）。

### 6-1. 直す前（実測・Plannerからの引き継ぎをこのセッションでも再確認）

```
$ git -C /root/projects/salesanchor log --oneline -1
b16a42241 Merge pull request #3427 from shingo-ops/release/frontend-icon-contract
$ git -C /root/projects/salesanchor rev-list --count HEAD..origin/main
13881
$ ls /root/projects/salesanchor/docs/ai-agents/lessons.d/ | wc -l
20
$ ls docs/ai-agents/lessons.d/ | wc -l
22
$ diff <(ls /root/projects/salesanchor/docs/ai-agents/lessons.d/) <(ls docs/ai-agents/lessons.d/)
20a21,22
> 20261015-go-record-delegated-issuer.md
> 20270102-agent-mistake-guards-recap.md
```

直す前の `scripts/lessons-view.sh`（`git show HEAD:scripts/lessons-view.sh` で復元した、
`GIT_COMMON_DIR` の親を `MAIN_REPO_ROOT` とする実装。本便の commit 5fc5ace3d 時点の内容）を
このworktree上の一時コピーに復元し、このworktree内から実行:

```
$ git show HEAD:scripts/lessons-view.sh > /tmp/.../lessons-before/lessons-view.sh
$ bash /tmp/.../lessons-before/lessons-view.sh | tail -3
（§6本文 155 行 ＋ ポスト 26 枚）
⚠️ ポストが20枚を超えています。清書便（本体§6への逐語移植）を計画してください。
$ bash /tmp/.../lessons-before/lessons-view.sh | grep -c "20270102-agent-mistake-guards-recap"
0
```

→ **赤（期待どおり）**: このworktreeに実在する新設ファイルが `lessons-view.sh` の出力に1件も出ない
（本店 `/root/projects/salesanchor` を読みに行っているため）。

### 6-2. 直した内容

`scripts/lessons-view.sh` の読み先決定を `git rev-parse --show-toplevel`（いまの作業ツリー自身）に変更。
変数名も実態に合わせ `MAIN_REPO_ROOT` → `REPO_ROOT` に改名。

before（6〜9行目）:
```sh
GIT_COMMON_DIR="$(git rev-parse --git-common-dir 2>/dev/null)"
if [[ "${GIT_COMMON_DIR}" = /* ]]; then MAIN_REPO_ROOT="$(dirname "${GIT_COMMON_DIR}")"; else MAIN_REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"; fi
DP_FILE="${MAIN_REPO_ROOT}/docs/ai-agents/design-partner.md"
LESSONS_DIR="${MAIN_REPO_ROOT}/docs/ai-agents/lessons.d"
```

after（6〜12行目）:
```sh
# 読み先は「いま実行している作業ツリー」(本店ではない)。
# scripts/ledger-*.sh の「本店固定」の型(git-common-dirの親を本店とみなす)を流用したのは写し間違い。
# 台帳(ledger)は本店にしか無い共有1枚だが、教訓(lessons.d/)はリポジトリの中身なので、
# 作業ツリーから読むのが正しい(本店から実行すれば従来どおり本店が読める。退行なし)。
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
DP_FILE="${REPO_ROOT}/docs/ai-agents/design-partner.md"
LESSONS_DIR="${REPO_ROOT}/docs/ai-agents/lessons.d"
```

直した後、このworktreeから再実行:

```
$ bash scripts/lessons-view.sh | tail -3
（§6本文 155 行 ＋ ポスト 28 枚）
⚠️ ポストが20枚を超えています。清書便（本体§6への逐語移植）を計画してください。
$ bash scripts/lessons-view.sh | grep -c "20270102-agent-mistake-guards-recap"
1
```

→ **緑**: 新設ファイルを含むポスト数が26→28に増え（本便で足した2件分）、新設ファイル名も出力に現れる。

### 6-3. 守り手 `scripts/dev/test_lessons_view_root.sh`（新設）の実測

偽の「本店＋そこから生やした作業ツリー」(`git worktree add`)を使い、本物の repo には触れていない。

直した後（緑）:
```
$ bash scripts/dev/test_lessons_view_root.sh
PASS T1 作業ツリーから実行すると新しい教訓(new.md)が出る
PASS T2 作業ツリーから実行すると古い教訓(old.md, mainから継承)も出る
PASS T3 本店から実行すると古い教訓(old.md)が出る(退行なし)
PASS T4 本店から実行すると work だけの新しい教訓(new.md)は出ない(本店には無いファイルなので)
PASS 4/4
```

直す前の `lessons-view.sh`（`git show HEAD:scripts/lessons-view.sh` で復元した、本便着手時点の本店固定版）
に同じ試験を当てた結果（赤）:
```
$ bash test_before.sh   # SCRIPT を直す前のlessons-view.shに差し替えた複製
FAIL T1 作業ツリーから実行すると新しい教訓(new.md)が出る
PASS T2 作業ツリーから実行すると古い教訓(old.md, mainから継承)も出る
PASS T3 本店から実行すると古い教訓(old.md)が出る(退行なし)
PASS T4 本店から実行すると work だけの新しい教訓(new.md)は出ない(本店には無いファイルなので)
PASS 3/4
(exit code 1)
```

→ **直す前は T1 が赤、直した後は4/4緑。**

### 6-4. 変異試験（直した `lessons-view.sh` に「本店固定」を戻す改変を当てる）

本物の `scripts/lessons-view.sh`（直した後の版）に、読み先決定部分だけを
「本店固定」に戻す改変を一時的に当てて、守り手が本当に本物であることを確認した
（確認後、直した版に戻している。`git status --short` で差分なしを確認済み）。

```sh
# MUTATION: 本店固定に戻した(変異試験用)
GIT_COMMON_DIR="$(git rev-parse --git-common-dir 2>/dev/null)"
if [[ "${GIT_COMMON_DIR}" = /* ]]; then REPO_ROOT="$(dirname "${GIT_COMMON_DIR}")"; else REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"; fi
DP_FILE="${REPO_ROOT}/docs/ai-agents/design-partner.md"
LESSONS_DIR="${REPO_ROOT}/docs/ai-agents/lessons.d"
```

```
$ bash scripts/dev/test_lessons_view_root.sh
FAIL T1 作業ツリーから実行すると新しい教訓(new.md)が出る
PASS T2 作業ツリーから実行すると古い教訓(old.md, mainから継承)も出る
PASS T3 本店から実行すると古い教訓(old.md)が出る(退行なし)
PASS T4 本店から実行すると work だけの新しい教訓(new.md)は出ない(本店には無いファイルなので)
PASS 3/4
$ echo $?
1
```

→ **変異で T1 が赤になる（守り手は本物。仕組みを壊すとちゃんと検知する）。**
変異を戻した後の再実行で4/4緑に復帰していることも確認済み（6-3の「直した後」と同一出力）。

---

## §7 `test-docs-commit-scope.js` が判定関数しか試験していなかった穴と修正（追加作業。Planner実測）

`frontend/scripts/test-docs-commit-scope.js` の既存8件は純粋関数 `checkDocsCommitScope()` しか
呼んでおらず、**`frontend/.husky/commit-msg` そのものを消しても8件は全部緑のまま**だった
（前便B-2・事故当時「守り手16件が全部緑だった」のと同じ壊れ方。Planner実測）。

### 7-1. 追加した通し試験（E2E）

- `E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook`
  （使い捨て git リポジトリに本物の `frontend/.husky/commit-msg`・`frontend/scripts/check-docs-commit-scope.js`
  をコピーし、本物の `git commit` を実行して 0 以外で終わる・コミットが増えないことを確認）
- `E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook`
  （同じ仕掛けで `fix(x):` は成立しコミットが1件作られることを確認）
- `the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js`
  （使い捨てリポジトリを使わず、本物の `frontend/.husky/commit-msg` の存在・実行権限・
  `check-docs-commit-scope.js` への呼び出しを直接確認。消されたら赤になる）

git が無い環境・`core.hooksPath` が効かない環境では `t.skip()` で飛ばす
（この端末では git もhooksPathも動くため、実際には全件走った。§7-2参照）。

### 7-2. 全件緑の実測

```
$ node --test frontend/scripts/test-docs-commit-scope.js
...
ok 1 - \#1 docs(x): … commit containing frontend/src/useSSE.ts is blocked
ok 2 - \#2 docs(x): … commit with only docs/a.md passes
ok 3 - \#3 docs: … commit with docs/a.md and README.md (*.md outside docs/) passes
ok 4 - \#4 fix(x): … commit containing frontend/src/useSSE.ts passes (not a docs commit)
ok 5 - regression: the actual incident file list (docs + 2 code files) is blocked
ok 6 - only the first line decides the type; later lines are ignored
ok 7 - a type that merely starts with "docs" but is not docs(...)/docs: is not treated as a docs commit
ok 8 - a docs commit with zero staged files is not blocked
ok 9 - E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook
ok 10 - E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook
ok 11 - the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js
1..11
# tests 11
# pass 11
# fail 0
```

### 7-3. 変異試験①: `frontend/.husky/commit-msg` を `exit 0` だけにする

```
$ printf '#!/usr/bin/env sh\nexit 0\n' > frontend/.husky/commit-msg; chmod +x frontend/.husky/commit-msg
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(ok|not ok)"
ok 1 - \#1 docs(x): … commit containing frontend/src/useSSE.ts is blocked
ok 2 - \#2 docs(x): … commit with only docs/a.md passes
ok 3 - \#3 docs: … commit with docs/a.md and README.md (*.md outside docs/) passes
ok 4 - \#4 fix(x): … commit containing frontend/src/useSSE.ts passes (not a docs commit)
ok 5 - regression: the actual incident file list (docs + 2 code files) is blocked
ok 6 - only the first line decides the type; later lines are ignored
ok 7 - a type that merely starts with "docs" but is not docs(...)/docs: is not treated as a docs commit
ok 8 - a docs commit with zero staged files is not blocked
not ok 9 - E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook
ok 10 - E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook
not ok 11 - the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js
# pass 9
# fail 2
```

→ **赤になった（#9・#11）。** 復元後:
```
$ cp <退避した原本> frontend/.husky/commit-msg; chmod +x frontend/.husky/commit-msg
$ git status --short frontend/.husky/commit-msg
(出力なし＝差分なし)
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^# (pass|fail)"
# pass 11
# fail 0
```

### 7-4. 変異試験②: `commit-msg` から `check-docs-commit-scope.js` の呼び出し行を消す

```sh
# 削除前の最終行
node "$REPO_ROOT/frontend/scripts/check-docs-commit-scope.js" "$1"
# 削除後
# (呼び出し行を変異試験で削除)
```

```
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(ok|not ok)|^# (pass|fail)"
ok 1 - \#1 docs(x): … commit containing frontend/src/useSSE.ts is blocked
ok 2 - \#2 docs(x): … commit with only docs/a.md passes
ok 3 - \#3 docs: … commit with docs/a.md and README.md (*.md outside docs/) passes
ok 4 - \#4 fix(x): … commit containing frontend/src/useSSE.ts passes (not a docs commit)
ok 5 - regression: the actual incident file list (docs + 2 code files) is blocked
ok 6 - only the first line decides the type; later lines are ignored
ok 7 - a type that merely starts with "docs" but is not docs(...)/docs: is not treated as a docs commit
ok 8 - a docs commit with zero staged files is not blocked
not ok 9 - E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook
ok 10 - E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook
ok 11 - the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js
# pass 10
# fail 1
```

→ **赤になった（#9）。**（#11はコメント行に同じファイル名の文字列が残っていたため今回は検知できなかったが、
呼び出し行そのものが消えたことは#9が確実に検知している。）復元後:
```
$ cp <退避した原本> frontend/.husky/commit-msg; chmod +x frontend/.husky/commit-msg
$ git status --short frontend/.husky/commit-msg
(出力なし＝差分なし)
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^# (pass|fail)"
# pass 11
# fail 0
```

---

## §8 `test_executor_preflight_freshness.sh` の環境依存（ネット到達・gh認証）の穴と修正（追加作業。Planner実測）

### 8-1. 直す前（実測・Plannerからの引き継ぎをこのセッションでも再現）

この端末でネット到達・gh認証の状態が変わり（起動時は到達していたが、現在は到達不可）、
直す前の `test_executor_preflight_freshness.sh`（本物の `executor-preflight.sh` をそのまま呼ぶ版）は
**鮮度とは無関係な検査1（ネット到達）が先に `[FAIL]` になり、`PREFLIGHT` 自体が常に赤になる**ため、
`exit 0`/`PREFLIGHT OK` を期待する T1・T2・T4 が軒並み赤になった:

```
$ bash scripts/dev/test_executor_preflight_freshness.sh
PASS T1 既定でも遅れ0のINFO行が出る
FAIL T1 既定は exit 0
PASS T2 遅れ3件を表示する(#5)
FAIL T2 既定では止めない(exit 0)
FAIL T2 PREFLIGHT OK のまま
PASS T3 --for-recon で遅れ1件を表示する
PASS T3 --for-recon は exit 1(#6)
PASS T3 PREFLIGHT FAIL
PASS T3 FAIL行に理由が出る
PASS T4 --for-recon で遅れ0を表示する
FAIL T4 --for-recon かつ最新は exit 0(#7)
FAIL T4 PREFLIGHT OK
PASS T4 OK行が出る
PASS T5 --check --for-recon でも遅れを検出して exit 1
PASS T5 --check --for-recon の遅れ表示
PASS 10/15
```

→ Plannerの実測（10/15・FAIL行も同一）と一致。CIのランナーでは `gh` が未認証のため、
実際にはもっと確実にこの壊れ方になる（検査2でも `bad` が呼ばれる）。

### 8-2. 直した内容

**`scripts/dev/executor-preflight.sh` 本体は変更していない**（逃げ道を作らない方針。design.md §4）。
試験側 (`scripts/dev/test_executor_preflight_freshness.sh`) だけを直した:

- 使い捨ての `bin/` ディレクトリに偽 `curl`（何を渡されても `exit 0`）と
  偽 `gh`（`auth status --active` に `account shingo-cc` を含む行を返して `exit 0`）を置き、
  `run()` で `PATH="$BIN_DIR:$PATH"` として先頭に差し込む
- `run()` で `HOME="$FAKE_HOME"`（使い捨てディレクトリ）にして、グローバルな `~/.gitconfig` 等の
  影響を排除する（`$WORK` 側には既にローカルな `user.name`/`user.email` を設定済みなので、
  HOMEを変えても鮮度判定には影響しない）

直した後、このworktree上で再実行:

```
$ bash scripts/dev/test_executor_preflight_freshness.sh
PASS T1 既定でも遅れ0のINFO行が出る
PASS T1 既定は exit 0
PASS T2 遅れ3件を表示する(#5)
PASS T2 既定では止めない(exit 0)
PASS T2 PREFLIGHT OK のまま
PASS T3 --for-recon で遅れ1件を表示する
PASS T3 --for-recon は exit 1(#6)
PASS T3 PREFLIGHT FAIL
PASS T3 FAIL行に理由が出る
PASS T4 --for-recon で遅れ0を表示する
PASS T4 --for-recon かつ最新は exit 0(#7)
PASS T4 PREFLIGHT OK
PASS T4 OK行が出る
PASS T5 --check --for-recon でも遅れを検出して exit 1
PASS T5 --check --for-recon の遅れ表示
PASS 15/15
```

### 8-3. 仕掛けを外すと10/15に戻ることの実測（仕掛けが効いている証拠）

`run()` の `PATH="$BIN_DIR:$PATH" HOME="$FAKE_HOME"` だけを取り除いた状態（本物の `curl`・`gh`・
グローバル環境に戻す）で再実行:

```
$ # run() を OUT="$(cd "$WORK" && bash "$SCRIPT" "$@" 2>&1)" に戻して実行
PASS T1 既定でも遅れ0のINFO行が出る
FAIL T1 既定は exit 0
PASS T2 遅れ3件を表示する(#5)
FAIL T2 既定では止めない(exit 0)
FAIL T2 PREFLIGHT OK のまま
PASS T3 --for-recon で遅れ1件を表示する
PASS T3 --for-recon は exit 1(#6)
PASS T3 PREFLIGHT FAIL
PASS T3 FAIL行に理由が出る
PASS T4 --for-recon で遅れ0を表示する
FAIL T4 --for-recon かつ最新は exit 0(#7)
FAIL T4 PREFLIGHT OK
PASS T4 OK行が出る
PASS T5 --check --for-recon でも遅れを検出して exit 1
PASS T5 --check --for-recon の遅れ表示
PASS 10/15
```

→ **8-1と完全に一致する10/15に戻った（仕掛けが効いている証拠）。** 実験後、
`git diff` で差分を確認しながら直した版に戻し、再実行で15/15に復帰することを確認済み。

### 8-4. 変異試験のやり直し（偽物を置いたことで数が変わるか）

`scripts/dev/executor-preflight.sh` を一時的に変異させ（実験後に原本へ復元。
`git status --short scripts/dev/executor-preflight.sh` が空であることを確認済み）、
直した試験(`test_executor_preflight_freshness.sh`、偽curl/gh入り)を当てた。

**変異A: `--for-recon` の閾値を `-gt 999999` に壊す**（103行目 `if [ "$behind_head" -gt 0 ]` →
`if [ "$behind_head" -gt 999999 ]`）

```
$ bash scripts/dev/test_executor_preflight_freshness.sh
PASS T1 既定でも遅れ0のINFO行が出る
PASS T1 既定は exit 0
PASS T2 遅れ3件を表示する(#5)
PASS T2 既定では止めない(exit 0)
PASS T2 PREFLIGHT OK のまま
PASS T3 --for-recon で遅れ1件を表示する
FAIL T3 --for-recon は exit 1(#6)
FAIL T3 PREFLIGHT FAIL
FAIL T3 FAIL行に理由が出る
PASS T4 --for-recon で遅れ0を表示する
PASS T4 --for-recon かつ最新は exit 0(#7)
PASS T4 PREFLIGHT OK
PASS T4 OK行が出る
FAIL T5 --check --for-recon でも遅れを検出して exit 1
PASS T5 --check --for-recon の遅れ表示
PASS 11/15
```

→ **11/15**（以前と同じ件数）。偽curl/ghのおかげで、今回は鮮度と無関係な検査1・2の汚染が無く、
純粋に閾値の変異だけが赤（T3の3件・T5の1件）として現れている。

**変異B: 遅れの表示行を消す**（101行目 `echo "  [INFO] HEAD は origin/main より ${behind_head} コミット遅れ"` を削除）

```
$ bash scripts/dev/test_executor_preflight_freshness.sh
FAIL T1 既定でも遅れ0のINFO行が出る
PASS T1 既定は exit 0
FAIL T2 遅れ3件を表示する(#5)
PASS T2 既定では止めない(exit 0)
PASS T2 PREFLIGHT OK のまま
FAIL T3 --for-recon で遅れ1件を表示する
PASS T3 --for-recon は exit 1(#6)
PASS T3 PREFLIGHT FAIL
PASS T3 FAIL行に理由が出る
FAIL T4 --for-recon で遅れ0を表示する
PASS T4 --for-recon かつ最新は exit 0(#7)
PASS T4 PREFLIGHT OK
PASS T4 OK行が出る
PASS T5 --check --for-recon でも遅れを検出して exit 1
FAIL T5 --check --for-recon の遅れ表示
PASS 10/15
```

→ **10/15**（以前と同じ件数）。どちらの変異も、偽物を置いたことで件数が変わらなかった
（今回の環境変化＝ネット到達不可、が無ければ元々この2種の変異の赤件数は11/15・10/15のままだった）。
復元後、`git status --short scripts/dev/executor-preflight.sh` が空、かつ再実行で15/15に復帰することを確認済み。

### 8-5. `test_lessons_view_root.sh` の環境依存の確認

```
$ EMPTY_HOME=$(mktemp -d)
$ env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" bash scripts/dev/test_lessons_view_root.sh
PASS T1 作業ツリーから実行すると新しい教訓(new.md)が出る
PASS T2 作業ツリーから実行すると古い教訓(old.md, mainから継承)も出る
PASS T3 本店から実行すると古い教訓(old.md)が出る(退行なし)
PASS T4 本店から実行すると work だけの新しい教訓(new.md)は出ない(本店には無いファイルなので)
PASS 4/4
$ echo $?
0
```

→ `scripts/lessons-view.sh` は `curl`・`gh` を一切使わず（`grep -n "curl\|gh auth\|network" scripts/lessons-view.sh` で
該当なしを確認）、`HOME` を空にしグローバル環境を消した `env -i` 実行でも4/4緑。**環境依存は無い。**

### 8-6. `.github/workflows/executor-preflight-test.yml` の変更要否

**変更不要と判断した。** 理由: このワークフローは `gh auth` のセットアップや実ネットワークへの
到達を前提にしていない（単に `bash scripts/dev/test_executor_preflight_freshness.sh` /
`test_lessons_view_root.sh` を呼ぶだけ）。今回の直しは試験スクリプト内部で完結しており、
ワークフロー側に追加の設定（`gh auth login` 等）を足す必要はない。

---

## まとめ

| # | 直す前 | 直した後 |
|---|---|---|
| 1 | 赤（§1-1） | 緑（§2-3, §3-1） |
| 2 | （該当なし） | 緑（§2-3, §3-2） |
| 3 | （該当なし） | 緑（§3-3） |
| 4 | （該当なし） | 緑（§2-3） |
| 5 | 赤（§1-2, §1-4） | 緑（§2-2） |
| 6 | 赤（§1-3, §1-4） | 緑（§2-2） |
| 7 | （該当なし。機能自体が無かった） | 緑（§2-2） |
| lessons-view本店固定 | 赤（§6-1, §6-3） | 緑（§6-2, §6-3, §6-4） |
| commit-msgフック未配線の穴(E2E) | 赤（§7-3, §7-4の変異試験で実証） | 緑（§7-2, 11/11） |
| freshness試験の環境依存(curl/gh) | 赤（§8-1, §8-3。10/15） | 緑（§8-2, 15/15）。変異A=11/15・変異B=10/15（§8-4、件数は従来と同じ） |
