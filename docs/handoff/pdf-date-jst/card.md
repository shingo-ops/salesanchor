# 実装カード: 用紙の日付を日本時間にする（pdf-date-jst）

受領確認: 読んだ後、返事の1行目に「カード pdf-date-jst を受領」と書く。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

- 枝: `release/pdf-date-jst`
- 設計: `docs/handoff/pdf-date-jst/design.md`（先に全部読む）
- 触ってよいファイル: `backend/app/services/time.py`、`backend/app/services/invoice_renderer.py`、`backend/app/services/po_renderer.py`、`backend/tests/test_pdf_date_jst.py`（新規）、`docs/handoff/pdf-date-jst/report.md`（新規）。これ以外は変えない。

## §1 試験を先に作る

`backend/tests/test_pdf_date_jst.py` を作り、設計の K1〜K6 を1つずつ試験にする。

- PDF の文字の取り出しは `backend/tests/test_issuer.py:37` の `_extract_text` と同じ形をこのファイルに書く。
- 請求書と見積の入力は `backend/tests/test_issuer.py:46` 付近の `_invoice_data`・`_quote_data` と同じ形。日付の値だけ `2026-12-31T18:00:00+00:00` にする。
- 発注書の入力は `backend/tests/test_po_renderer.py:39` 付近の `_make_data` と同じ形。日本語の文字は化けることがあるので、判定は数字の日付だけで行う。
- 発注書の用紙の他の場所に `2026-12-31` を書かない。
- K4・K5 は `jst_date_text` を直接呼ぶ。`jst_date_text` の読み込みは試験の関数の中で行う（直す前でも K1〜K3・K6 が流れるようにするため）。
- K6 は2つの用紙の部品のソースを読み、正規表現 `_at\[:10\]` に当たる行が0件であることを見る。

この時点で1回流し、K1〜K3・K6 が赤になることを記録する（設計の K7）。

## §2 直す

設計の「変更」1〜3 のとおり。`jst_date_text` の中身は設計のコードと同じにする。読み込みは2つの用紙の部品の先頭に `from app.services.time import jst_date_text` を足す。

## §3 確かめる

backend の場所で次を流す。

- `python -m pytest tests/test_pdf_date_jst.py tests/test_issuer.py tests/test_po_renderer.py tests/test_invoice_pdf_address.py tests/test_invoice_pdf_payment.py tests/test_time_handling.py -q`
- `ruff check app/`

DB が要って落ちる・飛ばされる試験は、名前と理由を報告に書く。DB は用意しなくてよい（全部の試験は GitHub が流す）。

## §4 残す

`docs/handoff/pdf-date-jst/report.md` に、直す前と後の試験の結果（passed・failed・skipped の数と命令の exit code）を書く。commit は「試験と直し」「報告」の2つ。`release/pdf-date-jst` へ push する。

## 停止する時

- カードに無い判断が要る時は停止し、NEEDS_DECISION で報告する。
- 見張りに止められた時は言い換えず停止し、BLOCKED で原文を報告する。

END OF CARD
