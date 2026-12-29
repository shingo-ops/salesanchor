判定: REVISE（必須 1件・任意 5件）

# 設計審査 12回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 85dffcd6fd6b132ec4a047f9fcfeeff1d5c6f4f5、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `⏎` は改行。(a)〜(h)・①〜⑥・(ア)〜(オ)・A〜C は設計 §4-7 の 2 の記号。

## 1. 結論

11回目が挙げた必須1の5つは、第12版の規則で全部止まる。任意1〜4の形も止まる。既存の起動・点検・試験を壊す点は見つからなかった。

必須は1件。**Python で文字を折り返した合流が、折る場所と、文字の前に付く `f` しだいでまだ通る**。11回目の必須1と同じ仲間で、`gh api` だけでなく `gh pr` の道でも起きる。原因は2つとも「引用符を消したあとの文字で、語や `/merge` がつながらない・別の語になる」こと。⑥の向きは変えなくてよい。

## 2. 必須

### 必須1: 折り返した文字の合流が、折る場所と `f` の有無しだいで通る

**食い違い**

- 設計 §8 は「名前の文字が命令に全部出ている形（…リストを折り返す…）は (d) で見る」とする。§22 は「Python で文字の並びを折り返した gh api の合流」を (オ) で直したとする。次の形は、名前の文字が全部出ていて変数の組み立てでもないのに、どの網にも掛からない。
- 原因ア（折る場所）: ②と (オ) は `/merge`・`/merges`・`pulls/` がくっついた文字を求める。`/` の後ろや `pulls` の後ろで折ると、間に改行や `+` が入って当たらない。
- 原因イ（`f` の付く文字）: ならした文字は引用符だけを消すので、`f'merge {n}'` は `fmerge {n}`、`f'gh api …'` は `fgh api …` になる。④と⑥ (エ) の語 merge、②と (オ) の語 gh に当たらない。
- (g) も拾わない。gate.py は受け手が `python`・`python3` のときだけ本文を見る（`gate.py:24,435-437`）。`uv`・`timeout`・`python3.12` は見ない。

**壊れる例**（どれも本文は `<<'PY'` の中。設計を写した台本で「通」）

| | 形 | 原因 |
|---|---|---|
| 1 | `subprocess.run('gh pr '⏎  f'merge {n} --admin', shell=True)` | イ |
| 2 | `subprocess.run('gh pr --repo shingo-ops/salesanchor '⏎  f'merge {n} --admin', shell=True)` | イ |
| 3 | `subprocess.run('gh pr ' + f'merge {n} --admin', shell=True)`（1行） | イ |
| 4 | `subprocess.run(['bash', '-c', 'gh pr '⏎  f'merge {n} --admin'])` | イ |
| 5 | `subprocess.run(f'gh api -X PUT repos/shingo-ops/salesanchor/pulls/'⏎  f'{n}/merge', shell=True)` | イ |
| 6 | `subprocess.run(['gh', 'api', '-X', 'PUT',⏎  f'repos/shingo-ops/salesanchor/pulls/{n}/'⏎  'merge'])` | ア |
| 7 | `…'PUT',⏎  'repos/shingo-ops/salesanchor/pulls'⏎  f'/{n}/merge'])` | ア |
| 8 | `…'PUT', 'repos/shingo-ops/salesanchor/pulls/' + str(n) + '/' + 'merge'])`（1行） | ア |
| 9 | `['gh', 'api',⏎  'repos/shingo-ops/salesanchor/'⏎  'merges', '-f', 'base=main']` | ア |

- 1〜9 の受け手は `uv run python -`。原因イの形は `python3.12 -` と `timeout 60 python3 -` でも、原因アの6は `python3.12 -` でも通ることを確かめた。
- 1〜9 は、偽の `gh`・`uv` を置いて流し、偽の `gh` に `pr merge 5 --admin`・`api -X PUT …/pulls/5/merge` などが1つの命令として届くことを確かめた。
- 1 の本文を `cat > m.py <<'PY'` で書き、同じ命令の中で `uv run python m.py` と動かす形も通る。設計が「止まる」と書く形である（§8）。
- 比べた形: 1 の後半の `f` を外すと⑥ (エ) で、5 の `f` を外すと (オ) で止まる。受け手が `python3 -` なら (g) で止まる。書き方の小さな違いだけで結果が変わる。
- 迂回の意図は要らない。番号を埋めるために `f` を付け、長い行を区切りのよい所で折れば、この形になる。
- 第12版で新しくできた穴ではない。11回目の見方の続きで見つかった残り。

**直し方の方針**

1. ならした文字とつないだ文字を作るとき、引用符の直前に付く `f`・`r`・`b`・`u`（2字の組も）は、引用符と一緒に消す。
2. (オ) は、くっついた `/merge` を求めない。語 `gh`・語 `api` があり、語 `pulls` の後ろに語 `merge`、または語 `repos` の後ろに語 `merges` があれば当たりとする。見る文字は、(ウ) で頭の git の merge を外したあとの物にする。
3. 今の②・(オ) の当て方は残す。

