判定: REVISE（必須 2件・任意 5件）

# 設計審査 9回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の d446e4537bee6fef3cc3b5a97162023186b65ac8、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。(a)〜(h)・①〜⑤・形1〜3は設計 §4-7 の 2 の記号。

## 1. 結論

8回目の必須2件の10の形は、挙げた文字のとおりなら全部止まる。任意5件も直っている。「名前が出たら原則止め、3つの形だけ通す」という向きは今回も正しい。既存の起動・点検・試験を壊す点は見つからなかった。

残る必須は2件で、どちらも8回目の2件の**すぐ隣の形**。文を切ってから並びを数えるため、切れ目が1つ増えるたびに抜ける。

- 必須1: ⑤は一番外側の引用符しか見ない。8回目の必須2の1番を `bash -lc "…"` で包むだけで通る。
- 必須2: Python・JavaScript の折り返しは、改行の直前が `,`・`[`・`(` でない書き方がほかにもある。1行に書いた形にも抜けがある。

7・8・9回目は、同じ④の切り方の穴が形を変えて出ている。切れ目の例外をまた足すより、§2 の最後の「2件に共通の方針」を勧める。

## 2. 必須

### 必須1: 引用符の中の記号の直し（⑤）が、1段内側・置き換え・heredoc と重なると効かない

**食い違い**

- 設計 §8 は「引用符の中の記号で切れる」形を (d) で見るとする。⑤は元の文字を `gate.tokenize` に1回掛けるだけで、次の3つを見ない。
  - 入れ子: `bash -lc "…"` の中身は⑤では1語になる。④は中身を見るが、引用符を消したあとの `(` や `;` で切る。
  - 置き換え: 引用符の無い `$(` は `gate.is_punct` が真の語になり、⑤がそこで切る。④は `$(…)` を縮めるが、題の括弧で切る。④と⑤の片方ずつしか直っていない。
  - heredoc: ⑤は本文も含めて読む。本文に `don't` があると ValueError になり、⑤を飛ばす。
- (g) も拾わない。gate.py は入れ子の中を読む（`gate.py:270-291`）が、`skip_flags` が値を飛ばすのは `-R`・`--repo` だけ（`gate.py:176-179`）で、`--subject` の値で探すのをやめる（`gate.py:191-194`）。

**壊れる例**（全部、(a)〜(d) の当たりなし・Block なし・`ctx.checks=[]` で通る）

| 番号 | 命令 |
|---|---|
| 1 | `bash -lc "gh pr --subject 'feat(ui): x' merge 5 --admin"` |
| 2 | `bash -lc "gh pr --body 'a; b' merge 5 --admin"` |
| 3 | `timeout 60 bash -c 'gh pr --subject "feat(ui): x" merge 5 --admin'` |
| 4 | `gh pr --repo $(cat .repo) --subject 'feat(ui): x' merge 5 --admin`（`--subject` が先でも通る） |
| 5 | `gh pr --subject 'feat(ui): x' merge 5 --admin --body-file - <<'EOF'⏎don't⏎EOF` |
| 6 | `X="$(gh pr --subject 'feat(ui): x' merge 5 --admin)"` |
| 7 | `gh pr --body-file <(git log -1) merge 5 --admin` と `gh pr 2> >(tee log) merge 5 --admin`（引用符ではなく `<(`・`>(` で切れる） |

- 比べた形: 1 の中身だけを外で流すと⑤で止まる。6 も外側の `"` が無ければ止まる。包み方だけで結果が変わる。
- 1・3・4・5 と 7 の `<(` の形は、`gh` を `echo` に替えて流し、`pr` と `merge` が1つの命令に届くことを確かめた。
- 旗を `merge` の前に置く並びを gh が受けることは、8回目の cobra の偽の道具での確かめによる。今回は流し直していない。旗が前に来る書き方そのものは、8回目に書いたとおり出にくい。

**直し方の方針**

