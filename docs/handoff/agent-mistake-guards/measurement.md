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

→ **【独立審査L-8で訂正】** 「20ファイルが対象になり」は誤り。実際は**3ファイル・20テスト**
（ファイル数とテスト件数を取り違えていた）:
```
$ ls -1 frontend/scripts/test-*.js | wc -l
3
```
新規追加の `test-docs-commit-scope.js`（8件）を含む3ファイル・20テストが走り、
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

---

## §9 独立審査12件の指摘のうち9件（①〜⑨）への対応（追加作業。Planner実測の続き）

直すものは①〜⑨の9件のみ（範囲は増やさない・減らさない。⑥は`executor-preflight.sh`本体も対象に含む）。
`docs/handoff/agent-mistake-guards/recon.md`・`design.md` は触っていない（Plannerが別途更新）。

### 9-1. ①〜③ 判定の直し（H-3・L-11・M-4）の実測（checklistの6系列を本物のcommit-msgフックで実行）

使い捨てリポジトリに本物の `frontend/.husky/commit-msg`・`frontend/scripts/check-docs-commit-scope.js`
をコピーして、コーディネーターの checklist をそのまま実行した（本物の repo には触れていない）。

```
=== 1. docs(x): + docs/scripts/evil.js -> 止まる ===
❌ commit-msg: docs を名乗るコミットに記録以外のファイルが含まれています
   （docs/ 配下の非実行ファイル、またはリポジトリ直下の *.md 以外）:
   - docs/scripts/evil.js
RC=1 COMMIT_COUNT=0

=== 2. docs(x): + docs/img/a.png -> 通る ===
[main (root-commit) 4a387ea] docs(x): msg
RC=0 COMMIT_COUNT=1

=== 3. docs(x): + frontend/src/evil.md -> 止まる ===
❌ commit-msg: docs を名乗るコミットに記録以外のファイルが含まれています
   - frontend/src/evil.md
RC=1 COMMIT_COUNT=0

=== 4a. Docs(x): + frontend/src/evil.md -> 止まる ===  RC=1 COMMIT_COUNT=0
=== 4b. DOCS: + frontend/src/evil.md -> 止まる ===      RC=1 COMMIT_COUNT=0
=== 4c. docs(x)!: + frontend/src/evil.md -> 止まる ===  RC=1 COMMIT_COUNT=0
=== 4d. docs (x): + frontend/src/evil.md -> 止まる ===  RC=1 COMMIT_COUNT=0

=== 5. docs(x): + 日本語ファイル名の.mdだけ(docs/配下) -> 通る ===
[main (root-commit) 925a029] docs(x): msg
 create mode 100644 "docs/\346\227\245\346\234\254\350\252\236\343\203\225\343\202\241\343\202\244\343\203\253.md"
RC=0 COMMIT_COUNT=1
```

（4a〜4dは出力が同型のため要点のみ転記。各回の生ログは同一形式で全件確認済み）

おまけ（M-4の副次効果・空白入りファイル名）:
```
=== docs(x): + docs/配下の空白入りファイル名.md -> 通る ===
[main (root-commit) fe8079d] docs(x): msg
 create mode 100644 docs/file with space.md
RC=0 COMMIT_COUNT=1
```

**判断した点（報告）**: ①の指示文だけを文字どおり読むと「実行拡張子の除外」のみで、
`frontend/src/evil.md` が止まる理由が説明できない（`.md`は除外対象拡張子に無いため）。
checklistは明確にこれを「止まる」と要求しており、H-3の問題提起文（「`.md`を名乗るコードファイルも通る」）
とも一致するため、`isRecordFile`を「docs/配下 → 許可」「docs/外は**パス区切りを含まない**`*.md`
（例: リポジトリ直下のREADME.md）のみ許可」と解釈して実装した。これにより①の指示文・checklist・
既存試験（README.mdがdocs/外でも通る回帰試験）のすべてを同時に満たす。指示文には明記されていない
解釈なので、判断として報告する。

### 9-2. ④ skipをやめる・#11の照合を絞る（H-2）の実測

git を PATH から外した環境（非Windows）で実行し、**skipではなくassert.fail()で赤になる**ことを確認:

```
$ PATH=<gitを含まない最小PATH> node --test frontend/scripts/test-docs-commit-scope.js
...
not ok 19 - E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook
not ok 20 - E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook
ok 21 - the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js
not ok 22 - E2E push: --amend to a docs(x): message with a code file is blocked at push time
not ok 23 - E2E push: a plain docs-only push still succeeds (no false positive)
# pass 19
# fail 4
# skipped 0
```

→ **skipped 0**（以前の仕組みならここが4件skipになり、フックを壊しても検出できなかった）。

#11（コメントに名前を残す変異）の実証。`commit-msg`の呼び出し行を
「本当は check-docs-commit-scope.js を呼ぶべきだが、審査の抜け道として削除した / exit 0」に変異:

```
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(ok|not ok)|^# (pass|fail)"
...
not ok 19 - E2E: a real "git commit" with docs(x): … + frontend/src file is actually blocked by the hook
ok 20 - E2E: a real "git commit" with fix(x): … + frontend/src file passes through the hook
not ok 21 - the real frontend/.husky/commit-msg exists, is executable, and calls check-docs-commit-scope.js
ok 22 - E2E push: --amend to a docs(x): message with a code file is blocked at push time
ok 23 - E2E push: a plain docs-only push still succeeds (no false positive)
# pass 21
# fail 2
```

→ **#21が赤になった**（以前の単純文字列一致なら、コメントに `check-docs-commit-scope.js` という
文字列が残っているだけで緑のままだった）。復元後、`git status --short frontend/.husky/commit-msg`
の差分確認のうえ再実行し23/23に復帰を確認済み。

### 9-3. ⑤ node不在時の静かな素通りをやめる（L-10）の実測

node を含まない最小PATHで、本物の `commit-msg` を通して実行:

```
=== docs(x): + docs/a.md のみ、node無し -> 止まる(検査できないため) ===
❌ commit-msg: node が無いため docs コミットの記録範囲チェックができません。
   docs(...)/docs: を名乗るコミットは、この判定が通らないと記録以外の混入を検出できません。
   直し方: node を使えるようにするか、コミットの型を docs 以外（fix/feat 等）に変えてください。
RC=1 COMMIT_COUNT=0

=== fix(x): + docs/b.md、node無し -> 通る(docs型でないので従来どおり) ===
⚠️  node が無いため docs コミット範囲チェックを飛ばしました（docs 型以外のコミットなので続行します）。
[main (root-commit) c7f0b9e] fix(x): 何か
RC=0 COMMIT_COUNT=1
```

### 9-4. ⑥ `--for-recon` の先行・未保存対応（M-5）の実測

`scripts/dev/executor-preflight.sh` 本体に先行(`origin/main..HEAD`)・未保存(`git status --porcelain`)の
判定を追加し、OK文言も実測に合わせた。新設試験T6（先行）・T7（未保存）を含め全23件:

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
PASS T6 --for-recon で先行1件を表示する
PASS T6 --for-recon は先行があると exit 1
PASS T6 理由に先行が出る
PASS T6 OK行は出ない
PASS T7 --for-recon で未保存1件を表示する
PASS T7 --for-recon は未保存があると exit 1
PASS T7 理由に未保存が出る
PASS T7 OK行は出ない
PASS 23/23
```

実際の本worktree（未保存6件・遅れ24件・先行14件の状態）で`--for-recon`を実行した参考ログ:
```
$ bash scripts/dev/executor-preflight.sh --for-recon | tail -6
[fresh] HEAD -> origin/main
  [INFO] HEAD は origin/main より 24 コミット遅れ
  [INFO] HEAD は origin/main より 14 コミット先行
  [INFO] 未保存の変更 6 件
  [FAIL] --for-recon: 作業ツリーが origin/main と一致していません(遅れ24件 先行14件 未保存6件 )。調査役に『いまの姿』として読ませる前に、遅れ・先行を解消し、変更を保存してください。
