# 実装カード 便A: 合流の見張り role_gate.py と、その試験を作る

**本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。**

- 設計: `docs/handoff/codex-solo-dev/design.md` 第16版（§4-7 が正本。審査15回目 APPROVE：`docs/handoff/codex-solo-dev/architect-review-15.md`、枝 `release/codex-solo-dev-review15`）
- 調査: `docs/handoff/codex-solo-dev/recon.md`
- ブランチ: `release/codex-solo-dev-design`（設計の書類の commit が既に載っている。PR はまだ無い）
- 区分: 開発の道具（`tools/codex-cli/`）だけ。製品コード・DB・本番は触らない
- PO 承認: 2026-12-29「1」（第7版の向きで書き、審査を通して合流まで完走する）と、同日の依頼「PRマージ、デプロイまで完走させてくれ」
- 便B（起動の台本・入れ先・名義の点検・PR）は別のカード。この便では PR を作らない

## カード発行前の点検（design-partner.md §5.5）

| 番号 | 点検 | 結果 |
|---|---|---|
| 1 | 記号を含む文字列はバッククォートで囲んだ | ○ |
| 2 | PR は作らない便なので下書きの指定は無い（便Bで ready と書く） | ○ |
| 3 | 報告の宛先: 完了報告の本文に生出力を全文含める | ○ |
| 4 | 1便1目的（見張りと試験だけ） | ○ |
| 5 | 既存の枝の起点: new-worktree.sh で作り、origin の枝を取り込む（覚え書き cloud_card_new_worktree が §5.5 の5より新しい） | ○ |
| 6 | 書式は実例で示した（手順の命令をそのまま書いた） | ○ |
| 7 | 合格基準を出力の文・数・削除が無いことまで書いた | ○ |
| 8 | 数で止める所に名前を出す手順を対で置いた（食い違いの名前を出す） | ○ |
| 9 | 出力に上限を付けた（`tail -40` など） | ○ |
| 10 | 報告の3点を書いた（§6） | ○ |
| 11 | 期待値は実測から引いた（台本の結果 `expected_out.txt`） | ○ |
| 12 | 停止は不可逆な操作だけ。数の食い違いは記録して続ける | ○ |
| 13 | sleep させない・Write/Edit で書く・止められたら言い換えない | ○ |

## 0. 守ること

- 最初の返事の1行目に「受領確認: 便A role_gate」と書く。
- 1手順1命令。出力は `| tail -40` などで上限を付ける。sleep で待たない。
- ファイルの作成と編集は Write/Edit の道具で行う。Bash のヒアドキュメントで書かない。
- Mac は使わない。試験はこのクラウドの中で流す。
- **大事**: このクラウドには、Bash の命令の文字に GitHub の合流の命令（語 gh と語 pr と語 merge を空白でつないだ物）を含むと止める見張りがある。Bash の命令・grep の語・echo・commit の `-m` に、その3語をつないだ文字を入れない。試験のファイルの中に書くのはよい（Write で書く）。grep するなら語は `merge` だけにする。
- commit の文は Write でファイルに書いて `git commit -F <ファイル>` で渡す。末尾に `Co-Authored-By: Claude Sonnet <noreply@anthropic.com>` を付ける。
- 見張りや自動の判定に止められたら、言い換えて流し直さない。止まった手順の番号・最後の命令・理由の原文を報告して終える。
- してはいけないこと: PR を作る・合流する・GO 記録を書く・本番に接続する・`.github/workflows/` を変える・`scripts/agent-hooks/review-gate/gate.py` を変える・下の「触るファイル」の外を変える。

## 1. 作業場所

0. 最初に `./scripts/dev/executor-preflight.sh 2>&1 | tail -15` を単独で流し、生出力を報告に貼る。クラウドでは [1/3] network と [2/3] gh auth の FAIL は起こるものとして先へ進む（`docs/handoff/status-ssot-contact-company/card-bin5.md:17`・`docs/handoff/auth-refresh-idle-7d/card.md:10` と同じ扱い）。[3/3] と [4/4] が OK でなければ `BLOCKED:`。この便は gh を使わず、git の fetch と push だけを使う。new-worktree.sh が作る `.claude-pipeline/active-work.d/` の未追跡の1件は commit しない（Stop の促しが出ても commit しない）。
1. リポジトリの最上位で `git fetch origin`
2. `bash scripts/new-worktree.sh release/codex-solo-dev-design`（`--claude` は付けない）
3. 出た場所へ `cd`
4. `git merge --no-edit origin/release/codex-solo-dev-design`（ぶつかったら止めて `BLOCKED: merge conflict`）
5. `git log --oneline -3 | tail -3` を報告に貼る
6. new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を新しく作らない。

## 2. 先に確かめる実物（違えば `BLOCKED:`。行番号だけの違いは続けてよい）

