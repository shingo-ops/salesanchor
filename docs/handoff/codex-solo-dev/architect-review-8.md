判定: REVISE（必須 2件・任意 5件）

# 設計審査 8回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 8b8ea279d273c1bf2183461c544b530b4189a8bb、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。行番号は対象の版のもの。(a)〜(h)・①〜④・形1〜3は設計 §4-7 の 2 の記号。

## 1. 結論

7回目の必須2件（13の形）は全部止まり、任意6件も直っている。「名前が出たら原則止め、3つの形だけ通す」という向きは正しく、変えなくてよい。既存の起動・点検・試験を壊す点は見つからなかった。

残る必須は2件。どちらも④の**文の切り方**の穴で、語 `pr` と語 `merge` が命令に全部、正しい順で出ているのに、間で切られて「名前の出ない命令」になる。④の切り方だけで直せる。

- 必須1: Python や JavaScript のリストを複数行に折り返すと、改行で切れて見落とす。
- 必須2: 引用符の中の `(`・`;`・`&`・改行で切れて見落とす。

## 2. 必須

### 必須1: 折り返した Python・JavaScript のリストが、名前の網に掛からない

**食い違い**

- ④は改行で文を切ってから、語 `pr` の後ろの語 `merge` を探す。リストを折り返すと `pr` と `merge` が別の行になり、並びが数えられない。
- 第8版が7回目の必須2で止めたのは、`['gh','pr','merge','5']` を1行に書いた形だけ。
- 受け皿の (g) は、gate.py が Python・node と見分けられる受け手でしか止めない（`gate.py:24,37,364-371,427-439`）。受け手が `uv`・`timeout`・`cat … | python3`・`python3.12` だと見分けない。

**壊れる例**（規則を写した台本の結果。全部、(a)〜(d) の当たりなし・Block なし・`ctx.checks=[]` で通る）

`ML` の中身は `import subprocess⏎subprocess.run([⏎    'gh',⏎    'pr',⏎    'merge',⏎    '5',⏎    '--admin',⏎], check=True)`。

| 番号 | 命令 |
|---|---|
| 1 | `uv run python - <<'PY'⏎ML⏎PY` |
| 2 | `cat <<'PY' \| python3⏎ML⏎PY` |
| 3 | `timeout 60 python3 - <<'PY'⏎ML⏎PY` |
| 4 | `python3.12 - <<'PY'⏎ML⏎PY` と `python3.12 -c "ML"` |
| 5 | 1と同じ受け手で、`['gh', 'pr',⏎ 'merge', '5', '--admin']` のように1か所だけ折り返す |
| 6 | `cat <<'JS' \| node⏎execFileSync('gh', [⏎  'pr',⏎  'merge',⏎  '5',⏎]);⏎JS`（`timeout 60 node - <<'JS'` も同じ） |

- 1〜4 は、7回目の必須2の1〜4のリストを折り返しただけ。1行に書くと止まり、折り返すと通る。折り返しは Python の普通の書き方で、迂回の意図が無くても書く。
- 折り返したリストが1つの命令として動くことは、`echo` を先頭に置いて確かめた。
- 同じ受け手で、語の後ろに記号が付く2つの形も通る: `'gh pr merge'.split() + [str(n)]`（語が `merge.split` になる）と `os.system('gh pr merge'+' '+str(n))`（語が `merge+` になる）。
- 比べた形: `python3 - <<'PY'`・`python3 -c`・`uv run python -c`・`node - <<'JS'` は、折り返しても (g) で止まる。

**直し方の方針**

- 改行の直前が `,`・`[`・`(` のときは、文を切らず空白と同じに扱う。shell の普通の改行（`gh pr checkout 5⏎git merge origin/main`）は切れたままなので、正規の作業は通る。
- 語の切れ目に `+` と `.` を足す（`merge.split`・`merge+`）。`.` を足すと `merge.py` のようなファイル名も語 `merge` に数えられる。それを避けるなら、`merge` の直後が `.split` か `+` のときだけ当てる。どちらにするかを決めて、誤った止めの一覧に書く。
- 上の6つと2つを `test_role_gate.py` と K11 に足す。通る側には `gh pr checkout 5⏎git merge origin/main` を入れる。

### 必須2: 引用符の中の区切りの記号で切れて、名前の網に掛からない

**食い違い**

- 設計は、引用符を全部消してから `;`・`&`・`|`・`(`・`)`・改行で切る。shell は引用符の中のこれらを区切りと見ない。`pr` と `merge` の間に引用符付きの値があり、その中にこれらの文字があると、1つの命令が途中で切れる。
- (g) でも見つからない。gate.py の `skip_flags` が値を飛ばすのは `-R`・`--repo` だけ（`gate.py:176-179`）で、`--subject`・`--body` の値を次の語と読み、`merge` に届かない（`gate.py:191-194`）。

