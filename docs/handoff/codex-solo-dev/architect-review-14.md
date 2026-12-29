判定: REVISE（必須 2件・任意 5件）

# 設計審査 14回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 5d7680363ff5230fe80431eb3e6ed6d2bc0793cf、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。(a)〜(h)・①〜⑥・(ア)〜(オ)・A〜C は設計 §4-7 の 2 の記号。

## 1. 結論

13回目の必須2件の例と任意5件は、第14版の規則で直っている。既存の起動・点検・試験を壊す点は見つからなかった。

必須は2件。どちらも13回目の必須の直しの残りで、名前の文字が全部命令に出ているのに判定が「通」になり、偽の gh に合流が届いた。

- 必須1: (ウ) の「git の merge を外す」が、文字の中の `\n` を越えて次の行の `gh pr` まで消す。書き方が素直で、迂回の意図が無くても起きる。
- 必須2: 前置きの字と引用符の間に `\` が2つ以上あると、`fmerge` が残る。入れ子が1段深いときだけで、起きやすさは必須1より低い。

直しはどちらも小さく、写しの台本で効き目を確かめた（§2 の最後）。

## 2. 必須

### 必須1: (ウ) が、文字の中の `\n` の後ろの `gh pr` まで外す

**食い違い**: (ウ) の外す終わりは「`;`・`&`・`|`・改行・括弧・バッククォート・`$`・`,` の手前」。8つの文字は `\n` の2字を消すか空白に変えるので、どちらでも本物の改行にならず、外しが止まらない。shell では `\n` の後ろは別の命令なので、「同じ命令の終わりまで」という (ウ) の決めと合わない。語 `gh pr` が消え、折った次の行には語 `merge` だけが残る。(エ) も (オ) の3つ目も当たらない。④は改行で切れ、⑤は heredoc の本文を外すので見ない。

**壊れる例**（写しの台本で「通」。4 のほかは偽の gh に届いた）

| | 形 |
|---|---|
| 1 | `uv run python - <<'PY'` の中の `os.system('git merge origin/main --no-edit\ngh pr '⏎  'merge 5 --admin')`（f の字も要らない） |
| 2 | 同じ受け手の `subprocess.run('git merge origin/main\ngh pr '⏎  f'merge {n} --admin', shell=True)`（`python3.12 -` でも、全体を `bash -lc "…"` で包んでも通る） |
| 3 | 同じ受け手の `subprocess.run('git merge origin/main\ngh api -X PUT repos/shingo-ops/salesanchor/pulls/%d/'⏎  'merge' % n, shell=True)` |
| 4 | `npx tsx - <<'JS'` の中の `execSync('git merge origin/main\ngh pr ' +⏎  'merge 5 --admin')`（判定だけ） |

**比べた形**: 次のどれも止まる。

- `\n` を ` && ` に変える（⑥ (エ)）
- 頭に `set -e\n` を足す（git が命令の頭でなくなり、⑥ (エ)）
- 1行に書く（④）
- `'''…'''` の中で本物の改行にする（⑥ (エ)）

**直し方の方針**（どちらか1つ）

- 案A: `\n`・`\r` を本物の改行に変えた文字も足し、同じ網に掛ける。今の8つは残す。
- 案B（勧め）: (ウ) で外す範囲に語 `gh`・`pr`・`api`・`pulls`・`repos` のどれかがあれば、`git … merge` の部分だけを外し、残りは残す。12〜14回目に続いた「外しすぎ」の元を断つので、終わりの記号を1つずつ足さずに済む。`x if a else y` で2つの文字を並べる形も止まる（案Aでは通ったまま）。

1〜4 を止まる側の表と K11 に足す。

### 必須2: 前置きの字と引用符の間に `\` が2つ以上あると消えない

**食い違い**: 8つの文字は「直後が引用符か、`\` と引用符（`\"`・`\'`）のとき」に前置きの字を消す。`bash -lc "…"` の中の `python3.12 -c \"…\"` では、中の引用符が `\\\"`（`\` が3つ）になり、`f` の直後の `\` の次が引用符でない。`fmerge` が残り、語 merge に当たらない。

**壊れる例**（写しの台本で「通」、偽の gh に届いた）

| | 形 |
|---|---|
| 1 | `bash -lc "python3.12 -c \"import subprocess; n=5; subprocess.run(\\\"gh pr \\\" + f\\\"merge {n} --admin\\\", shell=True)\""` |
| 2 | 同じ包み方の `f\\\"gh api -X PUT repos/a/b/pulls/\\\" + f\\\"{n}/merge\\\"` |

