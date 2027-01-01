---
mode: handoff
---
# 実装カード PR4a: 認めた用語を選んで翻訳に渡す・数の食い違いを知らせる

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4（G5〜G11・G16・G16b・G17）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。用語カードは段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 着手の前提: 受信の印（カード PR2）と用語カードの表（カード PR3）の枝を取り込んであること（この枝には取り込み済み）。
- 分け方: 設計 §8 の4番目を2つに分ける。このカードは「語を選んで翻訳に渡す所」と「数の見張り」だけ。用語カードの受け口・権限・古い用語集の受け口を外すことは、次のカード PR4b で行う。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（訳の前後の機械の仕事だけ。登録の画面と受け口は別） |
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

基準: origin/main 101fbba3c。

## 1. 目的

- 会社が認めた言葉と、マスタの正式な名前だけを、文に当たった時に翻訳のAIへ渡す。
- 逆の意味になる語（「シュリンク付きではない」の「シュリンク付き」など）は渡さない。
- 訳で数が変わったら、送る前に気づけるように、受け口の返事に入れる。画面の印は PR5 で作る。
- 今の用語集は本番で0件。用語カードも0件で始まる。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| backend/app/services/translation_terms.py（新規） | 語をそろえる・当てる・AIへ渡す文字を作る |
| backend/app/services/translation_number_check.py（新規） | 数の見張り |
| `backend/app/services/message_translator.py` | 古い用語集の代わりに、上の文字を渡す |
| `backend/app/routers/translation.py` | `outbound-preview` の返事に `number_mismatch` を足す（glossary の受け口は触らない） |
| `frontend/src/lib/messages.ts` | `OutboundPreviewResponse` の型に同じ欄を足す |
| `frontend/api-contract/openapi.json` | §5 手順4 の命令で作り直す（手で書かない） |
| backend/tests/test_translation_terms.py（新規） | 語の選び方の試験 |
| backend/tests/test_translation_terms_pg.py（新規） | 本物の PostgreSQL の試験 |
| backend/tests/test_translation_number_check.py（新規） | 数の見張りの試験 |
| backend/tests/fixtures/translation_number_cases.json（新規） | 正しい43件（下の §3-5） |
| `backend/tests/` の今ある試験 | §3-6 の追随だけ。確かめる中身を弱めない |

触らないもの: 指示文（`backend/app/services/translation_prompts/` の全部）・`secretary-codex/`・`backend/app/services/translation_glossary.py`・`backend/app/realtime/topics.py`・`migrations/`・`scripts/`・`.github/`・画面の部品・ADR と仕様書・`docs/specs/inbox/translation-glossary/ideal-state.md` と `kgi.md`・本番のデータ。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 語の置き場と読み方

- 用語の表とマスタを読む SQL は `translation_terms.py` にだけ書く。書き込みはしない。commit もしない。手本の書き方は `backend/app/services/secretary_rules.py`。
- 入口は1つ: `async def load_terms_block(db, tenant_id, text, target_language) -> str`。AIへ渡す文字を返す。当たる語が無い時と、訳す先が `ja` でも `en` でもない時は空文字。
- 当てる処理は、DBを使わない純粋な関数に分ける（試験しやすくするため）。
- 読む物:
  - `public.translation_term_cards` と `public.translation_term_words` の `approved` だけ。
  - マスタは `products`（`name`・`name_en`）・`tcg_series_master`（`name_ja`・`name_en`）・`condition_definitions`（`name`・`name_en`）・`line_units`（`name_ja`・`name_en`）の、使用中の行だけ。
- `tenant_id` の列がある表は、行の見え方（RLS）に加えて、WHERE でも「空（全社共通）か自分の会社」に絞る。
- 用語カード・マスタの名前を、コードや別の表に写さない。毎回その表から読む。
- 読むのに失敗した時、黙って「語なし」にしない。例外はそのまま上へ渡す。
- 語・文・訳を記録（ログ）に出さない。30件を超えた時は、会社の番号と超えた件数だけを記録する。

### 3-2. 渡す先の言葉の決め方

- つながないカード: 訳す先の言語の正式な語（`lang` が `both` の正式な語も使える）。
- 状態の定義につないだカード: `condition_definitions` の、訳す先の言語の名前。
- 商品につないだカード: `products` の、訳す先の言語の名前。
- つないだ先の行が使用中でない、または訳す先の言語の名前が空なら、そのカードは使わない。
- マスタの語も、訳す先の言語の名前が空なら使わない。
- 当てる側は、日本語と英語の両方の語を、文の言語に関係なく使う。

### 3-3. そろえ方・当て方・否定

