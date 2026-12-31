# design: 請求書・見積・発注書の用紙の日付を日本時間にする（pdf-date-jst）

- recon: `docs/handoff/pdf-date-jst/recon.md`
- 関連ADR: ADR-151（日付の基準は日本時間。この決定の適用漏れの直しなので、新しい ADR は作らない）、ADR-101
- PO の承認: 2027-01-01「1」（「3つの用紙の日付を日本時間にそろえる」。確認が通れば本番に出す）

## 目的（KGI）

日本時間の 00:00〜08:59 に作った書類でも、用紙の日付が日本時間の日付と同じになる（3種の用紙すべてで○）。

## 変更

1. `backend/app/services/time.py` に部品を1つ足す。

```python
def jst_date_text(value: str) -> str:
    """ISO 形式の時刻の文字列を、日本時間の日付 YYYY-MM-DD にする。時差の無い文字列は UTC とみなす。"""
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(JST).date().isoformat()
```

2. `backend/app/services/invoice_renderer.py:323`: `data.issued_at[:10]` → `jst_date_text(data.issued_at)`
3. `backend/app/services/po_renderer.py:399`: `data.ordered_at[:10]` → `jst_date_text(data.ordered_at)`
4. 試験 `backend/tests/test_pdf_date_jst.py` を新しく作る。

触らない: `backend/app/routers/`、DB、画面、為替の時刻の表記、用紙の書式（`YYYY-MM-DD` のまま）。

## 受入条件

| 基準 | 検証方法 |
|---|---|
| K1 `2026-12-31T18:00:00+00:00` の請求書の用紙が `Date: 2027-01-01` | `backend/tests/test_pdf_date_jst.py` で PDF の文字を取り出す |
| K2 同じ時刻の見積（`created_at`）の用紙が `Date: 2027-01-01` | 同上 |
| K3 同じ時刻の発注書の用紙に `2027-01-01` があり `2026-12-31` が無い | 同上 |
| K4 境目: `14:59:59+00:00` は当日、`15:00:00+00:00` は翌日 | 同上（部品を直接試す） |
| K5 時差が `+09:00` の値と、時差の無い値も正しい日付になる | 同上（部品を直接試す） |
| K6 用紙の部品2つに `_at[:10]` の切り出しが0件 | 同上（ソースを読む試験） |
| K7 直す前のコードでは K1〜K3・K6 の試験が赤になる | 実装役が直す前に1回流して記録する |
| K8 本番の請求書1件の用紙が画面の発行日と同じ | 反映後に見本Cの請求書で確かめる |

## 代替案

- 呼び出し元で日本時間に変えて渡す: 直す場所が4か所に増え、新しい呼び出し元で漏れる。採らない。
- DB の接続の時間帯を変える: 影響が全機能に及ぶ。採らない。

## リスクと対処

- 今までに発行した請求書の PDF を取り直すと、00:00〜08:59 に発行した分だけ日付が1日後になる。画面の発行日と一致する正しい値で、PO へ伝える。
- PayPal の請求書に添える写しは、送った時に作って保存する（`backend/app/routers/invoices.py:1181`）。保存済みの写しの日付は変わらない。本番の請求書は、テスト用の会社の4件だけ（2027-01-01 に5社の件数を読み取り）なので、お客様への影響は無い。
- 値の形が日付として読めない時は例外になる。値は `isoformat()` の結果だけなので起きない。
- 戻し方: この PR を取り消す PR を出す。DB は変わらない。

## 外部・過去事例の参照と我々への応用

過去の `docs/handoff/fix-import-date-jst/design.md` は、画面の時刻を日本時間と明示して直した。今回は同じ考えを用紙の側に当てる。Python 標準の `zoneinfo` だけで足り、外部の事例は不要。

## 維持の仕組み

守り手: `backend/tests/test_pdf_date_jst.py`（CI の全試験で毎回流れる）。K6 が、切り出しの書き方の再発を止める。

## 設計審査（同じ AI による自己審査。独立した審査ではない）

- 判定: APPROVE
- 根拠: ADR-151 と一致する。呼び出し元5か所すべてが、直す2か所を通る。既存の試験の値（00:00 の時差なし・10:30+09:00）は、変換後も同じ日付である。
- 未解決: K8 は本番反映の後に確かめる。
