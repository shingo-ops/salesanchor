---
mode: handoff
---
# 実装カード PR4b の直し: 失敗の文に「次にすること」を足す

親: `docs/specs/inbox/translation-glossary/design.md` §2-2／決定: ADR-1101・ADR-1071

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

画面の一括点検 `npm run check:all` の中の `check:error-text-next-action` が赤い。原因は次の2つで、どちらもこの枝の変更による。

- 新しい失敗の文1つに「次にすること」が無い。
- 古い用語集の文を消したのに、点検の覚え書きに2行残っている。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をするか |
|---|---|
| `frontend/src/locales/ja.json` | `apiError.termProductNotShared` の文を下の文に替える |
| `frontend/src/locales/en.json` | 同じキーの文を下の文に替える |
| `frontend/scripts/error-text-next-action-baseline.json` | `translation.glossary.loadError` と `translation.glossary.saveError` の2行を消す |

ja: `自社だけの商品につないだ用語は、全社共通に提案できません。全社共通の商品につないだ用語を作って、提案してください。`

en: `A term linked to your company-only product cannot be proposed for all companies. Please create a term linked to a shared product and propose it.`

ほかの文と行は変えない。

## 4. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR は作らない（Opus が ready で作る）。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-api --claude
    cd 作業場所 && git merge origin/release/translation-term-api
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 §2 の3ファイルを直す。

手順3 点検を流す（1行ずつ別の呼び出しで、作業場所は絶対パスの文字で書く）
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --coverage.enabled=false src/lib/apiErrorReason.test.ts
    期待する出力: どちらも失敗0件。`check:all` が別の理由で赤なら、直さずにその文を報告する。

手順4 commit して、差分を点検する
    cd 作業場所 && git add frontend/src/locales/ja.json frontend/src/locales/en.json frontend/scripts/error-text-next-action-baseline.json
    commit 文は Write でファイルに書き（1行目は `fix: 用語の失敗の文に次にすることを足す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の3ファイルだけ。

手順5 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-api
    期待する出力: 手順4 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 新しい失敗の文に、次にすることがある | `npm run check:all` が終了コード0 |
| 文の対応が崩れていない | `apiErrorReason.test.ts` が合格 |

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR4b の直しを受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、`check:all` と試験の終了コード、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
