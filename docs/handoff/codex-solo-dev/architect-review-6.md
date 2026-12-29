判定: REVISE（必須 2件・任意 6件）

# 設計審査 6回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の 6f894fd6ebb5ebb64437d91b31e1b41a2507fc15、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `<合流>` は、gh・pr・merge の3語を空白でつないだ命令を指す。`⏎` は改行。行番号は対象の版のもの。

## 1. 結論

5回目の必須2件で挙げられた12の形は、第6版の規則で全部止まる。既存の起動・点検・試験を壊す点は見つからなかった。

残る必須は2件。どちらも (b-3) の決め方の外側にある。

- 必須1: (b-2)・(b-3)・eval の止めが、命令のいちばん外側の語しか見ない。同じ形を `bash -lc '…'` や `"$(…)"` の中に入れると通る。
- 必須2: 区切りの文字が無い括弧（`X=$(git …) bash 台本`、`cat <(bash 台本)`）でも gate.py は台本を見落とすが、(b-3) の①は区切りの文字を含む語だけを見るので当たらない。

また、(b-3) は `2>&1` の付いた merge の命令を全部止める。必須の線引き（見張りが効かない・既存が壊れる・権限が広がる）には入らないので任意1としたが、普段の作業に毎回当たるので、必須と一緒に直すことを勧める。

## 2. 必須

### 必須1: 入れ子の中の同じ形が通る

**食い違い**: 設計 (b-3) は「`gate.tokenize` の語」、(b-2) は「命令の全体を `gate.tokenize` で語に分け」、(e) は「語に `eval` があり」と書く。引用符の中は1語になるので、どれも中を見ない。一方 gate.py の `analyze` は `bash -c` の文（`gate.py:269-291`）と `$(…)` の中（`gate.py:440-441`）へ入り、そこで `);` を同じように見落とす。見落としを補う網が、入れ子には掛かっていない。

**壊れる例**（規則を写した台本の結果。全部 `ctx.checks=[]`、Block なし、(b-2)・(b-3)・(e) の当たりなし＝通る）:

| 番号 | 命令 |
|---|---|
| 1 | `bash -lc '(cd backend); <合流> 5 --admin'` |
| 2 | `bash -lc 'PR=$(cat .pr-number); bash scripts/gh-pr-merge-safe.sh --merge'` |
| 3 | `bash -lc '(cd backend)⏎gh api -X PUT repos/shingo-ops/salesanchor/pulls/5/merge'` |
| 4 | `OUT="$(PR=$(cat .pr-number); bash scripts/gh-pr-merge-safe.sh --merge)"` |
| 5 | `OUT="$(SHA=$(git rev-parse HEAD); python3 scripts/dev/check-pr-merge-ready.py 5 release/x)"; echo "$OUT"` |
| 6 | `echo "$( (cd backend); <合流> 5 --admin )"` |
| 7 | `bash -lc 'eval "<合流> 5 --admin"'` |

- 1 は `--admin` 付きの合流がそのまま通る。審査の記録も確かめ（CI）も見ない。
- 2・4・5 は、出力を変数に受けるために普通に書く形。§8 が受け入れた「台本を書いてから流す」「変数で命令を組み立てる」のどちらでもない。
- 比べた形: 入れ子でもくっつきが無い `bash -lc 'cd backend && <合流> 5 --admin'` は (f-3) で止まる。`bash <<'EOF'⏎(cd backend); …⏎EOF` は本文が外側の語に出るので (b-3) で止まる。

**直し方の方針**: 必須2と合わせて、下の「2件に共通の方針」のとおり。

### 必須2: 区切りの文字が無い括弧で、台本と `gh api` の合流が通る

**食い違い**: 設計 (b-3) の①は「`SEP_CHARS` の文字を1つ以上含む」括弧の語だけを止める。しかし gate.py は括弧だけの語（`(`・`)`・`<(`）も区切りと見ない（`gate.py:105-106`）。括弧の中と後ろが1つの区切りになり、次の2つの見落としが起きる。