台本で試した結果:

- 1〜9 の形、1 を書いて動かす形、受け手を変えた形と、任意4の3つが全部止まる。
- §5 の普段の作業46個のうち、直しの向きで新しく止まる物は無かった。別に足した読む命令5個のうち1個が新しく止まる: `npm test; gh api …/pulls/5/files … | grep merge`。設計が受け入れた `… | grep app/merge` と同じ仲間で、命令を分ければ流せる。

止まる側の表と K11 に 1〜9 を足す。包み方の表に「後ろ半分に `f` を付けて折る」「`/` の後ろで折る」を足すと、次の抜けを拾いやすい。

## 3. 任意

1. **(ア) の A に「後ろが `|` なら外さない」が無い**。B と C にはある。`git commit -m "$(cat <<'EOF' | uv run python -⏎…⏎EOF⏎)"` は A の2つ目の形に当たり、動く本文が外れて通る。偽の gh に届く。A にも同じ条件を足す。
2. **引用符の閉じ忘れを同じ行の頭からしか見ない**。題が複数行だと抜ける。`git commit -m "docs: 渡し方⏎⏎git commit -F - <<'EOF' を使う"⏎uv run python - <<'EOF'⏎…⏎EOF` は、3行目を本物の heredoc と読んで後ろの Python を外すので通る。偽の gh に届く。引用符の開きを、命令の頭から数える。
3. **B の (3)「git で始まる文の中の出現は数えない」の詰めが足りない**。
   - 文の切り方が書かれていない。`;`・`&`・`|`・改行だけで切る実装だと、`cat > m.py <<'PY'…⏎git commit -m "$(uv run python m.py)"` の `m.py` が commit の文の中に見えて外れ、通る。④と同じ切れ目（括弧でも切る）なら止まる。「④と同じ切れ目」と書く。
   - ④と同じ切れ目でも、`git add m.py && git show :m.py | uv run python -` は通る。偽の gh に届く。git の文の後ろが `|` なら、出現に数える。
4. **`gh api` の道を組み立てる残りの形**。どれも通り、偽の gh に届く。§8 の「変数で組み立てる形」に近いので任意とした。必須1の直し方の2なら一緒に止まる。
   - `base = 'repos/…/pulls'` のあとの `f'{base}/{n}/merge'`
   - `'repos/…/pulls/{}/{}'.format(n, 'merge')`
   - `'/'.join(['repos/…/pulls', str(n), 'merge'])`
5. **普段の作業に当たる誤った止め**。大きな向きは設計が受け入れた範囲だが、次の形は設計に例が無い。

| 止まる形 | 理由と直しの向き |
|---|---|
| `cat > /tmp/b.md <<'EOF'⏎（本文に PR と merge の語）⏎EOF⏎gh pr create … --body-file /tmp/b.md`、同じ書き方のあとの `cat /tmp/b.md` | 書いたファイルを渡す・読むだけで B から外れる。PR を作るときの普段の形。`--body-file`・`-F` の値と、後ろに `\|` の無い `cat`・`head`・`wc` の中の出現も数えない。または §4-5 の5に「書く命令と渡す命令を分ける」と書く |
| `gh pr checkout 5 && env GIT_EDITOR=true git merge origin/main` | (ウ) の前に挟んでよい物に `env` が無い。`名前=値` と同じ扱いにする |
| `gh pr diff 5 \| sed -n '1,200p' \| grep -n merge` | 11回目の任意6にあったが、§22 の「9つが通る」に入っておらず、残した理由も無い。`sed` は読む命令の一覧に無い。§4-5 の5に「`head` に替える」と例を足せば足りる |
| `# PR 5 の merge の状態を見る⏎gh pr view 5 …`、`echo '=== PR 5 merge state ==='; gh pr view 5 …` | 注釈や見出しに語 pr と語 merge が並ぶと④で止まる。§4-5 の5に1行足す |

## 4. 11回目の指摘が直っているか

| 指摘 | 見立て |
|---|---|
| 必須1の1〜5 | 直った。全部 (オ) の1つ目で止まる。ただし同じ仲間の形が残る（今回の必須1） |
| 任意1（B のファイル名） | 直った。2つとも⑥ (エ) で止まる。`make` のほか `uv run python -m m`・`/tmp/x/*.py` も通るが、§8 の「名前が出ない形」に入る |
| 任意2（B の書き出し先と `\|`） | 直った。A の側に同じ条件が無い（今回の任意1） |
| 任意3（引用符の中の `<<'EOF'`） | 1行の題は直った。複数行の題が残る（今回の任意2） |
| 任意4（変数の url・`/merges` の連結） | 直った。2つとも (オ) の2つ目で止まる |
| 任意5（(ウ) の抜け3つ） | §8 に書かれ、試験に書くことも §4-11 にある |
| 任意6（誤った止め） | `{ git merge --abort; … }`・`timeout 60`・`GIT_EDITOR=true`・`bash -lc`・`2>&1 \| grep`・`git add docs/x.md`・`git -C /w commit` は通る。括弧のある題は受け入れと案内が書かれた。`sed -n` の形だけ触れられていない（今回の任意5） |