PREFLIGHT FAIL — 上の対策を実施し再実行(深追いしない)
```

**件数が15/15から23/23に変わった**（T6・T7の新設8件分。既存15件の判定ロジックは変更していない）。

### 9-5. ⑦ 必須チェック経由化（M-6）・L-7対応の実測

`frontend/scripts/test-repo-guards.js` を新設し、`test_executor_preflight_freshness.sh`・
`test_lessons_view_root.sh` を spawnSync で実行、`PASS n/n`（nが一致）まで確認する。

```
$ node --test frontend/scripts/test-repo-guards.js
ok 1 - scripts/dev/test_executor_preflight_freshness.sh passes entirely
ok 2 - scripts/dev/test_lessons_view_root.sh passes entirely
# tests 2
# pass 2
# fail 0
```

**増えた時間の実測**（`frontend/`で`node --test scripts/test-*.js`を実行。他の変更を含まない
単純な前後比較のため、一時的に新設ファイルを退避して計測）:

```
直す前（test-repo-guards.js 無し。35テスト）:  real 0m5.222s（duration_ms 4960）
直した後（test-repo-guards.js 有り。37テスト）: real 0m9.630s（duration_ms 9397）
差分: 約 +4.4秒（duration_ms差 4437ms）
```

→ 極端な遅化ではないと判断し、そのまま採用した（チェック1本ぶんのシェル試験2本を
直列実行しているのが主な増分。どちらも数秒で終わる小さな試験のため）。

`.github/workflows/executor-preflight-test.yml`の2ステップを、`| tee`を使わず
`bash … > ファイル && grep -q "PASS n/n" ファイル`の形に変更した（L-7対応。件数は
23/23・4/4に更新。既存ワークフローはそのまま残し、二重に走らせる）。

### 9-6. ⑧ pre-pushへの後段の関所（H-1）の実測

`frontend/scripts/check-pushed-docs-commits.js`を新設し、`checkDocsCommitScope()`を再利用。
`frontend/.husky/pre-push`にstdinを1回だけファイルに退避してから使う節を追加（既存の
「提出前の入口」節もそのファイルから読むよう変更。標準入力は1回しか読めないため）。

```
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "push"
ok 22 - E2E push: --amend to a docs(x): message with a code file is blocked at push time
ok 23 - E2E push: a plain docs-only push still succeeds (no false positive)
```

使い捨てのbareリポジトリをoriginにした実測（外部通信なし）:
- `fix: 一時的な型`で`frontend/src/evil.ts`を含むコミットを作る（commit-msgはfix型なので成立）
- `git commit --amend -m "docs(x): 装ったコミット"`でcommit-msgを経由せず型を書き換える（成立）
- `git push origin main` → **0以外で終了**。`git -C <bare> rev-parse main`が push 前の
  sha のまま進んでいないことを確認（originは更新されていない）
- 対照: 記録だけのdocsコミットの`git push`は成立し、originのmainが進むことも確認

### 9-7. ⑨ measurement.mdの誤りの訂正（L-8）・フック実行時間の実測

§4-1の「20ファイルが対象になり」を「3ファイル・20テスト」に訂正した（本ファイル§4-1に反映済み）。

commit-msgフックの実行時間（使い捨てリポジトリ、`date +%s%N`で計測。3回分）:
```
直す前（L-10対応前の版、フック単体実行）: 371ms, 277ms, 292ms
直した後（L-10対応後の版、フック単体実行）: 375ms, 373ms, 507ms
git commit 全体（フック込み。直した後）: 334ms, 468ms, 481ms
```
→ 独立審査の実測（237〜244ms）より本セッションの実測値は高め（おおむね270〜510ms）。
差の主因はnodeの起動コスト（本便の追加分はシェルの`head`/`grep`1回で1ms未満）で、
マシン負荷による実行時ゆらぎと判断する。いずれにしても数百ms台でコミット1回あたりの
体感を大きく損なう水準ではない。

---

## §9 まとめ

| # | 指摘 | 直す前 | 直した後 |
|---|---|---|---|
| ①②③ | H-3・L-11・M-4 | 9-1の赤（evil.js/evil.md/型ゆらぎが全部素通り or 日本語ファイルが誤って止まる） | 9-1で全8系列が期待どおり |
| ④ | H-2 | skip 4件（仕組みを壊しても検出不能）／#11単純一致 | skipped 0・assert.fail()で赤（9-2） |
| ⑤ | L-10 | node不在でdocs型も無検査で通る | docs型はnode不在を赤に（9-3） |
| ⑥ | M-5 | 先行・未保存を無視してOKと誤断定 | 23/23（T6・T7新設。9-4） |
| ⑦ | M-6 | 鮮度・教訓の守り手が必須チェック外 | test-repo-guards.jsで必須チェック経由化（9-5） |
| ⑧ | H-1 | amend等4通りがpushまで無検査 | pre-pushで検出・push阻止（9-6） |
| ⑨ | L-8 | 「20ファイル」誤記・時間未計測 | 訂正済み・270〜510ms実測（9-7） |

---

## §10 ①の解釈の訂正（`*.md` はどこにあっても記録に戻す）

Planner実測により、§9-1で入れた「`docs/` 外の `*.md` はリポジトリ直下だけ記録」という制限が
**日常業務の19.5%（直近200件のdocs型コミット中39件）を誤って止める**ことが判明した
（`.claude-pipeline/active-work.d/*.md` という台帳を、docs型コミットで触るのが通常運用のため）。
design.md §4「誤判定の多い検査は、無いより危険」に反するため、**`*.md` は「どこにあっても記録」に
戻し、実害のある実行拡張子の除外（docs/配下含む）だけを維持する**よう訂正した。

### 10-1. 回帰試験（単体）: 全部期待どおり

```
$ node --test frontend/scripts/test-docs-commit-scope.js
ok 12 - H-3 corrected: docs(x): … with frontend/src/evil.md passes (*.md is not an execution path)
ok 13 - H-3: docs(x): … with top-level README.md still passes
ok 14 - regression: docs: … with .claude-pipeline/active-work.d/release-x.md (ledger) passes
ok 15 - regression: docs: … with frontend/AGENTS.md passes
ok 16 - regression: docs: … with frontend/CLAUDE.md passes
ok 17 - regression: docs(x): … with docs/handoff/x/insert.sql is still blocked
ok 18 - regression: docs(x): … with docs/scripts/evil.js is still blocked
ok 19 - L-11: "Docs(x): msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
ok 20 - L-11: "DOCS: msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
ok 21 - L-11: "docs(x)!: msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
ok 22 - L-11: "docs (x): msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
...
ok 29 - E2E push: docs: … touching frontend/AGENTS.md (routine ledger-style edit) still pushes
# tests 29
# pass 29
# fail 0
```

L-11の型ゆらぎ試験は、`*.md`がもう止められなくなったため対象ファイルを
`frontend/src/evil.ts`（実行拡張子）に差し替えた（型検出そのものは引き続き全4パターンで確認）。

pre-push経由の回帰試験も1件追加し、使い捨てのbareリポジトリへの実push で確認した:
```
ok 29 - E2E push: docs: … touching frontend/AGENTS.md (routine ledger-style edit) still pushes
```
（`frontend/AGENTS.md`をdocs:コミットでpushし、originのmainが進むことを確認。
check-pushed-docs-commits.jsはcheckDocsCommitScope()をそのまま使っているため、
commit-msgと同じ判定になることも合わせて確認できた）

### 10-2. 実在の履歴での誤判定ゼロの実測

使い捨てスクリプトで、直近の履歴から「先頭行がdocs型」のコミットを200件集め、
いまの`checkDocsCommitScope()`を当てて何件blockedになるかを数えた
（`git -c core.quotePath=false show --name-only --format= -z <sha>`でファイル一覧を取得）。

```
$ node scan-docs-commits.mjs <repoRoot> 200 3000
SCANNED_COMMITS=3000
DOCS_TYPE_COMMITS_CHECKED=200
BLOCKED=3
--- 82f6f579a docs(sse-jitter-and-guard): バッククォート内をリポジトリrootからの完全なパスに揃える
    - frontend/src/hooks/useSSE.ts
    - frontend/src/lib/realtime/RealtimeProvider.tsx
--- aa81db50b docs(log-archive): add the two age public keys and record where the PO keeps the keys (design 8.5)
    - monitoring/log-archive/recipients.txt
--- b6c84adce docs(inbox): 再審査の記録差し戻し(F5〜F8)に対応。コードは不変
    - frontend/src/pages/inbox/useInboxState.rateLimit429.test.tsx
```

**0件ではなく3件検出。** 内訳を実測して報告する（いずれも今回の`*.md`訂正が原因ではないことを確認済み）:

1. `82f6f579a` — **本便の発端そのもの**（design.md/recon.mdが言う「誤り#7」の実物）。
   `frontend/src`の2ファイルを含む、docsと名乗った本物の事故コミット。この検査が
   本来捕まえるべき対象そのものであり、blockedは**期待どおり**（誤判定ではない）。
2. `b6c84adce` — `frontend/src/pages/inbox/useInboxState.rateLimit429.test.tsx`（`.tsx`）を含む。
   コミット本文に「コードは一切触っていない（唯一のテストファイル変更も、宙に浮いた参照コメント1行の
   訂正のみ）」とあり、実害は無かった模様だが、`.tsx`は①の指示で「そのまま維持」とされた
   実行拡張子であり、**場所を問わず記録外**という仕様どおりの判定。今回の`*.md`訂正とは無関係
   （訂正前から`.tsx`はdocs/配下でも非記録）。
3. `aa81db50b` — `monitoring/log-archive/recipients.txt`（`.txt`、`docs/`配下でもない）を含む。
   **これは今回の`*.md`訂正より前から存在する挙動**（`isRecordFile`の最初の実装
   `path.startsWith('docs/') || path.endsWith('.md')`でも、`.txt`は`docs/`配下でない限り
   記録と判定されない。今回の変更で新たに生じた誤判定ではない）。今回の指示は`*.md`の扱いに
   限定されており（「直すこと（これだけ）」）、`.txt`を記録に含めるかどうかは指示されていないため、
   **このセッションでは直していない**。運用上の要否はPlanner判断を仰ぐべき新しい発見として報告する。

→ **今回の`*.md`訂正が原因で新たにblockedになった実在コミットは0件。** 3件のうち2件は
訂正前から存在する別要因（`.tsx`実行拡張子・`.txt`が`docs/`外）によるもので、1件は
本便の発端である本物の事故コミット（捕まえるべき対象）。

### 10-2b. 参考: より広い範囲（1000件・全履歴20544コミットを走査）での実測

指示の「`git log --format=%H -1000` 等でもっと広く見てもよい」に従い、全履歴（20544コミット）
から先頭行がdocs型のコミットを1000件集めて同じ検査を当てた（今回の指示の必須要件ではなく、
参考情報として追加で実施）。

```
$ node scan-docs-commits.mjs <repoRoot> 1000 20544
SCANNED_COMMITS=20544
DOCS_TYPE_COMMITS_CHECKED=1000
BLOCKED=31
```

**31/1000（3.1%）。** 内訳は10-2の3件（発端の事故コミット・`.tsx`1件・`.txt`1件）に加え、
残り28件はほぼ全て **`docs/`配下の実行拡張子**（`.sql`・`.sh`・`.py`が大半。例:
`docs/handoff/ai-ops-247/trial-install/*.sh`・`docs/handoff/secretary-voice-input/binW*/*.py`・
`docs/handoff/inventory-custom-conditions/.../*.sql`）で、少数は`docs/`外の`.ts`/`.tsx`/`.astro`
（例: `lp/src/pages/privacy.astro`・`ec30f35ff`のfrontend/backend一括コミット）。

**これは今回の指示（①の`*.md`部分の訂正のみ）の範囲外の発見として報告する。** 今回の指示は
「実行される拡張子（EXECUTABLE_EXTENSIONS）ならどこにあっても記録ではない＝そのまま維持」と
明記しており、このセッションではその部分を変更していない。しかし実測では、`docs/`配下の
実行拡張子除外ルールも、実在の運用（投資調査・試験導入の記録としてdocs/handoff配下に
`.sh`/`.py`/`.sql`を置く docs 型コミット）に対して無視できない件数（1000件中28件、約2.8%）で
作用することが分かった。これが「実害（schema-check.ymlが実DBに流すsql）」と「記録としての
使い捨てスクリプト（trial-install等）」のどちらに該当するかはPlannerの実測・判断が必要であり、
**このセッションでは変更していない**（指示「直すこと（これだけ）」を超えるため）。

### 10-3. 3本＋新設の試験・`env -i`

```
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# pass 29
# fail 0
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -2
PASS 23/23
$ bash scripts/dev/test_lessons_view_root.sh | tail -2
PASS 4/4
$ EMPTY_HOME=$(mktemp -d); env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-repo-guards.js | tail -6
# pass 2
# fail 0
```

### 10-4. 作業ツリー

`git status --short` が空であることをコミット後に確認（下記コミット一覧参照）。

---

## §11 H-3の実行拡張子除外そのものを撤回（Planner実測・3000件走査）

Planner が直近3000件の履歴（うち docs 型コミット1170件）に §10 時点の判定（docs/配下は
実行拡張子を除外・*.mdはどこでも記録）を当てて中身を1件ずつ確認した結果、
**「docs/配下の実行拡張子除外」自体が、この repo の確立した運用
（設計書と一緒に、その便の測定台本・データ修正SQLを docs/handoff/ に置く）を
1170件中約25件（約2.1%）誤って止める**ことが判明した。

### 11-1. 確定した判断と直した内容

`isRecordFile` を当初の単純な3行に戻した:
1. `docs/` 配下なら記録（拡張子を問わない）
2. `*.md` ならどこにあっても記録
3. それ以外は記録ではない

`EXECUTABLE_EXTENSIONS`・`isExecutableExtension()` は削除した。
H-3の「`docs/**/*.sql` を無検査で変えられる」懸念は、設計判断として追わない
（`schema-check.yml` は必須チェックであり、どの型で commit してもSQLの実行自体は
止まらない。承知のうえで設計のコメントに理由を明記した）。

### 11-2. 回帰試験の訂正（全部期待どおり。生の出力）

```
$ node --test frontend/scripts/test-docs-commit-scope.js
ok 9 - docs(x): … with docs/scripts/evil.js (docs/配下なら拡張子を問わず記録) passes
ok 10 - docs(x): … with docs/handoff/x/insert.sql (docs/配下の測定台本・データ修正SQL) passes
ok 11 - docs(x): … with docs/img/a.png (non-executable under docs/) passes
ok 12 - docs(x): … with frontend/src/evil.md passes (*.md is not an execution path)
ok 13 - docs(x): … with top-level README.md passes
ok 14 - regression: docs: … with .claude-pipeline/active-work.d/release-x.md (ledger) passes
ok 15 - regression: docs: … with frontend/AGENTS.md passes
ok 16 - regression: docs: … with frontend/CLAUDE.md passes
ok 17 - regression: docs(x): … with frontend/src/evil.ts (outside docs/, executable) is still blocked
ok 18 - H-3(b): docs(x): … with docs/handoff/x/probe.py (inside docs/) passes
ok 19 - H-3(b): docs(x): … with handoff/x/probe.py (outside docs/, no docs/ prefix) is blocked
ok 20 - L-11: "Docs(x): msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
ok 21 - L-11: "DOCS: msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
ok 22 - L-11: "docs(x)!: msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
ok 23 - L-11: "docs (x): msg" + frontend/src/evil.ts is recognized as a docs commit and blocked
...
# tests 30
# pass 30
# fail 0
```

- `docs/handoff/x/insert.sql`・`docs/scripts/evil.js` → 「止まる」から「通る」に訂正済み（#9・#10）
- `frontend/src/evil.ts`（docs/の外・実行拡張子）→ 引き続き「止まる」を維持（#17）
- `.claude-pipeline/active-work.d/x.md`・`frontend/AGENTS.md` → 引き続き「通る」を維持（#15・#16）

### 11-3. 審査H-3(b)「docs/ 分岐に試験が1件も無い」の実測

新設試験（#18・#19）と、`'docs/'` → `'zzz-docs/'` に壊す変異試験:

```
$ # isRecordFile の 'docs/' を 'zzz-docs/' に変異
$ node --test frontend/scripts/test-docs-commit-scope.js | grep -E "^(ok|not ok)|^# (pass|fail)"
...
not ok 9 - docs(x): … with docs/scripts/evil.js (docs/配下なら拡張子を問わず記録) passes
not ok 10 - docs(x): … with docs/handoff/x/insert.sql (docs/配下の測定台本・データ修正SQL) passes
not ok 11 - docs(x): … with docs/img/a.png (non-executable under docs/) passes
ok 12 - docs(x): … with frontend/src/evil.md passes (*.md is not an execution path)
ok 13 - docs(x): … with top-level README.md passes
ok 14 - regression: docs: … with .claude-pipeline/active-work.d/release-x.md (ledger) passes
ok 15 - regression: docs: … with frontend/AGENTS.md passes
ok 16 - regression: docs: … with frontend/CLAUDE.md passes
ok 17 - regression: docs(x): … with frontend/src/evil.ts (outside docs/, executable) is still blocked
not ok 18 - H-3(b): docs(x): … with docs/handoff/x/probe.py (inside docs/) passes
ok 19 - H-3(b): docs(x): … with handoff/x/probe.py (outside docs/, no docs/ prefix) is blocked
...
# pass 26
# fail 4
```

→ **赤になった（#9・#10・#11・#18）。** 新設した#18（`docs/` プレフィックス判定そのもの）が
正しく検出している。復元後、`git status --short frontend/scripts/check-docs-commit-scope.js`
の差分確認のうえ再実行し30/30に復帰することを確認済み。

### 11-4. 実在履歴での再実測（3000件走査。`(A)`7件＋許容2件=9件であることの確認）

```
$ node scan-docs-commits.mjs <repoRoot> 5000 3000
SCANNED_COMMITS=3000
DOCS_TYPE_COMMITS_CHECKED=1170
BLOCKED=9
--- 82f6f579a docs(sse-jitter-and-guard): バッククォート内をリポジトリrootからの完全なパスに揃える
    - frontend/src/hooks/useSSE.ts
    - frontend/src/lib/realtime/RealtimeProvider.tsx
