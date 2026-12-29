判定: REVISE（必須 2件・任意 5件）

# 設計審査 13回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 68b9150477f55bb50ec61f2a6451b503cebfbc89、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。(a)〜(h)・①〜⑥・(ア)〜(オ)・A〜C は設計 §4-7 の 2 の記号。

## 1. 結論

12回目の必須1件と任意5件は、第13版の規則で直っている。既存の起動・点検・試験を壊す点は見つからなかった。普段の作業も、設計が受け入れた止めのほかは1つだけ（任意5）で、ほぼ止めない。

必須は2件。どちらも、名前の文字が全部命令に出ていて変数の組み立てでもないのに、どの網にも掛からず、偽の gh に合流が届いた。

- 必須1: 引用符や改行の書き方に付く `\` のせいで、語がくっついたまま残る（12回目の必須1-イの残り）。
- 必須2: (ウ) の「git の merge を外す」が、`,` の後ろの別の命令まで消す。

⑥の向きは変えなくてよい。直しは3か所の小さな詰めで足り、写しの台本で効き目を確かめた（§2 の最後）。

## 2. 必須

### 必須1: `\` を消したあとに語がくっつく形が残っている

**食い違い**: 設計は「4つの文字」で前置きの字の問題を直したとする（§23 の必須1-イ）。しかし前置きを消すのは「引用符の直前」の字だけ。`"…"` の中に書いた Python では、引用符の前に `\` が入って `f\"` になり、`f` は引用符の直前に無い。`\` と引用符だけが消えて `fmerge`・`fgh` が残る。同じく文字の中の `\n` は `\` だけが消え、次の語に `n` が付く（`\ngh` → `ngh`）。(オ) の3つはどれも語 `gh` を求めるので当たらない。

**壊れる例**（写しの台本で全部「通」。偽の gh に `pr merge 5 --admin` か `api -X PUT …/pulls/5/merge` が届いた）

| | 形 |
|---|---|
| 1 | `python3.12 -c "import subprocess; n = 5; subprocess.run(\"gh pr \" + f\"merge {n} --admin\", shell=True)"`（1行） |
| 2 | 1 の足し算を、改行で折った形（`'gh pr '⏎  f\"merge {n} --admin\"`） |
| 3 | `python3.12 -c "…subprocess.run(f\"gh api -X PUT repos/shingo-ops/salesanchor/pulls/\" + f\"{n}/merge\", shell=True)"` |
| 4 | `bash -lc "uv run python - <<'PY'⏎…subprocess.run(\"gh pr \"⏎  f\"merge {n} --admin\", shell=True)⏎PY"` |
| 5 | `uv run python - <<'PY'` の中の `subprocess.run('set -e\ngh api -X PUT repos/shingo-ops/salesanchor/pulls/'⏎  f'{n}/merge', shell=True)`（受け手が `python3.12 -` でも通る） |
| 6 | 同じ受け手の `subprocess.run('cd /w\ngh api -X PUT …/pulls/' + str(n) + '/merge', shell=True)` |

**比べた形**

- 1 から `f` を取ると④で止まる。外側を `'…'` にして `f"merge` と書いても④で止まる。受け手が `python3 -c`・`uv run python -c` なら (g) で止まる。
- 5 から `set -e\n` を取ると (オ) の1つ目で止まる。
- つまり、書き方の小さな違いだけで結果が変わる。12回目の必須1と同じ性質。

**§8 との関係**: §8 が受け入れたのは `printf 'gh pr merge\n' | timeout 60 bash`（`mergen`）の1つ。1〜6 は書かれていない。§8 の「名前の文字が命令に全部出ている形は (d) で見る」と食い違う。

**直し方の方針**

1. 前置きの字は、引用符との間に `\` が挟まっていても（`f\"`・`f\'`）引用符と一緒に消す。
2. `\n`・`\t`・`\r` の2字を空白に変えた文字も作り、同じ網に掛ける。今の4つの文字は残す（足すだけ）。
3. 止まる側の表と K11 に 1〜6 を足す。包み方の表に「`python3.12 -c "…"` で包む（中の引用符は `\"`）」と「文字の頭に `set -e\n` を付ける」を足す。
4. 2 を入れると `mergen` の形も止まりうるので、§8 の文を実際の動きに合わせる。

### 必須2: (ウ) が `,` の後ろにある別の命令の `gh pr` まで外す

**食い違い**: (ウ) は「間に挟む物は `,` と改行をまたがない」とするが、`merge` から後ろを外す終わりは「`;`・`&`・`|`・改行・括弧・バッククォート・`$` の手前」で、`,` が無い。Python の丸括弧の組では、頭の `(` の直後が「命令の頭」に当たり、次の文字に書いた `gh pr` ごと外れる。残った次の行には語 `merge` だけがあり、(エ)・(オ) の3つ目に当たらない。④は改行で切れ、⑤は heredoc の本文を外すので見ない。

