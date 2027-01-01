# recon: 用紙の日付が1日前になる件（pdf-date-jst）

起点: `origin/main` 101fbba3ce82efad9c2c08823383775d38168a39（2027-01-01 取得）

## 観測した事実

- 2027-01-01、本番のテナント001で請求書1件を日本時間の早朝に発行した。画面の発行日は 2027/1/1、PDF の用紙は `Date: 2026-12-31` だった。
- 請求書と見積の用紙: `backend/app/services/invoice_renderer.py:323` が `data.issued_at[:10]` で先頭10文字を切り出している。
- 発注書の用紙: `backend/app/services/po_renderer.py:399` が `data.ordered_at[:10]` で同じ切り出しをしている。
- 渡す値は、時差つきの列を `isoformat()` した文字列である。
  - 請求書: `backend/app/routers/invoices.py:1313`、PayPal の写し: `backend/app/routers/invoices.py:1360`
  - 見積: `backend/app/routers/invoices.py` の `download_quote_pdf`（`created_at`）
  - 発注書: `backend/app/services/po_renderer.py:322`
- 本番の接続が返す値は世界標準時なので、切り出した日付も世界標準時の日付になる。日本時間の 00:00〜08:59 に作った書類は、用紙の日付が前日になる。
- 見積と発注書は、コードが同じことを確かめた。本番の実物の用紙ではまだ確かめていない。

## 既存の決まりと部品

- `docs/adr/ADR-151-jst-date-basis.md`（Accepted）: バックエンドの日付の基準は日本時間。
- `backend/app/services/time.py:27` の `JST` が日本時間の正本。時刻の文字列を日本時間の日付にする部品はまだ無い。
- `docs/adr/FEATURE-INDEX.md` の見積・請求の行: ADR-101・ADR-1079・ADR-134。用紙の日付の時間帯を定めた記述は無い。

## 呼び出し元の全走査

- `render_invoice_pdf`: `backend/app/routers/invoices.py:1339`・`:1384`
- `render_quote_pdf`: `backend/app/routers/invoices.py:1515`
- `render_po_pdf_for`: `backend/app/routers/purchase_orders.py:369`・`:402`

用紙の部品の中で直せば、上の5か所すべてに効く。

## 対象にしない物

- 為替の時刻 `(as of …Z)`（`backend/app/services/invoice_renderer.py:439`）: 末尾の Z で世界標準時と明示しているため、誤りではない。
- `backend/app/routers/analytics.py:1333`・`:1370`・`:1408`・`:1949` にも `[:10]` の切り出しがある。用紙ではなく集計の画面なので、PO の今回の承認の外。別件として伝える。
