判定: REVISE（必須 1件・任意 6件）

# 設計審査 10回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の a234545d1ffaba547d4d70cd47fa7d25150f38c6、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。(a)〜(h)・①〜⑥・(ア)〜(エ)・形1〜3は設計 §4-7 の 2 の記号。

## 1. 結論

9回目の必須2件（13の形と試した変形）と任意5件は直っている。⑥を足した向きは正しく、変えなくてよい。既存の起動・点検・試験を壊す点は見つからなかった。

必須は1件。⑥の手順 (ア) は、heredoc の本文を外すかどうかを**行の頭**で決めると書いてある。このため、同じ行の前に `git commit … &&` があるだけで、Python や shell に渡す本文まで外れ、9回目の必須の形が戻る。「行」を「`<<` を受け取る命令」に変える1文の直しで済む。同じ直しで、普段の `git add -A && git commit -F - <<'EOF'` の誤った止めも消える。

## 2. 必須

### 必須1: (ア) が行の頭で決めるので、別の受け手に渡す本文まで⑥から外れる

**食い違い**

- 設計は「受け手の行が `git commit` か `cat >`・`cat >>` で始まる heredoc の本文だけを先に外す（commit の文・書き出す文書の本文は命令を動かさないので）」と書く。
- 行が `git commit` で始まっても、`<<` を受け取るのは同じ行の後ろの命令のことがある。その本文は命令を動かす。
- 外れると残りの網も効かない。
  - ④は、括弧・注釈・改行で切れる（9回目の必須2と同じ）。
  - ⑤は、heredoc の本文を外してから見る。
  - (g) の gate.py は、受け手を最後の1命令で見る（`gate.py:364-371`）。受け手が `uv` だと shell にも Python にも数えない（`gate.py:433-439`）。`bash` なら中を読むが、旗の値で探すのをやめる（`gate.py:176-179,191-194`）。

**壊れる例**（文のとおりに写した台本で、全部「名前の出ない命令」として通る）

| 番号 | 命令 |
|---|---|
| 1 | `git commit -q -m 'wip' && uv run python - <<'PY'⏎subprocess.run(['gh', 'pr', '--repo', str(repo), 'merge', '5'])⏎PY` |
| 2 | 1 の本文が `subprocess.run([⏎ 'gh', 'pr',  # PR⏎ 'merge', '5', '--admin'])` |
| 3 | 1 の本文が `os.system(⏎ 'gh pr '⏎ 'merge 5 --admin')`、`+` でつなぐ形、題に括弧のある1行のリスト |
| 4 | `git commit -qam wip; git push; uv run python - <<'PY'⏎…`（本文は1と同じ） |
| 5 | `git commit -q -m 'wip' && bash <<'EOF'⏎gh pr --subject 'feat(ui): x' merge 5 --admin⏎EOF`（`timeout 60 bash` でも同じ） |
| 6 | `cat >> log.txt < /dev/null; uv run python - <<'PY'⏎…` と、1行に heredoc が2つある `cat > a.txt <<'A' && uv run python - <<'PY'⏎…` |

- 比べた形: 1 の前置きを外す、または `git add -A &&`・`git push &&` に替えると、⑥で止まる。前置きだけで結果が変わる。
- 1〜6 は、偽の `gh`・`git`・`uv` を置いて流し、`pr` と `merge` が1つの命令として偽の `gh` に届くことを確かめた。
- 受け手が `python3 -` なら (g) で止まる（`gate.py:435-437`）。

**同じ原因の誤った止め**（普段の書き方。一覧に無い）

- `git add -A && git commit -F - <<'EOF'⏎fix: tidy the pr check⏎⏎run it after merge⏎EOF`
- `cd /w && git commit -F - <<'EOF'⏎…`、`git add -A && git commit -m "$(cat <<'EOF'⏎…⏎EOF⏎)"`
- `mkdir -p /tmp/x && cat > /tmp/x/b.md <<'EOF'⏎…`

前置きの無い `git commit -F - <<'EOF'` は、同じ本文で通る。§4-5 の5 は「1行の中に並べない」とだけ書くので、起動指示のとおりに書いても止まる。

**直し方の方針**

- (ア) の条件を「`<<` を受け取る命令（同じ行の `<<` より前で、最後の `;`・`&`・`|` より後ろ）が `git commit` か `cat >`・`cat >>` で始まるとき」に変える。1行に heredoc が2つあるときは1つずつ決める。
- この読み方でも同じ表を判定した。上の1〜6は全部⑥で止まり、上の誤った止めは全部通り、ほかの判定は変わらなかった。
- 設計担当の台本がすでにこの読み方なら、設計の文だけを直せばよい（台本はリポジトリに無く、確かめられない）。
- 止まる側に1〜6、通る側に上の普段の形を足す。

## 3. 任意

どれも通ってしまう形・止まりすぎる形だが、出にくい書き方か、代わりの書き方がある。直すか、§8・一覧に書くかを決めればよい。

