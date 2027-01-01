# recon.md — 使うほど手直しが減る翻訳（受信箱 翻訳・用語集）

> この文書は何か（専門用語なしの1行）:
> 翻訳を育てる仕組みを設計する前に、今のコードと本番のデータを確かめた記録。

調べた日: 2026-12-31。コードは origin/main `08711d340`。本番DBは読み取り専用の道で数えた（本文は読まず、件数だけ）。
親: [README](../../specs/inbox/translation-glossary/README.md) ／ 使う側: [design.md](../../specs/inbox/translation-glossary/design.md) ／ 合格基準: [kgi.md](../../specs/inbox/translation-glossary/kgi.md)

## 1. 着手前に探した既存の決まり

| 決まり | 今回に効く点 |
|---|---|
| `docs/adr/ADR-SA-17-*.md:44,67,72,88-91` | 会社専用→全社共通→AIの順。全社共通への自動の格上げは禁止。運営の承認が必須。出所は運ばない |
| ADR-110（SA翻訳サブシステム） | 送る前に人が確認する |
| ADR-1077 | 秘書の決まりは「案→人が承認→効く」。別のベクトルDBは採らない |
| ADR-1096 / ADR-1058 | 会社ごとの翻訳AI。割り当ての正本はDB |
| ADR-072 / ADR-1063 | 会社の切り替えと行ごとの見え方（RLS） |
| ADR-027 / 067 / 144 / 1071 | 画面の文言・色・部品・失敗の文 |

`docs/adr/FEATURE-INDEX.md:46` に翻訳の行がある。

## 2. 今のコード（事実）

| # | 事実 | 場所 |
|---|---|---|
| C1 | 用語集の表はある。1行が1方向で、別名の列が無い | `migrations/20260604_220000_create_translation_glossary.sql:16-33` |
| C2 | 一意の決まりは `(tenant_id, source_term, language_pair)`。全社共通は tenant_id が空なので、同じ語が何度でも入る | 同 `:29` |
| C3 | 翻訳のたびに、用語集を**全部**AIへ渡す。文に出た語だけを選ぶ仕組みは無い | 古い用語集のサービス translation_glossary の57・118行目（main e9c1f916 の時点。受け口のPRで削除）、`backend/app/services/message_translator.py:722,1035` |
| C4 | 商品マスタから用語集へ写す受け口がある（写し＝正本が2つになる）。しかも読もうとする `name_ja` 列は本番の products に無い | 同じサービスの308〜329行目（main e9c1f916 の時点。受け口のPRで削除）、`backend/app/routers/translation.py:368`（main e9c1f916 の時点の行番号） |
| C5 | 用語の追加・変更・取り消しは `messaging.send` を持つ人なら誰でもできる。全社共通を作る受け口は無い | `backend/app/routers/translation.py:264,300,349,370`（main e9c1f916 の時点の行番号） |
| C6 | 用語集の画面は無い。呼び出す関数だけある | `frontend/src/lib/messages.ts:354-394` |
| C7 | 英訳の下書きは「元の日本語・AIの訳・人が確定した訳」を1行で残す。送信後に `is_edited` と送信の番号も入る | `backend/app/services/tenant.py:2260`、`backend/app/routers/leads.py:2207-2220` |
| C8 | 過去の手直しは次の翻訳に使っていない。渡すのは用語集と、同じ相手の直近3通だけ | `backend/app/services/message_translator.py:756,1035` |
| C9 | ChatGPTの箱が受け取る欄は決まっている。用語は今の `glossary` 欄（文字）で渡せる。手本や決まりの欄は無い | `secretary-codex/server.mjs:53,275` |
| C10 | 指示文を組む処理は2か所にあり、1文字も違えてはならない | `backend/app/services/translation_prompts/compose.py`、`secretary-codex/server.mjs:247`、`backend/app/services/translation_prompts/compose-cases.json` |
| C11 | 低い自信の印と、あやしい語の一覧は、送信前の画面に出る | `frontend/src/pages/inbox/OutboundTranslationPreview.tsx:117-130` |
| C12 | 文字のそろえ方の正本は `normalize_en`。当たったかどうかだけを返し、文の何文字目かは返さない | `backend/app/services/tcg_analyzer_svc.py:255,291,513` |
| C13 | 承認式の表の手本がある | `migrations/20261113_100000_create_secretary_rules.sql`、`backend/app/services/secretary_rules.py` |
| C14 | 受け取った文の訳は、自信の数を保存している。受け口はそれを返さず、画面にも出ない。あやしい語の一覧は保存していない | `backend/app/services/message_translator.py:175-204`、`backend/app/routers/leads.py:1553-1559` |
| C15 | 所有者と管理者の権限は、権限の一覧から計算される。一覧に1行足せば届く | `backend/app/auth/system_roles.py:1-5` |
| C16 | 反映後の点検が、古い用語集の表の見え方の決まりを数え、会社の間の見え方と書き込みの拒否も同じ表で試している | `scripts/smoke_test_post_deploy.sh:14-34,49-96` |
| C17 | 言語の選択は日本語と英語の2つだけで、画面の文言と訳の言語を兼ねている。保存先は `public.users.locale` | `backend/app/routers/staff.py:212-232`、`migrations/053_add_users_locale.sql:5`、`frontend/src/pages/account-settings/PreferencesSection.tsx:76-85` |
| C18 | 保存済みの訳を会話に自動で出すのは、受け取った文だけ。送った文には付かない | `backend/app/routers/leads.py:1172-1194`、`frontend/src/pages/inbox/InboxMessageThread.tsx:338-344` |
| C19 | 届いた文を自動で訳す先は、日本語に固定 | `backend/app/services/inbound_translation.py:15` |
| C20 | 会社の分け方（RLS）の点検は、`tenant_id` 列を持つ表だけを見る | `backend/app/ops/tenant_rls_checks.py:12-22` |
| C21 | 送った後、下書きの行に送ったメッセージの番号と、直したかどうかが入る。元の文も同じ行にある | `backend/app/routers/leads.py:2207-2220`、`backend/app/services/tenant.py:2260-2277` |

