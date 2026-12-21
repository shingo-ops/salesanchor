# 受信箱の翻訳を ChatGPT に頼む — 今の状態の確認（草案 2026-12-22）

基準: origin/main 207e640a6。本番は読み取りだけ（変更0）。設計は [design.md](design.md)、例文は [sample-messages.md](sample-messages.md)。

## PO の言葉（2026-12-22）
- 「英訳も和訳も月額のchatgptに依頼する形にする」
- 「テナント00１とテナント004だけにまず実装して小さく試す」（同じ返事で、スタッフも使える・よその会社が加わる前にもう一度聞く、の案を選択）
- 「公式サイトを確認することは禁止する」→ 公式サイトに書かれた利用条件は PO 指示により未確認

## 既存の決まり（docs/adr と docs/specs を翻訳・担当・会話で検索）
| 文書 | 守ること |
|---|---|
| `docs/adr/ADR-1058-ai-job-assignments.md` | AI の担当の正本は DB の担当の表。読む所は1か所 |
| `docs/adr/ADR-110-sa-translation-subsystem.md`・`docs/adr/ADR-110-karte-reference-alignment.md` | 自動送信しない・人が確かめて送る・原文は変えない・用語集を守る |
| `docs/adr/ADR-141-inbound-translation-entry.md` | 受信の翻訳は標準の入口から |
| `docs/adr/ADR-072-tenant-schema-prefix-enforcement.md` | commit の直後に会社の文脈を張り直す |
| `docs/adr/ADR-027-ui-internationalization.md`・`docs/adr/ADR-067-design-token-enforcement.md`・`docs/adr/ADR-144-ui-component-governance.md` | 文字は翻訳キー・見た目はトークン・部品は金型 |
| `docs/specs/inbox/translation-glossary/kgi.md` | 翻訳と用語集の承認済みの合格条件9項目。今回は変えない |
| `docs/handoff/secretary-chatgpt/design.md:195`・`docs/handoff/secretary-chatgpt/design.md:202` | 翻訳を担当の表から読む段は未実施。記録の道に触る便はほかの便と同じ日に出さない |

## 事実
| # | 事実 | 根拠 |
|---|---|---|
| F1 | 翻訳の AI は担当の表を読まず、環境変数か固定値で決まる | `backend/app/services/message_translator.py:50`・`backend/app/services/message_translator.py:51` |
| F2 | 担当の表は仕事ごとに全社で1行。会社ごとの担当は持てない | `migrations/20261103_120000_create_ai_job_assignments.sql`（表 ai_job_assignments。主キーは job_key） |
| F3 | 担当を読む所は1か所。行が無ければ止まる | `backend/app/services/ai_assignment.py:33` |
| F4 | 予算の行が無い会社の翻訳は、AI を呼ばずに止まる。本番で行があるのはテナント4と6だけ | `backend/app/services/message_translator.py:463`・`backend/app/services/message_translator.py:617`、本番の読み取り |
| F5 | AI を待つ前に取引を閉じていない | `backend/app/services/message_translator.py:468`・`backend/app/services/message_translator.py:508`、`backend/app/services/message_translator.py:624`・`backend/app/services/message_translator.py:647` |
| F6 | 和訳は自信が低い時か長い時に、別のモデルなら取り直す。今は両方同じモデルなので取り直しは起きない | `backend/app/services/message_translator.py:481` |
| F7 | ChatGPT の容器の頼み口は秘書用の1つだけ。同時に1本で、重なると 429 を返す | `secretary-codex/server.mjs:224`・`secretary-codex/server.mjs:249` |
| F8 | 容器の本文の上限は16KB、時間切れは80秒 | `secretary-codex/server.mjs:18`・`secretary-codex/server.mjs:15` |
| F9 | 裏の和訳は失敗しても自動で送り直さない（設定はあるが呼び出しが無い） | `backend/app/tasks/translation.py`（translate_inbound_message） |
| F10 | 画面で切り替えられる仕事は秘書だけ。ほかは 409 | `backend/app/routers/super_admin_ai_jobs.py:260` |
| F11 | 秘書は、取引を閉じる→容器を待つ→別の取引で記録、の順。翻訳の手本になる | `backend/app/routers/assistant.py:314`・`backend/app/routers/assistant.py:176` |
| F12 | 翻訳の使用記録はテナント4が1件・テナント6が2件。すべて受信の和訳で gemini-3.5-flash-lite | 本番の読み取り（2026-12-22 06:05 JST） |
| F13 | 1分に届いた受信の最大は、テナント4が3通・テナント1が2通 | 本番の読み取り |
| F14 | 全 migration は配備のたびに先頭から流れる。消した行は `ON CONFLICT DO NOTHING` の登録文で戻ってしまう | `migrations/20261103_120000_create_ai_job_assignments.sql` の冒頭の説明 |
| F15 | PO の Mac の Codex は ChatGPT でログイン済み。版は 0.178.0 で、容器の 0.162.1 と違う | `codex --version`・`codex login status`、`secretary-codex/Dockerfile` |
| F16 | 英訳の処理は相手の番号（lead_id）をすでに受け取るが、記録にしか使っていない。画面も受け口も渡している | `backend/app/services/message_translator.py:598`・`backend/app/routers/translation.py:56`・`frontend/src/lib/messages.ts:317`・`frontend/src/pages/inbox/InboxMessageThread.tsx:697` |
| F17 | 相手の文は会話の表 meta_messages から、相手の番号・受信だけ・消した文を除く形で読んでいる前例がある。手の記録を除く形の前例もある | `backend/app/services/lang_judge.py:55`・`backend/app/routers/leads.py:2508` |
| F18 | 今の Gemini 用の英訳の指示文は「仕事らしい口調を保つ」と決めている。PO は 2026-12-22 にこれを NG とし、相手に合わせる形を選んだ | `backend/app/services/message_translator.py:313` |

## 未確認（どこで確かめるか）
| 項目 | 確かめる時 |
|---|---|
| 相手の文を3通渡した時の訳（1通では確かめ済み） | 便1（同じ43件） |
| 本番の容器の今の稼働とログイン | 便1の前（管理画面の秘書の行） |
| 本番の `TRANSLATION_MODEL_*` の値（F12 の3件は固定値と同じモデル） | 便2の前 |
| お客さんの文を ChatGPT に渡すことが個人情報の説明に入っているか・ChatGPT 側で文が学習に使われない設定か | 便3（入れる操作）の前に PO が確かめる |