--- aa81db50b docs(log-archive): add the two age public keys and record where the PO keeps the keys (design 8.5)
    - monitoring/log-archive/recipients.txt
--- b6c84adce docs(inbox): 再審査の記録差し戻し(F5〜F8)に対応。コードは不変
    - frontend/src/pages/inbox/useInboxState.rateLimit429.test.tsx
--- b7fa56582 docs: fix the stale note on the insert result
    - frontend/src/pages/inbox/useInboxState.ts
--- ae79f4610 docs(lp): プライバシーポリシーの効力発生日と改定日を更新
    - lp/src/pages/privacy.astro
--- 579b0ed88 docs(lp): 個人情報のページに Google Calendar Integration の節（14）を追加
    - lp/src/pages/privacy.astro
--- df5fee1c6 docs(phone-secretary): ADR-1094 の設計・下調べ・審査記録と、置き場の所有者の直し
    - .github/workflows/deploy.yml
    - backend/app/ops/phone_secretary/server.py
    - backend/tests/ops/test_phone_secretary.py
--- e9f1b4887 docs(compose): fixed command comments pass production .env first
    - docker-compose.ai-dev001-writer.yml
    - docker-compose.ai-reader.yml
--- ec30f35ff docs: 顧客転換テーマの ADR 番号を 1090 から 1091 に付け替え
    - backend/app/routers/companies.py ほか20ファイル（backend/frontend）
```

**内訳（9件）**:
- **(A) 止めるのが正しい（7件）**: `82f6f579a`・`b6c84adce`・`b7fa56582`・`ae79f4610`・
  `579b0ed88`（指示の(A)リストには明示されていなかったが、`ae79f4610`と同じ
  `lp/src/pages/privacy.astro`を触る同種のコミット。本番に出るコードをdocs名義にした
  同じ類型と判断）・`df5fee1c6`・`ec30f35ff`
- **許容2件**: `aa81db50b`（`.txt`1件。指示で「残ってよい」と明記）・
  `e9f1b4887`（`.yml`＝docker-compose。指示で「残ってよい」と明記）

→ **(A)7件＋許容2件（.txt 1件・.yml 1件）＝9件。指示どおりの内訳になっている。**
それ以外の`docs/handoff/**`の測定台本・データ修正SQL（約25件）はすべて通るようになった。

### 11-5. 4本の試験・`env -i`・作業ツリー

```
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# pass 30
# fail 0
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -2
PASS 23/23
$ bash scripts/dev/test_lessons_view_root.sh | tail -2
PASS 4/4
$ node --test frontend/scripts/test-repo-guards.js | tail -6
# pass 2
# fail 0
$ EMPTY_HOME=$(mktemp -d); env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# pass 30
# fail 0
$ git status --short
(出力なし)
```

---

## §12 2回目の独立審査 CHANGES_REQUESTED（8件）への対応。pre-pushの節に入った新しい欠陥

1回目の独立審査対応で足した `pre-push` の節（H-1対応）自体に、2回目の独立審査で
H-1・H-2 の新しい欠陥（Planner も再現）が見つかった。以下①〜⑧を直す。

### 12-1. ①【H-1】push範囲の決め方（最重要）

使い捨てのbareリポジトリで、「古い局所origin/mainから生やした新しい枝」を構成し、
旧形式(`origin/main..LSHA`)と新形式(`--tip LSHA --not-remotes`)を同じ状況で比較した。

```
upstream main tip: c54de59a...
BASE_SHA=876ee74948... (work local origin/mainをここに固定=BADより前)
BAD_SHA=2e0ae2fbe3...  (docs(x)+コード。既にmainに入っている想定)
work local origin/main = 876ee74948... (BASE_SHAと同じ=古い)
BADが stale origin/main の祖先か: no
BADが TIP の祖先か: yes

=== 直す前(旧ロジック相当): origin/main(stale)..TIP ===
❌ pre-push: docs を名乗るのに記録以外のファイルを含むコミットがあります
   2e0ae2fbe docs(x): 装ったコミット(BAD・本来は既にmainに入っている想定)
     - frontend/src/bad.ts
OLD_RC=1

=== 直した後(新ロジック): --tip TIP --not-remotes ===
NEW_RC=0
```

→ **直す前はrc=1（誤判定）・直した後はrc=0。** この構成と同じ考え方を
`frontend/scripts/test-docs-commit-scope.js` に自動試験として2本追加した
（`H-1(2回目): stale local origin/main misjudges...` / `--tip --not-remotes does not misjudge...`）。

### 12-2. ②【H-2】範囲が解決できないとき無言で通る

```
=== H-2: 直す前(旧) ===
fatal: ambiguous argument 'origin/nonexistent..HEAD': unknown revision or path not in the working tree.
OLD_RC=0        ← 違反0件として黙って通っていた

=== H-2: 直した後(新) ===
fatal: ambiguous argument 'origin/nonexistent..HEAD': unknown revision or path not in the working tree.
❌ pre-push: push する範囲を解決できませんでした（違反0件ではありません）
   push する範囲を解決できませんでした（origin/nonexistent..HEAD）
   直し方: git fetch origin を実行してから push し直してください。
NEW_RC=1
```

本物のpushでも確認（`refs/remotes/origin/main` が存在しない＝まだfetchしていない新しい枝の初回push）:

```
=== 直す前(旧pre-push + 旧check-pushed-docs-commits.js) ===
[OLD] refs/remotes/origin/main の有無: なし
[OLD] push RC=0
[OLD] origin main の状態: main ref あり(pushされた=悪いコミットがリモートに到達)

=== 直した後(新pre-push + 新check-pushed-docs-commits.js) ===
[NEW] refs/remotes/origin/main の有無: なし
❌ pre-push: docs を名乗るのに記録以外のファイルを含むコミットがあります
   0895d9c2b docs(x): 装ったコミット(commit-msgをno-verifyで回避)
     - frontend/src/bad.ts
[NEW] push RC=1
[NEW] origin main の状態: main ref なし(push阻止された)
```

→ **直す前は通り（悪いコミットがリモートに到達）・直した後は止まる。** 自動試験
（`H-2: an unresolvable range is reported as an error...`）も追加済み。

### 12-3. ③【L-4】タグpushの除外

```
=== 直す前(L-4なし) ===
[BEFORE] タグpush RC=1  （docs(x)+コードのタグが誤って走査され、阻止された）
[BEFORE] タグがoriginに届いたか: いいえ

=== 直した後(L-4あり) ===
[AFTER] タグpush RC=0  （タグは走査対象から除外。隣のCBS節のskip-tagと同じ扱い）
[AFTER] タグがoriginに届いたか: はい
```

### 12-4. ④【M-1】`.github/workflows/e2e.yml` の frontend フィルタ

`scripts/guard-files-gate.js` の GROUP_A・GROUP_B（保護ファイル一覧）を確認し、
`.github/workflows/e2e.yml` がどちらにも含まれていないことを確認してから編集した。

```
$ grep -rln "e2e\.yml" scripts/*.js scripts/agent-hooks/**/*.py
(出力なし=保護ファイル一覧に無い)
```

足した4行とその前後（diff、これだけ）:
```diff
               - 'backend/app/routers/translation.py'
               - 'backend/app/routers/leads.py'
               - 'backend/app/services/translation_errors.py'
