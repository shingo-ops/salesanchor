判定: REVISE（必須 2件・任意 6件）

# 設計審査 7回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 809028c6282b77194940305397c6d1cbaa80b4e6、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。行番号は対象の版のもの。(a)〜(h) と形1〜3は設計 §4-7 の 2 の記号。

## 1. 結論

6回目の必須2件（12の形）は全部止まる。任意6件も直っている。「名前が出たら原則止め、3つの形だけ通す」という向きは正しく、変えなくてよい。既存の起動・点検・試験を壊す点は見つからなかった。

残る必須は2件。どちらも (d) の**名前の数え方**の穴で、名前の文字は命令に全部出ているのに「名前の出ない命令」と判定される。設計の構えを変えず、(d) の②と④の数え方だけで直せる。

- 必須1: 名前の途中に `$(…)` やバッククォートが入ると、②と④が見落とす。
- 必須2: 名前が空白でなく `'`・`,`・`=` などで区切られていると、④が見落とす。

## 2. 必須

### 必須1: 名前の途中に置き換え `$(…)` が入ると、名前の網に掛からない

**食い違い**

- ④は `(`・`)`・バッククォート・`{`・`}` で文を切ってから gh→pr→merge を数える。gh と merge の間に `$(…)` があると別々の切れ端になり、並びが数えられない。
- ②の正規表現 `pulls/\S*merge` は空白をまたがない。番号を `$(cat .pr-number)` で書くと、`cat` の後ろの空白で切れる。
- 受け皿の (g) は gate.py に頼る。gate.py は `$(command -v gh)` を gh と読まず（`gate.py:182-195`）、`(cd …);` の後ろも読み飛ばす（`gate.py:105-106,411-419`）。6回目までと同じ見落としが、ここだけ残っている。

**壊れる例**（規則を写した台本の結果。全部、(a)〜(d) の当たりなし・Block なし・`ctx.checks=[]` で通る）

| 番号 | 命令 |
|---|---|
| 1 | `$(command -v gh) pr merge 5 --admin`（`"$(command -v gh)"`・`` `which gh` ``・`cd backend && $(command -v gh) …` でも同じ） |
| 2 | `bash -lc '$(command -v gh) pr merge 5 --admin'` |
| 3 | `gh --repo $(gh repo view --json nameWithOwner -q .nameWithOwner) pr merge 5 --admin` |
| 4 | `gh pr --repo $(cat .repo) merge 5 --admin`（バッククォートでも同じ） |
| 5 | `(cd backend); gh pr --repo "$(cat .repo)" merge 5 --admin` |
| 6 | `(cd backend); gh api -X PUT repos/shingo-ops/salesanchor/pulls/$(cat .pr-number)/merge`（`;` が改行でも、道を `"…"` で囲んでも同じ） |
| 7 | `X=$(cd backend) gh api -X PUT repos/shingo-ops/salesanchor/pulls/$(cat .pr-number)/merge` |
| 8 | `bash -lc '(cd backend); gh api -X PUT repos/shingo-ops/salesanchor/pulls/$(cat .pr-number)/merge'` |

- 6〜8 は、6回目の必須1の3・必須2の5の番号 `5` を `$(cat .pr-number)` に変えただけの形。
- §8 が受け入れたのは「名前の文字そのものが命令に出ない組み立て」。上の8つは名前が全部出ているので、当たらない。
- 比べた形: `gh pr merge $(cat .pr-number) --admin`、`GH=$(command -v gh); "$GH" pr merge 5 --admin`、`(cd …)` の無い `gh api …/pulls/$(cat .pr-number)/merge` は止まる。
- shell が 1・4・6 の形を1つの命令として動かすことは、`echo` に置き換えて確かめた。
- `$(command -v gh)`・`$(which gh)` と、`pulls/` の直後に `$(cat …)`・`$(gh …)` を書く形は、リポジトリの `scripts`・`docs`・`tools`・`.claude` には0件（`git grep`）。今の台本が使う形ではなく、Codex がその場で書きうる形である。