- 最初の語の判定（`gate.py:169-173`）は `X=$` と `(` を飛ばし、括弧の**中**の `git`・`cat` を最初の語とみなす。READONLY なので、後ろの台本を数えない（`gate.py:26,339`）。
- 括弧の中が `cd` だけなら、後ろの命令ごと飛ばす（`gate.py:411-419`）。

**壊れる例**（全部 `ctx.checks=[]`、くっついた語も行の継ぎも無く、通る）:

| 番号 | 命令 |
|---|---|
| 1 | `SHA=$(git rev-parse HEAD) bash scripts/gh-pr-merge-safe.sh --merge` |
| 2 | `PR=$(cat .pr-number) bash scripts/gh-pr-merge-safe.sh --merge` |
| 3 | `GH_TOKEN=$(cat ~/.t) python3 scripts/dev/check-pr-merge-ready.py 5 release/x` |
| 4 | `cat <(bash scripts/gh-pr-merge-safe.sh --merge)`（`tail`・`diff` でも同じ） |
| 5 | `X=$(cd backend) gh api -X PUT repos/shingo-ops/salesanchor/pulls/5/merge` |

- 1〜3 は、環境の値を1つの命令にだけ渡す普通の書き方。shell が後ろの命令を実際に動かすことは、無害な命令に置き換えて確かめた（`X=$(git --version) bash -c 'echo ran'` は `ran` を出す）。
- 台本 `gh-pr-merge-safe.sh:98` → `check-pr-merge-ready.py:195-198` は、必須の確かめと GO は見るが、審査役の記録は見ずに合流を送る（5回目の指摘と同じ）。
- 値を引用符で囲んだ `SHA="$(git rev-parse HEAD)" bash scripts/…` は (c) で止まる。引用符の有無で結果が変わる。
- `bash -lc` の中に入れた形（`bash -lc 'SHA=$(git rev-parse HEAD) bash scripts/gh-pr-merge-safe.sh --merge'`）も通る。

### 2件に共通の方針

gate.py が読めない形を1つずつ足す直しは、4〜6回目と続けて別の形が残った。向きを逆にすることを勧める。

- 元の文字（引用符の中も含む）に合流の道の名前のどれか（`gh-pr-merge-safe`・`check-pr-merge-ready`・`pulls/…/merge` の道・gh と pr と merge の並び）が出る命令は、原則止める。
- 通すのは3つだけにする。(f-3) の固定の形、(f-2) のほかのリポジトリの単独の合流、区切りも括弧も `$(` も無い読むだけの命令（(e) の `aeon-release.sh` の例外と同じ決め方）。
- こうすると、括弧・入れ子・行の継ぎの読み方に頼らずに済み、(b-3) の「merge を含むだけで止める」範囲も狭められる（任意1・2が一緒に直る）。
- 誤って止まるのは、PR の題や commit の文にこれらの名前を書く場合。`--body-file`・`-F` で渡す案内で足りる。`git merge origin/main` を含む命令は、名前の並びに gh・pr が無ければ当たらない。`gh pr checkout 5 && git merge origin/main` を通すため、並びは今の (b-2) と同じく区切りをまたがずに数えること。引用符の中の文字も、同じ数え方で見ること。

今の形を残すなら、最低でも次の2つが要る。(b-2)・(b-3)・eval の止めを、`analyze` が開く入れ子の文の全部に掛けること。括弧の語がある命令で上の名前が出たら止めること。

どちらの場合も、上の12個を `test_role_gate.py` と K11 に足す。

## 3. 任意

1. **`2>&1` の付いた merge の命令が全部止まる（先に直すことを勧める）**: `>&` と `&>` は、`&`（`SEP_CHARS`）と `>` が混ざった1語になり、(b-3) の①に当たる。次が止まることを確かめた。
   - `git merge origin/main --no-edit 2>&1 | tail -5`（main の取り込みは `salesanchor-sol.md:13` の手順）
   - `gh pr view 5 --json mergeable 2>&1`、`grep -rn merge scripts 2>&1 | head`、`python3 -m pytest -q tests/test_merge.py 2>&1 | tail -5`
   - 役割を問わず全部の Codex に掛かる。しかも止めの文は「区切りの前後に空白を入れる」と案内するが、`2> &1` は文法の誤りになる（bash で確認）ので、案内どおりに直せない。
   - 設計が確かめた「誤って止めない10個」には `2>&1` の形が無い。出力の向け先の語（`>&`・`&>`・`<&`・`>|` など、括弧も改行も `;` も含まない語）を①から外し、上の4つを通る形の試験に足す。
