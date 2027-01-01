---
mode: handoff
---
# 実装カード PR4b: 用語カードの受け口（会社・運営）と、古い用語集の受け口の撤去

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4（G6・G7・G12・G15・G18・G19）・§8・§12／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。用語カードは段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 着手の前提: 用語カードの表（カード PR3）と、語の選び方（カード PR4a）の枝を取り込んであること（この枝には取り込み済み）。
- 分け方: 設計 §8 の4番目の後ろ半分。画面・「用語に登録」・数の印・月ごとの4つの数は PR5 で作る。このカードでは作らない。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（用語の受け口を新しい物に入れ替える） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順4・手順5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main 4c1c9cb7f。

## 1. 目的

- 送る人が用語の案を出し、認める権限のある人が認めた語だけが翻訳に効くようにする。
- 会社が「全社共通に提案」し、運営が認めたら、会社の情報を写さずに全社共通のカードを作る。
- 誰でも用語を変えられる古い受け口を外す。古い表は消さない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をするか |
|---|---|
| `backend/app/services/translation_term_cards.py`（新規） | カードと語の読み書き。書き込みの SQL はここだけ |
| `backend/app/schemas/translation_terms.py`（新規） | 受け口の入れ物 |
| `backend/app/routers/translation_terms.py`（新規） | 会社の受け口 |
| `backend/app/routers/super_admin_translation_terms.py`（新規） | 運営の受け口 |
| `backend/app/main.py` | 新しい2つの受け口を登録。165行の説明文も合わせる |
| `backend/app/services/translation_terms.py` | 冒頭の説明だけ直す（「翻訳に渡すために読む SQL はこのファイルにだけ書く。書き込みと一覧は `translation_term_cards.py`」） |
| `backend/app/routers/translation.py` | 古い用語集の5つの受け口・入れ物・import・冒頭の説明を外す。`outbound-preview` と `outbound-confirm` は変えない |
| `backend/app/services/translation_glossary.py` | 消す（`git rm` を使う） |
| `backend/app/realtime/topics.py` | 古い4行を外し、新しい書き込みの受け口を `_PENDING` で載せる |
| `backend/tests/test_translation_glossary.py` | 消す（`git rm` を使う） |
| `backend/tests/test_translation_terms.py` | `format_glossary_for_prompt` に頼る比べ方を、期待する文字を直に書く形へ直す |
| `backend/tests/conftest.py` | `ALL_TEST_PERMISSIONS` に `translation.terms.manage` を足す |
| `backend/tests/test_translation_term_cards_pg.py`（新規） | 本物の PostgreSQL の試験 |
| `backend/tests/test_translation_terms_router.py`（新規） | 受け口と権限の試験 |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 新しい PostgreSQL の試験の登録（見張りが求める時だけ） |
| `frontend/api-contract/openapi.json` | 書き出し直す |
| `frontend/src/lib/messages.ts` | 古い用語集の型と関数を外す |
| `frontend/src/lib/apiErrorReason.ts` | §3-6 の理由コードを足す |
| `frontend/src/locales/ja.json`, `frontend/src/locales/en.json` | 理由の文を足し、使用0件の古い `glossary` の区画を外す |
| `frontend/src/constants/menuPermissions.ts` | chat の行の keys に `translation.terms.manage` を足す |
| `frontend/src/pages/roles/rolePermissionRows.test.ts` | 一覧に `["translation.terms.manage", "メッセージ"]` を足す |

触らないもの: `migrations/`、表 `translation_glossary` とその試験（`test_rls_translation_glossary.py`・`test_rls_invariants.py`・`rls_bootstrap.py`）、`scripts/`、`.github/`、翻訳の指示文、`docs/`。
今ある試験で、受け口の増減により期待値がずれる物があれば、その期待値だけ直してよい。名前と理由を報告に書く。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. サービスの作り