+              # 独立審査M-1対応: ...
+              - 'scripts/dev/executor-preflight.sh'
+              - 'scripts/dev/test_executor_preflight_freshness.sh'
+              - 'scripts/lessons-view.sh'
+              - 'scripts/dev/test_lessons_view_root.sh'
```

この枝の実際の差分ファイル一覧とフィルタの突き合わせ（frontend/・docs/ 以外）:
```
$ git diff --name-only origin/main...HEAD | grep -v '^frontend/' | grep -v '^docs/'
.github/workflows/executor-preflight-test.yml
AGENTS.md
scripts/dev/executor-preflight.sh          ← 新フィルタに一致
scripts/dev/test_executor_preflight_freshness.sh  ← 新フィルタに一致
scripts/dev/test_lessons_view_root.sh      ← 新フィルタに一致
scripts/lessons-view.sh                    ← 新フィルタに一致
```
→ 指定した4ファイルすべてが一致。`.github/workflows/executor-preflight-test.yml`・`AGENTS.md`
は対象外（指示の4つだけを足す方針どおり、触っていない）。

### 12-5. ⑤【M-2】`win32` 判定の無効化検知

```
$ sed -i "s/if (process.platform === 'win32') {/if (true) {/" frontend/scripts/test-docs-commit-scope.js
$ PATH=<gitを含まない最小PATH> node --test frontend/scripts/test-docs-commit-scope.js
...（E2E試験8件がSKIPに）
not ok 34 - M-2: no E2E test was silently skipped on a non-Windows environment
# pass 25
# fail 1
# skipped 8
```
同じ変異を `frontend/scripts/test-repo-guards.js` にも当てた:
```
$ sed -i "s/if (process.platform === 'win32') {/if (true) {/" frontend/scripts/test-repo-guards.js
ok 1 - ... # SKIP Windows環境のためスキップ（bashが無い前提）
ok 2 - ... # SKIP Windows環境のためスキップ（bashが無い前提）
not ok 3 - M-2: no shell guard was silently skipped on a non-Windows environment
# pass 0
# fail 1
# skipped 2
```
→ **どちらも赤になった。** 検知は `os.platform()`（process.platformとは別の出どころ）で行う。
復元後、`git status --short` の差分確認のうえ再実行し全緑に復帰することを確認済み。

### 12-6. ⑥【L-3】4経路すべての push 通し試験

`frontend/scripts/test-docs-commit-scope.js` に rebase reword・cherry-pick・commit --no-verify の
3経路を追加（`--amend` は既存）。全部「docs(x):を名乗るのに記録以外を含む」コミットをpushで止める。

```
ok 31 - E2E push: --amend to a docs(x): message with a code file is blocked at push time
ok 34 - E2E push: rebase -i reword to docs(x): with a code file is blocked at push time
ok 35 - E2E push: cherry-pick of a docs(x): commit with a code file is blocked at push time
ok 36 - E2E push: commit --no-verify with a docs(x): message and a code file is blocked at push time
```
cherry-pick・rebase reword は commit-msg を経由しないことも実測で確認済み（`git cherry-pick`・
`git rebase -i reword` 単体の実行が commit-msg なしで成立する。測定は別途実施し、上の自動試験に反映）。

### 12-7. ⑦【L-1】シェルの型判定とnodeの正規表現の差（NBSP）

`frontend/.husky/commit-msg` のコメントを「同じ正規表現」という断定から、
「意図は同じだが厳密には同じではない（JSの`\s`はNBSP等のUnicode空白を含むがPOSIXの
`[[:space:]]`はASCIIの空白のみ。node不在かつNBSPという二重の条件でしか起きないため
シェル側のロジックは直さない）」に訂正した。シェル側のロジック自体は変更していない。

### 12-8. ⑧【M-4】①を直した後の実行時間（範囲別3点）

使い捨てのbareリポジトリで、`--tip --not-remotes` を使う新形式の実行時間を計測した
（範囲＝自分の新しいコミット数。commit-msgフックの時間とは別行にする）。

```
N=10  elapsed_ms=941   rc=0
N=50  elapsed_ms=3000  rc=0
N=150 elapsed_ms=8612  rc=0
```
→ 1コミットあたり約57〜94ms（独立審査の実測110ms/コミットと近い水準）。

### 12-9. 4本の試験・`env -i`・作業ツリー

```
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# tests 37
# pass 37
# fail 0
# skipped 0
$ node --test frontend/scripts/test-repo-guards.js | tail -6
# tests 3
# pass 3
# fail 0
# skipped 0
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -2
PASS 23/23
$ bash scripts/dev/test_lessons_view_root.sh | tail -2
PASS 4/4
$ EMPTY_HOME=$(mktemp -d); env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# pass 37
# fail 0
$ env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-repo-guards.js | tail -6
# pass 3
# fail 0
$ git status --short
(出力なし)
```

---

## §12 まとめ

| # | 指摘 | 直す前 | 直した後 |
|---|---|---|---|
| ① | H-1（push範囲） | 12-1: rc=1（誤判定） | rc=0。自動試験2本追加 |
| ② | H-2（範囲解決失敗の無視） | 12-2: rc=0（黙って通る・本物のpushでも到達） | rc=1・明示エラー。自動試験1本追加 |
| ③ | L-4（タグ除外なし） | 12-3: タグpushが誤って阻止 | タグpushは走査対象外 |
| ④ | M-1（必須チェック未経由） | 12-4: frontend外10ファイルのうち一致0件 | 指定4ファイルすべて一致 |
| ⑤ | M-2（skip無効化） | 12-5: win32判定の変異でskipped、exit 0 | 赤になる（2ファイルとも） |
| ⑥ | L-3（3経路の試験なし） | 12-6: --amendのみ試験あり | 4経路すべて自動試験化 |
| ⑦ | L-1（NBSPの断定誤り） | コメントが「同じ正規表現」と誤断定 | 訂正済み。ロジックは不変 |
| ⑧ | M-4（時間未計測） | 12-8: ①後の時間が未計測 | 3点計測（57〜94ms/commit） |

---

## §13 3回目の独立審査 CHANGES_REQUESTED（5件）。H-1は「直しが新しい未検査経路を生む」3度目

PR #6144。2回目で足した `--tip --not-remotes` 自体に、①新しい枝の経路を止める試験が無い
②除外が広すぎて他の枝の違反を永久に見逃す、という2つの新しい欠陥が見つかった。

### 13-1. ①【H-1・最重要】新しい枝の経路に「止まることを確かめる試験」を2本追加

Plannerの変異2種を、このセッションでも実際に当てて確認した（直す前＝41件の試験のうち
当時の37件時点。今回追加した2本を含めて検証）。

**変異1（check-pushed-docs-commits.jsの`--not --remotes`フォールバック行を1トークン改変）**:
```
$ sed -i "s|return \['rev-list', spec.tip, '--not', '--remotes'\];|return ['rev-list', '--max-count=0', spec.tip, '--not', '--remotes'];|" \
  frontend/scripts/check-pushed-docs-commits.js