2. **heredoc の本文で止まる**: (b-3)・(b-2) は本文を除かずに語に分けるため、`cat > a.md <<'EOF'` の本文に merge があると、行末の `)`（`merge (main)⏎`）で①に当たる。本文の `don't` は `tokenize` が ValueError になり、そのときの扱いが設計に書かれていない（(a) の「ほかの例外も止める」に従えば止まる）。gate.py 自身は本文を除いて読む（`gate.py:379-382`）。`grep -n ');' tests/test_merge.py` や、`git log --oneline \⏎ --merges` も止まる。本文の扱いと ValueError の扱いを1行ずつ決める。
3. **(f-2) は、旗の値に `--repo=` を入れると通る**: `<合流> 5 --admin --subject --repo=other/x`（`-t -Rother/x` も同じ）は、単独の命令で、gate.py は `repo` を `other/x` と読む（`flag_value`、`gate.py:198-207` は値の位置を見ない）。gh がこの語を題の値として読むなら、実際の合流先は今の場所の salesanchor になる。gh の読み方は本物を呼ばずには確かめていない。意図しないと書かない形なので任意とした。(f-2) も、行き先の旗の位置を決めた固定の形にすれば消える。
4. **文字で渡す道と、向け先を途中に挟む形が残る**: `watch -n 30 '<合流> 5 --admin'`・`trap '…' EXIT`・`env -S '…'`・`bash -c -- '…'`・`awk 'BEGIN{system("…")}'`・`git bisect run bash scripts/gh-pr-merge-safe.sh --merge`・`gh pr 2>/dev/null merge 5 --admin`・`bash -b scripts/gh-pr-merge-safe.sh --merge` はどれも通る。迂回の意図が要る形なので必須にはしていないが、§8 は「変数で組み立てる形」しか書いていない。共通の方針を採れば大半は止まる。採らないなら §8 に受け入れると書く。
5. **行番号のずれ**: (a) の一覧の `gate.py:348-354`（`gh api`）は 349-355 行、`gate.py:356-360`（curl）は 356-361 行、(c) の `338-360` は 338-361 行。§4-8 の `gate.py:457・476`（60秒の指定）は 455・474 行。(b) の「`kind` が `gh api`」は、実物では `gh api merge`（355行）。動きの説明は合っている。
6. **通る合流の書き方を起動指示に足す**: (f-3) は完全一致なので、正しい合流でも `2>&1 | tail` を付けると止まる。§4-5 の5に「後ろに何も付けない」と書くと、最初の本当の合流（K14）でつまずかない。

## 4. 5回目の7件の直しが足りているか

| 指摘 | 見立て |
|---|---|
| 必須1（くっついた区切り・行の継ぎ） | 挙げられた6つと相乗りの形は全部止まる。入れ子の中（今回の必須1）と、区切りの文字の無い括弧（必須2）が残る |
| 必須2（前の命令の `--repo`） | 足りる。4つとも (b-3) で止まる。1つ目の形は `bash -lc` の中に入れても (f-2) の単独の条件で止まる（ほかの3つの入れ子は試していない）。旗の値の形だけ残る（任意3） |
| 任意1（並びの数え方） | 足りる。`gh pr checkout 5 && git merge origin/main --no-edit` などは通る。ただし `2>&1` を付けると (b-3) で止まる（任意1） |
| 任意2（gate.py の点検） | 足りる。`install.sh:147` の2つの比べ方の両方に足すと書いてある |
| 任意3（行番号） | 指摘の3か所は直った。別のずれが残る（任意5） |
| 任意4（K11） | 足りる |
| 任意5（apply_patch で守る先） | 足りる |

設計の「止まる12個・通る10個」は、同じ結果を再現できた。

## 5. 設計が引く gate.py の行番号と動き

