判定: REVISE（必須 2件・任意 9件）

# 設計審査 3回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の f692137966c35e50c9cc843be6607206d118d6d3、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: `<合流>` は、gh・pr・merge の3語を空白でつないだ命令を指す。クラウドの見張りに当たるため、続けた形では書かない。`<sha>` は40桁の番号。

## 1. 結論

通す形を1つに絞る考え方、`--match-head-commit`、信頼の手順、K12 の直しは正しい。既存の起動・点検を壊す点も見つからなかった。

残る必須は、合流の見張りの**入口の見分け**の2件。どちらも「通す形の照合」へ進む前に素通りする。直しは §4-7 の 2 と試験の場面だけで済み、ほかの設計は変えなくてよい。

2件とも、Claude 側の見張り `scripts/agent-hooks/review-gate/gate.py` が既に止めている形で、試験の場面も `test_review_gate.sh` にある。設計 §6 の案B は記録の作り方の違いを理由に流用を退けているが、**合流の命令の見分け**は記録の作り方と関係がなく、手本にできる。

## 2. 必須

### 必須1: 「別のリポジトリなら通す」の例外で、salesanchor の合流が通る

**食い違い**: 設計 §4-7 の 2 (c) は、`--repo` か `-R` の値が `shingo-ops/salesanchor` 以外と明示された合流を、審査の記録を見ずに通す。しかし gh では、この文字と違う書き方でも salesanchor を指せる。G2（記録なしの合流は止まる）を満たさない。

**壊れる例**（どれも記録なしで通る）:

| 番号 | 命令 | gh が実際に見る先 |
|---|---|---|
| 1 | `<合流> 5 --repo github.com/shingo-ops/salesanchor --admin` | shingo-ops/salesanchor |
| 2 | `<合流> 5 --repo https://github.com/shingo-ops/salesanchor --squash` | shingo-ops/salesanchor |
| 3 | `<合流> 5 --repo Shingo-Ops/SalesAnchor --squash` | Shingo-Ops/SalesAnchor（GitHub は大文字小文字を区別しない） |
| 4 | `<合流> 5 --repo other/x --repo shingo-ops/salesanchor` | shingo-ops/salesanchor（後ろが勝つ） |
| 5 | `<合流> https://github.com/shingo-ops/salesanchor/pull/5 --repo other/x` | shingo-ops/salesanchor（URL が勝つ） |

1 は迂回の意図が無くても出る。このリポジトリの台本自身が同じ書き方を使っている（`scripts/dev/check-pr-merge-ready.py:16` の `GH_REPO`、`scripts/check-process-artifacts.js:40` の `TARGET_GH_REPO`）。

「実際に見る先」は、gh 2.89.0 の `pr view` に同じ引数を渡し、通信の出口をふさいで、送ろうとした問い合わせの owner と repo を読んで確かめた。合流の命令そのものは流していない。設計の (a)〜(e) を写した判定に5つを当てると、全部「別のリポジトリ」として通った。

**直し方**: 例外で通すのは、次の全部を満たすときだけにする。1つでも欠ければ止める。

- `--repo`・`--repo=`・`-R`・`-R` に値を続けた形を全部数えて、ちょうど1つ。
- 値が `持ち主/名前` の2つの部分だけ（`github.com/` や `https://` が付けば止める）。小文字にそろえて比べ、`shingo-ops/salesanchor` と違う。
- PR の指定が数字だけ（URL は止める）。

手本は `gate.py:323-335`（重ね書きと URL の食い違いを止める）、場面は `test_review_gate.sh:294,302`。上の1〜5を `test_role_gate.py` と K11 に足す。

### 必須2: 既にある合流用の台本・入れ子の shell・全パスの gh が、合流の疑いに入らない

**食い違い**: 設計 §4-7 の 2 (b) は、語の中に `gh` と `merge` がそのままあるときだけ合流の疑いとする。次の形は語が一致しないので (c)(d) へ進まず、(e) にも当たらずに通る。

**壊れる例**:

1. **既にある合流用の台本**。どれも、審査の記録を見ずに合流を送る。
   - `bash scripts/gh-pr-merge-safe.sh --merge`（`:98` で次の台本を呼ぶ）
   - `python3 scripts/dev/check-pr-merge-ready.py 5 release/x`（`:195-198` で合流を送る。見るのは必須の確かめ・HEAD・GO 記録など）
   - `bash scripts/aeon-release.sh 5`（`:97` で1つ目を呼ぶ）

   設計 §8 が受け入れたのは「台本を**書いてから**流す道」で、これは違う。main にある正規の道で、`scripts/register-pr.sh:80` が PR 登録のあとの次の手順として1つ目の台本を案内する。Codex が案内に従うだけで見張りを抜ける。
