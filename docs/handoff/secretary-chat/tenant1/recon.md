# 秘書チャット テナント1でも使えるようにする — 現在地

親: [../design.md](../design.md)（§4・§11 段5）／ ADR-1056。調べた基準は origin/main `aba078ae5`（2026-12-23）。

## 1. PO の言葉（2026-12-23）
- 「テナント001にチャット機能が実装されていないので実装してくれ」

## 2. 分かったこと（事実）
- 画面の部品は全社共通で、もう本番にある。出す条件は `frontend/src/features/secretary/useSecretaryAccess.ts:17-21` の 4 つ（会社の入口 `secretary_chat`・super admin・`customers.view`・`invoices.create`）。裏側の口も同じ 4 つ（`backend/app/routers/assistant.py:93-102`）。
- 会社の入口の正本は `public.tenant_features`。行を入れる手順は `migrations/20261101_120000_enable_secretary_chat_tenant4.sql:9-11` の 1 本だけで、テナント 4 の行しか入れない。
- 本番の読み取り（2026-12-23 06:15 JST、AUDIT sha 1965a004de1a）: `secretary_chat` の行はテナント 4 の 1 行だけ。テナント 1 の行は無い。これが、001 で印が出ない理由。
- 本番の読み取り（同 06:15 JST、AUDIT sha 188251e98e5e）: super admin で有効な人はテナント 1 の id 1 と、テナント 4 の id 3 の 2 人だけ。
- 本番の読み取り（同日）: id 1 の役割は「オーナー」（`system_key` = `owner`）。
- オーナーの権限は、権限の表から計算した分が自動で足される（`backend/app/auth/dependencies.py:571-573`）。

## 3. id 1 の持ち主（前の設計の未確認 U5）
- 前の設計は「id 1 が PO 本人のものだと PO が答えてから足す」と決めていた（[../design.md](../design.md) §4）。
- 2026-10-30 に PO が「tenant1のオーナーのメールアドレス」を自分の宛先へ変えるよう頼み、PO 本人が変更を実行した。
- 2026-12-23 に PO が、001 の画面で秘書が出ないことを知らせ、001 に入れるよう頼んだ。001 で条件を満たせる人は id 1 だけ。
- この 2 つをもって、前の設計の条件は満たされたと読む。PO が「id 1 は自分だ」と文字で答えた記録は無い。

## 4. 確かめていないこと
- id 1 の権限 2 つを本番の表で直接読むこと。読み取りの道が文の中の語を書き込みと見なして断ったため、コードの決まりで確かめた。反映のあと、PO の画面に印が出ることで確かめる。

## 5. 既存 ADR
- ADR-1056（秘書チャット）・ADR-135／ADR-136（migration の GO）・ADR-1003（委任の GO）。新しい ADR は作らない。
