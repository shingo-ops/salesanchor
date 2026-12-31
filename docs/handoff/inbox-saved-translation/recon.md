# recon — 受信した文の和訳が、押すまで画面に出ない

**仕事名**: inbox-saved-translation
**日付**: 2026-12-31
**対象ADR**: ADR-110（関連: ADR-088・ADR-027・ADR-067・ADR-072）
**担当**: Opus（設計）

起点: origin/main `3c8d26699`。行番号はこの時点のもの。

## 1. 起きていること

- 2026-12-31 に会社4へ届いた英語の文は、自動で和訳されて保存された（gpt-6-luna・成功）。画面には原文だけが出て、和訳は出ていない。
- 決まりは `docs/adr/ADR-110-sa-translation-subsystem.md:212`「受信は原文 + 和訳を併記表示」。画面が決まりに合っていない。

## 2. 原因

- 一覧の API `backend/app/routers/leads.py:1029` は、保存済みの訳を返していない。
- 画面 `frontend/src/pages/inbox/InboxMessageThread.tsx:335` の `handleTranslate` は、ボタンを押した時だけ訳を取りに行く。

## 3. 使える物

| 物 | 場所 |
|---|---|
| 訳の正本 | 会社ごとの `message_translations`（`backend/app/services/tenant.py:2048`）。`UNIQUE (message_id, target_language)`、message_id の索引、RLS あり |
| 書く所 | `backend/app/services/message_translator.py` の `_save_translation` だけ |
| 後から1文で重ねる形 | `backend/app/routers/leads.py:1118` 付近のリアクション |
| 訳の見た目 | `frontend/src/pages/inbox/InboxPage.css:530` の `msg-translation`。トークン使用済み |
| 前例 | `frontend/src/pages/company-detail/CompanyConvLogsTab.tsx:128`。原文と違う時だけ訳を出す |
| 後から届く訳 | `backend/app/tasks/translation.py` が保存後に知らせを出し、`frontend/src/pages/inbox/useInboxState.ts:622` が会話を読み直す |
| 読み直し後の位置 | `frontend/src/pages/inbox/useInboxState.ts:766` が一番下へ送る。最後の文の訳も見える |

## 4. 本番の数（2026-12-31・読み取りだけ）

| 会社 | 訳の言語 | 件数 | 原文と同じ訳 |
|---|---|---|---|
| 1 | ja | 5 | 0 |
| 4 | ja | 23 | 5 |
| 4 | en | 14 | 0 |
| 6 | ja | 2 | 0 |

- 訳はすべて受信の文のもの。言語の値は `ja` と `en` だけ。会社3・5は0件で、5社とも表はある。

## 5. 画面の言語

- `frontend/src/i18n.ts` の言語は `ja` か `en`。訳のキーと同じ形。
- かなだけの受信文には `ja` の訳が無い（日本語なので訳さない）。この時は何も出さないのが正しい。

## 6. 別の課題（この仕事では直さない）

- 一覧は古い順に50件まで（`backend/app/routers/leads.py:1061` 以降）。画面は続きを取りに行かない（`frontend/src/lib/messages.ts:206`）。会話が50件を超えると新しい文が出ない読みになる。会社1・4で50件を超える会話は今0件。