2. **入れ子の shell**: `bash -c '<合流> 5 --squash'`、`bash -lc "…"`、`eval '…'`。引用符の中は1つの語になる（`eval` は ADR-1029 `:34` が Claude 側の受け入れるリスクに挙げている。`bash -c` は Claude 側でも止めている。`test_review_gate.sh:106`）。`bash -c 'gh api -X PUT repos/shingo-ops/salesanchor/pulls/5/merge'` も、`api` が語にならないので (e) を抜ける。
3. **全パスの gh**: `/opt/homebrew/bin/` を付けた gh。語が `gh` と一致しない。2回目の審査は「先頭の語の**名前**が gh」と書いたが、設計で落ちている。
4. **語の分け方の指定もれ**: (a) の `shlex.shlex(punctuation_chars=True)` を書いてあるとおりに使うと、`#` の後ろを捨てる。`echo a#b; <合流> 5` は `echo`・`a` の2語になり通る（shell では語の途中の `#` は注釈ではない）。引用符も外れず、`"gh"` は `gh` と一致しない。手本に挙げた `adapter.py:559-561` と `pre_tool_use_guard.py:288-290` は、どちらも `posix=True` と `commenters = ""` を付けている。

2〜4は、設計の判定を写した台本と Python の shlex で確かめた。1は命令の文字と台本の中身から言える（流してはいない）。

**直し方**:

- (a) に `posix=True`・`commenters=""`・改行を区切りとして残すこと（`pre_tool_use_guard.py:289` の `whitespace`）を明記する。今の (a) の「改行も同じに扱われる」は、(b) の「改行があれば止める」と食い違う。
- (b) の `gh` は、パスを除いた名前で比べる（`gate.py:97-98,185`）。
- `gh-pr-merge-safe.sh`・`check-pr-merge-ready.py`・`aeon-release.sh` を**実行する**命令は止める。読むだけ（`grep`・`git diff` など）は通す（`gate.py:338-348`、場面は `test_review_gate.sh:223-226`）。設計担当の合流の道は §4-5 の5の1つだけなので、止めて困る正規の道は無い。
- `bash`・`sh`・`zsh` の `-c` は、中の文字を同じ判定に再び通すか、`merge` を含めば止める（`gate.py:269-291`）。`eval` も同じ扱いにするのが簡単だが、受け入れるなら設計 §8 に書く。
- 上の1〜4を `test_role_gate.py` と K11 に足す。

## 3. 任意

1. **CI の確かめ**: ADR-1029 の What 7（`:22`）は、salesanchor の合流を、必須でない確かめも含めて全部が pass か skipping のときだけ通す。role_gate はこれを見ないので、Codex の道だけ基準が低くなる。同 `:29` は「道によって基準が違う状態をなくす」と書く。(d) に `gh pr checks` を足すか、足さない理由を書く。
2. **ADR-1029 が設計に無い**: 設計の「対象 ADR」と recon §2 に出てこない。recon の検索語（codex・cxsa・astra）では当たらないため。参照に足し、`test_review_gate.sh` の合流の場面を `test_role_gate.py` へ写す元にする。
3. **普段の命令の誤止め**: `git merge origin/main --no-edit && gh pr create …` は `gh` と `merge` の両方があるので (b) で止まる。`gh api repos/shingo-ops/salesanchor/pulls/5 --jq .merged`（合流済みかを読むだけ）は (e) で止まる。`gh` と `merge` を含む本文を heredoc で書く命令も止まる。安全側だが、main の取り込みは `salesanchor-sol.md:13` の手順なので、区切りごとに見分けるか、分けて流すよう係の指示に書く。
4. **見張りの登録を外す道**: 止める語に `.codex/hooks.json` が無い。`bash tools/codex-cli/install.sh --restore <古い退避>` でも、role_gate の無い `hooks.json` に戻る（`install.sh:108-128`）。次の cxsa の起動は §4-3 の3件の点検で止まるが、cxsa 以外の Codex は止まらない。語と、apply_patch で止める先に足す。
5. **K12 の後半の見分け**: `tools/` への apply_patch は、adapter などほかの見張りでも止まりうる。merge-gate.jsonl には書かれないので、「止めた理由の文が role_gate のもの」を○の条件に足す。
6. **通る側の実機の確かめが無い**: K3 は合成の試験だけ。見張りの中の `gh pr view` が Mac の Codex から GitHub に届くかは未確認。届かなければ全部止まる（安全側）が、KGI は満たせない。最初の実際の合流で「通した」行を1つ見る条件を足す。
7. **models.env を確かめる位置**: 設計は「退避（155行）より前」と書くが、`install.sh:154` で退避フォルダを作る。「何も書かずに exit 2」にするには154行より前に置く。
8. **K10 の場面**: 新しい名義が通る1件に加えて、例外の PR（構造を消す migration など）では新しい名義が落ちる1件も足す。§4-9 の「委任を含むので本人扱いにならない」を試験で固定できる。
9. **`CXSA_ROLE` の渡し方**: `CXSA_ROLE="$go_role" command "$go_codex_bin" …` の形はクラウドに zsh が無く、流して確かめていない。K12 の `role` が `lead` かどうかで分かるので、設計はこのままでよい。

## 4. 2回目の指摘の直しが足りているか

