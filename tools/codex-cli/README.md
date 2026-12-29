# tools/codex-cli — Codex CLI 設定一式の正本

Mac の `~/.codex` などに入れる Codex 設定の**正本はここ**です。Mac 側を直すときはここを直し、`install.sh` で入れます（Mac 側を直接直さない）。設計: `docs/handoff/codex-cli-parity/design.md`。

## 中身と入れ先
入れ先の表は `install.sh` の中にあり、この表の場所にしか書きません。`hooks.*.json` の `__HOME__` は入れるときに `$HOME` へ置き換わります。
`salesanchor.rules` は `~/.codex/rules/salesanchor.rules` に入り、git の add・commit・fetch・origin/main の取り込みを Codex の守りの外で流す許可の一覧です。

## 使い方
- `bash tools/codex-cli/install.sh` — origin/main と同じ中身のときだけ、今の入れ先を `~/.codex/backups/codex-cli-<日時>/` に退避してから入れる。最後に古い札の掃除と `--check` を流す。
- `bash tools/codex-cli/install.sh --check` — 何も書かず、入れ先との違いのファイル名と行数だけを出す（違い0件で終了コード 0）。
- `bash tools/codex-cli/install.sh --restore <退避フォルダ名>` — 退避した中身を元の場所へ戻す（退避の前に無かったファイルは消す）。

`install.sh` は `origin/main` と同じ中身のときだけ入れる。点検の対象は `tools/codex-cli/` と `scripts/agent-hooks/review-gate/gate.py`（Codex の見張りに写して使う Claude 側の見張りの正本）。

## cxsa の役割とモデル
- `cxsa` は設計担当（lead）で起動する。lead が `generator`（作る係・書ける）と `reviewer`（審査役・読むだけ）を呼ぶ。係の定義は `agents/*.toml`、lead の起動指示は `salesanchor-lead.md`。
- モデルの名前は `models.env` の3行（`LEAD_MODEL`・`WORKER_MODEL`・`REVIEWER_MODEL`）だけに書く。ほかのファイルは `__LEAD_MODEL__` などの印を使い、`install.sh` が入れるときに置き換える。
- モデルを差し替えるときは、`models.env` の1行を直し、PR を合流させ、`bash tools/codex-cli/install.sh` を流す。Mac の `~/.codex` を手で直さない（`--check` で差分が出る）。`install.sh` は入れるときと `--check` のときだけ `models.env` を読む（`--restore` では読まない）。
- 合流は `role_gate.py`（見張り）が止める。審査役の APPROVE の記録と PR の今の HEAD が一致するときだけ通る。設計担当本人は `docs/` と `.claude-pipeline/` の外へ書けない。
- `role_gate.py` を直す PR は、見張りが記録の名前を含む命令を止めるため Codex だけでは作れない。Claude 側で作る。`scripts/agent-hooks/review-gate/gate.py` を直す PR でも `python3 -m pytest -q tools/codex-cli/tests` を流し、結果を PR 本文に書く。
- ほかのリポジトリの合流は `--repo` を明示すれば対象外（`--merge`・`--squash`・`--rebase`・`--delete-branch` だけ通る）。

## 見張りを信頼する手順
Codex は、新しい見張りと中身が変わった見張りを、人が信頼するまで動かさない。`install.sh` のあと、Codex を1回開き、起動の画面（Hooks need review）か `/hooks` で新しい3件（`role_gate.py` の Bash・apply_patch・SubagentStop）を信頼する。`hooks.global.json` か `role_gate` の登録の文字を変えるたびに要る。信頼が済んだかは、起動前の点検（登録の件数）では分からない。実在しない PR 番号の合流の命令を1回流させ、止まり、`~/.codex/salesanchor/merge-gate.jsonl` に行が増えることで確かめる。

## 戻し方
`--restore` で Mac 側を戻す（`bash tools/codex-cli/install.sh --restore <退避フォルダ名>`。install のたびに `~/.codex/backups` に退避される）。リポジトリ側はこの PR の merge commit を `git revert -m 1` する PR で戻す。退避フォルダは消さない。

## 引き継ぎ
`cxsa` は既存の作業場所を開く前に `claim_handover.py` を呼び、札の持ち主が別のタブなら、最後の動きが30分より前のときだけ確認のうえ引き継ぐ。`claim_handover.py --prune` はフォルダが無い作業場所の札だけを外す。

## 試験
`python3 -m pytest -q tools/codex-cli/tests`（標準ライブラリと pytest だけ。本物の HOME・claims.json・ネットには触らない）。
Mac では流さずクラウドで流す（PO 決定 2026-11-02）。
