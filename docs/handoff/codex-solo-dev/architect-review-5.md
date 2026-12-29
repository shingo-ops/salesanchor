判定: REVISE（必須 2件・任意 5件）

# 設計審査 5回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の e94f622e648ce510a761eb5187eb0256331f78d5、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `<合流>` は、gh・pr・merge の3語を空白でつないだ命令を指す。`⏎` は改行。行番号は対象の版のもの。

## 1. 結論

4回目の4件は、挙げられた形そのものは全部止まる。既存の起動・点検・試験を壊す点は見つからなかった。

残る必須は2件。根は同じで、gate.py が `);` や `)⏎` を区切りと見ない（`gate.py:105-106,110`）ことの影響が、第5版の直しより広い。

- 必須1: `<合流>` 以外の合流（`gh api`・合流用の台本）が、見落としの網にも当たらず通る。
- 必須2: 別の命令の `--repo` を合流の行き先と取り違え、(f-2) で審査なしに通る。

直しは §4-7 の 2 の (b-2)・(f-2) と、試験・K11 の場面だけで済む。

## 2. 必須

### 必須1: `gh api` の合流と合流用の台本が、gate.py にも (b-2) の網にも見つからない

**食い違い**: 設計 (c) は `<合流>` 以外の合流を全部止めると書くが、止まるのは gate.py が `ctx.checks` に入れたときだけ。(b-2) の網が見るのは、`gh`…`pr`…`merge` の並び・graphql の2つの名前・`graphql`/`api.github.com` だけで、`gh api` の REST の道と台本の名前は入っていない。gate.py が見落とすと、どちらにも当たらず通る。

**壊れる例**（gate.py を読み込んで流した結果。全部 `ctx.checks=[]`、Block なし、網の当たり 0）:

| 番号 | 命令 | 見落とす理由 |
|---|---|---|
| 1 | `(cd backend); bash scripts/gh-pr-merge-safe.sh --merge` | `);` が1語になり、`cd` の区切りごと飛ばす（`gate.py:411-419`） |
| 2 | `(cd backend)⏎gh api -X PUT repos/shingo-ops/salesanchor/pulls/5/merge` | 同じ（`)⏎` も1語） |
| 3 | `SHA=$(git rev-parse HEAD)⏎bash scripts/gh-pr-merge-safe.sh --merge` | 1つの区切りになり、最初の語が `git` なので READONLY の扱い（`gate.py:26,339`） |
| 4 | `PR=$(cat .pr-number); bash scripts/gh-pr-merge-safe.sh --merge` | 同じ（最初の語が `cat`） |
| 5 | `V=$(git log -1 --format=%H); python3 scripts/dev/check-pr-merge-ready.py 5 release/x` | 同じ |
| 6 | `gh api -X PUT \⏎  repos/shingo-ops/salesanchor/pulls/5/merge` | 行の継ぎ（`\` と改行）の改行が区切りの語になり、`gh api` と道の文字が別の区切りに分かれる（`gate.py:105-106,350-352`） |

- 比べた素の形（1行で、括弧も継ぎも無い）は3種とも (c) で止まる。
- 3・4・6 は、迂回の意図が無くても普通に書く形。§8 が受け入れた「台本を書いてから流す」「変数で命令を組み立てる」のどちらでもない。
- 台本 `scripts/gh-pr-merge-safe.sh:98` → `scripts/dev/check-pr-merge-ready.py:195-198` は、審査役の記録を見ずに合流を送る。`scripts/register-pr.sh:80` が次の手順として案内する道でもある。
- ほかのリポジトリの合流に相乗りする形も残る。`<合流> 5 --repo other/x --squash; (cd b); bash scripts/gh-pr-merge-safe.sh --merge` は、並び1回・`ctx.checks` 1件で数が合い、(f-2) へ進む。後ろの台本は誰も見ない。

**直し方の方針**:

- (b-2) の網を、gate.py が見つける合流の種類の全部（`<合流>`・台本2つの実行・`gh api` の merge の道・curl）に広げ、種類ごとに `ctx.checks` の件数と比べる。
- または、`merge` を含む命令のうち gate.py の区切り方で読めない形（括弧と区切りがくっついた語、行の継ぎ）を、中身を問わず止める。こちらの方が数え漏れが出にくい。
- 台本を読むだけの命令（`cat`・`grep`・`git diff`）は通すこと。上の1〜6と相乗りの形を `test_role_gate.py` と K11 に足す。

### 必須2: 別の命令の `--repo` を合流の行き先と取り違え、(f-2) で通る

**食い違い**: 設計 (f-2) は、`c["repo"]` が空でなければ、命令に行き先がはっきり書いてあるとみなす。しかし `gate.py:318` は区切りの中の**全部の語**から最初の `--repo`/`-R` を拾う。`);` や `)⏎` で2つの命令が1つの区切りになると、前の命令の `--repo` が合流の行き先として入る。

**壊れる例**（どれも `ctx.checks` は1件で `repo` が `other/x`、並びも1回。(b-2)・(c) に当たらず (f) へ進む）:

| 番号 | 命令 |
|---|---|
| 1 | `S=$(gh pr view 3 --repo other/x --json state --jq .state); <合流> 5 --admin` |
| 2 | `S=$(gh pr view 3 --repo other/x --json state)⏎<合流> 5 --admin` |
| 3 | `(gh pr view 3 --repo other/x --json state); <合流> 5 --admin` |
| 4 | `S=$(gh run list -R other/x --limit 1); <合流> 5 --admin` |

salesanchor の作業場所で流すと、(f-1) は `other/x` の5番を尋ねる。その番号の PR が `other/x` にあれば、答えは `other/x` なので (f-2) が「対象外」として通す。実際に合流するのは salesanchor の5番で、審査の記録も確かめ（CI）も見ない。`--admin` も通る。`other/x` に同じ番号が無ければ、読めないので止まる。

4回目の必須1（作業場所の取り違え）の直しは、`repo` が空のときだけ効くので、この形には届かない。

**直し方の方針**: (f-2) で対象外にするのは、命令の全体が `<合流>` 1つだけのとき（区切り・括弧・`$(`・バッククォート・行の継ぎが無い）に限る。それ以外は止めて、合流だけを単独で流すよう案内する。必須1の相乗りの形もこれで止まる。上の4つを試験と K11 に足す。

## 3. 任意

1. **網が正規の作業を誤って止める**: 並びの数え方が区切りや引用符を見ないため、次が止まる（数え方を写した台本で確認）。どれも言い換えれば流せるので任意とした。設計の「誤って止めない形」の説明と試験に足りない。
   - `gh pr checkout 5 && git merge origin/main --no-edit`、`gh pr diff 5; git merge origin/main --no-edit`（main の取り込みは `salesanchor-sol.md:13` の手順）
   - `gh pr create --draft --title "merge guard" …`、`gh pr edit 5 --title 'fix: merge gate'`（題に merge の語がある PR が作れない）
   - `gh pr view 5 && <合流> 5 --repo other/x --squash`（1つの合流を2回と数える）
   - 読むだけの `gh api graphql` で `mergeStateStatus` を見る命令、`curl …api.github.com… | jq .merged_at`
2. **入れる前の点検が gate.py を見ない**: `install.sh:146-150` が origin/main と比べるのは `tools/codex-cli/` だけ。表に足す `../../scripts/agent-hooks/review-gate/gate.py` は範囲の外なので、手元で変わった gate.py がそのまま Codex の見張りに入り、`--check` も差分0件になる。README の「origin/main と同じ中身のときだけ入れる」も崩れる。点検の範囲に gate.py を足す。
3. **行番号のずれ**: §4-7 の 2 (a) の `gate.py:566-570`（main の呼び方）は実物では 561-569 行、`gate.py:566-567`（当たらなければ通す）は 559-560 行。§4-2 の `BACKUP_DIR=` は 152 行でなく 153 行（152 行は注釈）。動きの説明は合っている。
4. **K11 の文が第5版に追いついていない**: K11 の一覧に §15 の形（`(cd …); <合流>`、`cd` のあとの合流、`&&` のあとの aeon-release.sh）が無く、通す形も「4つ」のまま。§4-11 には足してあるので、K11 からも指す。
5. **apply_patch で守る先**: (e) は `.codex/hooks.json` を含む Bash を止めるが、§4-7 の 3 が全部の Codex に止めるのは `~/.codex/salesanchor/` の下だけ。`~/.codex/hooks.json` と `~/.codex/agents/reviewer.toml`（審査役の決まり）も足すとそろう。salesanchor の作業場所からは `adapter.py` の `validate_patch_boundaries` が既に止めるので、効くのはほかの場所で動く Codex だけ。

## 4. 4回目の4件の直しが足りているか

| 指摘 | 見立て |
|---|---|
| 必須1（入力の cwd で尋ねる） | 挙げた形は止まる。`cd /tmp && <合流> 5 --admin` は `wd` が `/tmp`・`repo` が空で、(f-3) へ進んで止まる。ただし `repo` の取り違えが別に残る（今回の必須2） |
| 必須2（括弧の後ろ） | `<合流>` は止まる（並び1・checks 0）。`gh api` と台本は止まらない（今回の必須1） |
| 必須3（graphql） | 足りる。`gh api graphql` も curl も、2つの名前と `graphql`/`api.github.com` で止まる |
| 必須4（aeon-release.sh の例外） | 足りる。`&&`・改行・`<( )` の中はどれも例外に入らず、`cat scripts/aeon-release.sh` は通る |

数え方そのものは、`<合流>` については漏れを見つけられなかった。`<合流>` の途中で行を継ぐ形も、並びが1回・checks が0件で止まる。`ctx.checks` が2件以上なら (c) で止まるので、入れ子で件数が増えて漏れが隠れることも無い。

## 5. 設計が引く gate.py の行番号と動き

任意3の2か所のほかは、§4-7 が引く行（22・25・26・44-45・71-75・97-98・105-106・109-115・185・256-263・269-291・292-297・306-310・312-317・322-327・332-334・338-360・379-380・411-426・427-439・440-441・448-464・467-480・485-487・495）は、実物の中身と合う。

## 6. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示（`cxsa.zsh:30-33,121-134`）と起動の役割・モデル（152-155行）だけ。`sol` の空のモデルを渡すのもここだけ |
| cxastrago | 壊れない。既定の `astra:gpt-6-astra`（99・103行）は残る。adapter の3件の点検（223行）は `adapter.py` のパスを数えるので、role_gate を足しても3件のまま |
| install.sh --check | 壊れない。表は 11 行に 5 行足して 16 行で、設計の「差分: 16件」と合う。`SRC / "../../…"` の書き方で gate.py に届く |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。落ちるのは `test_install_check.py:14` の件数だけの見込みで、設計が直す |
| Claude 側の review-gate | 壊れない。gate.py を変えず、`main` は 574 行の条件の中だけで動く。`test_review_gate.sh` は PASS 162 / FAIL 0 |
| GO 点検 | 今の試験は 326 PASS / 0 FAIL。新しい名義は 47 行の「委任」に当たり、例外の PR では本人扱いにならない |

## 7. 審査なしで合流できる、残る抜け道

- 今回の必須1の6形と相乗りの形、必須2の4形。
- §8 が受け入れ済みのもの（台本を書いて流す・変数で組み立てる・Bash と apply_patch 以外の道具）は除いた。語の途中に `\` や引用符を挟む難読化も、ADR-1029 が受け入れたリスクと同じ種類として数えていない。

## 8. 受入条件 K1〜K14 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4 | できる | 試験の結果で決まる |
| K5・K6 | できる | 「差分: 0件」と G1 の表示の有無 |
| K7・K8 | できる | 行数の前後と deny の有無 |
| K9・K10 | できる | grep の結果と失敗0件 |
| K11 | できる | ただし場面が足りない。今のままでは必須1・2の抜けが残っていても○になる |
| K12 | できる | 理由の文の先頭と記録の1行で決まる |
| K13・K14 | できる | 記録の行のパス、番号、sha を読む |

## 9. 確かめた範囲と、確かめていない範囲

**確かめた**

- 読んだもの: 設計・recon・3回目の審査・`tools/codex-cli/` の台本と見張り・gate.py・ADR-1003・ADR-1029 の全文。`tools/codex-cli/tests` は `conftest.py` と `test_install_check.py`、`test_review_gate.sh` は合流の場面の部分。
- gate.py を読み込み、`analyze` に合成の命令約50個を渡した結果（`ctx.checks` と Block）。本物の gh は呼んでいない。
- (b-2) と (e) の判定は、設計の文を審査役が写した台本で見た。実装そのものではない。
- 流した試験（設計を入れる前のコード）: §6 の3つ。審査の作業場所は origin/main 起点だが、`tools/codex-cli`・`review-gate`・`AGENTS.md`・`check-process-artifacts.js` は対象の版と違いが無い。

**確かめていない**

- (f-2) が最後に通すところ。gh を呼ばないため、`other/x` に同じ番号の PR があるときの答えは gate.py の `gh_view`（448-464行）を読んで判断した。
- 必須の形を Mac のほかの見張り（`~/.claude/scripts/gh-scope-guard.sh` など）が偶然止めるか。リポジトリに無く読めない。`cd $(…)` で始まる命令は `adapter.py:251-254` が止めるため、例から外した。
- Codex の実機の動き全部（信頼・`onFailure`・`timeout`・SubagentStop・動いている shell への追加の入力が見張りを通るか）。設計の引用をそのまま受けた。
- Mac の zsh での起動、GitHub の設定、`.github/workflows/` の中身（指示により読んでいない）。
- 本番には接続していない。見張りに止められた命令は無かった。