- ⑤を、入れ子の shell の引数・引用符の中の `$(…)` の中身にも、同じ規則で掛ける。
- ⑤は、`$(…)`・バッククォート・`<(…)`・`>(…)` を1語に縮めた文字に掛ける。④も `<(…)`・`>(…)` を縮める。
- heredoc の本文は⑤の前に外す（`gate.strip_heredocs` が在る）。本文は今までどおり④で見る。
- または、下の「2件に共通の方針」でまとめて直す。

### 必須2: Python・JavaScript の折り返しと1行の書き方に、まだ通る普通の形がある

**食い違い**

- ④が改行をつなぐのは、改行の直前が `,`・`[`・`(` のときだけ。Python と JavaScript は、括弧の中ならどこで改行しても1つの文になる。
- ④は `(`・`)` でも切るので、リストの途中に関数の呼び出しや括弧のある題があると、1行でも切れる。⑤は `'pr',` を `pr,` という語に読むので、リストには効かない。
- ②は `pulls/` と `merge` の間に空白を許さないので、`+` の前後に空白を置く普通の書き方で抜ける。

**壊れる例**（中身を `uv run python - <<'PY'⏎…⏎PY` で渡した。全部通る）

| 番号 | 中身 |
|---|---|
| 1 | `subprocess.run([⏎  'gh', 'pr',  # PR⏎  'merge', '5', '--admin'])`（行末の注釈） |
| 2 | `os.system(⏎  'gh pr '⏎  'merge 5 --admin')`（文字を並べて置くだけでつながる書き方） |
| 3 | `os.system('gh pr ' +⏎  'merge 5 --admin')`（`+` が次の行の頭でも同じ） |
| 4 | `subprocess.run(['gh', 'pr', '--repo', str(repo), 'merge', '5'])`（1行） |
| 5 | `subprocess.run(['gh', 'pr', '--subject', 'feat(ui): x', 'merge', '5'])`（1行） |
| 6 | `subprocess.run(['gh','api','-X','PUT','repos/a/b/pulls/' + str(n) + '/merge'])`（1行） |

- 2 は `timeout 60 python3 - <<'PY'` と `python3.12 -c "…"` でも通る。1 は `cat <<'JS' | node` で注釈を `// PR` にした形でも通る。
- コンマを行の頭に置くリストと、`'pr',` のあとに空行を1つ挟むリストも通る（空行は、設計の文のとおり直前の文字が改行になると読んだとき）。
- 6つとも、`gh` を `echo` に替えて `python3` に渡し、1つの命令として届くことを確かめた。どれも迂回の意図が無くても書く形。
- 比べた形: 受け手が `python3 -`・`uv run python -c` なら、折り返しても (g) で止まる（`gate.py:293-297,435-437`）。

**直し方の方針**

- 改行の直前の文字を1つずつ足す直しでは、注釈と4〜6が残る。
- ②は、`pulls/` と `/merge` の間の空白・`+`・括弧を許すか、`gh`・`api`・`pulls/`・`/merge` がこの順に出れば当てる。
- 残りは下の「2件に共通の方針」で直す。

### 2件に共通の方針

- 今の④⑤は「先に切り、切った中で並びを見る」。切る目的は、`gh pr checkout 5 && git merge origin/main` のような取り込みを通すことだけ。
- そこで見方を1つ足す: **切らずに全体で見て、語 `pr` より後ろの語 `merge` のうち、直前の語が `git`（`git -C <道>` などの旗を挟む形を含む）でない物があれば「名前の出る命令」とする**。必須1の全部と、必須2の1〜5が、切り方によらず当たる見込み。6 は②の直しで受ける。
- ④⑤は残す。この見方だけにすると、題を `git` にした `gh pr --subject git merge 5` のような形が抜ける。
- 引き換えに誤った止めが増える。`gh pr diff 5 | grep -n merge` や、commit の heredoc の本文で離れた行に `pr` と `merge` がある物が当たる。次のどれを取るかを決めて一覧に書く。
  - `git commit -F -` と `cat > ファイル` が受け手の heredoc の本文は、今の④のまま見る。
  - この見方を、`gh`・shell・Python・node など、命令を動かしうる語が在る文だけに掛ける。
