---
mode: handoff
---
# 実装カード PR4b の直し3: main の2回目の取り込み

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§8／決定: ADR-1101

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

main に、役割の失敗の理由が2つ増えた（`role_super_admin_only`・`role_not_invitable`）。枝 `release/translation-term-api` に main を取り込み、食い違い1か所を解く。

## 2. 食い違いの解き方

| ファイル | 解いた後の形 |
|---|---|
| `frontend/src/lib/apiErrorReason.test.ts` | main の役割の2行も、枝の用語の行も、両方残す。表の行数は 95（main の 88 と用語の 7）。説明の文に数があれば同じ数に合わせる |

ほかのファイルは git が自動で合わせた形のままにする。このほかに食い違いが出たら、解かずに止まって報告する。

## 3. 取り込みのほかに触ってよいファイル

`frontend/api-contract/openapi.json` だけ。手順3の道具で書き出し、差が出た時だけ commit に入れる。手で直さない。

## 4. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。openapi.json だけは手順3の道具が書く。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR #6137 は作成済み。新しい PR は作らず、合流もしない。active-work.d のファイルは足さない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作り、食い違いを §2 のとおりに解く
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-api --claude
    cd 作業場所 && git merge origin/release/translation-term-api
    期待する出力: §2 の1ファイルの CONFLICT。以後「作業場所」は作られた場所の絶対パスに読み替える。`new-worktree.sh` の末尾の `Input must be provided` のエラーは無害。

手順2 Python を準備する（1行ずつ別の呼び出しで流す。絶対パスを文字で書き、変数を使わない）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    期待する出力: 終了コード0。`backend/.venv` は git の対象外なので commit に入れない。

手順3 返事の形を書き出し、画面側の点検を流す（1行ずつ別の呼び出し）
    cd 作業場所/backend && ENVIRONMENT=test 作業場所/backend/.venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --coverage.enabled=false
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_api_error_reason_sync.py tests/test_translation_term_cards_pg.py tests/test_translation_terms_router.py -q
    期待する出力: 失敗0件。skipped は数と理由を書いて続ける。別の理由で赤なら、直さずにその文を報告する。

手順4 取り込みを commit して、差分を点検する
    cd 作業場所 && git add frontend/src/lib/apiErrorReason.test.ts frontend/api-contract/openapi.json
    commit 文は Write でファイルに書き（1行目は `chore: main を取り込み、失敗の理由の数を合わせる`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git status --short
    cd 作業場所 && git diff --stat origin/main HEAD
    期待する出力: 食い違いの印が残っていない。差分は用語の変更だけ。

手順5 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-api
    期待する出力: 手順4 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 役割の2つと用語の7つが両方残る | `npx vitest run` の `apiErrorReason.test.ts` が合格（行数95） |
| 画面側の点検が全部通る | `npm run check:all` が終了コード0 |
| 理由の対応と用語の受け口が崩れていない | 手順3 の試験が失敗0件 |

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR4b の直し3を受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、`check:all` と試験の結果の数、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
