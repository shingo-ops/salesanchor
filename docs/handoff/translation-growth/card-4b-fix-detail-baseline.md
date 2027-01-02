---
mode: handoff
---
# 実装カード PR4b の直し4: 直書きの失敗の文の基準を下げる

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§8／決定: ADR-1101

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

古い用語集の受け口を消したので、`backend/app/routers/translation.py` の直書きの失敗の文が 3 件から 1 件に減った。基準の数が 3 のままなので、全体の試験で `tests/test_error_detail_guard.py` の `test_detail_guard_no_stale_baseline` だけが赤になった。基準を今の数に合わせる。

## 2. 変える所（1ファイル1行だけ）

| ファイル | 変更前 | 変更後 |
|---|---|---|
| `backend/tests/error_detail_baseline.json` の 88 行目 | `"app/routers/translation.py": 3,` | `"app/routers/translation.py": 1,` |

ほかのファイルには触らない。試験やコードは変えない。数が 1 で合わない時は、別の数にせず止まって報告する。

## 3. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR #6137 は作成済み。新しい PR は作らず、合流もしない。active-work.d のファイルは足さない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 4. 手順

手順1 作業場所を作り、枝を合わせる
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-api --claude
    cd 作業場所 && git merge --no-edit origin/release/translation-term-api
    期待する出力: 食い違いなし。食い違いが出たら解かずに止まって報告する。以後「作業場所」は作られた場所の絶対パスに読み替える。`new-worktree.sh` の末尾の `Input must be provided` のエラーは無害。

手順2 Python を準備する（1行ずつ別の呼び出しで流す。絶対パスを文字で書き、変数を使わない）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    期待する出力: 終了コード0。`backend/.venv` は git の対象外なので commit に入れない。

手順3 §2 の1行を Edit で直し、試験を流す（1行ずつ別の呼び出し）
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_error_detail_guard.py tests/test_api_error_reason_sync.py tests/test_translation_terms_router.py -q
    cd 作業場所 && python3 -I scripts/ci/check_feature_index.py --root .
    期待する出力: 失敗0件。目次の検査は `dead_glob=0`。別の理由で赤なら、直さずにその文を報告する。

手順4 commit して、差分を点検する
    cd 作業場所 && git add backend/tests/error_detail_baseline.json
    commit 文は Write でファイルに書き（1行目は `test: 直書きの失敗の文の基準を今の数に合わせる`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git status --short
    cd 作業場所 && git show --stat HEAD
    期待する出力: 変わったのは1ファイル1行だけ。

手順5 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-api
    期待する出力: 手順4 の commit と同じ番号。

## 5. 受入条件

| 基準 | 検証方法 |
|---|---|
| 基準と今の数が同じ | `tests/test_error_detail_guard.py` が失敗0件 |
| 機能の目次に無いファイルが残っていない | `scripts/ci/check_feature_index.py` が `dead_glob=0` |

## 6. 報告

- 受領確認: 受け取ったら最初に「カード PR4b の直し4を受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、試験の結果の数、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