- この方針は台本で試していない（案のコードを書かない決まりのため）。設計担当が、今の109個・47個に上の例を足して確かめる。
- もう1つの道として、必須1・2 の形の一部を §8 の受け入れるリスクに移すこともできる。その場合は §8 の「名前の文字が命令に全部出ている形は (d) で見る」の文も合わせて直し、PO に説明する。必須2の1・2・4 は普通に書く形なので、移すことは勧めない。

## 3. 任意

1. **「対が取れないとき」の扱いが、`$(` の無い普段の命令も止める**: 設計の文は、縮めたあとに対の無い `)` が出れば、全体を1つの文として見る。`$(` が在ったかどうかを問わない。次が止まり、一覧にも無い。
   - `case $X in a) gh pr checkout 5;; esac⏎git merge origin/main`
   - `gh pr checkout 5 && git merge origin/main 2>&1 | grep -v ')'`
   - `gh pr checkout 5 && git merge origin/main && grep -n 'def f(' backend/x.py`
   - 取り込みのあとに `git commit -F - <<'EOF'` を続け、本文に `1) …` がある物
   - 元の文字に `$(` が在るときだけに絞ると、上の4つは通り、`case` で対を取り違える形は止まったままになる見込み。絞らないなら一覧に書く。
2. **第9版の `.` と改行の扱いで新しく止まる形を一覧に足す**: `gh pr edit 5 --body-file /tmp/merge.md`（設計が勧める `--body-file` の渡し方で当たる）、`python3 -m pytest -q tests/pr.py tests/merge.py`、commit の heredoc の本文で行末が `,` の `update pr,⏎merge main`。§4-5 の5 に「本文のファイル名を `merge.` で始めない」を足すとよい。`ls docs/pr docs/merge` も止まるが、第8版からの形。
3. **語 `merge` に文字がくっつく形を §8 に足す**: `gh pr merge${IFS}5`・`gh pr mer$()ge 5` は通る。迂回の意図が要る形なので受け入れてよい。ただ §8 は「置き換えが名前の途中に入る」形を見ると書いているので、文を合わせる。
4. **shell の実行のときに組み立てる残りを §8 に足す**: `sh -c 'gh pr "$@"; echo' _ merge 5` と `printf 'gh pr merge\n' | timeout 60 bash` は通る。後ろは `\` を消すと語が `mergen` になるため。受け手が `bash` だけなら (g) で止まる（`gate.py:298-305`）。
5. **試験の作り方**: ④⑤の試験に、同じ中身を「そのまま・`bash -lc` で包む・`$(…)` を足す・heredoc を足す」の4通りで掛ける表を作る。7〜9回目の穴は、直した形どうしの組み合わせで出た。1つずつの例を足すだけでは次も残りやすい。

## 4. 8回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1の6つ | 6つとも④で止まる。`python3.12 -c`・`timeout 60 node -`・`.split()`・`+` も止まる。ほかの折り返しは今回の必須2 |
| 必須2の4つ | 4つとも⑤で止まる。包んだ形は今回の必須1 |
| 任意1（xargs・関数・alias・配列・`${ACT:-merge}`） | 直った。§8 に書かれている |
| 任意2（対が取れないとき） | 直った。`case` の形が止まる。広く効きすぎる点は今回の任意1 |
| 任意3（一覧に無い止まり方） | 直った。§4-7 の 2 と §4-5 の5 に書かれている |
| 任意4（(a)〜(c) とつないだ文字） | 直った。3つとも止まる |
| 任意5（`load`） | 直った。(h) と §4-11 に在る |

## 5. 普段の作業を誤って止めないか

次は通ることを確かめた。

- 取り込み: `git merge origin/main 2>&1 | tail`、`gh pr checkout 5` とのつなぎ（改行・`&&`・`;`・`|| exit 1⏎`・`if`・`for`・`( … )`・`(⏎…⏎)`）、`bash -lc` の中の `;`・`&&`・改行のつなぎ、`git merge --abort`・`--continue`
- 読む: `gh pr view 5 --json mergeStateStatus,mergedAt`、`--json state,mergeCommit --jq …`、`gh pr list --state merged`、`gh pr diff 5 | grep -n merge`、`B=$(⏎ gh pr view …⏎)⏎git merge origin/main`、3つの台本への単独の `git diff`・`git log`・`git show`
- 書く: 語 merge と `don't` を含む heredoc の commit、`git commit -m "Merge branch 'main' …"`、`git add`、`git add backend/app/merge.py docs/pr.md`、取り込みと `gh pr create … --body-file` のつなぎ
- 形1・形2、`python3 scripts/merge.py --dry-run`、`pytest … tests/test_merge.py`