1. **⑥の命令を動かしうる語の一覧に抜けがある**。次は通る。
   - `"gh pr --subject 'feat(ui): x' merge 5 --admin"` を渡す形: `ssh h`・`su -c`・`fish -c`・`flock … -c`・`script -qc`・`tmux new -d`・`parallel`・`pwsh -c`・`make X=`
   - `"…(⏎ 'gh pr '⏎ 'merge 5 --admin')"` を渡す形: `tsx -e`・`ts-node -e`・`nodejs -e`・`pypy3 -c`・`ipython -c`・`python2.7 -c`・`lua -e`・`Rscript -e`
   - どれも、題の括弧や折り返しが重なったときだけ抜ける。素直な `ssh h "gh pr merge 5"` は④で止まる。
   - 動かす語を並べる作りは、一覧に無い語が必ず残る。向きを逆にし、「語が `gh`・`git`・`grep` など決まった読む命令だけで始まる文は⑥を掛けない」とする方が、第7版の「原則止め」にそろう。並べる作りのままなら、上の語を足し、残りを §8 に書く。
2. **(ウ) で `git` の直後の merge を外す所にも抜けがある**。次は通る。「④⑤を残すので抜けない」という設計の説明は、括弧や `$(` が重なると成り立たない。
   - `X="$(gh pr --subject 'feat(x): git' merge 5 --admin)"`、`gh pr --repo $(cat .r) --subject 'feat(x): git' merge 5 --admin`
   - Python の `['gh','pr','--repo',str(r),'--subject','git','merge','5']`、行末の注釈が `# not git` で次の行が `'merge'` の形
   - 題や注釈が `git` で終わるときだけなので出にくい。`,` と改行をまたいで外さないようにすると、後ろの2つは止まる見込み。
3. **括弧のある題と、途中の向け先が重なると通る**: `gh pr --subject 'feat(ui): x' 2>/dev/null merge 5 --admin`（`2>&1`・`> /tmp/log` も同じ）。④は括弧で、⑤は向け先で切れ、⑥は動かす語が無いので掛からない。④だけにある「向け先を空白に変える」を⑤にも足すか、§8 に書く。
4. **(ア) で外した本文が、同じ命令の中で動く形**。必須1の直しのあとも通る。
   - `cat > /tmp/m.py <<'PY'⏎…⏎PY⏎uv run python /tmp/m.py`（本文が必須1の1や3）。素直な `gh pr merge 5` を書いた本文は④で止まる。§8 の「台本を書いてから流す道」の仲間だが、名前は命令に全部出ているので、§8 に1行足すか、残りの文に動かす語があるときは外さない。
   - 引用符の無い `git commit -F - <<EOF` の本文の `$(gh pr --subject 'feat(ui): x' merge 5 --admin)`、`cat > >(bash) <<'EOF'`。外すのを、引用符付きの区切りで、`>(` の無い行に限ると止まる見込み。
5. **誤って止まる形の一覧に足す物**。どれも命令を分ければ流せる。
   - ⑥の語 merge は後ろの `-` を許すので、④では当たらない `merge-…` の名前でも止まる: `B=$(gh pr view 5 …); git fetch origin release/merge-guard-fix`、`N=$(gh pr view …); cat docs/handoff/merge-queue/design.md`、`BODY=$(mktemp); gh pr create … --body-file docs/handoff/merge-guard/body.md`。`docs/handoff/merge-` で始まる資料は14個あり、名前に merge を含む遠隔の枝は71本ある。④と同じく後ろの `-` も許さなければ通る見込み。
   - 第10版で②に足した順の当て方は、区切りをまたぐ: `gh api repos/…/pulls/5/files --jq '.[].filename' | grep app/merge`、`gh api …/pulls/5/comments; git fetch origin refs/pull/5/merge`。
   - `gh pr checkout 5 && git -C "$(git rev-parse --show-toplevel)" merge origin/main`（(ウ) の道に空白が入る）、`B=$(gh pr view …); git merge origin/main -m 'merge main'`、`cat <<'EOF' > ファイル` と `tee ファイル <<'EOF'` の本文の離れた行に pr と merge がある物。
6. **文の細かい食い違い**
   - §4-7 の 2 は、使う gate.py の部品を7つ「だけ」とする。第10版は `gate.strip_heredocs`・`gate.SHELLS` も使い、(g) は `gate.Block` も使う。
   - ⑥の (イ) は語の切り方を書いていない。`X=1;bash`・`(bash` のように記号がくっつく形の扱いが実装で分かれる。④と同じ切れ目と書くとよい。
   - ②の「間の空白・`+`・括弧・改行を許す」は、`str(n)` の文字も許す必要がある。「間に何があってもよい」と書く方が正確。
   - 4通りの表に「前に `git commit -m x &&` を付ける」包み方を足すと、今回の必須1を拾える。