任意5の4か所のほかは、§4-7 が引く行（22・25・26・44・44-45・71-75・97-98・105-106・109-115・185・256-263・269-291・292-297・306-310・312-317・318・322-327・332-334・339・357-358・379-380・389-399・411-419・411-426・424・427-439・440-441・448-464・467-480・485-487・495・559-560・561-569）は、実物の中身と合う。

## 6. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示（`cxsa.zsh:30-33,121-134`）と起動の役割・モデル（152-155行）だけ |
| cxastrago | 壊れない。`astra:gpt-6-astra`（99・103行）は残る。3件の点検（223行）は `adapter.py` のパスを数えるので、role_gate を足しても3件のまま |
| install.sh --check | 壊れない。11 行＋5 行で 16 件。写す gate.py に `__HOME__`・`__…_MODEL__` の文字は無く、「印が残っている」の差分に誤って数えられない |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。落ちる見込みは `test_install_check.py:14` の件数だけで、設計が直す |
| Claude 側の review-gate | 壊れない。gate.py を変えず、`main` は 574 行の条件の中だけで動く。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL |
| 普段の merge の命令 | 起動と点検は壊れないが、`2>&1` 付きが止まるようになる（任意1） |

今ある Codex の見張り（`adapter.py`・`pre_tool_use_guard.py`）には合流を止める決まりが無く、必須の形を代わりに止めない。

## 7. 審査なしで合流できる、残る抜け道

- 必須1の7形、必須2の5形。
- 任意3の形（gh の読み方しだい）、任意4の形。
- §8 が受け入れ済みのもの（台本を書いて流す・変数で組み立てる・Bash と apply_patch 以外の道具）は除いた。

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4 | できる | 試験の結果で決まる |
| K5・K6 | できる | 「差分: 0件」と G1 の表示の有無 |
| K7・K8 | できる | 行数の前後と deny の有無 |
| K9・K10 | できる | grep の結果と失敗0件 |
| K11 | できる | ○×の決め方は明確。ただし今の場面では、必須1・2の抜けが残っていても○になる。`2>&1` の誤った止めも見つからない |
| K12 | できる | 理由の文の先頭と記録の1行で決まる |
| K13・K14 | できる | 記録の行のパス、番号、sha を読む |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計・5回目の審査・gate.py・ADR-1029・`tools/codex-cli/` の `install.sh`・`cxsa.zsh`・`adapter.py`・`pre_tool_use_guard.py`・README・hooks の2つ・`salesanchor-sol.md`・`salesanchor.rules`・`test_install_check.py`・`gh-pr-merge-safe.sh` の全文。
- 一部だけ読んだもの: recon（長い行は途中まで）、ADR-1003（2026-11-02 の追記の途中まで）、`cxastrago.zsh`（85行から）、`permit_bridge.py`・`claim_handover.py`（冒頭60行）、`check-pr-merge-ready.py`、`register-pr.sh`、`aeon-release.sh`、`AGENTS.md`（会話に読み込まれた作業場所の版）。
- gate.py を読み込み、`analyze` に合成の命令を約75個渡した結果（`ctx.checks` と Block）。(b-2)・(b-3)・(c)・(e) の eval・(f-2) の単独の条件は、設計の文を審査役が写した台本で見た。実装そのものではない。本物の gh は呼んでいない。
- 括弧の後ろ・入れ子・`<( )`・向け先を挟む形を shell が実際に動かすことは、`echo` に置き換えて確かめた。
- 流した試験（設計を入れる前のコード）: §6 の3つ。審査の作業場所は origin/main 起点だが、`tools/codex-cli`・`scripts/agent-hooks`・`AGENTS.md`・`check-process-artifacts.js` とその試験・ADR 2つは、対象の版と違いが無い。

**確かめていない**

- `test_review_gate.sh` と、`tools/codex-cli/tests` の `test_install_check.py` 以外の中身。流した結果だけを見た。
- gh が `--subject --repo=other/x` をどう読むか（任意3）。
- 必須の形を Mac のほかの見張り（`~/.claude/scripts/` の下）が偶然止めるか。リポジトリに無く読めない。
- Codex の実機の動き全部（信頼・`onFailure`・`timeout`・SubagentStop・命令の文字が見張りに届くときの形）。
- Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。見張りに止められた命令は無かった。
