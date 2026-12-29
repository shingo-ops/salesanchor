# 実装カード 便B: cxsa の起動・入れ先・係の設定・名義の点検を作る

**本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。**

- 設計: `docs/handoff/codex-solo-dev/design.md` 第16版（§4-1〜§4-6・§4-8・§4-9・§4-10 の残り・§4-11 の `test_install_check.py`・§7 の K1・K9・K10。審査15回目 APPROVE）
- 調査: `docs/handoff/codex-solo-dev/recon.md`
- ブランチ: `release/codex-solo-dev-design`（便A の role_gate.py と試験が既に載っている前提）
- 区分: 開発の道具（`tools/codex-cli/`）と GO 名義の点検（`scripts/check-process-artifacts.js`）。製品コード・DB・本番は触らない
- PO 承認: 2026-12-29「1」と、同日の依頼「PRマージ、デプロイまで完走させてくれ」
- PR は設計担当が作る。この便では PR を作らない

## カード発行前の点検（design-partner.md §5.5）

| 番号 | 点検 | 結果 |
|---|---|---|
| 1 | 記号を含む文字列はバッククォートで囲んだ | ○ |
| 2 | PR は設計担当が ready で作る（この便は push まで） | ○ |
| 3 | 報告の宛先: 完了報告の本文に生出力を全文含める | ○ |
| 4 | 1便1目的（cxsa を動く形にそろえる。見張りの本体は便A） | ○ |
| 5 | 既存の枝の起点: new-worktree.sh で作り、origin の枝を取り込む | ○ |
| 6 | 書式は実例で示した（設計 §4-1・§4-6 の中身をそのまま使う） | ○ |
| 7 | 合格基準を出力の文・数・削除が無いことまで書いた | ○ |
| 8 | 数で止める所に名前を出す手順を対で置いた | ○ |
| 9 | 出力に上限を付けた | ○ |
| 10 | 報告の3点を書いた（§7） | ○ |
| 11 | 期待値は実測から引いた（今の試験の数・差分の件数） | ○ |
| 12 | 停止は不可逆な操作だけ。数の食い違いは記録して続ける | ○ |
| 13 | sleep させない・Write/Edit で書く・止められたら言い換えない | ○ |

## 0. 守ること

- 最初の返事の1行目に「受領確認: 便B cxsa」と書く。
- 1手順1命令。出力は `| tail -40` などで上限を付ける。sleep で待たない。
- ファイルの作成と編集は Write/Edit の道具で行う。Bash のヒアドキュメントで書かない。
- Mac は使わない。試験はこのクラウドの中で流す。
- **大事**: このクラウドには、Bash の命令の文字に GitHub の合流の命令（語 gh と語 pr と語 merge を空白でつないだ物）を含むと止める見張りがある。Bash の命令・grep の語・echo・commit の `-m` に、その3語をつないだ文字を入れない。ファイルの中に書くのはよい（Write/Edit で書く）。
- commit の文は Write でファイルに書いて `git commit -F <ファイル>` で渡す。末尾に `Co-Authored-By: Claude Sonnet <noreply@anthropic.com>` を付ける。
- 見張りや自動の判定に止められたら、言い換えて流し直さない。止まった手順の番号・最後の命令・理由の原文を報告して終える。
- してはいけないこと: PR を作る・合流する・GO 記録を書く・本番に接続する・`.github/workflows/` を変える・`scripts/agent-hooks/review-gate/` の中を変える・`tools/codex-cli/role_gate.py` を変える（便A の物。直したいときは `NEEDS_DECISION:`）・`docs/adr/`・`docs/handoff/go-record-transcription/`・`AGENTS.md` を変える・下の「触るファイル」の外を変える。

## 1. 作業場所