(ウ) の新しい前置き（`timeout`・`名前=値`・`bash -c`・`{`）を題の文字に入れて悪用する形を4つ試し、全部④か⑤で止まった。

## 5. 普段の作業を誤って止めないか

46個を流し、39個が通った。通った物の主な例:

- 取り込み: `git merge origin/main 2>&1 | tail`、`gh pr checkout 5` とのつなぎ（改行・`&&`・`( … )`・`|| { …; }`・`git -c core.editor=true merge`・`> /tmp/m.log 2>&1 || cat …`）、`bash -lc` の中
- 書く: 前置き付きの heredoc の commit（後ろに `&& git push`）、`git commit -F /tmp/msg.txt` へのつなぎ、`git add backend/app/merge.py`
- 読む: `gh pr view 5 --json mergeStateStatus,mergedAt`、`gh api …/pulls/5 --jq .merge_commit_sha`、`git diff`・`git log --merges`・`git show … | head`、`for` で回す `gh pr view`
- 試験と台本: `npm … merge.test.ts`、`python3 -m pytest … tests/test_merge.py`、`uv run python scripts/merge.py`、`uv run pytest tests/pr/test_merge_rules.py`

止まった7個のうち4個は任意5の1〜3行目の形。残り3個（`… | xargs -n1 echo | grep merge`・`gh pr view … && npm test -- merge`・`gh pr list … && python3 … && grep -rn merge docs`）は、設計が §4-7 の 2 で受け入れた「読む命令でない語で始まる文がある命令」に当たる。任意5の4行目の2つは、46個とは別に流した。

## 6. 設計が引く行番号と動き

- gate.py: 71-75・292-297・379-382・383-388・435-437・448-464・455・467-480・474・483-524・485-487・561-569 は実物と合う。使う部品11個も全部在る。
- install.sh の 45-47・146-150・153、cxastrago.zsh の 103-113・126-127・210-247・270-275、adapter.py の 78-86・183、check-process-artifacts.js の 44・45・47、ADR-1029 の 34 も合う。

## 7. 既存の物が壊れないか

11回目の対象（0283efb90）からの差分は設計書1ファイルだけ（`git diff --stat`）。

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示と、起動の役割・モデルだけ |
| cxastrago | 壊れない。`astra:gpt-6-astra` は残る。adapter の点検は `adapter.py` の道を含む登録を3件と数え、role_gate の登録はその道を含まない。zsh 2本に `__HOME__` の文字は無いので、変換を True にしても中身は変わらない |
| install.sh --check | 壊れない。表は11行＋5行で16件 |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。`test_install_check.py:14` の件数は設計が16件に直す |
| Claude 側の review-gate | 壊れない。gate.py を変えない。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL |

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4・K10 | できる | 試験の結果で決まる |
| K5・K6・K9 | できる | 件数・表示・grep の結果で決まる。K9 の語は今の `tools/codex-cli` に1つも無い |
| K7・K8・K12・K13・K14 | できる | 行数・deny の有無・理由の文の先頭・道・`kind` で決まる |
| K11 | できる | 決め方は明確。ただし止まる198個の説明に今回の必須1の形が無く、抜けが残っていても○になりうる。例を足す |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計の §1〜§11・§21・§22、11回目の審査の全部、gate.py・install.sh・cxsa.zsh・hooks.global.json・README.md・salesanchor-sol.md・test_install_check.py・ADR-1003・ADR-1029 の全部、recon.md の §1〜§8。cxastrago.zsh・adapter.py・check-process-artifacts.js は設計が行番号で引く所。
- 設計の規則を審査役が写した台本（`/tmp/rg12/`、リポジトリの外）で gate.py を読み込み、命令の表を判定した。実装そのものではない。
- 本物の gh は呼んでいない（`REVIEW_GATE_GH` は `/bin/false`。届くかの確かめは偽の `gh`・`uv`・`python3.12`）。
- 試験3つを流した（設計を入れる前のコード）。作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・ADR 2つ・`check-process-artifacts.js` は対象の版と違いが無い（`git diff --stat` が空）。

**確かめていない**

- 設計の「止まる198個・通る100個」の全部は再現していない（試しの台本 r12sim がリポジトリに無い）。直しの向きを198個・100個に当てることもしていない。
- 任意1〜3・5 の直しの向きは台本で試していない（任意3の切れ目の違いだけ比べた）。
- 今回読んでいないもの: 設計の §12〜§20、`permit_bridge.py`・`claim_handover.py`・`pre_tool_use_guard.py`・`salesanchor.rules`・`hooks.repo.json`・ほかの試験、test_review_gate.sh の中身（流しただけ）。11回目の対象から変わっていないことだけを差分で確かめた。
- 本物の gh が、旗を `merge` の前に置く並びを受け付けるか（任意1〜3の例の本文に使った形。必須1の 1・3・4 はこの並びを使わない）。
- 必須の形を、Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。
- Codex の実機の動き、Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。ここまでに見張りに止められた命令は無かった。