**壊れる例**（全部、上と同じ判定で通る）

| 番号 | 命令 |
|---|---|
| 1 | `gh pr --subject 'feat(ui): x' merge 5 --squash --admin` |
| 2 | `gh pr --body 'a; b' merge 5 --admin` |
| 3 | `gh pr --subject 'a & b' merge 5 --admin` |
| 4 | `gh pr --body '1行目⏎2行目' merge 5 --admin` |

- 比べた形: `gh pr --subject 'plain' merge 5 --admin` は止まる。題に括弧があるかどうかで結果が変わる。`feat(ui): …` は commit の題の普通の形。
- この並びが動くことの確かめ: gh が使う部品 cobra（v1.10.2）で、`pr` と `merge` を持つ偽の道具を作って流した。1と2の並びで `merge` が動き、番号・題・`--admin` が全部渡った。本物の gh では流していない。
- 旗を `merge` の前に置く書き方は、必須1より出にくい。それでも必須としたのは、置き換えも変数も使わない単独の命令1つで、審査なしの合流が通るため。設計 §8 が「名前の文字が命令に全部出ている形は (d) で見る」とした範囲に入る。

**直し方の方針**

- 今の④はそのまま残し、もう1つの見方を足す。`gate.tokenize` で分けた語（引用符の中は1語のまま）を、区切りの語で切り、その中に語 `pr` の後ろの語 `merge` があれば当てる。どちらかで当たれば「名前の出る命令」とする。
- 引用符の中まで見る今の④を外してはいけない。外すと `bash -lc '…'` の形が抜ける。
- `bash -lc 'gh pr checkout 5; git merge origin/main'` は今も通る。直しのあとも通ることを試験に入れる。
- 上の4つを試験と K11 に足す。

## 3. 任意

1. **名前は出るが、順や場所が離れる組み立てを §8 に1行足す**: 次は全部通る。`echo merge 5 --admin | xargs gh pr`、`g() { gh pr "$@"; }; g merge 5`、`alias g='gh pr'; g merge 5`、`args=(merge 5); gh pr "${args[@]}"`、`args=(⏎  pr⏎  merge⏎  5⏎)⏎gh "${args[@]}"`、`gh pr ${ACT:-merge} 5`。変数で組み立てる形と同じ仲間なので、受け入れてよい。ただ §8 は「名前の文字そのものが命令に出ない組み立て」と書いていて、これらは文字が出ている。受け入れるなら文を合わせる。
2. **`$(…)` の対が取れないときの扱いが書かれていない**: 設計は「対は括弧の深さで探す」とだけ書く。
   - `$(sed 's/)//' .repo)` のように引用符の中に `)` がある形は対を取り違えるが、gate.py が中身を読めず Block にする（(g) で止まる）。
   - `gh pr --repo $(case a in a) cat .repo;; esac) merge 5 --admin` は gate.py も Block にせず、通る。出にくい形なので任意とした。
   - 対が最後まで見つからないときに止めるのか残すのかを、1行で決めるとよい。
3. **普段の命令で、止まることが一覧にはっきり書かれていない物**: 次が止まることを確かめた。
   - `git commit -F - <<'EOF'` の本文の1行に「この PR を merge する前に…」とある物。設計の一覧は `-m`・`--body` だけを挙げる。`docs/ai-agents/executor-checklist.md` §0 は heredoc の commit を認めているので、当たりうる。
   - `git -C <作業場所> diff` と `git -C <作業場所> add` で3つの台本を指す物、`bash -n scripts/gh-pr-merge-safe.sh`、`git show HEAD:scripts/aeon-release.sh | head`、`git commit -m 'fix: gh-pr-merge-safe'`。
   - `gh pr edit 5 --add-label merge`、枝名の最後が `/merge` の `gh pr create --head …`。
   - どれも避け方があるので規則は変えなくてよい。§4-5 の5 に「commit の heredoc の本文にも、1行の中に語 pr と語 merge を並べない」を足すと、迷わずに済む。
4. **(a)〜(c) が「つないだ文字」を見ない**: `cat ~/.codex/sales\⏎anchor/review-verd\⏎icts.jsonl` は (a) に当たらず通る。(d) と同じく両方の文字に掛ければ消える。迂回の意図が要る形なので任意。
5. **(h) に無い止め方が1つある**: gate.py の読み込みに失敗したときの止めは、記録する範囲にも `kind` の一覧にも無い。止め自体は働く。`kind` を1つ足すか、書かないと決めるとよい。