| 指摘 | 見立て |
|---|---|
| 必須1（合流の見分け） | 挙げた1〜5は全部止まる（写した判定で確認）。ただし入口の見分けに別の抜けが残る（今回の必須1・2） |
| 必須2（信頼と K12） | 足りる。信頼の手順が反映の手順と README に入り、K12 は cxsa からの実機の1回で、信頼・登録・環境の値を一度に見られる |
| 任意1・2 | 足りる。会話の記録の置き場所は K13 で確かめる |
| 任意3 | 意図は合うが、例外の条件が広すぎる（今回の必須1） |
| 任意4 | 足りる。`onFailure` を 0.178.0 が受け付けるかは未確認で、K12 で分かると設計に書いてある |
| 任意5〜8 | 足りる |
| 任意9 | 足りる。位置だけ1行ずれている（今回の任意7） |
| 任意10・11 | 足りる。`AGENTS.md` は46行で、上限80行（`frontend/scripts/check-claude-size.js`）に余裕がある |

## 5. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。変わるのは表示（`cxsa.zsh:30-33,121-134`）と起動の役割・モデル（`:152-155`）だけ |
| cxastrago | 壊れない。既定の `astra:gpt-6-astra`（`cxastrago.zsh:99,103`）は残る。adapter の3件の点検（`:213-228`）は `adapter.py` のパスを数えるので、role_gate を足しても3件のまま |
| install.sh --check | 壊れない。表は11行（`install.sh:32-42`）に4行足して15行。models.env は表に入らないので件数に影響しない |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。落ちるのは `test_install_check.py:14` の件数だけの見込みで、設計が直す。`test_install_keeps_current_permission_of_destination`（`:18-32`）は埋め込みの Python だけを取り出して流すため、models.env はその Python の中で読む必要がある。外の shell から環境の値で渡す作りだと落ちる |
| GO 点検 | 壊れない。`check-process-artifacts.js:1276` は一覧のどれかを含めば通す。新しい名義は `:47` の語「委任」に当たり、例外の PR では `:1279` で落ちる。今の試験は 326 PASS / 0 FAIL |

## 6. 審査なしで合流できる、残る抜け道

- 今回の必須1の5形と必須2の4形。直せば止まる。
- 任意4の、見張りの登録を外してから cxsa 以外の Codex で流す道。
- 台本を新しく書いて流す道、変数で命令を組み立てる難読化。前者は設計 §8 が受け入れ済み。後者は ADR-1029 `:34` が Claude 側で受け入れているが、設計 §8 には無いので1行足すとよい。
- Bash と apply_patch 以外の道具で合流する道。Mac の Codex にそうした道具があるかは未確認。

## 7. 受入条件 K1〜K13 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1〜K4 | できる | 試験の結果で決まる |
| K5・K6 | できる | 「差分: 0件」と、G1 に書いた表示の有無 |
| K7・K8 | できる | 行数の前後と、deny の有無 |
| K9・K10 | できる | grep の結果と、失敗0件 |
| K11 | できる | ただし場面が足りない。今のままでは、必須1・2の抜けが残っていても○になる |
| K12 | できる | 前半は merge-gate.jsonl の1行で決まる。後半は任意5を足すと確か |
| K13 | できる | 記録の行のパスを読む |

## 8. 確かめた範囲と、確かめていない範囲

**確かめた**

- 設計・recon・2回目の審査の全文。
- `tools/codex-cli/` の全ファイル。origin/main（daf53f503）との間で、このフォルダ・`check-process-artifacts.js`・`scripts/tests`・`AGENTS.md` に違いが無いこと。
- `ADR-1003` の全文、`ADR-1029` の本文、`check-process-artifacts.js` の30〜62行と1225〜1300行。
- `scripts/agent-hooks/review-gate/gate.py` の1〜480行、合流用の台本2つの全文、`aeon-release.sh` の1〜30行と85〜100行。
- 流した試験（設計を入れる前の今のコード）: `python3 -m pytest -q tools/codex-cli/tests` は 90 passed, 1 skipped。`node scripts/tests/test-process-artifacts.js` は 326 PASS / 0 FAIL。
- 設計 §4-7 の 2 (a)〜(e) を写した判定の台本に20場面を当てた結果。写しは審査役が書いたもので、実装そのものではない。
- gh 2.89.0 が見る先のリポジトリ（必須1の表）。

**確かめていない**

- Codex の実機の動き全部（信頼・`onFailure`・`timeout`・SubagentStop の届き方・係の箱・free 契約での `spawn_agent`）。設計が引く openai/codex の元のコードは、設計の引用をそのまま受けた。
- Mac の `~/.codex`・`~/.claude/scripts` の中身と、zsh での起動。
- GitHub の設定（自動の合流の可否、main の保護の中身）。
- 作業前の点検 `scripts/dev/executor-preflight.sh` は、クラウドに shingo-cc の gh の認証が無いため × だった。審査だけの作業なので続けた。
- 本番には接続していない。