**比べた形**: 1 から `f` を取ると④で止まる。`python3 -c` なら (g) で止まる。

**§8 との関係**: §8 は「名前の文字が命令に全部出ている形」は (d) で見るとし、受け入れる形の一覧にこの形は無い。

**直し方の方針**: 前置きの字を消す条件を「直後が、`\` が0個以上続いたあとの引用符」にする。1・2 を止まる側の表と K11 に足す。

### 直しの向きを写しの台本に当てた結果

`\` の個数の直しに、案A か案B を足して掛けた。

| | 必須1・2の形 | 止まるはず39個 | 普段の作業66個 |
|---|---|---|---|
| 案A | 全部止まる | 抜けなし | 新しく止まる物なし |
| 案B | 全部止まる | 抜けなし | 1個: `gh pr checkout 5 && npm test; git merge origin/main -m 'merge main into PR 5'` |

案B の1個は、題の `PR` で範囲の中に語 pr があるため。`-F` で渡せば流せるので、受け入れる形に書けば足りる。

## 3. 任意

1. **(ア) の B・C の残り2つ**。どちらも本文は「`'gh pr '⏎ f'merge …'` と折った台本」。
   - C（`tee ファイル`）は「B の (2)・(3) と同じ探し方」とだけあり、第14版の (4) が掛かると書かれていない。文のとおりに作ると `F=/tmp/m.py⏎tee "$F" <<'PY' …⏎uv run python /tmp/m.py` が通る。C にも (4) を掛けると書く。
   - (5) は「git の文に `>` があるとき」だが、文は `&` で切るので、`git show :m.py &> /tmp/n.py` では `>` が次の文へ移り、数えない。通って偽の gh に届いた（`&>>` も同じ）。文の直後が `&>` のときも数える、とする。
2. **K11 の例の文字が、書いたままでは止まらない**。K11 の「止まるはず」にある `git merge origin/main -m 'sync, merge main'` は、語 pr が無く、読む命令だけなので⑥も掛からず、「通」になる。止まるのは §8 にある全体の形（前に `gh pr checkout 5 && npm test;` が付く物）。§4-5 の5・§24 の同じ例も、語 pr が同じ命令にあるときだけ止まる、と書き足す。K11 は全体の形に直す。
3. **第14版で新しく止まる普段の形が、ほかにもある**。§24 は「この1個だけ」とするが、B の (4)(5) で次も止まる。どれも本文の別々の行に「PR #5 の続き」「main を merge した後」とある場合。
   - `cat > "$TMPDIR/body.md" <<'EOF' …`（書くだけ。実名の `/tmp/body.md` なら通る）
   - `cat > docs/x.md <<'EOF' …⏎git add docs/x.md 2>&1`
   - `cat > docs/x.md <<'EOF' …⏎git diff docs/x.md > /tmp/d.txt`

   受け入れてよいが、§4-5 の5に「本文の書き出し先は変数でなく実名で書く」、§24 に3つを足す。`2>&1` は④と同じく先に空白へ変えれば、2つ目は通せる。
4. **名前の一部だけで動かす形を §8 の例に足す**。`cat > /tmp/x/m5.py <<'PY' …⏎cd /tmp/x && uv run python -m m5` は、`.py` の無い `m5` だけが出るので B の (2) で見つからず通る（届いた）。`cat > tests/test_x5.py …⏎uv run pytest -q tests` も判定は「通」。§8 が受け入れた「名前が出ずに動く形」（`make` の例）と同じ仲間なので、例に足すだけでよい。
5. **「括弧」がどれを指すかを書く**。(ウ) の終わりの「括弧」に `{`・`}`・`[`・`]` が入るかが書かれていない。写しでは `{`・`}` を入れて判定した。作る人で結果が変わるので、文字を並べて書く。

## 4. 13回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1の1〜6 | 直った。全部止まる。`\\n`（`\` が2つ）も止まる。前置きの字の `\` が2つ以上の形が残る（今回の必須2） |
| 必須2の1・2 | 直った。止まる。`,` でなく `\n` で並べる形が残る（今回の必須1） |
| 任意1（変数の名前・git で写す） | 直った。3つとも止まる。`tee` と `&>` が残る（今回の任意1） |
| 任意2（元の文字で行う手順） | 直った。`--subject 'feat(ui): x'` は止まる |
| 任意3（gh を使わない合流） | 直った。§8 と §4-5 に書かれた。判定は「通」で、書かれたとおり |
| 任意4（数え方） | 直った。234+19+10=263、106+5+6=117 で合う |
| 任意5（変数の名前 `pr`） | 直った。避け方が書かれた。止まる |

悪用の見方で頼まれた3点: 8つの文字は必須2、(ウ) の `,` は必須1、B の (4)(5) は任意1に書いた。

## 5. 普段の作業を誤って止めないか

66個を流し、全部通った。任意3の形は別に探して見つけた物で、この66個に入れていない。通った主な物:

- 取り込み: `git merge origin/main 2>&1 | tail -5`、`gh pr checkout 5` とのつなぎ（`&&`・改行・`bash -lc`）、`|| { git merge --abort; … }`、`env`・`timeout 60` 付き
- 書く: 前置き付きの heredoc の commit（本文に `don't` あり）、`git commit -m "$(cat <<'EOF' …)"`、`cat > docs/x.md` のあとの `git add`・commit
- 読む: `gh pr view 5 --json …`（`--jq` に `\n` を書く物も）、`gh api …/pulls/5 --jq .merge_commit_sha`、`gh api …/files | grep merge`、`git diff`・`git log --format='%h\t%s\n' --merges`・`git show`・`git add`
- 試験と台本: `python3 -m pytest … test_merge.py`、`uv run pytest …`、`npm test -- src/merge.test.ts`、`npm ci && npm run build && gh pr ready 5`
- Python の heredoc: f・r の文字、`\n`・`\t` を使う台本、`b.merge(c)`、gh で PR を読む台本、`'git fetch origin\ngit merge origin/main'`
- `printf 'pr 5\nmerged\n' > …`、`printf 'a\npr view\n'; git merge origin/main`、設計の形1・形2（形の一致まで。gh の照らし合わせは試していない）