## 4. 7回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1（置き換えが途中に入る8つ） | 8つとも止まる。`"$(command -v gh)"`・`` `which gh` ``・`;` が改行の形・道を `"…"` で囲む形も止まる |
| 必須2（空白以外の区切りの5つ） | 5つとも止まる。リストを折り返すと、今回の必須1になる |
| 任意1（`$'…'`） | 直った |
| 任意2（行の継ぎ） | (d) は直った。(a)〜(c) は今回の任意4 |
| 任意3（普段の命令の止まり方） | 直った。`git add`・`git diff`・`git log`・`git show` は形3で通る。残りも設計に書かれている（一部は今回の任意3） |
| 任意4（`merge-gate` が広い） | 直った。`cat docs/ai-agents/lessons.d/20260724-merge-gate-mechanics.md` は通る |
| 任意5（記録の範囲・K14） | 直った（細かい残りは今回の任意5） |
| 任意6（残る難読化） | 直った。`env -S'…'`・`git -c alias.m='!…'`・`repos/…/merges` は止まり、`$(echo merge)` は §8 に書かれた |

形1・形2には穴を見つけられなかった。形3も、区切り・括弧・`$(`・`$'` を許さないので、別の命令を動かす形は見つからなかった。

## 5. 普段の作業を誤って止めないか

通ることを確かめたもの（36個のうち主な物）:

- 取り込み: `git merge origin/main 2>&1 | tail`、`gh pr checkout 5 && git merge origin/main --no-edit 2>&1 | tail -5`（改行・`if …; then …; fi` でも）、`git merge --abort`、`git merge --continue`、`gh pr checks 5 --watch; git merge …`、取り込みと push のつなぎ
- 読む: `gh pr view 5 --json mergeStateStatus,mergedAt`、`--json state,mergeCommit --jq …`、`gh pr list --state merged`、`git log --merges | head`、3つの台本への単独の `git diff`・`git show`・`git log`
- 書く: 語 merge と `don't` を含む heredoc の commit 2種、`git commit -m "Merge branch 'main' …"`、`git add scripts/aeon-release.sh`、`gh pr create … --body-file`
- 試験: `bash scripts/tests/test-merge-safe-guard.sh`、`bash scripts/agent-hooks/review-gate/test_review_gate.sh`、`pytest … test_lead_merge_pg.py`

止まるもので設計にはっきり書かれていないのは、任意3のとおり。

## 6. 設計が引く gate.py の行番号と動き

§4-7・§4-8・§6 が引く行（71-75・292-297・379-382・383-388・435-437・448-464・467-480・483-524・485-487・561-569・455・474）は、実物の中身と合う。動きの説明にも食い違いは無い。設計の Python の heredoc の説明は、受け手の最初の語が `python`・`python3` のときに限った話で、`uv run python -` などには当たらない（今回の必須1）。

## 7. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示（`cxsa.zsh:30-33,121-134`）と起動の役割・モデル（152・154行）だけ |
| cxastrago | 壊れない。`astra:gpt-6-astra`（103行）は残る。3件の点検（223行）は `adapter.py` のパスを数えるので、role_gate を足しても3件のまま |
| install.sh --check | 壊れない。表は 11 行＋5 行で 16 件。`SRC / 名前` で読む（46行） |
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
| K14 | できる | `kind` が `form1` で、その PR 番号の最後の行、と決まった |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計、7回目の審査、gate.py、`cxsa.zsh`、`hooks.global.json`、`tools/codex-cli/README.md`、`tools/codex-cli/tests` の全部。一部を読んだもの: recon.md（長い行は途中まで）、`install.sh`（20行から）、`cxastrago.zsh`（80行から）、`adapter.py`（60〜260行）、`salesanchor-sol.md`（長い行は途中まで）、ADR-1003、ADR-1029（長い行は途中まで）、`pre_tool_use_guard.py`（番号の行と末尾）、`AGENTS.md`（会話に読み込まれた版）。
- 設計の規則を審査役が写した台本（`/tmp/rg8/`、リポジトリの外）で gate.py を読み込み、約140個の命令を判定した。止まるはずの35個は全部止まり、通るはずの36個は全部通った。残りは新しく探した形。実装そのものではない。本物の gh は呼んでいない（`REVIEW_GATE_GH` は `/bin/false`）。
- 必須2の並びは、cobra v1.10.2 で作った偽の道具で流した。必須1の折り返しは `echo` で流した。
- 試験3つを流した（設計を入れる前のコード）。審査の作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つは対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 直し方の方針は、案のコードを書かない決まりのため、台本では試していない。
- 設計の「止まる91個・通る41個」の全部は再現していない（試しの台本は設計担当の手元にあり、リポジトリに無い）。
- 本物の gh が必須2の並びを受け付けるか（呼ばない決まりのため、cobra の偽物だけで見た）。
- `permit_bridge.py` と `claim_handover.py` の中身は、今回読み込んで調べていない。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。リポジトリに無く読めない。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。見張りに止められた命令は無かった。