0. 最初に `./scripts/dev/executor-preflight.sh 2>&1 | tail -15` を単独で流し、生出力を報告に貼る。クラウドでは [1/3] network と [2/3] gh auth の FAIL は起こるものとして先へ進む（`docs/handoff/status-ssot-contact-company/card-bin5.md:17`・`docs/handoff/auth-refresh-idle-7d/card.md:10` と同じ扱い）。[3/3] と [4/4] が OK でなければ `BLOCKED:`。この便は gh を使わず、git の fetch と push だけを使う。new-worktree.sh が作る `.claude-pipeline/active-work.d/` の未追跡の1件は commit しない（Stop の促しが出ても commit しない）。
1. リポジトリの最上位で `git fetch origin`
2. `bash scripts/new-worktree.sh release/codex-solo-dev-design`（`--claude` は付けない）
3. 出た場所へ `cd`
4. `git merge --no-edit origin/release/codex-solo-dev-design`（ぶつかったら止めて `BLOCKED: merge conflict`）
5. `git log --oneline -4 | tail -4` を報告に貼る
6. new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を新しく作らない。

## 2. 先に確かめる実物（違えば `BLOCKED:`。行番号だけの違いは続けてよい）

| ファイル | 今の中身 |
|---|---|
| `tools/codex-cli/role_gate.py` | 在る（便A）。無ければ `BLOCKED: card A not on branch` |
| `tools/codex-cli/tests/test_role_gate.py` | 在る（便A） |
| `tools/codex-cli/install.sh` | `converted()` があり `__HOME__` を置き換える。入れ先の表がある。`BACKUP_DIR=` の行がある |
| `tools/codex-cli/cxastrago.zsh` | 許す組の並びに `sol:''` と `astra:gpt-6-astra` がある |
| `tools/codex-cli/cxsa.zsh` | `CXASTRAGO_ROLE=` と `CXASTRAGO_MODEL=` を渡す行がある |
| `tools/codex-cli/hooks.global.json` | PreToolUse の Bash と apply_patch の登録がある。`SubagentStop` はまだ無い |
| `tools/codex-cli/tests/test_install_check.py` | `assert "差分: 11件" in result.stdout` がある |
| `scripts/check-process-artifacts.js` | `const DELEGATED_GO_ISSUER = 'POの委任に基づくClaude Opus発行';` と `const AUTHORIZED_GO_ISSUERS = [...PO_GO_ISSUERS, DELEGATED_GO_ISSUER];` がある |
| `tools/codex-cli/agents/` | まだ無い |
| `tools/codex-cli/models.env`・`tools/codex-cli/salesanchor-lead.md` | まだ無い |

7. 作る前の数を取る: `python3 -m pytest -q tools/codex-cli/tests 2>&1 | tail -3` と `node scripts/tests/test-process-artifacts.js 2>&1 | tail -3` と `bash scripts/agent-hooks/review-gate/test_review_gate.sh 2>&1 | tail -2` の生出力を報告に貼る。

## 3. 読むもの（全部読んでから書く）

- `design.md` の §4-1〜§4-6、§4-7 の 1・3・4（記録の形と役割の見分け方。2 の名前の網は §4-5 の5を書くのに要る所だけ）、§4-8、§4-9、§4-10、§4-11 の `test_install_check.py` の項、§7、§8、§9。
- `tools/codex-cli/` の今の全部のファイルと `tools/codex-cli/README.md`。
- `docs/adr/ADR-1003-go-delegation-to-opus.md` の末尾の「追記（2026-12-29）」と `docs/handoff/go-record-transcription/codex-delegation.md`（salesanchor-lead.md の 4 で参照する。変えない）。

## 4. 触るファイル

設計の段の番号どおりに作る。設計の文と実物が合わない所は、作らずに `NEEDS_DECISION: <§の番号と中身>` で止める。