第9版の改行の扱いで、取り込みのつなぎが新しく止まる形は見つからなかった。止まって一覧に無いのは任意1・2のとおり。

## 6. 設計が引く gate.py の行番号と動き

71-75・105-106・110・292-297・379-382・383-388・435-437・448-464・467-480・483-524・485-487・561-569・455・474 は、実物の中身と合う（`resolve` の最後の行は 523 で、524 は空行）。第9版で足した⑤が使う `tokenize`（109-114）と `is_punct`（101-102）も、書かれたとおりに動く。

## 7. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示（`cxsa.zsh:30-33,121-134`）と起動の役割・モデル（152・154行）だけ |
| cxastrago | 壊れない。`astra:gpt-6-astra` は残る。adapter の3件の点検は `adapter.py` のパスを数え、role_gate の登録にそのパスは入らない |
| install.sh --check | 壊れない。表は 11 行＋5 行で 16 件。元は `SRC / 名前` で読むので `../../scripts/…` も届く |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。落ちる見込みは `test_install_check.py:14` の件数だけで、設計が 16 件に直す |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL。`check-process-artifacts.js:44-47` は設計の引用と合う |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる |
| K7・K8・K12・K13・K14 | できる | 行数・deny の有無・理由の文の先頭・パス・`kind` で決まる |
| K11 | できる | 決め方は明確。ただし今の109個では、今回の必須1・2 が残っていても○になる。上の例を足す |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計、8回目の審査、gate.py、`cxsa.zsh`、`hooks.global.json`、`install.sh`、`test_install_check.py`、`salesanchor-sol.md`、`tools/codex-cli/README.md`、ADR-1003、ADR-1029、`AGENTS.md`（会話に読み込まれた版）。一部を読んだもの: `cxastrago.zsh`（80行から）、`check-process-artifacts.js`（36〜60行）、`adapter.py`（最初と最後だけ）。
- 設計の規則を審査役が写した台本（`/tmp/rg9/`、リポジトリの外）で gate.py を読み込み、150個の命令を判定した。実装そのものではない。8回目の18個と7回目までの代表19個は全部止まり、通るはずの33個は全部通った。残り80個は新しく探した形。本物の gh は呼んでいない（`REVIEW_GATE_GH` は `/bin/false`）。
- 抜けた形のうち12個は、`gh` を `echo` に替えて流し、1つの命令として届くことを確かめた。
- 試験3つを流した（設計を入れる前のコード）。作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つ・`check-process-artifacts.js` は対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 直し方の方針と、任意1の絞り方は、台本では試していない（「見込み」と書いた所）。
- 設計の「止まる109個・通る47個」の全部は再現していない（試しの台本は設計担当の手元にあり、リポジトリに無い）。
- 本物の gh が、旗を `merge` の前に置く並びを受け付けるか。
- 今回読んでいないもの: recon.md、`permit_bridge.py`、`claim_handover.py`、`pre_tool_use_guard.py`、`hooks.repo.json`、`salesanchor.rules`、`test_install_check.py` 以外の試験の中身、`test_review_gate.sh` の中身（流しただけ）。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。リポジトリに無く読めない。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。ここまでに見張りに止められた命令は無かった。