## 4. 9回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1の7つ | 全部止まる（⑤か⑥）。`>(…)`・`--subject` を先に置く形も止まる |
| 必須2の6つ | 全部止まる（1〜5は⑥、6は②）。`timeout 60 python3 -`・`python3.12 -c`・`// PR` の node・コンマを行頭に置く形・空行を挟む形も止まる。前置きが付く形は今回の必須1 |
| 任意1（対が取れないとき） | 直った。4つとも通る |
| 任意2（一覧） | 直った。§4-7 の 2 と §4-5 の5 に在る |
| 任意3（`merge${IFS}5` など） | 直った。§8 に在り、文も合う |
| 任意4（組み立てる残り） | 直った。`sh -c 'gh pr "$@"; echo' _ merge 5` は⑥で止まる。後ろは §8 に在る |
| 任意5（4通りの表） | 直った。§4-11 に在る |

## 5. 普段の作業を誤って止めないか

次は通ることを確かめた。

- 取り込み: `git merge origin/main 2>&1 | tail`、`gh pr checkout 5` とのつなぎ（改行・`&&`・`;`・`|| { … }`・`( … || git merge --abort)`）、`bash -lc` の中の `&&` と改行のつなぎ、`source .venv/bin/activate && …`、`timeout 60 git merge --no-edit …`、`git -c merge.conflictstyle=diff3 merge …`、`--abort`・`--continue`
- 読む: `gh pr view 5 --json mergeStateStatus,mergedAt`、`--json state,mergeCommit`、`gh pr diff 5 | grep -n merge`、`$(gh pr view …)` のあとの `git merge-base`・`git merge-tree`・`git log --merges`
- 書く: 前置きの無い heredoc の commit、`git commit -m "$(cat <<'EOF' …)"`、`cat > ファイル <<'EOF'`、`git add`・`git diff`・`git log`・`git show`
- 試験と台本: `python3 -m pytest -q …test_pr.py …test_merge.py`、`uv run pytest … -k merge`、`uv run python scripts/merge.py`
- 形1・形2・形3

一覧に無い誤った止めは、必須1の後半と任意5のとおり。

## 6. 設計が引く行番号と動き

- gate.py: 71-75・292-297・379-382・383-388・435-437・448-464・455・467-480・474・483-524・485-487・561-569 は実物と合う（`resolve` の最後の行は 523）。第10版で使う `strip_heredocs`（117-143）と `SHELLS`（23）も書かれたとおりに動く。
- install.sh の 45-47・49-67・146-150・153、cxsa.zsh の 121-134・152-155、cxastrago.zsh の 103-113・126-127・210-247・270-275、adapter.py の 78-86・183、check-process-artifacts.js の 44・45・47 も合う。

## 7. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示と、起動の役割・モデルだけ |
| cxastrago | 壊れない。`astra:gpt-6-astra` は残る。adapter の3件の点検は `adapter.py` のパスを数え（210-228行）、role_gate の登録はそのパスを含まない |
| install.sh --check | 壊れない。表は11行＋5行で16件 |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。`test_install_check.py:14` の件数は設計が16件に直す |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる |
| K7・K8・K12・K13・K14 | できる | 行数・deny の有無・理由の文の先頭・パス・`kind` で決まる |
| K11 | できる | 決め方は明確。ただし今の150個では、必須1が残っていても○になる。必須1の例を足す |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計の全部、9回目の審査、gate.py、install.sh、hooks.global.json、hooks.repo.json、salesanchor.rules、README.md、salesanchor-sol.md、conftest.py、cxsa.zsh、cxastrago.zsh、adapter.py、permit_bridge.py、claim_handover.py、pre_tool_use_guard.py、ADR-1029、ADR-1003（2026-11-02 の追記の途中まで）、recon.md、`AGENTS.md`（会話に読み込まれた版）。一部を読んだもの: test_install_check.py（40行まで）、test_review_gate.sh（80行まで。ほかは流しただけ）、check-process-artifacts.js（36〜60行）。
- 設計の規則を審査役が写した台本（`/tmp/rg10/`、リポジトリの外）で gate.py を読み込み、命令の表を判定した。実装そのものではない。(ア) は文のとおり「行の頭」と読んだ版と、「`<<` を受け取る命令」と読んだ版の2通りで比べた。
- 本物の gh は呼んでいない（`REVIEW_GATE_GH` は `/bin/false`。届くかの確かめは偽の `gh`）。
- 試験3つを流した（設計を入れる前のコード）。作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つ・`check-process-artifacts.js` は対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 「見込み」と書いた直し方は、台本では試していない。
- 設計の「止まる150個・通る73個」の全部は再現していない（試しの台本がリポジトリに無い）。
- 本物の gh が、旗を `merge` の前に置く並びを受け付けるか。
- 読むよう指示された物のうち、読み切っていないもの: `test_adapter_messages.py`・`test_claim_handover.py`・`test_guard_skip_checks.py` の中身と `test_review_gate.sh` の81行から（どれも流しただけ）。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。ここまでに見張りに止められた命令は無かった。
