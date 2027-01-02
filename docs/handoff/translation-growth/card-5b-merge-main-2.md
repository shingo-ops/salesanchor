---
mode: handoff
---
# 実装カード PR5b の取り込み直し: main を取り込み、食い違い1か所を解く

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§8／決定: ADR-1101

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

この枝の後に、ロールの標準の画面が main へ入った。どちらも全体設定の項目の一覧に足していて、`frontend/src/pages/super-admin/settings/settingsNav.ts` の1か所で食い違う。両方を残して取り込む。

## 2. 変える所

食い違いは `frontend/src/pages/super-admin/settings/settingsNav.ts` の説明文1か所だけの見込み。解いた後の形は次のとおり。

    /** 翻訳の組（ADR-1101）。 */
    export const SETTINGS_TRANSLATION_ITEMS: readonly SettingsNavItem[] = [
      { key: "translation-terms", labelKey: "nav.superAdminSharedTerms" },
      { key: "translation-term-proposals", labelKey: "nav.superAdminTermProposals" },
    ];

    /** マスタ管理の組（LINE解析にあった11件（並びも同じ）の後ろに、ロールの標準）。 */
    export const SETTINGS_MASTER_ITEMS: readonly SettingsNavItem[] = [

`SETTINGS_MASTER_ITEMS` の中身は main の 12 件のまま変えない。ほかのファイルは自動の取り込みの結果をそのまま使う。`frontend/api-contract/openapi.json` だけは、手順3で作り直した形にする。

## 3. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。作り直しの道具（手順3）だけは例外。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR は作らず、合流もしない。active-work.d のファイルは足さない。
- §2 以外のファイルで食い違いが出た時と、点検が赤で原因が §2 に無い時は、直さずに止まって報告する。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 4. 手順

手順1 作業場所を作り、枝を合わせて、食い違いを解く
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-shared-page --claude
    cd 作業場所 && git merge --no-edit origin/release/translation-term-shared-page
    期待する出力: 食い違いは `settingsNav.ts` の1ファイルだけ。以後「作業場所」は作られた場所の絶対パスに読み替える。`new-worktree.sh` の末尾の `Input must be provided` のエラーは無害。食い違いは Edit で §2 の形に直す。まだ commit しない。

手順2 Python と画面側を準備する（1行ずつ別の呼び出しで流す。絶対パスを文字で書き、変数を使わない）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    期待する出力: 終了コード0。`backend/.venv` と作られた型のファイルは git の対象外なので commit に入れない。

手順3 受け口の形の控えを、今のコードから作り直す
    cd 作業場所/backend && ENVIRONMENT=test 作業場所/backend/.venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所 && git diff --stat -- frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm run generate:api-types
    期待する出力: 終了コード0。控えが変わったら、変わった道の名前を報告に書く。

手順4 点検と試験を流す（1行ずつ別の呼び出し）
    cd 作業場所/frontend && npm run check:uncalled-api
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --coverage.enabled=false
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_error_detail_guard.py tests/test_api_error_reason_sync.py tests/test_translation_terms_router.py -q
    cd 作業場所 && python3 -I scripts/ci/check_feature_index.py --root .
    期待する出力: 失敗0件。目次の検査は `dead_glob=0`。

手順5 取り込みを commit して、差分を点検する
    cd 作業場所 && git add frontend/src/pages/super-admin/settings/settingsNav.ts frontend/api-contract/openapi.json
    cd 作業場所 && git diff --check --cached
    commit 文は Write でファイルに書き（1行目は `Merge origin/main into release/translation-term-shared-page`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git status --short
    cd 作業場所 && git diff --stat origin/main...HEAD
    期待する出力: 未保存の変更なし。食い違いの印（`<<<<<<<` など）が残っていない。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-shared-page
    期待する出力: 手順5 の commit と同じ番号。

## 5. 受入条件

| 基準 | 検証方法 |
|---|---|
| 翻訳の組2件とマスタの組12件が両方ある | `settingsNav.ts` を読む。`SettingsHubPage.test.tsx` が合格 |
| 受け口の形の控えが今のコードと同じ | 手順3の作り直しの結果が commit に入っている |
| 画面側の点検がすべて通る | `npm run check:all` が終了コード0 |
| 画面側の試験が通る | `npx vitest run` が失敗0件 |
| 機能の目次に無いファイルが残っていない | `scripts/ci/check_feature_index.py` が `dead_glob=0` |

## 6. 報告

- 受領確認: 受け取ったら最初に「カード PR5b の取り込み直しを受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、試験と点検の結果の数、控えの変化、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