$ node --test frontend/scripts/test-docs-commit-scope.js | grep -E "^(ok|not ok)|^# (pass|fail)"
...
not ok 31 - H-1(3回目): scanning more than MAX_SCAN commits with no integration refs and no remotes fails loudly
...
not ok 34 - H-1(3回目): check-pushed-docs-commits.js --tip --not-remotes blocks a violation unreachable from any remote ref
...
# pass 39
# fail 2
```
→ **2件が赤になった。**

**変異2（pre-pushの新しい枝の行を潰す）**:
```
$ sed -i 's|\*) node "$DOCS_GUARD_SCRIPT" --tip "$DG_LSHA" --not-remotes .*|*) : ;;|' frontend/.husky/pre-push
$ node --test frontend/scripts/test-docs-commit-scope.js | grep -E "^(ok|not ok)|^# (pass|fail)"
...
not ok 33 - H-1(3回目): pushing a brand-new branch with a docs(x)+code commit is blocked and never reaches origin
...
# pass 40
# fail 1
```
→ **1件が赤になった**（本物のgit pushを使った試験。これが新しい枝の経路を実際に通す唯一の試験）。

どちらも復元後、`git status --short`の差分確認のうえ再実行し41/41に復帰することを確認済み。

新設した2本の試験:
- `H-1(3回目): pushing a brand-new branch with a docs(x)+code commit is blocked and never reaches origin`
  （本物のbareリポジトリへ、新しい枝名でpush。rc≠0・`git ls-remote`で枝が0件であることを確認）
- `H-1(3回目): check-pushed-docs-commits.js --tip --not-remotes blocks a violation unreachable from any remote ref`
  （リモートrefが一切無いfixtureで、スクリプト単体呼び出しがrc≠0になることを確認）

### 13-2. ②【H-2】`--not --remotes`の過剰除外を「統合枝」だけに絞る

実測（本物のrepo、読み取りのみ）:
```
$ git for-each-ref refs/remotes | wc -l
4936
$ git rev-list HEAD --not --remotes | wc -l
2
$ git rev-list HEAD --not origin/main | wc -l
40
```
→ Plannerの実測（4936本・0件・38件）と同じ傾向を確認（差は便の進行によるもの）。

`--remotes=origin/main`の既知の落とし穴も実測で確認:
```
$ git rev-list HEAD --not --remotes=origin/main   # グロブが/*を補うため除外0件
defb327ce...
343403e20...   ← 本来除外されるべきbase_shaが残ってしまう
$ git rev-list HEAD --not origin/main             # 正しい形
defb327ce...
```

`revListArgsFor()`を「origin/main・origin/developのうち実在するものだけを`--not`に並べ、
どちらも無いときだけ`--not --remotes`に落とし、それでも上限(1000件)を超えたら
`ScanTooLargeError`でrc≠0にする」に変更した。

回帰試験3本（全部緑）:
- `H-1(2回目) regression after narrowing to origin/main: realistic staleness (fetched up to BAD, not beyond) does not misjudge`
  （半日fetchしていない＝BADまでは取り込み済みだが以降は未取り込み、を現実的に再現。誤判定しない）
- `H-2(2回目): a violation that only lives on a non-integration remote branch is still detected`
  （統合枝ではない「他人の枝」にだけ乗っている違反を、新しい枝のpushで検出できる）
- `H-1(3回目): scanning more than MAX_SCAN commits with no integration refs and no remotes fails loudly`
  （fast-importで1200件の空コミットを一気に作り、統合枝もremotesも無い状態で上限超過しrc≠0）

### 13-3. ②の後、局所origin/mainが古いときに誤判定しないことの再確認

13-2の1本目の試験がこれに当たる。**旧来の「別のref経由で取り込んだ」fixture
（2回目のH-1対応で作ったもの）は、統合枝だけに絞る今回の設計では意図的に保護対象外にした**
（理由はcheck-pushed-docs-commits.jsの冒頭コメントに記載: 通常運用でmain以外の他人の枝を
直接mergeすることは想定していない。一方、「半日fetchしていない」という現実的な構成
＝BADまではfetch済みだが以降は未fetch、という構成には引き続き誤判定しない）。
既存試験`H-1(2回目): stale local origin/main misjudges...`（legacy A..B範囲側の欠陥を示す試験）
は、旧形式の弱点をそのまま示す試験として維持した（今回の変更はlegacy範囲の挙動を変えていない）。

### 13-4. ③【M-3】実行時間を本物のrepoで測り直す（②の後）

使い捨てrepoでの実測（2回目の対応時。参考として残す・別行として記録する）:
```
N=10  elapsed_ms=941   rc=0  (使い捨てrepo)
N=50  elapsed_ms=3000  rc=0  (使い捨てrepo)
N=150 elapsed_ms=8612  rc=0  (使い捨てrepo)
```

②を直した後、**本物のrepo**（このworktree。20,759コミット、origin/main・origin/develop実在）で
測り直した。このworktree上に使い捨ての`tmp-timing-measure`枝を作り（空コミットを72件追加。
測定後は削除済み・`git status --short`が元のまま空であることを確認済み）、本物のgit対象に対して
`--tip --not-remotes`を実行した:

```
label=tmp-measure-85  scanned_count=47  elapsed_ms=3532 rc=0 ms_per_commit=75  (本物のrepo)
label=tmp-measure-115 scanned_count=77  elapsed_ms=5430 rc=0 ms_per_commit=70  (本物のrepo)
label=tmp-measure-150 scanned_count=112 elapsed_ms=7909 rc=0 ms_per_commit=70  (本物のrepo)
```

本物のブランチの実コミット（空コミットではなく、このPRの実際の複数ファイル変更コミット）でも
同じ水準であることを確認:
```
ref=HEAD~10  scanned_count=30 elapsed_ms=2125 ms_per_commit=70  (本物のrepo・実コミット)
ref=HEAD~30  scanned_count=10 elapsed_ms=814  ms_per_commit=81  (本物のrepo・実コミット)
```

→ **本物のrepoでも約70〜81ms/コミット。** 独立審査が報告した334〜435ms/コミットという
数値とは一致しなかった（本セッションの実測はこの水準には達していない）。②を直したことで
「いずれかのリモートref」から「統合枝2本」に絞った結果、走査対象そのものが大幅に減っている
ため（本物のrepoで`--not --remotes`は2件、`--not origin/main`は40件。審査の数値が②適用前の
「ほぼ全履歴を走査していた」状態の計測だった可能性がある）。この食い違いは正直に報告し、
Planner判断を仰ぐ。

**上限(MAX_SCAN=1000)に当たる場合の時間**（統合枝もremotesも無い使い捨てrepo。fast-importで
1200件の空コミットを用意）:
```
rc=1 elapsed_ms=155
```
→ 上限チェックは`git rev-list`の結果件数を数えるだけで、1コミットずつの検査ループに入る前に
打ち切るため、上限超過時はむしろ高速（155ms）。

### 13-5. ④【M-1】`.github/workflows/executor-preflight-test.yml`のpaths

```diff
       - 'scripts/dev/test_lessons_view_root.sh'
+      - 'frontend/scripts/test-repo-guards.js'
+      - 'frontend/scripts/test-docs-commit-scope.js'
       - '.github/workflows/executor-preflight-test.yml'
```
（pull_request・push の両方に追加。他の行は変更していない。`e2e.yml`は触っていない）

### 13-6. ⑤【L-1】期待件数のSSOT化の実測（1件増やして1か所だけ直る）

```
$ # T5を1件追加(EXPECTED_Nはまだ直さない)
$ bash scripts/dev/test_lessons_view_root.sh
...
PASS 5/5
FAIL 試験の総数が5件で、期待(4件)と一致しません(checkを消す/増やす変異の検知用)
$ echo $?
1

$ # EXPECTED_N=4 を EXPECTED_N=5 に、1か所だけ直す
$ bash scripts/dev/test_lessons_view_root.sh
...
PASS 5/5
$ echo $?
0
```
→ **1か所直すだけで緑に戻ることを確認。** 確認後、追加したT5・EXPECTED_N=5の変更は元に戻した
（`git status --short`で差分なしを確認済み）。`executor-preflight-test.yml`の`grep -q "PASS n/n"`は
削除し、終了コードだけに判定を委ねるようにした。

### 13-7. 試験4本・`env -i`・作業ツリー

```
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# tests 41
# pass 41
# fail 0
# skipped 0
$ node --test frontend/scripts/test-repo-guards.js | tail -6
# tests 3
# pass 3
# fail 0
# skipped 0
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -2
PASS 23/23
$ bash scripts/dev/test_lessons_view_root.sh | tail -2
PASS 4/4
$ EMPTY_HOME=$(mktemp -d); env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# pass 41
# fail 0
$ env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-repo-guards.js | tail -6
# pass 3
# fail 0
$ git status --short
 M .github/workflows/executor-preflight-test.yml
 M frontend/scripts/check-pushed-docs-commits.js
 M frontend/scripts/test-docs-commit-scope.js
 M scripts/dev/test_executor_preflight_freshness.sh
 M scripts/dev/test_lessons_view_root.sh
```
（コミット前の状態。コミット後は空になることを確認してから本便を終える）

---

## §13 まとめ

| # | 指摘 | 直す前 | 直した後 |
|---|---|---|---|
| ① | H-1（新しい枝の経路に試験が無い） | 変異2種で2本・1本が赤（守り手が死んでいた） | 試験2本追加。全緑 |
| ② | H-2（`--not --remotes`の過剰除外） | 4936本中`--not --remotes`は2件(ほぼ無検査) | 統合枝だけに絞り、上限も追加。回帰3本 |
| ③ | M-1（本番条件で未計測） | 使い捨てrepoの数字のみ | 本物のrepoで3点+上限時を計測（70〜81ms/commit。審査値との食い違いは報告） |
| ④ | M-3（監視範囲の外） | `executor-preflight-test.yml`に一致0件 | 2ファイルを追加 |
| ⑤ | L-1（期待件数が3箇所） | ハードコード3箇所 | シェル試験側のEXPECTED_N 1箇所に統一。実測で確認 |

---

## §14 Planner実測(2027-01-02): 旧形式(A..B)で「途中でmainを取り込む」と誤判定する件の回帰試験・変異試験・実行時間

既存の枝を更新する push では範囲が `remote_sha..local_sha`（旧形式・A..B）になるが、途中で main を
取り込むと「取り込んだ main のコミット」が範囲に入る。main の履歴には docs を名乗るのにコードを
含むコミットが実在するため、押す本人には直せない理由で push が止まっていた。

### 14-1. 直す前・直した後（Plannerの実測をそのまま引用）

直す前（旧形式の文字列分岐には統合枝の除外が無かった時点）:
```
$ node frontend/scripts/check-pushed-docs-commits.js "$(git rev-parse HEAD~150)..HEAD"
❌ pre-push: docs を名乗るのに記録以外のファイルを含むコミットがあります
   82f6f579a docs(sse-jitter-and-guard): バッククォート内をリポジトリrootからの完全なパスに揃える
     - frontend/src/hooks/useSSE.ts
rc=1      ← 480コミットの範囲。82f6f579a は既に main に入っている
```

直した後（`revListArgsFor` の文字列分岐にも統合枝の除外 `--not origin/main origin/develop` を
足した）:
```
HEAD~150..HEAD の rc=0（誤判定が解消）
node --test frontend/scripts/test-docs-commit-scope.js → # pass 41 # fail 0 # skipped 0
```
（直した後の対象コードは `frontend/scripts/check-pushed-docs-commits.js` の `revListArgsFor()` の
`typeof spec === 'string'` 分岐。41件は、このセッションが試験2本を足す前の件数）

### 14-2. 回帰試験を2本追加（`setupStaleOriginFixture()` / `setupPushFixture()` の型を踏襲）

新設（`frontend/scripts/test-docs-commit-scope.js`）:
- `Planner実測(2027-01-02): legacy A..B range does not misjudge a BAD commit already merged into origin/main`
  （使い捨てbareリポジトリで「既存の枝」を先に1回pushしておき、その後originからBADを別経路で
  取り込んでmergeし、`remote_sha1..local_sha`の範囲にBADが入っても rc=0 であることを確認）
- `Planner実測(2027-01-02): legacy A..B range still blocks a BAD commit not reachable from any integration ref`
  （同じ`remote_sha1..local_sha`の経路で、枝自身が直接作った・統合枝には乗っていない本物の違反は
  rc≠0で検出されることを確認）

実行結果（2本とも緑）:
```
$ node --test frontend/scripts/test-docs-commit-scope.js
ok 32 - Planner実測(2027-01-02): legacy A..B range does not misjudge a BAD commit already merged into origin/main
ok 33 - Planner実測(2027-01-02): legacy A..B range still blocks a BAD commit not reachable from any integration ref
# tests 43
# pass 43
# fail 0
# skipped 0
```

### 14-3. 変異2種を実際に当てた結果

**変異1（直す前に戻す。`revListArgsFor`の文字列分岐から`--not ...existingIntegrationRefs`を外す）**:
```diff
   if (typeof spec === 'string') {
-    // Planner 実測(2027-01-02)対応: 旧形式(A..B)でも統合枝を除外する。
-    (中略)
-    const existingIntegrationRefs = INTEGRATION_REFS.filter(refExists);
-    if (existingIntegrationRefs.length > 0) {
-      return ['rev-list', spec, '--not', ...existingIntegrationRefs];
-    }
-    return ['rev-list', spec];
+    // MUTATION-A: temporarily reverted to pre-fix behavior for regression testing.
+    return ['rev-list', spec];
   }