- 手本は `backend/app/services/secretary_rules.py`。SQL はこのファイルだけに書く。commit は呼ぶ側。`text()` の定数を先頭に並べる。値は必ず束縛して渡す。
- 持ち主は `owner_key` で表す。会社は会社の番号、全社共通は 0。RLS に加えて、すべての SQL の WHERE に `owner_key = :owner_key` を書く。提案の確認だけは §3-4 の条件にする。
- `word_norm` は `translation_terms.normalize_term` で作る。同じ物をもう1つ作らない。
- カードを変える動きは、必ず最初に `SELECT … FOR UPDATE` で1枚を握る。無ければ 404、状態が違えば 409。
- カードか語を変えたら `updated_at` も新しくする。
- 認める・断る・外す・直すの時は `decided_at`・`decided_by` を同じ書き込みで入れる（DB の決まり `(status='candidate') = (decided_at IS NULL)`）。

### 3-2. カードの動き

| 動き | 決まり |
|---|---|
| 案を出す | カードと語を1つの取引で作る。語は1〜20個。状態は candidate、share_status は none |
| 語を足す・消す | candidate だけ。それ以外は 409 `term_wrong_status` |
| 認める | candidate だけ。呼ぶ側が見ていた `updated_at` を `expected_updated_at` で受け、今の値と違えば 409 `term_changed`。見た後に語が変わったカードを、知らずに認めないため |
| 断る | candidate → rejected |
| 外す | approved → removed。同じ1回の UPDATE で share_status を none に戻す |
| 直す | approved だけ。古い方を外してから、新しい1枚を作って認める。1つの取引。どこかで失敗したら全部戻る。新しい方の share_status は none |
| 提案する | approved の会社のカードだけ。share_status が none・rejected → requested。商品につないだカードは、共通の商品の時だけ。違えば 409 `term_product_not_shared` |
| 取り下げる | requested → none |

中身の決まり（案を出す時に確かめる。語がそろっているかは、認める時と直す時に確かめる）:

- 状態の定義と商品の両方は入れられない。状態につなぐカードは kind が state、商品につなぐカードは kind が name。
- マスタにつないだカードに正式な語（official）は入れられない。別名（alias）が1つ以上要る。
- つながないカードは、日本語（ja か both）と英語（en か both）の正式な語がそろうまで認められない。409 `term_words_incomplete`。
- 日本語と英語の正式な語が1文字も違わず同じ時は、サービスが both の1行にまとめる。綴りが違うのに `word_norm` が同じ時は、まとめずに 409 `term_word_duplicate`。
- 商品は `products` を普通の SELECT で探し、「共通か自社」で使用中の物だけ許す。全社共通のカードは共通の商品だけ。使用中の見分け方は `translation_terms.py` のマスタの読み方と同じにする。状態の定義も同じ。見つからなければ 409 `term_master_not_found`。
- 語は、前後の空白を落とした後に、100字以内・制御文字なし。`normalize_term` の後に2文字以上で、文字を1つ以上含む。U+00A0 などの特殊な空白だけの語もここで断る。どれも 422。
- メモは200字以内・制御文字なし。空は NULL にする。

### 3-3. DB が断った時の返し方

- `IntegrityError` は、制約の名前で分ける。取り出し方の手本は `backend/app/routers/units.py` の `constraint_name`。
- `uq_translation_term_words_approved_word`・`uq_translation_term_words_card_word`・`uq_translation_term_words_official_ja`・`uq_translation_term_words_official_en` は 409 `term_word_duplicate`。
- それ以外は 409 `conflict_constraint`（今ある言葉）。記録には制約の名前だけを残し、語や値は出さない。
- 会社の受け口は、断る前に `rollback` し、`reset_tenant_context` で会社の番号を張り直す。

### 3-4. 会社の受け口（`/api/v1/translation/terms`）

| 受け口 | 権限 |
|---|---|
| GET `/translation/terms` 一覧 | `messaging.view` |
| POST `/translation/terms` 案を出す | `messaging.send` |
| POST `/translation/terms/{card_id}/words` 語を足す | `messaging.send` |
| DELETE `/translation/terms/{card_id}/words/{word_id}` 語を消す | `messaging.send` |
| POST `/translation/terms/{card_id}/approve`・`/reject`・`/remove`・`/replace` | `translation.terms.manage` |
| POST `/translation/terms/{card_id}/propose`・`/withdraw` | `translation.terms.manage` |

