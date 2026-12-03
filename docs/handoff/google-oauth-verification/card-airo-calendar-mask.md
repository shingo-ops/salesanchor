# 実装カード: ai_ro から予定の中身の5列を外す

- 設計: `docs/handoff/google-oauth-verification/design-airo-calendar-mask.md`（§3 が変更の中身・§4 が触らない範囲）
- PO 承認: 方向を PO が「1」で承認（2026-12-03 JST）。実装は PO の委任に基づき Opus が発行する。
- 触るファイルは次の3つだけ:
  - `migrations/20261017_130100_create_ai_ro_views.sql`（設計 §3-2 の変更前→変更後のとおり。ほかの行は変えない）
  - `backend/tests/ops/test_ai_ro_views.py`（設計 §3-3 の試験を末尾に1つ足す）
  - `docs/adr/ADR-1024-ai-readonly-db-path.md`（設計 §3-4 の節を末尾に足す）。そのあと `node scripts/generate-adr-index.js` を流し、`docs/adr/README.md` に差分が出たら一緒に入れる

## 想定される分岐
- `deny constant text := ...` の行が設計の変更前と1文字でも違う → 止まって `NEEDS_DECISION:`。
- `:34-41` の SELECT の形が設計の変更前と違う → 止まって `NEEDS_DECISION:`。
- 試験の補助（`_make_table`・`_rebuild_views`・`_rows`）の名前や引数が違う → 既存の `test_bank_account_number_and_iban_are_hidden` と同じ使い方に合わせる。合わせられなければ止まる。

## 確かめ（実装役が行い、生の出力を最後の報告に貼る）
| 基準 | 確かめ方 |
|---|---|
| C1 deny の文字は変わらない | `git diff origin/main -- migrations/20261017_130100_create_ai_ro_views.sql` に `deny constant` の行の削除が無い |
| C2 hide の一覧が5列 | `grep -o "'calendar_events\.[a-z_]*'" migrations/20261017_130100_create_ai_ro_views.sql` が title・description・location・meet_url・recurrence_rule の5行 |
| C3 差分のファイル | `git diff --name-only origin/main...HEAD` が上の3つ（と `docs/adr/README.md`）と設計・カード・台帳だけ |
| C4 Python の文法 | `python3 -m py_compile backend/tests/ops/test_ai_ro_views.py` が成功 |
| C5 試験 | 手元では回さず CI に任せる（「未実行（CI で確かめる）」と書く） |

迷ったら止まり、`NEEDS_DECISION:` で返す。