| ファイル | 種類 | 設計 |
|---|---|---|
| `tools/codex-cli/models.env` | 新規 | §4-1（3行そのまま） |
| `tools/codex-cli/install.sh` | 変更 | §4-2（置き換えの3つ・読む時の決まり・入れ先の表の5行と変換 True の2行・手順0の gate.py） |
| `tools/codex-cli/cxastrago.zsh` | 変更 | §4-3 |
| `tools/codex-cli/cxsa.zsh` | 変更 | §4-4 |
| `tools/codex-cli/salesanchor-lead.md` | 新規 | §4-5 の 1〜9 全部 |
| `tools/codex-cli/agents/generator.toml` | 新規 | §4-6 |
| `tools/codex-cli/agents/reviewer.toml` | 新規 | §4-6 |
| `tools/codex-cli/hooks.global.json` | 変更 | §4-8（3件・onFailure・timeout） |
| `tools/codex-cli/README.md` | 変更 | §4-10 の README の3項と §4-8 の信頼の手順・§9 の戻し方 |
| `tools/codex-cli/salesanchor-sol.md` | 変更 | §4-10 の1行目の直し |
| `scripts/check-process-artifacts.js` | 変更 | §4-9 |
| `scripts/tests/test-process-artifacts.js` | 変更 | §7 の K10（新しい名義の試験を2件。既存の `POの委任に基づくClaude Opus発行` の試験の並びに置く） |
| `tools/codex-cli/tests/test_install_check.py` | 変更 | §4-11（`差分: 16件` と、追加の3つ） |

- 日本語で書くファイルは日本語、試験の関数の名前は英語。
- モデルの名前（`gpt-5.6-terra`・`gpt-reserve`）は `models.env` の外に書かない（K9）。ほかのファイルは `__LEAD_MODEL__` などの印を使う。

## 5. 確かめ（記録して続ける。止めるのは §6 の push だけ）

1. `python3 -m pytest -q tools/codex-cli/tests 2>&1 | tail -40`（K1。期待: 失敗0件）
2. `node scripts/tests/test-process-artifacts.js 2>&1 | tail -5`（K10。期待: 失敗0件、通る数は §2 の7の数に2を足した数）
3. `bash scripts/agent-hooks/review-gate/test_review_gate.sh 2>&1 | tail -2`（期待: `PASS 162 / FAIL 0`）
4. `git grep -n -E 'gpt-5.6-terra|gpt-reserve' -- tools/codex-cli ':!tools/codex-cli/tests'`（K9。期待: models.env の行だけ。ほかに出たらその行を全部貼る）
5. `bash -n tools/codex-cli/install.sh && echo SH_OK` と `zsh -n tools/codex-cli/cxsa.zsh && zsh -n tools/codex-cli/cxastrago.zsh && echo ZSH_OK`（zsh が無ければその旨を書いて続ける）と `python3 -c "import json,sys; json.load(open('tools/codex-cli/hooks.global.json')); print('JSON_OK')"`
6. `python3 -c "import tomllib; [tomllib.load(open(p,'rb')) for p in ('tools/codex-cli/agents/generator.toml','tools/codex-cli/agents/reviewer.toml')]; print('TOML_OK')"`
7. `git diff origin/main --stat | tail -30` と `git diff origin/main --numstat | awk '$1==0 && $2>0'`（期待: 中身を全部消したファイルが無い）
8. `git status --short`（§4 の表のファイルだけ）

## 6. commit と push

1. `git add` で §4 の表のファイルだけを足す（1つずつ名前を書く）。
2. commit の文を Write で `/tmp/commit_b.txt` に書く。題は `feat(codex-cli): cxsa lead role, worker/reviewer agents, model file (card B)`。本文に §5 の数を書く。
3. `git commit -F /tmp/commit_b.txt`
4. `git push -u origin release/codex-solo-dev-design`（止められたら止めて報告）
5. `git ls-remote origin release/codex-solo-dev-design` と `git rev-parse HEAD` を貼り、番号が合うことを見る。

## 7. 報告の形（完了報告の本文に全部含める）

1. 冒頭に「本報告はカード 便B cxsa の実行結果である」。
2. §1 の5・§2 の7・§5 の1〜8・§6 の5 の生出力。
3. 設計と違う作りにした所があれば、その所と理由（無ければ「無し」）。
4. 止まったときは「止まった手順の番号／最後に流した命令／止まった理由の原文」。
5. 最後の行は `DONE` か `BLOCKED: <理由>` か `NEEDS_DECISION: <中身>` の1つ。
