判定: REVISE（必須 1件・任意 6件）

# 設計審査 11回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 0283efb9074661b660b6cb815b4932239ae9dddf、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。(a)〜(h)・①〜⑥・(ア)〜(エ)・A〜C は設計 §4-7 の 2 の記号。

## 1. 結論

10回目の必須1件と任意6件は直っている。⑥の作り（受け手ごとの (ア)、逆向きの (イ)）は正しく、変えなくてよい。既存の起動・点検・試験を壊す点は見つからなかった。

必須は1件で、⑥ではなく②にある。10回目の任意5（②が区切りをまたぐ誤った止め）を直したとき、②を改行で切ったため、**第10版なら止まった `gh api` の合流が、Python のリストの折り返し方しだいで通る**。9回目の必須2の6と同じ仲間の形。⑥と同じ見方を②にも使えば直る。

## 2. 必須

### 必須1: ②の「gh・api・pulls/・/merge の順」が改行で切れ、折り返した `gh api` の合流が通る

**食い違い**

- 第10版の②は、この順の間に改行を許していた。第11版は `;`・`&`・`|`・改行をまたがず、つなぐのは `,`・`[`・`(` の直後の改行だけにした。
- Python では、`+` の前後、並べた文字と文字の間、行末の注釈の後ろでも改行する。
- ほかの網にも掛からない。
  - ②の `pulls/\S*merge` は、間に空白があるので当たらない。
  - ③は graphql と `api.github.com` だけを見る。
  - ④⑤⑥は語 pr を探すが、この命令に語 pr は無い（`pulls` は別の語）。
  - (g) の gate.py は、受け手が `uv`・`timeout` だと本文を見ない（`gate.py:427-439`。受け手は `gate.py:364-371`）。
- 名前の文字は命令に全部出ていて、変数での組み立てではない。§8 が受け入れた形にも入らない。

**壊れる例**（設計を写した台本で全部「通」。第10版の当て方に戻すと全部②で止まる）

1. 文字を並べて折り返す
   `uv run python - <<'PY'⏎subprocess.run(['gh', 'api', '-X', 'PUT',⏎  'repos/shingo-ops/salesanchor/pulls/'⏎  f'{n}/merge'])⏎PY`
2. `+` を行の頭に置く
   `…'PUT',⏎  'repos/shingo-ops/salesanchor/pulls/'⏎  + str(n)⏎  + '/merge'])`
3. `+` を行の終わりに置く
   `…'PUT',⏎  'repos/shingo-ops/salesanchor/pulls/' +⏎  str(n) + '/merge'])`
4. 行末に注釈がある
   `…'PUT',  # REST⏎  'repos/shingo-ops/salesanchor/pulls/' + str(n) + '/merge'])`
5. 1 の受け手が `timeout 60 python3 -`

- 1〜5 は、偽の `gh`・`uv` を置いて流し、偽の `gh` に `api -X PUT repos/shingo-ops/salesanchor/pulls/5/merge` が1つの命令として届くことを確かめた。
- 比べた形: 折り返しが `,` の直後だけなら②で止まる。受け手が `python3 -` なら (g) で止まる（`gate.py:435-437`）。折り返し方だけで結果が変わる。

**直し方の方針**

- 今の②（文ごとの当て方）は残す。そのうえで、**⑥を掛ける文（(イ) で決まる）では、同じ順を切らずに全体でも見る**。文字は (ア) で本文を外したあとの物を使う。
- 台本で試した結果:
  - 1〜5 は全部止まる。
  - 10回目の任意5で挙げた `gh api …/pulls/5/files --jq '.[].filename' | grep app/merge` と `gh api …/pulls/5/comments; git fetch origin refs/pull/5/merge` は、読む命令だけなので通ったまま。
  - 審査役の「通るはず」の表（§5）にも、新しい誤った止めは出なかった。
- 止まる側の表に 1〜5 を足す。

## 3. 任意

1. **(ア) の B で「ファイル名」が道の全部か名前だけかが決まっていない**。
   - 書いたとおりの道で探す実装だと、次が通る: `mkdir -p /tmp/x && cat > /tmp/x/m.py <<'PY'⏎subprocess.run(['gh', 'pr', '--repo', str(repo), 'merge', '5'])⏎PY⏎cd /tmp/x && uv run python m.py`、`cat > ./m.py …` のあとの `uv run python m.py`。どちらも偽の gh に届く。
   - 最後の `/` より後ろの名前で探すと、両方止まる。設計に「名前だけで探す」と書くとよい。
   - `cat > Makefile <<'EOF'…⏎make` のように名前が出ない形は、それでも通る。§8 の「同じ命令の中で動かす形は止まる」は、名前が出る形に限ると書く。
   - 任意とした理由: 10回目の任意4と同じく、§8 の「台本を書いてから流す道」の仲間のため。
