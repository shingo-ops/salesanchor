# 実装カード 便C: models.env の2行を gpt-reserve に替える

**本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。**

- 設計: `docs/handoff/codex-solo-dev/design.md` 第17版 §27（PO 2026-12-30「1」）
- ブランチ: `release/codex-models-reserve`（設計書とこのカードが既に載っている）
- 区分: 開発の道具（`tools/codex-cli/`）。製品コード・DB・本番は触らない
- PR は設計担当が作る。この便では PR を作らない

## カード発行前の点検（design-partner.md §5.5）

| 番号 | 点検 | 結果 |
|---|---|---|
| 1 | 記号を含む文字列はバッククォートで囲んだ | ○ |
| 2 | PR は設計担当が作る（この便は push まで） | ○ |
| 3 | 完了報告に生出力を全文含める | ○ |
| 4 | 1便1目的（models.env の2行だけ） | ○ |
| 5 | 枝の起点: new-worktree.sh で作り、origin の枝を取り込む | ○ |
| 6 | 書式は実例で示した（下の「変更後」） | ○ |
| 7 | 合格基準を出力の文・数まで書いた | ○ |
| 8 | 数で止める所に名前を出す手順を対で置いた | ○ |
| 9 | 出力に上限を付けた | ○ |
| 10 | 報告の3点を書いた（§4） | ○ |
| 11 | 期待値は実測から引いた（合流時の試験 90 passed 以上・1 skipped） | ○ |
| 12 | 停止は不可逆な操作だけ | ○ |
| 13 | sleep させない・Edit で書く・止められたら言い換えない | ○ |

## 0. 守ること

- 最初の返事の1行目に「受領確認: 便C models」と書く。
- 1手順1命令。出力は `| tail -40` で上限を付ける。sleep で待たない。
- ファイルの編集は Edit の道具で行う。
- Bash の命令・commit の文に、語 gh と語 pr と語 merge を空白でつないだ文字を入れない。
- commit の文は Write でファイルに書いて `git commit -F <ファイル>` で渡す。末尾に `Co-Authored-By: Claude Sonnet <noreply@anthropic.com>` を付ける。
- 止められたら言い換えて流し直さない。手順の番号・最後の命令・理由の原文を報告して終える。
- してはいけないこと: PR を作る・合流する・本番に接続する・下の「触るファイル」の外を変える。

## 1. 触るファイル

- `tools/codex-cli/models.env` だけ。

変更前:

```
LEAD_MODEL=gpt-5.6-terra
WORKER_MODEL=gpt-reserve
REVIEWER_MODEL=gpt-5.6-terra
```

変更後（3行。末尾は改行1つ）:

```
LEAD_MODEL=gpt-reserve
WORKER_MODEL=gpt-reserve
REVIEWER_MODEL=gpt-reserve
```

## 2. 手順

1. `bash scripts/new-worktree.sh release/codex-models-reserve` で作業場所を作り、そこへ移る。`git log --oneline -3` を貼る（期待: 先頭が設計書の commit）。
2. Edit で `tools/codex-cli/models.env` を上の「変更後」にする。
3. `git diff --stat`（期待: `tools/codex-cli/models.env | 4 ++--`・1 file changed）。違えば `git diff` を全部貼って止める。
4. `git grep -n -E 'gpt-5.6-terra|gpt-reserve' -- tools/codex-cli ':!tools/codex-cli/tests'`（期待: models.env の3行だけ。ほかに出たら全部貼る）。
5. `python3 -m pytest -q tools/codex-cli/tests 2>&1 | tail -15`（期待: failed 0。数を貼る）。
6. Write で commit の文を書き、`git add tools/codex-cli/models.env` → `git commit -F <ファイル>`。文の1行目は `chore(codex-cli): use gpt-reserve for lead and reviewer models`。
7. `git push origin release/codex-models-reserve`（単独で流す）。

## 3. 想定分岐

- 手順1で枝が既にある: 取り込んで続ける。設計書の commit が無ければ `BLOCKED:` で止める。
- 手順5で失敗が出た: 失敗の名前と最後の20行を貼り、commit せずに `BLOCKED:` で止める。

## 4. 完了報告

- 1行目 `DONE` か `BLOCKED: <理由>`。
- 手順1・3・4・5 の生出力全文と、commit の sha（40桁）。
