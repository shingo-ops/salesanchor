# 結果: 招待リンクの一覧をなくし、使い終わった招待の記録を毎日消す

## commit

- `e4ca12c8f` 画面（一覧のボタンと Modal を消し、作った直後に「取り消す」を付けた）
- `cc24814da` 片付け（`purge_staff_join_invites` と毎日 5:15 の予定、試験）

## 確かめ

| 確かめ | 命令 | 終わりの行 |
|---|---|---|
| A | `python -m pytest`（カードの4ファイル） | `21 passed, 11 skipped, 1 warning in 21.48s` |
| A | `ruff check`（触った3ファイル） | `All checks passed!` |
| B | `npx vitest run src/pages/staff` | `Test Files  2 passed (2)` / `Tests  14 passed (14)` |
| C | `npm run generate:api-types` と `npx tsc --noEmit` | `tsc exit 0` |
| C | `npx eslint --max-warnings=0`（触った3ファイル） | `eslint exit 0` |

- A の pytest は一部のファイルだけを流したため、被覆率の下限（60%）の行が `FAIL` と出る。試験の失敗は0。
- skip は11件。本物の PostgreSQL が要る試験で、内訳は招待の RLS 5件・今回の片付け1件（K4・K5）・閲覧専用の掃除5件。K4・K5 は手元では流れていない。GitHub の自動確認で流れる。
- 消した文のキーと部品名は `frontend/src` に残っていない（`git grep` の一致は別の名前空間の同名キーだけ）。`frontend/tests-e2e` に招待の参照は無い。
- `git diff --stat origin/main...HEAD` は、触るファイルと設計の文書だけ。