**直し方の方針**

- 数える前に、`$(…)`・バッククォート・`${…}` を内側から順に「何か1語」に縮め、外側をつないだまま②と④を数える。縮めた中身は別の文として同じ網に掛ける。中身に `|` や `;` があっても、外側の並びは切れなくなる。
- ④は gh を必須にせず、同じ区切りの中の「語 `pr` の後ろに語 `merge`」で当てる。gh の部分が置き換えになった1・2も当たる。
- `gh pr checkout 5 && git merge origin/main` と `PR=$(gh pr view 5 --json number -q .number); git merge origin/main` は、`&&` と `;` で切れるので通るまま。この2つを通る側の試験に入れる。
- 上の8つを `test_role_gate.py` と K11 に足す。

### 必須2: 名前が空白以外の記号で区切られていると、名前の網に掛からない

**食い違い**: ④は切れ端を**空白だけ**で語に分け、語がちょうど `gh`・`pr`・`merge` のときだけ数える。`['gh','pr','merge','5']` は引用符を消すと `[gh,pr,merge,5]` という1語になり、当たらない。(g) は `python3 -c` と `python3 - <<` なら止める（`gate.py:292-297,435-437`）が、gate.py が Python と見分けるのは、語が `python`・`python3` のときと、heredoc の受け手の**最初の語**がそれのときだけ（`gate.py:24,364-371,428`）。

**壊れる例**（同じ台本で、全部通る。`PY` の中身は `import subprocess⏎subprocess.run(['gh','pr','merge','5','--admin'])`）

| 番号 | 命令 |
|---|---|
| 1 | `uv run python - <<'PY'⏎…⏎PY` |
| 2 | `cat <<'PY' \| python3⏎…⏎PY` |
| 3 | `timeout 60 python3 - <<'PY'⏎…⏎PY` |
| 4 | `python3.12 - <<'PY'⏎…⏎PY` と `python3.12 -c "…"` |
| 5 | `CMD="gh pr merge 5 --admin"; bash -c "$CMD"`（`$CMD` でも同じ） |

- 1〜4 は、Python から命令を呼ぶときの普通の書き方。台本を別のファイルに書いて流す形（§8 が受け入れた物）ではなく、中身が命令の文字に全部出ている。
- 5 は §8 の「変数で命令を組み立てる形」とも読める。ただし §8 の後半は「名前の文字が出ない組み立て」と限っていて、5 は `CMD=gh` が1語になるせいで外れているだけ。1〜4 と同じ直しで止まるので、一緒に扱うことを勧める。
- 比べた形: `python3 - <<'PY'` と `python3 -c` は (g) で止まる。受け手の書き方で結果が変わる。

**直し方の方針**: ④の語の分け方で、空白のほかに `,`・`[`・`]`・`=`・`<`・`>`・`!` も語の切れ目にする（文を切る記号ではなく、空白と同じ扱い）。`{`・`}` も空白と同じ扱いにすると `gh pr {merge,} 5` も当たる。`--merge`・`mergeable`・`mergeStateStatus`・`merge-base` は別の語のままなので当たらない。上の5つを試験と K11 に足す。

## 3. 任意