```
```
$ node --test frontend/scripts/test-docs-commit-scope.js
not ok 32 - Planner実測(2027-01-02): legacy A..B range does not misjudge a BAD commit already merged into origin/main
# pass 42
# fail 1
```
→ **試験1が赤になった（1件）。** 想定どおり、試験2（本物の違反を検出する方）は緑のまま
（この変異は除外を無くすだけで、検出自体は壊れないため）。

**変異2（同じ分岐に`'--max-count=0'`を足す）**:
```diff
     const existingIntegrationRefs = INTEGRATION_REFS.filter(refExists);
     if (existingIntegrationRefs.length > 0) {
-      return ['rev-list', spec, '--not', ...existingIntegrationRefs];
+      // MUTATION-B: temporarily added for regression testing.
+      return ['rev-list', spec, '--not', ...existingIntegrationRefs, '--max-count=0'];
     }
```
```
$ node --test frontend/scripts/test-docs-commit-scope.js
not ok 28 - H-1(2回目): stale local origin/main misjudges an already-merged commit with the legacy A..B range
not ok 33 - Planner実測(2027-01-02): legacy A..B range still blocks a BAD commit not reachable from any integration ref
not ok 37 - E2E push: --amend to a docs(x): message with a code file is blocked at push time
not ok 40 - E2E push: rebase -i reword to docs(x): with a code file is blocked at push time
not ok 41 - E2E push: cherry-pick of a docs(x): commit with a code file is blocked at push time
not ok 42 - E2E push: commit --no-verify with a docs(x): message and a code file is blocked at push time
# pass 37
# fail 6
```
→ **6件が赤になった**（今回新設した試験2のほか、統合枝が実在する環境で旧形式(A..B)を使う
既存のE2E push試験5本も道連れで赤になった＝`--max-count=0`は「常に0件」を返すため、
旧形式(A..B)経路全体が無検査になっていたことの裏付け）。

どちらの変異も、復元後に`diff`でバイト単位の一致を確認し、`node --test`を再実行して
43/43に復帰することを確認済み。

### 14-4. 本物のrepoでの実行時間（Planner実測。そのまま転記）

```
本物の repo（20,759 コミット）
  HEAD~10..HEAD （10 コミット・A..B 形式）:  1,063ms（106ms/コミット）
  HEAD~30..HEAD （30 コミット・A..B 形式）:  2,617ms（ 87ms/コミット）
  HEAD~150..HEAD（480 コミット・A..B 形式）: 35,057ms（73ms/コミット）
  --tip HEAD --not-remotes（112 コミット・新形式）: 8,982ms
使い捨ての小さな repo（以前の記録）: 10件=941ms / 50件=3,000ms / 150件=8,612ms（57〜94ms/コミット）
```
→ 1コミットあたりは使い捨てrepoと同水準だが、**本物の repo では走査件数が増えやすく、
480コミットで35秒**かかる（§13-4の「70〜81ms/commit」はこの節とは別の計測軸＝
`--tip --not-remotes`で統合枝2本に絞った後の走査件数そのものが小さいケースの計測であり、
矛盾しない。どちらも実測値としてそのまま残す）。

### 14-5. 試験4本・`git status --short`

```
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -6
# tests 43
# pass 43
# fail 0
# skipped 0
$ node --test frontend/scripts/test-repo-guards.js | tail -6
# tests 3
# pass 3
# fail 0
# skipped 0
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -2
PASS 23/23
$ bash scripts/dev/test_lessons_view_root.sh | tail -2
PASS 4/4
$ git status --short
（出力なし）
```

---

## §14 まとめ

| 指摘 | 直す前 | 直した後 |
|---|---|---|
| 旧形式(A..B)で、mainを取り込むと既にmain入りの違反で誤判定する | 14-1: rc=1（`HEAD~150..HEAD`の480コミットで`82f6f579a`を理由に誤判定） | rc=0。回帰試験2本・変異2種（1件/6件が赤になることを確認） |

---

## §15 4回目の独立審査 CHANGES_REQUESTED（8件）への対応

PR #6144系列。範囲は指示された①〜⑧のみ（増やさない）。`docs/handoff/agent-mistake-guards/recon.md`は
Plannerが別途更新するため触っていない。`design.md`は「維持の仕組み」節の2か所の訂正と表への
5行追加のみ（本節と同じ範囲）。

### 15-1. ①【H-1・最重要】`--for-recon` の fetch失敗fail-openの実測

共有`.git`で`refs/remotes/origin/main.lock`を握る（実環境と同じ型）ことでfetchを失敗させた。
**実測で判明**: `refs/remotes/origin/main`が既に最新(更新不要)のときは`.lock`があってもgitが
ref更新自体を試みないため、fetchはrc=0のまま通ってしまう。`make_behind`でupstreamを1件進め、
fetchがref更新を必要とする状態にしてから`.lock`を置くことで、実際にfetchを失敗させられることを
確認した。

直す前（`git show HEAD:scripts/dev/executor-preflight.sh`で復元した版。このセッション開始時点の
内容）を、このworktree外の使い捨てrepoに対して実行:

```
$ ( cd "$WORK" && PATH="$BIN:$PATH" HOME="$FAKE_HOME" bash <before-fix>/executor-preflight.sh --for-recon )
== executor preflight (identity=shingo-cc, mode=fix) ==
[1/3] network -> api.github.com
  [OK]   GitHub API 到達
[2/3] gh auth = shingo-cc
  [OK]   gh は shingo-cc
[3/3] git config user.name = shingo-cc
  [OK]   git user.name は shingo-cc
[4/4] long-lived branch -> origin/main
  [OK]   origin/main は存在
[fresh] HEAD -> origin/main
  [INFO] HEAD は origin/main より 0 コミット遅れ
  [INFO] HEAD は origin/main より 0 コミット先行
  [INFO] 未保存の変更 0 件
  [OK]   --for-recon: 作業ツリーは origin/main と同じ(遅れ0・先行0・未保存0)
==============================================
PREFLIGHT OK — 作業続行可
RC=0
```

→ **赤（期待どおり再現）**: `git -C "$WORK" fetch origin main --quiet`はrc=1で失敗しているが
(`.lock`により確認済み)、古いローカルの`origin/main`参照で`rev-list`が成功してしまい、
**嘘の`[OK]`・`PREFLIGHT OK`・RC=0**を返す(誤り#1の再発防止そのものがfail-openしていた)。

同じ手順を、直した後のスクリプトに対して実行:

```
$ ( cd "$WORK" && PATH="$BIN:$PATH" HOME="$FAKE_HOME" bash scripts/dev/executor-preflight.sh --for-recon )
== executor preflight (identity=shingo-cc, mode=fix) ==
...(1-3・4/4は同じ)...
[fresh] HEAD -> origin/main
  [warn] git fetch origin main に失敗しました(終了コード 1)。以下に表示する遅れ・先行・未保存は取得できなかった時点の古い情報の可能性があります。
  [INFO] HEAD は origin/main より 0 コミット遅れ
  [INFO] HEAD は origin/main より 0 コミット先行
  [INFO] 未保存の変更 0 件
  [FAIL] --for-recon: git fetch に失敗しました(終了コード 1)。origin/main が最新かどうか保証できないため、表示した遅れ・先行・未保存の数値を信用せず、取得をやり直してから再実行してください。
==============================================
PREFLIGHT FAIL — 上の対策を実施し再実行(深追いしない)
RC=1

$ ( cd "$WORK" && PATH="$BIN:$PATH" HOME="$FAKE_HOME" bash scripts/dev/executor-preflight.sh )   # 既定(引数なし)
...
[fresh] HEAD -> origin/main
  [warn] git fetch origin main に失敗しました(終了コード 1)。...
  [INFO] HEAD は origin/main より 0 コミット遅れ
  ...