**壊れる例**（受け手は `uv run python - <<'PY'`。写しの台本で「通」、偽の gh に届いた）

| | 形 |
|---|---|
| 1 | `for c in ('git merge origin/main', 'gh pr '⏎          f'merge {n} --admin'):⏎    subprocess.run(c, shell=True)`（`python3.12 -` でも通る） |
| 2 | `for c in ('git merge origin/main', f'gh api -X PUT repos/shingo-ops/salesanchor/pulls/{n}/'⏎          'merge'):⏎    subprocess.run(c, shell=True)` |

**比べた形**: 丸括弧を `[` に変える、`gh pr` を次の行から始める、`,` の代わりに `&&` でつなぐ、のどれでも⑥ (エ) で止まる。取り込みと合流を並べて流すのは普段の順番なので、迂回の意図は要らない。

**直し方の方針**: (ウ) の外す終わりに `,` を足す。1・2 を止まる側の表と K11 に足す。

### 直しの向きを写しの台本に当てた結果

- 必須1・必須2の形は全部止まる。止まるはずの38個（12回目の形35個と基本の形3個）で、通るようになった物は無い。
- 普段の作業49個（§5 の41個と、足した8個）のうち、新しく止まったのは1個: `gh pr checkout 5 && npm test; git merge origin/main -m 'sync, merge main'`（題の `,` の後ろに語 merge がある）。`-F` のファイルで渡せば流せるので、受け入れる形に書けば足りる。

## 3. 任意

1. **(ア) の B の、書いたファイルを探す所の残り**。本文は 12回目の必須1の1。どれも通り、偽の gh に届いた。迂回に近い書き方なので任意とした。
   - 名前が変数で、使う側の書き方が違う: `cat > "${F}" …⏎uv run python "$F"`、`F=/tmp/m.py⏎cat > "$F" …⏎uv run python /tmp/m.py`（両方 `$F` なら止まる）。書き出し先に `$` があれば外さない、とすれば足りる。
   - git で別の名前に写して動かす: `git add m.py⏎git show :m.py > /tmp/n.py⏎uv run python /tmp/n.py`。後ろが `|` のときと同じく、git の文に `>` があれば出現に数える。
2. **「4つの文字」と、引用符の要る手順の関係が読み違えやすい**。(a) は「4つの文字に①〜⑥を掛ける」と書く。4つの文字は引用符を消した物だが、⑤と (ア) は引用符のある元の文字でないと働かない。⑤に4つの文字を渡すと `gh pr --subject 'feat(ui): x' merge 5 --admin` を見逃すことを確かめた（元の文字なら当たる）。「⑤と (ア) は元の文字で行い、そのあとで4つにする」と1行書く。
3. **gh を使わない合流の道が §8 に無い**。`uv run --with pygithub python - <<'PY'` の中の `…get_repo('shingo-ops/salesanchor').get_pull(5).merge()` は、合流の道の名前が1つも出ないので通る（台本の判定だけで、届くかは試していない）。受け手が `python3 -` なら (g) で止まる。受け入れるリスクとして §8 と §4-5 に1行書く。
4. **§4-11 の表の数え方**。包み方を7通りにすると止まる側の件数が増えるが、K11 は「234個」のまま。7通りの表を含む数か、別に数えるのかを書く。
5. **誤った止めの例が1つ足りない**。`uv run python -` の中で `pr = pd.read_csv('pr.csv')⏎x = pr.merge(…)` のように、変数の名前が `pr` だと④で止まる（`.` が語の切れ目のため）。§4-5 の5に「変数名を `pr` にしない、または台本のファイルに書いて流す」と足す。

## 4. 12回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1の1〜9 | 直った。受け手3つ（`uv run python -`・`python3.12 -`・`timeout 60 python3 -`）の27個と、書いて動かす形が止まる。`\` が絡む形が残る（今回の必須1） |
| 任意1（A と `\|`） | 直った。止まる |
| 任意2（複数行の題） | 直った。止まる |
| 任意3（B の (3)） | 直った。2つとも止まる。`\|` でなく `>` で写す形が残る（今回の任意1） |
| 任意4（組み立てる3つ） | 直った。3つとも止まる |
| 任意5（誤った止め） | 直った。`env GIT_EDITOR=true git merge origin/main` は通る。ほかの3つの避け方は §4-5 の5に書かれた |

悪用の見方で頼まれた3点:

- 前置きの消し方: 消さない文字も残すので、消したせいで隠れる形は見つからなかった（`cat r'eview-verdicts.jsonl'` は (a) で止まる）。残るのは `\` が挟まる形（必須1）。
- (オ) の3つ目: (ウ) のあとの文字を使うので、必須2の2が抜ける。
- (ア) の引用符の数え方: 注釈の `don't` で数えをずらし、題の中の `<<"EOF"` を本物と読ませる形を試した。⑥は抜けるが、(g) が「引用符の閉じ忘れ」で止めた。

## 5. 普段の作業を誤って止めないか

41個を流し、39個が通った。通った主な物:

- 取り込み: `git merge origin/main 2>&1 | tail -5`、`gh pr checkout 5` とのつなぎ（`&&`・改行・`bash -lc`）、`npm test && git merge …`
- 書く: 前置き付きの heredoc の commit（後ろに `&& git push` も）、`git commit -m "$(cat <<'EOF' …)"`、`cat > docs/x.md` のあとの `git add`・commit
- 読む: `gh pr view 5 --json …`、`gh api …/pulls/5 --jq .merge_commit_sha`、`gh api …/files | grep merge`、`git diff`・`git log --merges`・`git show … | head`・`git add`
- 試験と台本: `python3 -m pytest … test_merge.py`、`uv run pytest …`、`npm … merge.test.ts`、`python3 scripts/merge_suppliers.py`
- Python の heredoc: f・r・b・u の文字を使う台本、`re.search(r'^merged?\b', …)`、`a.merge(b)`、gh で PR を読む台本
- 設計の形1・形2

止まった2個は、任意5の形と、注釈に `don't` がある行のあとの heredoc の commit。後者は第12版の数え方でも (g) が止めるので、第13版で新しく止まる物ではない。

## 6. 設計が引く行番号と動き

- gate.py: 71-75・292-297・379-382・383-388・435-437・448-464・455・467-480・474・483-524・485-487・561-569 は実物と合う。設計が使う部品11個も全部在る。
- install.sh の 45-47・49-67・146-150・153、cxastrago.zsh の 103-113・126-127・210-247・270-275、cxsa.zsh の 121-134・152-155、adapter.py の 78-86・183、check-process-artifacts.js の 44・45・47、test_install_check.py の 14・18-32、ADR-1029 の 34 も合う。

## 7. 既存の物が壊れないか

12回目の対象（85dffcd6f）からの差分は設計書1ファイルだけ（`git diff --stat`）。

| 対象 | 見立て |
|---|---|
| cxsa・cxastrago | 壊れない。adapter の点検は `adapter.py` の道を含む登録を3件と数え、足す role_gate の命令はその道を含まない。`astra:gpt-6-astra` は残る |
| install.sh --check | 壊れない。今の表は11行で、足す5行で16件 |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる。K9 の語は今の `tools/codex-cli` に1つも無い |
| K7・K8・K12・K13・K14 | できる | 行数・deny の有無・理由の文の先頭・道・`kind` で決まる |
| K11 | できる | 決め方は明確。ただし必須1・必須2の形が一覧に無く、抜けが残っても○になりうる。例を足す |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計の §1〜§11・§21〜§23、12回目の審査の全部、gate.py・hooks.global.json の全部、recon.md・README.md・salesanchor-sol.md・ADR-1003・ADR-1029（長い行は途中まで表示）。install.sh・cxsa.zsh・cxastrago.zsh・adapter.py・check-process-artifacts.js・test_install_check.py は設計が行番号で引く所。
- 設計の規則を審査役が写した台本（`/tmp/rg13/`、リポジトリの外）で gate.py を読み込み、命令の表を判定した。実装そのものではない。
- 必須の例は、偽の `gh`・`git`・`uv`・`python3.12` を置いて流し、届くことを見た（`python3.12 -` を受け手にした書き方違いは判定だけ）。本物の gh は呼んでいない。
- 試験3つを流した（設計を入れる前のコード）。作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つ・`check-process-artifacts.js` は対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 設計の「止まる234個・通る106個」の全部は再現していない（試しの台本 r13sim がリポジトリに無い）。直しの向きを当てたのも、審査役の表だけ。
- 任意の直しの向きは台本で試していない。
- 今回読んでいないもの: 設計の §12〜§20、`tools/codex-cli/` の残り（`permit_bridge.py`・`claim_handover.py`・`hooks.repo.json`・ほかの試験の全部、`pre_tool_use_guard.py`・`salesanchor.rules` は一部だけ）、`test_review_gate.sh` の中身（流しただけ）。依頼の「tools/codex-cli/ の全部」は読み切っていない。12回目の対象から変わっていないことは差分で確かめた。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。ここまでに見張りに止められた命令は無かった。