## 3. 本番のデータ（2026-12-31）

| 項目 | 数 |
|---|---|
| 用語集の登録 | 0件 |
| 英訳の下書き（004 / 001） | 1件 / 0件。手直しは0件 |
| 004の会話 | 受信27件・送信1件 |
| 使用中の商品 | 1,449件。英語名あり603件・なし846件（ヴァイス450・遊戯王159・ユニオンアリーナ109ほか）。ポケモン・ONE PIECE・ドラゴンボール・ガンダムは「なし」0件 |
| 状態の定義 `condition_definitions` | 8件。日本語名と英語名がすべてある |
| 単位 `line_units` | 10件。日英名あり6件 |
| PostgreSQL | 16.13。`pg_trgm` は入っている。ベクトル検索は入れられる一覧に無い |

文字の似かた検索（`similarity`）は本番の日本語で動いた。

| 比べた文 | 値 |
|---|---|
| 「在庫はありますか」と「在庫ありますか」 | 0.55 |
| 「送料はいくらですか？どの国に送りますか」と「どの国へ送ればいいですか」 | 0.19 |
| 「在庫はありますか」と「発送は明日です」 | 0.00 |

言い回しが違うと値は低い。手本の足切りの値は、記録が貯まってから測って決める。

## 4. 設計を変えた発見

1. **出品文の仕分け用の語は、会話の翻訳に流用できない。** `line_conditions` の語には「ダメ」「美品」「痛み」「状態B」が「傷あり」の印として入っている。仕分けでは正しい。会話で使うと「ダメです」が Damaged になる。
2. 「シュリ付き」「シュリなし」はこの仕分け用の語に入っている。ただし発見1のため、丸ごとは使わない。
3. 商品の検索語も同じ。数字だけの「151」や、2商品以上で共有する語が205件ある。会話の値段や個数に当たる。
4. ポケモンの名前は、日常の普通の言葉と同じつづりの物がある。強制の訳にすると誤る。
5. 状態の「封」と「損傷」は、定義8件の組み合わせで表せる（SEALED / NO_SHRINK / OPENED と DAMAGED）。新しい列は要らない。

## 5. 未確認

- gpt-6-luna での43例文の測定（過去の測定は別のモデル）。
- 無料版ChatGPTの1日の回数の上限。
- 手本・決まりを足した時の、当社での効き目。記録がまだ無い。
