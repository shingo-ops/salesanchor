# 実装結果: オーナーとシステム管理者を付けられるのは super admin だけにする

- 実施: 2027-01-02（UTC では 2027-01-01）。クラウドの実装役。PR は作っていない。

## commit

| 番号 | 中身 |
|---|---|
| `2c7249e8b` | サーバー（実装と試験） |
| `81e3d759b` | 画面（実装と試験） |
| この文書を足す commit | result.md |

## 確かめ（流した命令と終わりの行）

| 命令 | 終わりの行 |
|---|---|
| `pytest`（触った5つ + `tests/test_roles.py` + `tests/test_staff*.py`、`--no-cov`） | `266 passed, 11 skipped, 90 warnings in 13.19s` |
| `ruff check`（触った Python 9ファイル） | `All checks passed!` |
| `npx vitest run src/pages/staff src/lib` | `Test Files  28 passed (28)` / `Tests  240 passed (240)` |
| `npm run generate:api-types` | `api-contract/openapi.json → src/api/generated/schema.d.ts [1.1s]` |
| `npx tsc --noEmit` | 終了コード 0（出力なし） |
| `npx eslint --max-warnings=0`（触った ts・tsx） | 終了コード 0（出力なし） |
| `npx vitest run src/lib/query` | `Test Files  10 passed (10)` / `Tests  81 passed (81)` |

- skip は 11 件。PostgreSQL は立てていない。
- `git grep -n "check_assignable_role\|ensure_target_below_me"`: 古い呼び方は残っていない。
- `git diff --stat origin/main...HEAD`: カードのファイルと、設計の文書のほかは無い。

## 途中で直した赤

- 試験の絞り込みでは、`pytest` の全体の網羅率の下限（60%）に届かず赤の表示になるため、`--no-cov` を付けた。
- 新しい試験で利用者の番号が重なり2件落ちた。番号の間を空けて直した。
- `test_roles_hidden_system_admin.py` の今ある関数の import の並びが `ruff` の指摘に当たった。並びだけ直した。

## カードとの違い

- A と B は同時ではなく順に流した。
- `batch3ePages.test.tsx` は直していない（落ちなかった）。