1. **形3 が `$'…'` で抜ける**: `cat $'\'' ; gh pr merge 5 --admin # '` は、`gate.tokenize` には引用符の中の1語に見え、記号の語が無いので形3で通る。bash は `;` の後ろを動かす（`echo` に置き換えて確かめた）。迂回の意図が要る形なので任意とした。(e) の前提の「元の文字に無いこと」に `$'` を足せば消える。
2. **行の継ぎの扱いが shell と違う**: 設計は `\`＋改行を空白に変えるが、shell は何も残さずつなぐ。`gh pr mer\⏎ge 5 --admin` は `merge` の文字も無くなり、(g) にも行かず通る。空白にした文字と、消してつないだ文字の両方を見ればよい。
3. **名前の出る普段の命令で、§8 と §17 の一覧に無い止まり方がある**: 次が止まることを確かめた。
   - 読む・git に載せる: `sed -n '1,200p' scripts/gh-pr-merge-safe.sh`、`rg -n gh-pr-merge-safe scripts`、`git diff origin/main -- scripts/gh-pr-merge-safe.sh`、`git show HEAD:scripts/aeon-release.sh`、`git log --oneline -5 -- scripts/dev/check-pr-merge-ready.py`、`git add scripts/aeon-release.sh`
   - 文に書く: `gh pr comment 5 --body 'merge after CI'`、`gh pr list --search 'merge guard'`
   - Python: `python3 - <<'PY'` の本文に `df.merge(b)` がある物、`python3 -c "print('merge')"`。gate.py の決まりで Claude 側と同じだが、(g) の説明「merge を含む heredoc の本文は通る」と合わない。
   - `sed -n` と `git diff` はよく使う読み方で、3つの台本を触る・審査する回では毎回当たる。単独の `git add`・`git diff`・`git log`・`git show` を形3に足すか、足さないなら §8 と §4-5 の5 に「止まる」と書く。`sed` は別の命令を動かす書き方があるので、足さずに `cat`・`head` を使う案内でよい。
4. **(a) の `merge-gate` が広い**: 今あるファイル `docs/ai-agents/lessons.d/20260724-merge-gate-mechanics.md` を `cat` するだけで止まる。`release/merge-gate-…` という枝名も同じ。目次が「過去の失敗を確かめるとき」に開かせる置き場なので、`merge-gate.jsonl` に絞るとよい。
5. **記録に残す範囲があいまい**: (h) は「通した・止めたを書く」とだけあり、形3（読むだけ）や (g) で通した行も書くのか決まっていない。書くと、K14 の「最後の行が allow・その PR 番号」が後の `cat` 1回で外れ、§8 の突き合わせ（「通した」行と合流の数）にも読むだけの行が混ざる。また記録に命令の種類が無いので、§8 の「止めた行のうち合流でなかった物を数える」が記録だけではできない。書く範囲を1行で決め、`kind`（形1・形2・形3・名前の網・gate の網など）を足す。
6. **残る難読化を §8 に1行足す**: `gh pr $(echo merge) 5`、`env -S'gh pr merge 5'`、`git -c alias.m='!gh pr merge 5' m`、`(cd x); gh api repos/…/merges -f base=main -f head=…`（枝を直接合流する別の道）も今は通る。必須1・2 の直しで `env -S'…'` と `alias.m='!…'` は当たる見込み。`$(echo merge)` は受け入れる側、`repos/…/merges` は②に足すのが簡単。最後の道を GitHub の main の守りが断るかは確かめていない。

## 4. 6回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1（入れ子の7形） | 7つとも止まる（6つは (e)、eval の1つは (c)） |
| 必須2（区切りの無い括弧の5形） | 5つとも (e) で止まる。番号を `$(cat …)` で書くと今回の必須1になる |
| 任意1（`2>&1`） | 直った。`git merge origin/main --no-edit 2>&1 \| tail -5` などは通る |
| 任意2（heredoc・ValueError） | 直った。`don't merge (main)` を含む heredoc の commit は、`-F -` でも `-m "$(cat <<'EOF' …)"` でも通る。扱いも書かれている |
| 任意3（旗の値の `--repo=`） | 直った。2つとも止まる |
| 任意4（包む形8つ） | 8つとも止まる |
| 任意5（行番号） | 直った |
| 任意6（起動指示） | 直った（§4-5 の5） |

形1 は語の並びの完全一致、形2 は旗が4つだけなので、この2つに穴は見つからなかった。形3 は任意1だけ。

## 5. 普段の作業を誤って止めないか

