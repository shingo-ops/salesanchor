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

## 直し: 取り消しの確認画面で Esc を押すとリンクが消える（2027-01-01）

- 原因: Esc で確認画面の取り消しと同時に、外側の「招待リンクを作る」画面の `onClose` も呼ばれていた。
- 直し: `close()` の先頭の条件に `confirmRevoke` を足した。確認画面が開いている間は閉じない。
- 試験を1件追加した（Esc の後も作る画面とリンクの値が残り、取り消しの送信は0回）。

| 確かめ | 命令 | 終わりの行 |
|---|---|---|
| 直す前（試験だけ追加） | `npx vitest run src/pages/staff` | `Test Files  1 failed \| 1 passed (2)` / `Tests  1 failed \| 14 passed (15)` |
| 直した後 | `npx vitest run src/pages/staff` | `Test Files  2 passed (2)` / `Tests  15 passed (15)` |
| 直した後 | `npx tsc --noEmit` | `tsc exit 0` |
| 直した後 | `npx eslint --max-warnings=0`（触った2ファイル） | `eslint exit 0` |