design.md §2-2 の「語の選び方」を、1から6までそのとおりに作る。細かい決まり:
- 場所取りを先に全部終える。順番は、カード（長い語から。同じ場所で同じ語なら会社が共通に勝つ）、次にマスタ（長い語から）。その後で、当たった場所ごとに否定を見る。
- 否定で渡さない場所も、取ったままにする。短い語に取り直させない（「未開封」を渡さない時に、別の短い語を当てない）。
- 同じカードが2か所で当たり、片方だけ否定なら、そのカードは渡さない。逆の意味になる危険を避けるため。
- 会社のカードと全社共通のカードが同じ語なら、会社の1枚だけを使う。
- 1つの名前が、訳す先の言語で2つ以上の違う名前を指すマスタの語は使わない。
- 英数字の語が3文字以下なら、マスタの語としては使わない。カードの語は、人が認めた物なので使う。
- 英語の否定は、曲がった引用符をそろえた後の `isn't` のような形も拾う（`n't` で終わる語）。
- 特定の例文だけを通す分岐を書かない。決まりで通らない例が出たら `NEEDS_DECISION:` で報告する。

### 3-4. AIへ渡す文字と、翻訳への差し替え

- 形は次のとおり。片方の区分に語が無ければ、その見出しごと出さない。

```text
## 必ず守る用語（左の語は、必ず右の語で訳す）
- リザードンの別名 → Charizard

## 文がその物・その状態を指している時だけ使う用語
- シュリンク付き → Sealed
```

- 上の区分は name のカード。下の区分は state のカードとマスタの語。
- 左は、登録された語をそのまま（そろえる前の形）。右は §3-2 の言葉。どちらも、改行と続く空白を1つの空白にしてから入れる。前後の空白は取る。
- 並びは文に出た順。同じ「左 → 右」の行は1つにする。最大30行で、カードの行を先に残す。
- メモ・会社の番号・カードの番号は入れない。
- `message_translator.py` の `load_glossary` と `format_glossary_for_prompt` を使う所を、全部 `load_terms_block` の文字1本に替える（和訳と英訳・初回と取り直し・Gemini と外の道の全部）。引数の名前は `glossary_block: str` にそろえる。
- 読むのは、今と同じく commit の前。1回の翻訳で読むのは1回だけ。取り直しでは同じ文字を使い回す。
- 3つの道（Gemini・OpenAI API・ChatGPT）に、同じ文字が渡る。空文字の時の指示文は、今の「用語集が0件の時」と1文字も違わない。
- 当てる文は、訳す文だけ。相手の前の文（`customer_messages`）には当てない。

### 3-5. 数の見張り

- 入口は1つ: `find_number_mismatch(source: str, translated: str)`。足りない数（元の文だけにある）と、余分な数（訳だけにある）を、文字の一覧で返す。AIもDBも使わない。
- `outbound-preview` の返事に `number_mismatch` を足す。形は `{"missing": ["12"], "extra": ["10"]}`。食い違いが無い時も、空の一覧2つで必ず返す。
- 送信は止めない。下書きの表には保存しない。数を記録（ログ）に出さない。
- 数の読み方:
  - 全角と半角をそろえ、桁区切りを取る。「1万8500」「1.85万」「18,500」「18.5k」は同じ数。千・億・thousand・million も同じ考え方で読む。
  - 小数は値で比べる（「1.50」と「1.5」は同じ）。先頭の0は無視する（「05」と「5」は同じ）。
  - 比べるのは値だけ。通貨や単位の違いは見ない。
- 数字で書かれた数は、相手の文に同じ値が無ければ食い違いにする。相手側は、次の「言葉で書かれた数」でも満たせる: 英語の数詞（one・first・dozen・a couple など）、漢数字、英語の月の名前、午前午後の時刻（「3pm」は 3 と 15 の両方）。
- 「言葉で書かれた数」だけが片方に余っていても、食い違いにしない（「one more thing」「一番」などで誤るため）。
- 正しい43件: 元の文は `docs/handoff/inbox-translation-chatgpt/trial-inputs.md` の「相手の文を渡す43件（K9）」。訳は `docs/handoff/inbox-translation-chatgpt/trial-0-results.md` の「3通を渡した43件」の表。番号で突き合わせ、`id`・`source`・`translated` だけの JSON にする。表の中の逃がし文字（縦棒や改行の印）は元に戻す。43件そろわない時は、足りない番号を報告に書く。
- 誤った印は43件中2件以下。印が出た番号と理由を報告に書く。例文に合わせた特別扱いはしない。

### 3-6. 試験

`test_translation_terms.py`（DBなし）:
1. G5: 会社と共通の両方にある語で、会社の言葉が渡る。長い語が短い語に勝つ。
2. G8: 「サイズ」「ダメです」「美品」、ポケモンの名前と同じつづりの普通の言葉、「151ドル」で、マスタが当たらない。
3. G16: design.md §4 の G16 の22の文を1件ずつ全部。語は渡らない。G16b の5つの文では渡る。
4. G17: 半角カタカナ・全角空白・複数形6組。
5. 否定が片方だけの2か所、つないだ先が使用中でない、訳す先の名前が空、2つの名前を指すマスタの語、語の中の改行、30件の上限（カードが先に残る・記録に語が出ない）。
6. G9: 43件の文を、語が0件の時と、当たらない語だけがある時で組む。どちらも空文字になり、`compose` の結果と Gemini 用の指示文が、用語集0件の今の形と1文字も違わない。

