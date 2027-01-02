---
mode: handoff
---
# 実装カード PR5b の直し: 呼ばれていない道の表を、運営用の画面に合わせる

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§8／決定: ADR-1101

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

この枝へ、受け口（PR #6137）と会社用の画面（PR #6143）を取り込んだ。受け口の PR は、画面がまだ無い運営用の道を `frontend/scripts/uncalled-api-baseline.json` に理由つきで載せた。この枝で運営用の画面が入るので、表を今の姿に合わせる。

点検（`frontend/scripts/check-uncalled-api.js`）は、`/` と英字で始まる文字列だけを道として読む。画面は `SHARED_TARGET.path`（`frontend/src/pages/translation-terms/terms.ts`）の後ろに文字をつないで道を作る。そのため `/api/v1/super-admin/translation-terms` だけが「呼ばれている」と読まれ、その下の道は画面が呼んでいても「呼ぶ所が見つからない」と出る。

## 2. 変える所（1ファイルだけ）

`frontend/scripts/uncalled-api-baseline.json` の、運営用の道（`/api/v1/super-admin/translation-terms` で始まる行）だけを直す。

| 道 | 直し |
|---|---|
| `/api/v1/super-admin/translation-terms` | 行を消す |
| `/api/v1/super-admin/translation-terms/master-options` | 受け口があり、点検が「呼ぶ所が見つからない」と挙げた時だけ行を足す（並びは道の名前の順）。理由は下の文 |
| `/api/v1/super-admin/translation-terms/` で始まる残りの 9 行 | 理由を下の文に置き換える |

理由の文（どの行も同じ）:

    運営用の用語の画面が呼ぶ。道の頭と後ろをつないで作るため、この点検からは見えない

会社用の道（`/api/v1/translation/terms` で始まる行）と、ほかの行には触らない。画面のコード・点検の台本・試験は変えない。点検が上と違う道を挙げた時は、表に足さずに止まって報告する。

## 3. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。点検の `--write` も使わない。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR は作らず、合流もしない。active-work.d のファイルは足さない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 4. 手順

手順1 作業場所を作り、枝を合わせる
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-shared-page --claude
    cd 作業場所 && git merge --no-edit origin/release/translation-term-shared-page
    期待する出力: 食い違いなし。食い違いが出たら解かずに止まって報告する。以後「作業場所」は作られた場所の絶対パスに読み替える。`new-worktree.sh` の末尾の `Input must be provided` のエラーは無害。

手順2 Python と画面側を準備する（1行ずつ別の呼び出しで流す。絶対パスを文字で書き、変数を使わない）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    期待する出力: 終了コード0。`backend/.venv` と作られた型のファイルは git の対象外なので commit に入れない。

手順3 受け口の形の控えが、今のコードと同じか確かめる
    cd 作業場所/backend && ENVIRONMENT=test 作業場所/backend/.venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所 && git status --short
    期待する出力: 変わったファイルなし。`frontend/api-contract/openapi.json` が変わったら、差分の要点を報告に書き、そのまま commit に入れる。

手順4 §2 の表を Edit で直し、点検を流す（1行ずつ別の呼び出し）
    cd 作業場所/frontend && npm run check:uncalled-api
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --coverage.enabled=false
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_error_detail_guard.py tests/test_api_error_reason_sync.py tests/test_translation_terms_router.py -q
    cd 作業場所 && python3 -I scripts/ci/check_feature_index.py --root .
    期待する出力: 失敗0件。目次の検査は `dead_glob=0`。赤が出て、それが §2 の表の直しと関係ない時は、直さずにその文を報告する。

手順5 commit して、差分を点検する
    cd 作業場所 && git add frontend/scripts/uncalled-api-baseline.json
    commit 文は Write でファイルに書き（1行目は `chore: 呼ばれていない道の表を運営用の用語の画面に合わせる`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git status --short
    cd 作業場所 && git show --stat HEAD
    期待する出力: 変わったのは §2 の1ファイル（手順3で差分が出た時だけ2ファイル）。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-shared-page
    期待する出力: 手順5 の commit と同じ番号。

## 5. 受入条件

| 基準 | 検証方法 |
|---|---|
| 運営用の道の表が今の画面と合う | `npm run check:uncalled-api` が終了コード0 |
| 画面側の点検がすべて通る | `npm run check:all` が終了コード0 |
| 画面側の試験が通る | `npx vitest run` が失敗0件 |
| 機能の目次に無いファイルが残っていない | `scripts/ci/check_feature_index.py` が `dead_glob=0` |

## 6. 報告

- 受領確認: 受け取ったら最初に「カード PR5b の直しを受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、試験と点検の結果の数、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