2. **B の「書き出し先」の決め方と、`|` の条件**。
   - C は後ろに `|` が続く物を除くが、B は除かない。
   - `cat <<'EOF' 2>/dev/null | uv run python -` の `2>/dev/null` を書き出し先に数える実装だと、動く本文が外れる。
   - 「書き出し先は標準出力の `>`・`>>` だけ。後ろに `|` が続けば外さない」と書くと決まる。
3. **引用符の中の `<<'EOF'` を本物の heredoc と読む**。
   - `git commit -m "docs: use <<'EOF' in hooks"⏎uv run python - <<'EOF'⏎…⏎EOF` は、題の文字を A と読み、後ろの Python の命令ごと外すので通る（偽の gh に届く）。
   - 題に heredoc の記号を書いたときだけの形。`<<` の前の引用符が閉じていない行は外さない（`"$(cat ` の形だけ例外）とするか、§8 に書く。
4. **`gh api` の残る形**。どちらも第10版から通っていて、偽の gh に届く。②の仲間として見るか、§8 に書く。
   - 道を先に変数へ置く: `url = 'repos/…/pulls/' + str(n) + '/merge'⏎subprocess.run(['gh','api','-X','PUT',url])`
   - 枝を直接合流する道の連結: `['gh','api','repos/' + r + '/merges', …]`
5. **(ウ) の抜け。どれも出にくい**。§8 に1行あれば足りる。
   - 引用符の中の区切りのあとに `git` が来る題: `X="$(gh pr --subject 'a; git' merge 5 --admin)"`
   - 命令の終わりまで外すとき、後ろの別の文字も外れる: Python の `for c in ('git merge origin/main', "gh pr --subject 'feat(ui): x' merge 5 --admin")`
   - 読む命令だけに見える文: `git rebase -x "gh pr --subject 'a; echo b' merge 5" HEAD~1`
6. **第11版で増えた、一覧に無い誤った止め**。下の表の形は、設計の「誤って止まるようになる形」にも §4-5 の5 にも出ていない。命令を分ければ流せるので任意とするが、上の4行は PR の枝に main を取り込む普段の作業に当たる。

| 止まる形 | 理由と直しの向き |
|---|---|
| `gh pr checkout 5 && git merge origin/main \|\| { git merge --abort; exit 1; }` | (イ) は `{` で文を切るのに、(ウ) の「頭」に `{` が無い。頭に `{` を足す |
| `gh pr checkout 5 && timeout 60 git merge --no-edit origin/main`、`… && GIT_EDITOR=true git merge origin/main` | (ウ) が、前に `timeout 60` や `名前=値` のある git を頭と見ない。挟んでよい物に足す。`timeout 60 git merge` は10回目に通ると確かめた形 |
| `gh pr checkout 5 && bash -lc 'git merge origin/main'` | `bash -lc` の直後の git を頭と見ない |
| `gh pr checkout 5 && git merge origin/main -m 'chore(sync): merge main'`、`… && git commit -m 'chore(sync): merge main'` | 題の括弧で文が切れる。題に括弧を書かないか、`-F` で渡すと案内する |
| `gh pr diff 5 2>&1 \| grep -n merge`、`gh pr diff 5 \| grep -nE '(merge\|rebase)'`、`gh pr diff 5 \| sed -n '1,200p' \| grep -n merge` | 1つ目は `2>&1` の `&` で切れて `1` が文の頭になる。(イ) でも④と同じく向け先を先に空白へ変えれば通る見込み。設計は `gh pr diff 5 \| grep -n merge` を通る形に挙げている |
| `cat > docs/x.md <<'EOF'⏎…pr…⏎…merge…⏎EOF⏎git add docs/x.md && git commit -m docs` | 書いたファイルを `git add` で指すだけで B から外れる。§4-5 の5 は「動かさない」としか書いていない |
| `git -C /w commit -F - <<'EOF'` の本文に pr と merge | A は `git commit` で始まる形だけ |

## 4. 10回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1の1〜6と書き方違い（`+`・`timeout 60 bash`・1行に heredoc 2つ） | 全部⑥で止まる。前置きの付いた commit の heredoc・`"$(cat <<'EOF'"`・`mkdir … && cat >` は通る |
| 任意1（語の一覧の抜け） | 直った。`ssh`・`make`・`tsx`・`script`・`parallel` を試し、全部⑥で止まる。残りも一覧に無いので同じ扱い。一覧は31語で、設計の数と合う |
| 任意2（(ウ) の抜け） | 直った。挙げた4つが止まる。残りは今回の任意5 |
| 任意3（途中の向け先） | 直った。3つが⑤と⑥で止まる |
| 任意4（外した本文が動く） | 挙げた3つは止まる。名前の探し方の文が足りない（今回の任意1・2） |
| 任意5（誤った止め） | 試した形（merge- の枝名の fetch・`-C "$(…)"`・`-m 'merge main'`・pulls/5/files と comments）は通る。ただし②の直しが今回の必須1を生んだ |
| 任意6（文の食い違い） | 直った。部品の一覧・切れ目・②の文・5通りの表が書かれている |

