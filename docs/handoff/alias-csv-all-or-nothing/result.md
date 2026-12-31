# 結果: 仕入元個別ルールの CSV 取り込み

## commit

| 順 | 番号 | 中身 |
|---|---|---|
| 1 | `1f8925782` | 本物の PostgreSQL の試験1ファイルだけ（アプリのコードは変えていない） |
| 2 | `0ac02975f` | 直しと DB なしの試験 |
| 3 | `04e3e9c2f` | 試験の用意の直し（アプリのコードは変えていない） |

## 流した命令と終わりの行（`backend/`、commit 2 の中身で実行）

- A: `python -m pytest tests/test_supplier_alias_rules.py tests/test_supplier_alias_import_pg.py tests/test_super_admin_aliases.py tests/test_error_detail_guard.py tests/test_api_error_reason_sync.py -q -p no:cacheprovider --no-cov`
  - `27 passed, 18 skipped in 5.12s`
  - カードの命令に `-p no:cacheprovider --no-cov` を足して流した。
- B: `ruff check`（触った4ファイル）
  - `All checks passed!`
- commit 1 の時点で、本物の DB の試験だけを流した結果は `15 skipped in 9.92s`（全体の網羅率の下限 60% に届かないという行も出た。1ファイルだけを流したため）。

## 本物の PostgreSQL での結果（GitHub の自動確認、2027-01-01）

同じ試験を、直した後のコードと、直す前のコードで流した。違いは `backend/app/routers/super_admin_aliases.py` の1ファイルだけ。

| コード | commit | 結果 | 記録 |
|---|---|---|---|
| 直した後 | `04e3e9c2f` | 11578 passed, 79 skipped, 1 xfailed | PR #6103、job 164102201121 |
| 直す前 | `4e5deab85`（記録用の枝。マージしない） | 13 failed, 11565 passed, 79 skipped, 1 xfailed | PR #6104、job 164103166487 |

直す前に落ちた13件の中身。

| 基準 | 直す前に起きたこと |
|---|---|
| K1 | 3行を取り込み、返事は `inserted` 2。表に残ったのは最後の1行だけ |
| K2 | 無い仕入元の行があるのに、下見が 200 で `would_insert` 3 |
| K3（言語・登録元・確からしさ3通りの5件） | 返事は 200 で `inserted` 1。表は0行 |
| K3（501文字・仕入元の番号と商品の番号が整数の範囲外の3件） | 500「データベースエラーが発生しました。」。行番号は出ない |
| K4 | 理由コードの無い 500 |
| K7（省略・null） | 409 `conflict_constraint` |

K5・K6 は、直す前のコードでも通る（K9 の対象ではない）。これで K1〜K7 と K9 は合格。

## 本番への反映（2027-01-01）

- PR #6103 をマージした（`52a06f4a6`）。マージした版の自動確認は 11581 passed, 79 skipped, 1 xfailed（job 164127023900）。
- 本番反映は成功した（run 53012221815、03:01 JST に終了）。アプリ本体は、`52a06f4a6` の印が付いた入れ物（`sha256:53d12c6a…`）に切り替わった。`/api/health` は 200。

## 確かめていないこと

- 誤りの行番号は、語の中の改行や空行が前にあると、ファイルの実際の行とずれる（前からの動き。直していない）。
- 本番の画面・API での取り込みは流していない。本番の登録は0件で、試すと本番に行が増えるため。
