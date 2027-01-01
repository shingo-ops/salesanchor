# 実装の報告: 用紙の日付を日本時間にする（pdf-date-jst）

- 環境: クラウド（Python 3.12.3、requirements.txt と requirements-dev.txt を版を変えずに仮想環境へ導入）
- 試験と直しの commit: `05389152c`
- 命令は `backend/` で実行。手元に生成物を残さないため `-p no:cacheprovider` を付けた。

## 直す前（試験だけを追加した状態）

命令: `python -m pytest tests/test_pdf_date_jst.py -q`

- 0 passed・11 failed・0 skipped、exit code 1
- K1〜K3・K6（2件）は赤（設計の K7）
- K4・K5（6件）も赤（`jst_date_text` がまだ無いため）

## 直した後

命令: `python -m pytest tests/test_pdf_date_jst.py tests/test_issuer.py tests/test_po_renderer.py tests/test_invoice_pdf_address.py tests/test_invoice_pdf_payment.py tests/test_time_handling.py -q -rs`

| 流し方 | passed | failed | skipped | exit code |
|---|---|---|---|---|
| カードのとおり | 72 | 0 | 0 | 1 |
| `--no-cov` を足した確認 | 72 | 0 | 0 | 0 |

- 1行目の exit code 1 は、一部の試験だけを流したため、網羅率が下限 60% に届かないこと（30.34%）による。試験の失敗は無い。
- DB が要って落ちた・飛ばされた試験は無い。
- 命令: `ruff check app/` → `All checks passed!`、exit code 0

## 未実施

- 全部の試験（GitHub が流す）。
- K8（本番反映の後に確かめる）。

## 環境の記録

- `./scripts/dev/executor-preflight.sh` は exit code 1。FAIL は GitHub API と gh の2項目だけで、git の名前の項目は OK（カードの指示どおり続けた）。
