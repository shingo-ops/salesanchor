# tools/codex-cli — Codex CLI 設定一式の正本

Mac の `~/.codex` などに入れる Codex 設定の**正本はここ**です。Mac 側を直すときはここを直し、`install.sh` で入れます（Mac 側を直接直さない）。設計: `docs/handoff/codex-cli-parity/design.md`。

## 中身と入れ先
入れ先の表は `install.sh` の中にあり、この表の場所にしか書きません。`hooks.*.json` の `__HOME__` は入れるときに `$HOME` へ置き換わります。
`salesanchor.rules` は `~/.codex/rules/salesanchor.rules` に入り、git の add・commit・fetch・origin/main の取り込みを Codex の守りの外で流す許可の一覧です。

## 使い方
- `bash tools/codex-cli/install.sh` — origin/main と同じ中身のときだけ、今の入れ先を `~/.codex/backups/codex-cli-<日時>/` に退避してから入れる。最後に古い札の掃除と `--check` を流す。
- `bash tools/codex-cli/install.sh --check` — 何も書かず、入れ先との違いのファイル名と行数だけを出す（違い0件で終了コード 0）。
- `bash tools/codex-cli/install.sh --restore <退避フォルダ名>` — 退避した中身を元の場所へ戻す（退避の前に無かったファイルは消す）。

## 戻し方
`--restore` で Mac 側を戻す。リポジトリ側は PR を戻す。退避フォルダは消さない。

## 引き継ぎ
`cxsa` は既存の作業場所を開く前に `claim_handover.py` を呼び、札の持ち主が別のタブなら、最後の動きが30分より前のときだけ確認のうえ引き継ぐ。`claim_handover.py --prune` はフォルダが無い作業場所の札だけを外す。

## 試験
`python3 -m pytest -q tools/codex-cli/tests`（標準ライブラリと pytest だけ。本物の HOME・claims.json・ネットには触らない）。
Mac では流さずクラウドで流す（PO 決定 2026-11-02）。