通ることを確かめたもの: `git merge origin/main 2>&1 | tail`、`gh pr checkout 5 && git merge origin/main --no-edit 2>&1 | tail -5`（改行でつないでも、`if …; then …; fi` でも）、`PR=$(gh pr view 5 …); git merge origin/main`、`gh pr view 5 --json mergeStateStatus,mergedAt`、`gh pr view 5 --json mergeable 2>&1`、heredoc の commit 3種、`git commit -m "Merge branch 'main' …"`、`git merge --abort`、`git merge-base`、`git log --merges | head`、`bash scripts/tests/test-merge-safe-guard.sh 2>&1 | tail -3`、`cat docs/adr/ADR-1029-review-gate-hook.md`。

止まるもので設計に書かれていないのは、任意3・4 のとおり。

## 6. 設計が引く gate.py の行番号と動き

第7版の §4-7・§4-8 が引く行（71-75・338-361・349-355・356-361・379-382・383-388・448-464・467-480・485-487・561-569・455・474）は、実物の中身と合う。動きの説明で合わないのは、任意3 の Python の heredoc だけ。

## 7. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示（`cxsa.zsh:30-33,121-134`）と起動の役割・モデル（152・154行）だけ |
| cxastrago | 壊れない。`astra:gpt-6-astra`（103行）は残る。3件の点検（223行）は `adapter.py` のパスを数えるので、role_gate を足しても3件のまま |
| install.sh --check | 壊れない。表は 11 行＋5 行で 16 件。`SRC / 名前` で読む（46行）ので `../../` の元も届く |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。落ちる見込みは `test_install_check.py:14` の件数だけで、設計が 16 件に直す |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL。`check-process-artifacts.js:44-47` は設計の引用と合う |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる |
| K7・K8・K12・K13 | できる | 記録の行数、deny の有無、理由の文の先頭、パスで決まる |
| K11 | できる | 決め方は明確。ただし今の場面では、必須1・2 の抜けが残っていても○になる。上の例を足す |
| K14 | 条件つき | 読むだけの行も記録するなら「最後の行」が外れる（任意5）。「その PR 番号の最後の行」とすれば決まる |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 全文を読んだもの: 設計、6回目の審査、gate.py。一部を読んだもの: `install.sh`（25行から）、`cxastrago.zsh`（80行から）、`cxsa.zsh`（20行から）、`hooks.global.json`、`salesanchor-sol.md`、`adapter.py`（deny の形と `parse_patch`）、`test_install_check.py`（冒頭）、`aeon-release.sh`（末尾）、ADR-1029（長い行は途中まで）、ADR-1003（見出しと例外の行）、`AGENTS.md`（会話に読み込まれた版）。
- 設計の規則を審査役が写した台本（`/tmp/rg7/`、リポジトリの外）で gate.py を読み込み、約120個の命令を判定した。実装そのものではない。本物の gh は呼んでいない（`REVIEW_GATE_GH` は `/bin/false`）。
- 試験3つを流した（設計を入れる前のコード）。審査の作業場所は origin/main 起点だが、`tools/codex-cli`・`review-gate`・`AGENTS.md`・ADR 2つは対象の版と違いが無い（`git diff --stat` が空）。
- 合流を行う台本をほかに探した。`scripts`・`tools` の sh・py・js・zsh の中では、①の3つのほかに合流を送る台本は見つからなかった。

**確かめていない**

- 直し方の方針は、案のコードを書かない決まりのため、台本では試していない。
- 設計の「止まる61個・通る22個」の全部は再現していない。6回目の必須12・任意3・4の10個と、普段の作業の約30個を試した。
- recon.md、`permit_bridge.py`・`claim_handover.py`・`pre_tool_use_guard.py`、`tools/codex-cli/README.md` は今回読み直していない。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。リポジトリに無く読めない。
- gh が `--repo` を `pr` や `merge` の前に置く形をどう読むか（本物を呼ばないため）。設計 §4-11 は止める場面として挙げている。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。見張りに止められた命令は無かった。