`test_translation_terms_pg.py`（本物の PostgreSQL。手本は `backend/tests/test_translation_term_tables_pg.py`。`salesanchor_app` でつなぐ）:
1. 案・断った物・外した物は渡らない。認めた物だけ渡る（G7）。
2. 会社Aの語は会社Bの翻訳に渡らない。全社共通は両方に渡る（G6）。他社だけの商品の名前も渡らない。
3. カード1,000枚とマスタ1,500行で、`load_terms_block` が0.2秒以下（G11）。3回測って真ん中の値で比べ、値を出力に残す。
4. 状態につないだカード（例: 「シュリンク付き」を未開封の定義に）で、訳す先の名前がマスタから出る。マスタの名前を変えると、渡る言葉も変わる。
5. 表は、本物の移行を流して作る。本番の表の定義を試験に写さない（自動確認が止める）。必要なら `backend/tests/conftest.py` の共通の定義を使う。

`test_translation_number_check.py`: 正しい43件で誤り2件以下。その43件のうち数字のある10件を選び、訳の数を1つ変えると、10件全部で印が出る（G10）。万・桁区切り・英語の数詞・月の名前・午後の時刻の同じ数を1つずつ。

3つの道に同じ文字が渡ることを、和訳と英訳の両方で確かめる試験を、今ある翻訳の試験に足す。

今ある試験の追随:
- `load_glossary` を差し替えている試験（`test_message_translator.py`・`test_message_translator_usage_ledger.py`）は、`load_terms_block` を差し替える形に直す。
- `test_translation_tenant_assignment_pg.py` の用語集が渡る試験は、用語カードを使う形に直す。
- 本物の PostgreSQL で翻訳を動かす試験（`test_openai_translation_pg.py`・`test_ai_credentials_pg.py`・`test_translation_task_context.py`・`test_inbound_translation.py`・`test_ticket_channel_translation.py` など）は、用語カードとマスタの表が土台に要るようになる。1つずつ確かめる。クラウドでは skipped になるので、コードを読んで確かめ、結果を報告に書く。
- `outbound-preview` の返す中身を丸ごと比べている試験を、`_pg.py` も含めて全部探し、`number_mismatch` を足す。探した語と、直したファイルを報告に書く。
- 後片付けの文を含む試験を足す時は、`backend/tests/test_shared_db_cleanup_lock_guard.py` が登録を求めるか確かめる。求めた時だけ、このファイルも直してよい。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルは Write / Edit で書く。
- 消す命令は使わない。掃除は不要。Python は python3.12 を使う。
- SQL は試験の中だけで流す。データベースを作らない・立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-select --claude
    cd 作業場所 && git merge origin/release/translation-term-select
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-6 を作る。

手順4 返事の形を書き出し、試験を流す
    cd 作業場所/backend && ENVIRONMENT=test python3.12 -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npx tsc --noEmit -p tsconfig.json
    cd 作業場所/backend && python3.12 -m pytest tests/test_translation_terms.py tests/test_translation_terms_pg.py tests/test_translation_number_check.py tests/test_translation_compose.py tests/test_shared_db_cleanup_lock_guard.py -q
    cd 作業場所/backend && python3.12 -m pytest tests -q -k "translat or glossary or inbound or outbound"
    cd 作業場所 && python3.12 scripts/check_test_schema_dup.py
    期待する出力: 失敗0件。skipped は数と理由を報告に書いて続ける。最後の命令は exit 0。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `feat: 認めた用語を翻訳に渡し、数の食い違いを知らせる`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-select
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 会社の言葉が共通に勝つ（G5） | 自動試験 1 |
| 他社の言葉・認めていない言葉が訳に渡らない（G6・G7） | 本物の PostgreSQL の試験 1・2 |
| 普通の言葉に誤って当たらない（G8） | 自動試験 2 |
| 当たる語が無い時、AIへ渡す文が今と同じ（G9） | 自動試験 6 |
| 変えた数の10件に全部印。正しい43件で誤り2件以下（G10） | 数の見張りの試験 |
| 1,000枚で0.2秒以下（G11） | 本物の PostgreSQL の試験 3 |
| 逆の意味の語が渡らない22件中22件。否定の無い文で渡る5件中5件（G16・G16b） | 自動試験 3 |
| 半角カタカナ・全角空白・複数形でも当たる（G17） | 自動試験 4 |
| 3つの道に同じ文字が渡る | 今ある翻訳の試験に足した試験 |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: backend/app/services/translation_terms.py, backend/app/routers/translation.py`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- 本番へ出すのは、用語カードの表が本番にあることを確かめた後。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR4a を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR4a（語の選び方と数の見張り）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、43件で誤った印の番号、直した既存の試験、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