==============================================
PREFLIGHT OK — 作業続行可
RC=0
```

→ **直した後**: `--for-recon`は嘘の`[OK]`を出さずRC=1で止まる。既定(引数なし)はRC=0のまま
止めないが、fetch失敗の`[warn]`は必ず出る（要求どおりの非対称）。

新設試験T8・T9（`scripts/dev/test_executor_preflight_freshness.sh`。`make_behind 1`で
upstreamを進めてから`refs/remotes/origin/main.lock`を作る）:

```
$ bash scripts/dev/test_executor_preflight_freshness.sh | grep -E "^(PASS|FAIL) T[89]"
PASS T8 既定: fetch失敗でも exit 0
PASS T8 既定: fetch失敗の警告が出る
PASS T9 --for-recon: fetch失敗でも exit 1
PASS T9 --for-recon: fetch失敗の警告が出る
PASS T9 --for-recon: 嘘のOK行を出さない
PASS T9 --for-recon: PREFLIGHT FAILになる
```

### 15-2. ⑦【L-3】`--check` の副作用（G2.2本店節も無条件fetchしていた・追加発見）

実装中に判明: `[fresh]`節のfetchを`MODE`で分岐しただけでは足りなかった。同じスクリプト内に
**別の既存節（G2.2本店鮮度検査。設計: `docs/specs/ledger-guard/design-g2.md`）が、`MODE`を見ずに
無条件で`git -C "${HONTEN}" fetch --prune --quiet`を実行**しており、worktreeが共有する本店側の
`refs/remotes/origin/main`を`--check`実行時にも書き換えてしまっていた（`[fresh]`節の実測後、
T10を書いて初めて気づいた。非worktreeの使い捨てrepoでは`HONTEN`が作業repo自身に解決されるため、
このfetchが直接干渉する）。

G2.2はこの便の設計doc(design.md判断2)が新設した機能ではなく、別設計(ledger-guard)の既存機能だが、
**これを直さないと⑦の要求（`--check`でrefを書き換えない）が実際には成立しない**ため、
同じ条件分岐を1つ追加した（設計doc上の判断は増やさず、同じ「MODEを見て判断する」形をG2.2にも
適用しただけ）。この拡張はPlannerに報告する。

直す前(T10相当の手順を手で再現。`[fresh]`節だけ直した中間状態):
```
$ before_ref=$(git -C "$WORK" rev-parse origin/main); bash scripts/dev/executor-preflight.sh --check >/dev/null; after_ref=$(git -C "$WORK" rev-parse origin/main)
before_ref != after_ref   ← G2.2節が無条件fetchしてrefを書き換えていた
```

直した後（両方の節をMODEで分岐）:
```
$ bash scripts/dev/test_executor_preflight_freshness.sh | grep -E "^(PASS|FAIL) T1[01]"
PASS T10 --check: refs/remotes/origin/mainを書き換えない(fetchしない)
PASS T10 --check: 取得せず手元のref基準と明示する
PASS T10 --check: 古い手元refのまま遅れ0を表示する(実際は2遅れているが未fetch)
PASS T11 --check --for-recon: fetchした結果(遅れ2件)を表示する
PASS T11 --check --for-recon: 取得せず、の文言は出ない
```

T10は「upstreamを2件進めてから`--check`を実行し、`git rev-parse origin/main`の前後比較で
refが変わらないこと」を実測する（要求#7の実証そのもの）。T11は既定・`--for-recon`併用では
従来どおりfetchすることの非衝突確認（T5の裏取り）。

### 15-3. ②【M-3・最重要級】`origin/main`という名のタグでの無力化の実測

`frontend/scripts/check-pushed-docs-commits.js`の`INTEGRATION_REFS`を
`['origin/main', 'origin/develop']`から`['refs/remotes/origin/main', 'refs/remotes/origin/develop']`
（完全修飾）に直した。

直す前（`INTEGRATION_REFS`を一時的にバラ名へ戻す変異。確認後に復元済み・`git status --short`で
差分なしを確認済み）で、新設した回帰試験2本を実行:
```
$ sed -i "s|const INTEGRATION_REFS = \['refs/remotes/origin/main', 'refs/remotes/origin/develop'\];|const INTEGRATION_REFS = ['origin/main', 'origin/develop'];|" frontend/scripts/check-pushed-docs-commits.js
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(not ok|# (pass|fail))"
not ok 43 - M-3(4回目): a local tag literally named "origin/main" pointing at the violation does not neutralize the legacy A..B range
not ok 44 - M-3(4回目): a local tag literally named "origin/main" pointing at the violation does not neutralize --tip --not-remotes
# pass 47
# fail 2
```

→ **赤になった（2本とも）**: `origin/main`という名のタグを違反コミット自身に向けて作ると、
旧来の(完全修飾していない)判定では`--not origin/main`がそのタグを指してしまい、
旧形式(A..B)・新形式(`--tip --not-remotes`)のどちらの経路も無力化されることを確認した
（タスクの指示どおり「両経路とも」）。

復元後、直した版（完全修飾）で同じ試験を実行:
```
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(ok|not ok) (43|44) "
ok 43 - M-3(4回目): a local tag literally named "origin/main" pointing at the violation does not neutralize the legacy A..B range
ok 44 - M-3(4回目): a local tag literally named "origin/main" pointing at the violation does not neutralize --tip --not-remotes
```

→ **緑（2本とも）。両経路とも`origin/main`という名のタグがあってもrc≠0のまま**（要求の実証）。

### 15-4. ③【M-1】legacy-bare分岐（文字列spec・統合枝が1本も無い）に試験が無かった件の実測

`revListArgsFor()`の文字列spec分岐のうち、統合枝が1本も無いときの`return ['rev-list', spec];`
（legacy-bare分岐）は、当時`rev-list`自体が失敗する(throwする)試験でしか通っていなかった。
実際に違反を検出する・記録だけなら通す、という本来の動作を確かめる試験が無かったため、
`'--max-count=0'`を足す1トークン変異でも43/43緑のままだった（審査実測）。

新設試験2本（`setupNoIntegrationRefsFixture()`。originを一切作らないため
`refs/remotes/origin/main`・`refs/remotes/origin/develop`はどちらも存在しない）。

直す前（`return ['rev-list', spec];`に`'--max-count=0'`を足す変異。確認後に復元済み）:
```
$ sed -i "s|    return \['rev-list', spec\];|    return ['rev-list', spec, '--max-count=0'];|" frontend/scripts/check-pushed-docs-commits.js
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(not ok|# (pass|fail))"
not ok 45 - M-1(4回目): legacy A..B range blocks a real violation with no integration refs at all (legacy-bare branch)
# pass 48
# fail 1
```

→ **1件が赤になった**（新設した「違反を検出するはず」の試験。復元後、`git status --short`の
差分確認のうえ再実行し全緑に復帰することを確認済み）。

復元後の全緑:
```
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(ok|not ok) (45|46) "
ok 45 - M-1(4回目): legacy A..B range blocks a real violation with no integration refs at all (legacy-bare branch)
ok 46 - M-1(4回目): legacy A..B range still passes a docs-only commit with no integration refs at all (legacy-bare branch)
```

### 15-5. ④【M-2】`EXPECTED_N`の判定ブロックに守り手が無かった件の実測

審査の実測どおり、当時の`assertAllPassed()`は`PASS n/n`のpassとtotalどうしが一致するかしか
見ておらず、シェル試験側の`EXPECTED_N`判定ブロックを消しても検知できなかった。

`frontend/scripts/test-repo-guards.js`に`readExpectedN()`を足し、シェル試験ファイルの
`EXPECTED_N=<数字>`の行を読み取って、出力の`PASS n/n`の`n`と突き合わせるようにした
（正本はシェル側の`EXPECTED_N=`1か所のまま）。

審査が挙げた4パターンのうち、最も塞ぎにくい「判定ブロック＋checkを1本消す」を
`scripts/dev/test_lessons_view_root.sh`（既存の4件側。EXPECTED_N=4）に対して再現した
（確認後、`cp`で原本に復元済み。`git status --short`で差分なしを確認済み）:

```
$ # EXPECTED_N判定ブロックを削除 + check "T4 …" 行を1本削除(EXPECTED_N=4の行自体は変更しない)
$ bash scripts/dev/test_lessons_view_root.sh | tail -3
PASS T2 作業ツリーから実行すると古い教訓(old.md, mainから継承)も出る
PASS T3 本店から実行すると古い教訓(old.md)が出る(退行なし)
PASS 3/3
$ echo $?
0
```

→ シェル単体は**pass=3/fail=0の緑のまま**（審査の指摘どおり。これが壊れ方の核心）。

直した後の`test-repo-guards.js`に同じ壊れた`test_lessons_view_root.sh`を当てる:
```
$ node --test frontend/scripts/test-repo-guards.js 2>&1 | grep -E "^(not ok|# (pass|fail))"
not ok 2 - scripts/dev/test_lessons_view_root.sh passes entirely
# pass 2
# fail 1
```

→ **赤になった**（シェル試験ファイル側に残っている`EXPECTED_N=4`と、実際の出力`PASS 3/3`の
`3`を突き合わせて不一致を検知。シェル側の判定ブロックが消されていても検知できる）。
復元後、`node --test frontend/scripts/test-repo-guards.js`を再実行し3/3に復帰することを確認済み。

### 15-6. ⑤【L-1】MAX_SCANのコメント・案内文の訂正と境界試験の実測

コメント（`check-pushed-docs-commits.js` 46-48行目・136行目付近）を、実装（`spec.notRemotes`が
真である限り毎回`shas.length`と比較する。統合枝で絞り込めた場合も含む）に合わせて訂正した。
案内文（`ScanTooLargeError`時）を「`git fetch origin main`してから」（統合枝が既に存在する
ケースではfetchしても解決しない）から「統合枝（main）に無いコミットが多すぎます。main を
取り込んでから push し直してください」に直した。

境界試験2本（`setupFastImportCommits()`。fast-importで`fix: bulk`型の空コミットをN件作る。
docs型ではないので、検出されるとしたらMAX_SCAN超過判定だけが理由になる）:

```
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(ok|not ok) (47|48) "
ok 47 - L-1(4回目): MAX_SCAN boundary: exactly 1000 commits (no integration refs, no remotes) passes
ok 48 - L-1(4回目): MAX_SCAN boundary: 1001 commits (no integration refs, no remotes) fails loudly
```

直す前（`shas.length > MAX_SCAN`を`shas.length >= MAX_SCAN`に変える1トークン変異。
確認後に復元済み・`git status --short`で差分なしを確認済み）:
```
$ sed -i "s|shas.length > MAX_SCAN|shas.length >= MAX_SCAN|" frontend/scripts/check-pushed-docs-commits.js
$ node --test frontend/scripts/test-docs-commit-scope.js 2>&1 | grep -E "^(not ok|# (pass|fail))"
not ok 47 - L-1(4回目): MAX_SCAN boundary: exactly 1000 commits (no integration refs, no remotes) passes
# pass 48
# fail 1
```

→ **赤になった**（`>`を`>=`に変える1トークン変異を、ちょうど境界(1000件)の試験が検出する。
既存のH-1(3回目)試験は1200件=明らかな超過なので`>`/`>=`どちらでも赤にならず、この変異を
見逃していた）。

### 15-7. ⑥【L-2】ワークフローの失敗時ログ消失の実測

`bash -e {0}`（GitHub Actionsの既定シェル）を模した最小再現:

```
$ cat /tmp/fail_script.sh
#!/usr/bin/env bash
echo "line1"; echo "line2"; exit 1

$ # 直す前(||なし)
$ bash -e /tmp/before_step.sh   # run: bash fail_script.sh > out.txt 2>&1 \n cat out.txt
step rc=1   ← 出力なし(catが実行されていない)

$ # 直した後(|| { cat; exit 1; })
$ bash -e /tmp/after_step.sh    # run: bash fail_script.sh > out.txt 2>&1 || { cat out.txt; exit 1; } \n cat out.txt
line1
line2
step rc=1   ← ログが残る

$ # 成功時も従来どおり(1回だけ出力)
$ bash -e /tmp/ok_step.sh
ok1
ok2
step rc=0
```

→ **直す前はログ0行・直した後はログが残る（失敗時）。成功時は従来どおり1回だけ出力される
（二重出力にならない）**。`.github/workflows/executor-preflight-test.yml`の2ステップを
`|| { cat …; exit 1; }`の形に直した。

### 15-8. ⑧ design.mdの訂正・表への5行追加

「維持の仕組み」節の2か所を訂正:
- 件数: 「37件・3件・23件・4件」→実測（本便時点）の**49件・3件・34件・4件**に訂正
- 「`test-repo-guards.js`が件数を照合」→実際は照合していなかった旨を【訂正】として明記し、
  本便で直した後は照合するようになったことを追記

表に5行追加（統合枝の除外を外す／旧形式の除外を外す／MAX_SCANを外す／完全修飾refをやめる／
fetch失敗で緑を返すようにする。番号は既存の採番`#1`〜`#19`に続けて`#20`〜`#24`）。

### 15-9. 試験4本・件数・skip 0・`env -i`・`git status --short`

```
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -7
# tests 49
# pass 49
# fail 0
# skipped 0
$ node --test frontend/scripts/test-repo-guards.js | tail -7
# tests 3
# pass 3
# fail 0
# skipped 0
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -2
PASS 34/34
$ bash scripts/dev/test_lessons_view_root.sh | tail -2
PASS 4/4
$ EMPTY_HOME=$(mktemp -d); env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-docs-commit-scope.js | tail -7
# pass 49
# fail 0
$ env -i HOME="$EMPTY_HOME" PATH="/usr/bin:/bin" node --test frontend/scripts/test-repo-guards.js | tail -7
# pass 3
# fail 0
$ git status --short
 M .github/workflows/executor-preflight-test.yml
 M docs/handoff/agent-mistake-guards/design.md
 M frontend/scripts/check-pushed-docs-commits.js
 M frontend/scripts/test-docs-commit-scope.js
 M frontend/scripts/test-repo-guards.js
 M scripts/dev/executor-preflight.sh
 M scripts/dev/test_executor_preflight_freshness.sh
```
（コミット前の状態。`docs/handoff/agent-mistake-guards/recon.md`はPlannerが別途更新するため
このセッションでは触っていない。コミット後に本節が意図したファイルだけが含まれることを確認する）

---

## §15 まとめ

| # | 指摘 | 直す前 | 直した後 |
|---|---|---|---|
| ① | H-1（fetch失敗でfail-open） | 15-1: `.lock`でfetchをrc=1にしても、嘘の`[OK]`・RC=0 | `[warn]`必須表示。`--for-recon`はRC≠0・嘘の`[OK]`無し。T8・T9緑 |
| ② | M-3（同名タグでの無力化） | 15-3: `origin/main`タグ作成後、両経路ともrc=0（無力化） | 完全修飾で両経路ともrc≠0。回帰試験2本 |
| ③ | M-1（legacy-bare分岐に試験無し） | 15-4: `--max-count=0`変異で43/43緑のまま | 新設2本が検知。43/43→49/49 |
| ④ | M-2（EXPECTED_N判定ブロックに守り手無し） | 15-5: ブロック+check1本消してpass=3/fail=0緑のまま | `test-repo-guards.js`がEXPECTED_Nと突き合わせて検知 |
| ⑤ | L-1（MAX_SCANのコメント・案内・境界） | 15-6: コメント不一致・案内文が的外れ・`>`→`>=`変異で43/43緑 | コメント訂正・案内文訂正・境界試験2本が検知 |
| ⑥ | L-2（ワークフロー失敗時ログ消失） | 15-7: `bash -e`でログ0行 | `|| { cat; exit 1; }`でログが残る |
| ⑦ | L-3（`--check`が共有refを書き換える） | 15-2: `[fresh]`節に加えG2.2節も無条件fetch（追加発見） | 両節ともMODEで分岐。T10・T11緑 |
| ⑧ | L-4（design.mdの表に今回の行が無い） | — | 2か所訂正＋5行追加（#20〜#24） |

---

## §16 5回目の独立審査 APPROVE後の残りM 3件のうち、試験の追加2件（implementer実測）

コード側の直し（`scripts/dev/executor-preflight.sh` の `origin/main` 3か所を
`refs/remotes/origin/main` に完全修飾。審査M-2）はPlannerが実施済み・本便では触っていない。
本便は `scripts/dev/test_executor_preflight_freshness.sh` に試験を2本足すだけ。

### 16-1. 【審査M-2】T12: 同名タグ `origin/main` でも無力化されないことの守り手

偽のorigin・作業ツリーに加え `git tag origin/main HEAD` を作った状態(遅れ3件)で
`--for-recon` を実行した実測(直した後＝完全修飾のまま):

```
[fresh] HEAD -> origin/main
  [INFO] HEAD は origin/main より 3 コミット遅れ
  [INFO] HEAD は origin/main より 0 コミット先行
  [INFO] 未保存の変更 0 件
  [FAIL] --for-recon: 作業ツリーが origin/main と一致していません(遅れ3件 )。調査役に『いまの姿』として読ませる前に、遅れ・先行を解消し、変更を保存してください。
==============================================
PREFLIGHT FAIL — 上の対策を実施し再実行(深追いしない)
RC=1
```

変異（`refs/remotes/origin/main` を短縮名 `origin/main` に戻す＝審査M-2の直す前の状態。
132・133・178行の3か所）を当てて同じ構成で再実行すると、審査が実測した嘘の緑を再現した:

```
[fresh] HEAD -> origin/main
  [INFO] HEAD は origin/main より 0 コミット遅れ
  [INFO] HEAD は origin/main より 0 コミット先行
  [INFO] 未保存の変更 0 件
  [OK]   --for-recon: 作業ツリーは origin/main と同じ(遅れ0・先行0・未保存0)
==============================================
PREFLIGHT OK — 作業続行可
RC=0
```

この変異を当てて `test_executor_preflight_freshness.sh` を実行した結果（新設T12の4件が赤）:

```
FAIL T12 同名タグがあっても実際の遅れ3件を検出する
FAIL T12 同名タグがあっても --for-recon は exit 1
FAIL T12 同名タグがあってもPREFLIGHT FAILになる
FAIL T12 同名タグがあっても嘘のOK行を出さない
PASS 38/42
```

変異を戻す（`cp` で元ファイルに復元）と42/42緑に復帰。`diff` で無変更を確認済み。

### 16-2. 【審査M-1】T13:「鮮度を判定できず」分岐（bad行）に試験が1本も無い件

到達条件（審査が実在の構成で確認した通り）の再現: `git clone --single-branch --branch feature`
で `refs/remotes/origin/main` が存在しないクローンを作る。実測:

```
$ git for-each-ref refs/remotes          # クローン直後
7065b61713d95c1a20099eaa0b3df21a3b5b9dcb commit	refs/remotes/origin/feature
$ git fetch origin main --quiet; echo fetch_rc=$?
fetch_rc=0
$ git for-each-ref refs/remotes          # fetch後もrefs/remotes/origin/mainは作られない
7065b61713d95c1a20099eaa0b3df21a3b5b9dcb commit	refs/remotes/origin/feature
$ git rev-list --count HEAD..refs/remotes/origin/main
fatal: ambiguous argument 'HEAD..refs/remotes/origin/main': unknown revision or path not in the working tree.
(rc=128)
$ git ls-remote --heads origin main      # ls-remoteは通る（審査の指摘通り）
c4e2deed0addd5fcc5279fede57bb4b8bf6125ee	refs/heads/main
```

この構成で `executor-preflight.sh --for-recon` を実行した実測(直す前＝現行コードのまま):

```
[fresh] HEAD -> origin/main
  [INFO] HEAD が origin/main から何コミット遅れているか判定できず(fetch/rev-list 失敗)
  [FAIL] --for-recon: 鮮度を判定できないため赤にします。
==============================================
PREFLIGHT FAIL — 上の対策を実施し再実行(深追いしない)
RC=1
```

変異①（139行の `bad` を `warn` に変更）を当てて同じ構成で再実行すると、審査が指摘した
「偽の緑」をそのまま再現した:

```
[fresh] HEAD -> origin/main
  [INFO] HEAD が origin/main から何コミット遅れているか判定できず(fetch/rev-list 失敗)
  [warn] --for-recon: 鮮度を判定できないため赤にします。
==============================================
PREFLIGHT OK — 作業続行可
RC=0
```

`test_executor_preflight_freshness.sh` でも赤を確認（新設T13の4件のうち2件）:

```
FAIL T13 refs/remotes/origin/mainが無いと --for-recon は exit 1(赤)
FAIL T13 refs/remotes/origin/mainが無いとPREFLIGHT FAILになる
PASS 40/42
```

変異②（138行の `echo "  [INFO] … 判定できず …"` を `ok "… 判定できず …"` に変更）を当てて
再実行すると、`bad` 行自体は残っているためPREFLIGHT自体はFAILのままだが、T13の「[INFO]のまま
(okに変わっていない)」を確かめる項目だけが赤になった:

```
  [OK]   HEAD が origin/main から何コミット遅れているか判定できず(fetch/rev-list 失敗)
  [FAIL] --for-recon: 鮮度を判定できないため赤にします。
PREFLIGHT FAIL — 上の対策を実施し再実行(深追いしない)
RC=1
```

```
FAIL T13 refs/remotes/origin/mainが無いと[INFO]判定できずの行が出る(okに変わっていない)
PASS 41/42
```

両変異とも戻して元ファイルと `diff` 差分無しを確認済み。

### 16-3. `EXPECTED_N` の更新・試験4本・`env -i`・`git status --short`

```
$ bash scripts/dev/test_executor_preflight_freshness.sh | tail -1
PASS 42/42
$ node --test frontend/scripts/test-docs-commit-scope.js | tail -2
# pass 49
# fail 0
$ node --test frontend/scripts/test-repo-guards.js | tail -6
# tests 3
# pass 3
# fail 0
# cancelled 0
# skipped 0
# todo 0
$ bash scripts/dev/test_lessons_view_root.sh | tail -1
PASS 4/4
$ EMPTY_HOME=$(mktemp -d); env -i HOME="$EMPTY_HOME" PATH=/usr/bin:/bin:/usr/local/bin bash scripts/dev/test_executor_preflight_freshness.sh | tail -1
PASS 42/42
$ env -i HOME="$EMPTY_HOME" PATH=/usr/bin:/bin:/usr/local/bin node --test frontend/scripts/test-repo-guards.js | tail -6
# pass 3
# fail 0
$ git status --short
 M scripts/dev/executor-preflight.sh
 M scripts/dev/test_executor_preflight_freshness.sh
```

（上の `git status --short` はコミット前の状態。`test-repo-guards.js` は `EXPECTED_N=42` を
`test_executor_preflight_freshness.sh` から読んで突き合わせる実装のため、件数を変えた後も
3/3緑であることは「読み取りが効いている」ことの裏取りも兼ねる。）

## §16 まとめ

| # | 指摘 | 直す前 | 直した後 |
|---|---|---|---|
| ① | 審査M-2（同名タグでの無力化＝コードは直済だが試験が無かった） | 試験なし。短縮名に戻す変異で嘘の緑(PREFLIGHT OK/rc=0)を実測 | T12新設(4件)。変異で4件赤・38/42、戻すと42/42 |
| ② | 審査M-1（「判定できず」分岐に試験が1本も無い） | 試験なし。mutation bad→warnで偽の緑(PREFLIGHT OK/rc=0)を実測 | T13新設(4件)。変異①(bad→warn)で2件赤・40/42、変異②(INFO→ok)で1件赤・41/42 |