## 5. 普段の作業を誤って止めないか

次は通ることを確かめた。

- 取り込み: `git merge origin/main 2>&1 | tail`、`gh pr checkout 5` とのつなぎ（改行・`&&`・`;`）、`bash -lc` の中の `&&` と改行のつなぎ、`if …; then git merge …; fi`、`source .venv/bin/activate && …`、`( … || git merge --abort )`、`|| { echo NG; git merge --abort; exit 1; }`
- 書く: 前置き付きの heredoc の commit（後ろに `&& git push`・`2>&1 | tail` が付く物も）、`git add`
- 読む: `gh pr view 5 --json mergeStateStatus,mergedAt`、`gh pr diff 5 | grep -n merge`、`git diff`・`git log --merges`・`git show`
- 試験と台本: `npm run lint && gh pr view 5 --json mergeable`、`python3 -m pytest -q tests/test_pr.py tests/test_merge.py`、`uv run python scripts/merge.py`

一覧に無い誤った止めは任意6のとおり。

## 6. 設計が引く行番号と動き

- gate.py: 71-75・292-297・379-382・383-388・435-437・448-464・455・467-480・474・483-524・485-487・561-569 は実物と合う（`resolve` の最後の行は 523）。使う部品11個も全部在る（`SHELLS` 23行、`HEREDOC_RE` 35行、`Block` 62行、`strip_heredocs` 117-143行）。
- install.sh の 45-47・49-67・146-150・153、cxsa.zsh の 121-134・152-155、cxastrago.zsh の 103-113・126-127・210-247・270-275、adapter.py の 78-86・183、check-process-artifacts.js の 44・45・47 も合う。

## 7. 既存の物が壊れないか

10回目の対象（a234545d1）からの差分は設計書1ファイルだけ（`git diff --stat`）。

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示と、起動の役割・モデルだけ |
| cxastrago | 壊れない。`astra:gpt-6-astra` は残る。adapter の点検は `adapter.py` の道を含む登録を3件と数え、role_gate の登録はその道を含まない |
| install.sh --check | 壊れない。表は11行＋5行で16件 |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。`test_install_check.py:14` の件数は設計が16件に直す |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる |
| K7・K8・K12・K13・K14 | できる | 行数・deny の有無・理由の文の先頭・道・`kind` で決まる |
| K11 | できる | 決め方は明確。ただし、設計が書き出している止まる形に今回の必須1の折り返しは無い。このままだと抜けが残っていても○になりうるので、例を足す |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 今回読んだもの: 設計の §1〜§11 と §19〜§21、10回目の審査の全部、gate.py の全部、hooks.global.json の全部。設計が行番号で引く install.sh・cxsa.zsh・cxastrago.zsh・adapter.py・check-process-artifacts.js の該当の行、test_install_check.py の40行まで。
- 設計の規則を審査役が写した台本（`/tmp/rg11/`、リポジトリの外）で gate.py を読み込み、命令の表を判定した。実装そのものではない。(ア) の B は「書いたとおりの道」と「名前だけ」の2通りで比べた。②は第10版の当て方とも比べた。
- 本物の gh は呼んでいない（`REVIEW_GATE_GH` は `/bin/false`。届くかの確かめは偽の `gh`・`uv`）。
- 試験3つを流した（設計を入れる前のコード）。作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つ・`check-process-artifacts.js` は対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 設計の「止まる186個・通る91個」の全部は再現していない（試しの台本 r11sim がリポジトリに無い）。
- 任意の直しの向きは、任意1の「名前だけで探す」のほかは台本で試していない。
- 今回は読み直していないもの: recon.md、ADR-1003・ADR-1029 の本文、設計の §12〜§18、`tools/codex-cli/` の残りのファイル（permit_bridge.py・claim_handover.py・pre_tool_use_guard.py・README.md・salesanchor-sol.md・salesanchor.rules・hooks.repo.json・ほかの試験）と、test_review_gate.sh の中身（流しただけ）。10回目の対象から変わっていないことだけを差分で確かめた。
- 本物の gh が、旗を `merge` の前に置く並びを受け付けるか。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。ここまでに見張りに止められた命令は無かった。
