# 結果: 仕入元個別ルールの CSV 取り込み

## commit

| 順 | 番号 | 中身 |
|---|---|---|
| 1 | `1f8925782` | 本物の PostgreSQL の試験1ファイルだけ（アプリのコードは変えていない） |
| 2 | `0ac02975f` | 直しと DB なしの試験 |

## 流した命令と終わりの行（`backend/`、commit 2 の中身で実行）

- A: `python -m pytest tests/test_supplier_alias_rules.py tests/test_supplier_alias_import_pg.py tests/test_super_admin_aliases.py tests/test_error_detail_guard.py tests/test_api_error_reason_sync.py -q -p no:cacheprovider --no-cov`
  - `27 passed, 18 skipped in 5.12s`
  - カードの命令に `-p no:cacheprovider --no-cov` を足して流した。
- B: `ruff check`（触った4ファイル）
  - `All checks passed!`
- commit 1 の時点で、本物の DB の試験だけを流した結果は `15 skipped in 9.92s`（全体の網羅率の下限 60% に届かないという行も出た。1ファイルだけを流したため）。

## 確かめていないこと

- 本物の PostgreSQL の試験（K1〜K7、15件）は、ここでは全部 skip。直した後に緑になることは未確認。
- K9（直す前のコードで K1・K2・K3・K4・K7 が赤になる）は未確認。commit 1 を push した時に GitHub で動いたのは `active-work lint` だけで、pytest は動いていなかった。
- `recon.md` の「実際に動かした結果」は、上の理由でまだ書けない。