`subprocess.run('gh pr checkout 5\ngit merge origin/main', shell=True)` は④で止まる。`\n` を消しただけの文字でも語 pr と語 merge が並ぶので、第14版で新しく止まる物ではない。

## 6. 設計が引く行番号と動き

- gate.py: 71-75・292-297・379-382・383-388・435-437・448-464・455・467-480・474・483-524・485-487・561-569 は実物と合う。使う部品11個も全部在る。
- install.sh の 32-42・45-47・49-67・146-150・153、cxastrago.zsh の 103-113・126-127・210-247・270-275、cxsa.zsh の 121-134・152-155、adapter.py の 78-86・183、check-process-artifacts.js の 44・45・47、test_install_check.py の 14・18-32、ADR-1029 の 34 も合う。

## 7. 既存の物が壊れないか

13回目の対象（68b915047）からの差分は設計書1ファイルだけ（`git diff --stat`）。

| 対象 | 見立て |
|---|---|
| cxsa・cxastrago | 壊れない。adapter の点検（cxastrago.zsh:213-228）は `adapter.py` の道を含む命令を3件と数え、足す role_gate の命令はその道を含まない。`astra:gpt-6-astra` は残る |
| install.sh --check | 壊れない。今の表は11行で、足す5行で16件 |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる。K9 の語は今の `tools/codex-cli` に0件 |
| K7・K8・K12・K13・K14 | できる | 行数・deny の有無・理由の文の先頭・道・`kind` で決まる |
| K11 | 直せばできる | 任意2の例は、書いたまま試験にすると×になる。必須1・必須2の形も一覧に無い |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計の §1〜§11・§23・§24、13回目の審査の全部、gate.py・install.sh・cxsa.zsh・cxastrago.zsh・hooks.global.json・hooks.repo.json・permit_bridge.py・claim_handover.py の全部、adapter.py の1〜330行。recon.md・ADR-1003（80行目まで）・ADR-1029・README.md・salesanchor-sol.md・salesanchor.rules は、長い行を途中まで表示して読んだ。
- 設計の規則を審査役が写した台本（`/tmp/rg14/`、リポジトリの外）で gate.py を読み込み、命令の表を判定した。実装そのものではない。
- 必須の例（必須1の4を除く）と、任意1の `&>`・任意4の `-m` の形は、偽の `gh`・`git`・`uv`・`python3.12` を置いて流し、届くことを見た。本物の gh は呼んでいない。
- 試験3つを流した（設計を入れる前のコード）。作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つ・`check-process-artifacts.js` は対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 設計の「止まる263個・通る117個」の全部は再現していない（試しの台本 r14sim がリポジトリに無い）。流したのは審査役の表だけ。
- 任意の直しの向きは台本で試していない。
- 読んでいないもの: 設計の §12〜§22、`tools/codex-cli/` の残り（adapter.py の331行目から、`pre_tool_use_guard.py`、試験の大半）、`test_review_gate.sh` の中身（流しただけ）。依頼の「tools/codex-cli/ の全部」は読み切っていない。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。ここまでに見張りに止められた命令は無かった。