- 一覧は、自社の全部のカードと、全社共通の approved のカードだけ。新しい順。`status`・`q`（`normalize_term` した部分一致。`%` と `_` は文字として扱う）・`limit`（1〜100、普段は50）・`offset`。`total` も返す。
- 1枚の返す中身: 番号・`scope`（company / shared）・kind・status・share_status・メモ・状態の定義と商品の番号・`master_ja`・`master_en`・`master_inactive`・語の一覧・作った日時・決めた日時・`updated_at`。人の番号は返さない。全社共通のカードの share_status とメモは空で返す。
- マスタの名前は、その時にマスタから読む。写しを持たない。
- 会社の受け口は、全社共通のカードを変えられない。番号を指定されても 404。
- 会社の受け口から share_status を approved・rejected にする道は作らない。
- 書き込みは、同じ取引で会社の監査の記録に残す（`record_audit_log`。会社の番号は `get_current_tenant` の値）。語とメモの中身は記録に入れず、番号・動き・前後の状態だけを入れる。
- 会社の受け口と翻訳の道では、運営の文脈を張らない（G12）。

### 3-5. 運営の受け口（`/api/v1/super-admin/translation-terms`）

- 全部に `require_super_admin`。形の手本は `backend/app/routers/super_admin_condition_defs.py` と `backend/app/routers/admin.py`（try / except で rollback / finally で戻す）。
- 文脈の順番は「`clear_tenant_context` → `set_operator_context`」。逆にすると、未提案のカードが運営に見える（G19）。finally で `reset_operator_context` を呼ぶ。
- 全社共通のカード: 一覧・作る・語を足す・語を消す・認める・断る・外す・直す。会社と同じサービスを `owner_key` 0 で呼ぶ。提案と取り下げは無い。
- GET `/super-admin/translation-terms/proposals`: share_status が requested のカード。返すのは、カードの番号・kind・状態の定義と商品の番号と名前・語・`updated_at` だけ。会社の番号・名前・人・メモは返さない（G19）。
- POST `/super-admin/translation-terms/proposals/{card_id}/approve`: `expected_updated_at` を受ける。①提案の行を握る ②全社共通のカードを新しく作る（写すのは kind・状態の定義の番号・商品の番号・語だけ） ③新しいカードを認める ④元の行の share_status を approved にする。1つの取引。
- POST `…/proposals/{card_id}/reject`: share_status を rejected にする。
- 会社の行に運営が書く列は share_status・decided_at の2つだけ。UPDATE 文にほかの列を書かない。会社の行の語は書かない。
- 同じ語が全社共通にもうあれば 409 `term_word_duplicate`。元の行は requested のまま残る。
- 運営の監査の記録: 作った全社共通のカードの番号と動きだけ。会社と元のカードの番号は残さない。断った時は、動きだけを残す。
  書く時は、同じ取引の中で `reset_operator_context` → `reset_tenant_context(db, current_user.tenant_id)` → `record_audit_log` → commit の順にする。

### 3-6. 理由の文

`frontend/src/lib/apiErrorReason.ts` と `ja.json`・`en.json` の `apiError` に足す。`en.json` は同じ意味の英語。

| コード | 日本語の文 |
|---|---|
| `term_not_found` | この用語が見つかりません。画面を読み込み直してください。 |
| `term_wrong_status` | この用語の状態が変わっています。画面を読み込み直してください。 |
| `term_changed` | 開いた後に、この用語の中身が変わりました。画面を読み込み直して、もう一度確かめてください。 |
| `term_word_duplicate` | 同じ語がもう登録されています。登録済みの用語を確かめてください。 |
| `term_words_incomplete` | 正式な語が日本語と英語でそろっていません。足りない語を足してください。 |
| `term_master_not_found` | 選んだ商品か状態が使えません。選び直してください。 |
| `term_product_not_shared` | 自社だけの商品につないだ用語は、全社共通に提案できません。 |

404 は `term_not_found` を使う。422 は今ある入力の誤りの返し方に従う。

### 3-7. 試験

本物の PostgreSQL（`test_translation_term_cards_pg.py`。土台と後片付けは `test_translation_terms_pg.py` と `test_secretary_rules_service_pg.py` に合わせる。表の定義は写さない。アプリの役割で流す）:

1. G18 の6つ: 「BOX」と「box」を別のカードで認める → 断る／case と cases も同じ／認めたカードに語を足す → 断る／提案中のカードを外す → 外れて提案も消える／提案中のカードを直す → 新しい1枚だけが効く／運営が提案を認める → 正しく終わる。
2. 直す途中で語が重なったら、古いカードが approved のまま残る。
3. G15: 会社 A が提案 → 運営が認める → 会社 B の `load_terms_block` にその語が出る。新しいカードの行に、会社 A の番号・人・メモが無い。
4. G19: 運営に、提案していない会社のカードと語が見えない。先に会社 A の文脈を張ってから運営の受け口と同じ順番で切り替えても見えない。
5. 運営が決めた後、会社の行は share_status・decided_at 以外の全部の列が前と同じ。
6. G6・G7: 会社 B から会社 A のカードを番号で指定して、見る・認める・外す・提案するが全部 404。案・断った・外したカードの語は `load_terms_block` に出ない。
7. 会社 A が会社 B の商品の番号でカードを作る → `term_master_not_found`。自社だけの商品のカードを提案 → `term_product_not_shared`。
8. 認める前に語が変わった → `term_changed`。

受け口（`test_translation_terms_router.py`。手本は `test_assistant_rules_router.py`）:

9. `messaging.send` だけの人: 案は出せる。認める・外す・直す・提案は 403。`messaging.view` だけの人は一覧だけ。
10. G12: 会社の人が運営の受け口を全部呼ぶ → 全部 403。会社の受け口のファイルに `set_operator_context` の語が無い。
11. 提案の一覧の答えの項目名が、決めた物と完全に同じ（会社・人・メモの項目が無い）。
12. 特殊な空白だけ・1文字・数字と記号だけ・101字・制御文字・21個の語 → 422。
13. 古い5つの受け口が登録されていない。`outbound-preview` と `outbound-confirm` は残っている。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルは Write / Edit で書く。
- 消してよいのは §2 で「消す」と書いた2つのファイルだけ。掃除は不要。Python は python3.12 を使う。
- SQL は試験の中だけで流す。データベースを作らない・立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-api --claude
    cd 作業場所 && git merge origin/release/translation-term-api
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-7 を作る。

手順4 返事の形を書き出し、試験を流す
    cd 作業場所/backend && ENVIRONMENT=test python3.12 -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npx tsc --noEmit -p tsconfig.json
    cd 作業場所/frontend && npx vitest run src/lib/apiErrorReason.test.ts src/pages/roles/rolePermissionRows.test.ts src/constants
    cd 作業場所/backend && python3.12 -m pytest tests/test_translation_term_cards_pg.py tests/test_translation_terms_router.py tests/test_realtime_topics.py tests/test_api_error_reason_sync.py tests/test_shared_db_cleanup_lock_guard.py -q
    cd 作業場所/backend && python3.12 -m pytest tests -q -k "translat or glossary or inbound or outbound or permission"
    cd 作業場所 && python3.12 scripts/check_test_schema_dup.py
    期待する出力: 失敗0件。skipped は数と理由を報告に書いて続ける。最後の命令は exit 0。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `feat: 用語カードの受け口を作り、古い用語集の受け口を外す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-api
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 同じ語が2つ効かない。外す・直す・提案が正しく動く（G18 6件中6件） | 試験 1・2 |
| 提案した語が別の会社で効き、提供した会社が出ない（G15） | 試験 3 |
| 提案していない会社のカードが運営に見えない（G19） | 試験 4・11 |
| 運営が会社の行で変える列は2つだけ | 試験 5 |
| 他社のカードを見る・変えることができない（G6・G7） | 試験 6・7 |
| 見た後に変わったカードを認められない | 試験 8 |
| 権限の無い人が認められない。会社の人が運営の受け口に入れない（G12） | 試験 9・10 |
| 使えない語を断る | 試験 12 |
| 古い受け口が無く、送信前の訳の受け口は残る | 試験 13 |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: backend/app/routers/translation_terms.py, backend/app/main.py`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- 本番へ出すのは、用語カードの表・権限の行 `translation.terms.manage`・語の選び方（PR4a）が本番にあることを確かめた後。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR4b を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR4b（用語カードの受け口）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