| ファイル | 今の中身 |
|---|---|
| `docs/handoff/codex-solo-dev/design.md` | 7行目付近に「第16版」の文がある。`### 4-7.` の見出しがある |
| `docs/handoff/codex-solo-dev/sim/role_gate_sim.py.txt` | 在る。`SIMDIR` と `GATE = os.path.join(SIMDIR, ...` の行がある |
| `scripts/agent-hooks/review-gate/gate.py` | `def tokenize`・`def analyze`・`class Ctx`・`def gh_view`・`def gh_checks`・`def strip_heredocs`・`SHELLS`・`HEREDOC_RE`・`class Block` がある |
| `tools/codex-cli/adapter.py` | `permissionDecision` を返す所がある（78〜86行付近） |
| `tools/codex-cli/role_gate.py` | まだ無い |

6. `python3 -I docs/handoff/codex-solo-dev/sim/role_gate_sim.py.txt > /tmp/sim_out.txt 2>&1` を流し、`cmp /tmp/sim_out.txt docs/handoff/codex-solo-dev/sim/expected_out.txt && echo SAME` の出力を報告に貼る（SAME でなければ `tail -5 /tmp/sim_out.txt` も貼り、続ける）。

## 3. 読むもの（全部読んでから書く）

- `design.md` の §4-7（`### 4-7.` から `### 4-8.` の前まで）全部。ここが role_gate.py の作りの正本。
- `design.md` の §7 の K2〜K4・K8・K11 と §8。
- `design.md` の §4-11 の `test_role_gate.py` の項（全部）。
- `docs/handoff/codex-solo-dev/sim/role_gate_sim.py.txt`（§4-7 の 2 の名前の網を写した見本）と `cases13.txt`〜`cases16.txt`。
- `tools/codex-cli/adapter.py`・`tools/codex-cli/tests/conftest.py`・`scripts/agent-hooks/review-gate/test_review_gate.sh`（試験の形の手本）。

## 4. 触るファイル（2つだけ）

### (1) `tools/codex-cli/role_gate.py`（新規）

- §4-7 の 1〜4 のとおりに作る（SubagentStop の記録・PreToolUse Bash の止め・apply_patch の書き込みの制限・記録のファイル）。
- gate.py は `importlib.util.spec_from_file_location` で、自分と同じフォルダの `review_gate_detect.py` を読む（§4-7 の 2）。試験ではリポジトリの `scripts/agent-hooks/review-gate/gate.py` を同じ名前で読ませられるように、読む場所を引数か環境の値で差し替えられるようにする（§4-7 に書いた名前があればそれを使う）。
- `--state-dir` の引数で記録のフォルダを受ける（§4-8 の登録の命令の形）。
- 名前の網（§4-7 の 2 の (a)〜(h)）は、見本の台本の判定と同じにする。台本と §4-7 の文が食い違うと思ったら、作らずに `NEEDS_DECISION: <§の番号と食い違いの中身>` で止める。
- 頭に、何をする台本かの説明を日本語で数行書く。

### (2) `tools/codex-cli/tests/test_role_gate.py`（新規）

- §4-11 の `test_role_gate.py` の項に書いた場面を全部試験にする。
- 止まる・通るの形の一覧は、見本の台本の `stop`・`passes` の一覧（cases ファイルを含む）をそのまま入力にする。同じ文字の形は1件にまとめる。
- 本物の gh を呼ばない（偽の gh を `PATH` の前に置く。手本は test_review_gate.sh）。
- 題（試験の関数の名前）は英語。

## 5. 確かめ（記録して続ける。止めるのは手順6だけ）

1. `python3 -m pytest -q tools/codex-cli/tests 2>&1 | tail -40` の生出力を報告に貼る。
2. 止まるはずの形と通るはずの形の数を、試験の中で数えて出す（`pytest -q -k role_gate -rA 2>&1 | grep -c PASSED` などでよい）。期待は止まる 280・通る 121（同じ文字を1つに数えた数）。違えば、違う形の名前を全部出す。
3. `bash scripts/agent-hooks/review-gate/test_review_gate.sh 2>&1 | tail -3`。期待は `PASS 162 / FAIL 0`（Claude 側の見張りが壊れていないこと）。
4. `git diff origin/main --stat | tail -15` と `git diff origin/main --numstat -- tools scripts | awk '$2>0'`（削除の行がある物の一覧。期待は空）。
5. `git status --short` が上の2ファイルだけ（とこの便で増えた試験の付属の物）であること。

## 6. commit と push

1. `git add tools/codex-cli/role_gate.py tools/codex-cli/tests/test_role_gate.py`
2. commit の文を Write で `/tmp/commit_a.txt` に書く。題は `feat(codex-cli): add role_gate hook and its tests (card A)`。本文に §5 の数を書く。
3. `git commit -F /tmp/commit_a.txt`
4. `git push -u origin release/codex-solo-dev-design`（止められたら止めて報告）
5. `git ls-remote origin release/codex-solo-dev-design` と `git rev-parse HEAD` を貼り、番号が合うことを見る。

## 7. 報告の形（完了報告の本文に全部含める）

1. 冒頭に「本報告はカード 便A role_gate の実行結果である」。
2. §1 の5・§2 の6・§5 の1〜5・§6 の5 の生出力。
3. 止まったときは「止まった手順の番号／最後に流した命令／止まった理由の原文」。
4. 最後の行は `DONE` か `BLOCKED: <理由>` か `NEEDS_DECISION: <中身>` の1つ。
