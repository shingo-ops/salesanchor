---
mode: handoff
---
# 実装カード PR2: 自信が低い受信の訳に印を出す

親: `docs/specs/inbox/translation-glossary/design.md` §2-2「自信が低い訳の印」・§4（G3）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。この印は段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A（`migrations/` と `scripts/` と `frontend/api-contract/` を触るため。ADR-1015）。
- 着手の前提: 表示の3通り（カード PR1）が main に入っていること（入っている）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（列だけ／印だけ） |
| 5 | 起点の明示（新しい枝を origin/main から） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順7） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順7） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main c4e02474a。

## 1. 目的（利用者に見える変化）

- 受信箱で、AIの自信が低い訳と、AIがあやしいと答えた語がある訳に、印が出る。
- どの語があやしいかと、その理由も出る。原文は今までどおり吹き出しに出ている。
- 印が要らない訳の見え方は、今と同じ。送る側の画面の見え方も、今と同じ。

## 2. 触るファイル（これ以外は触らない）

**2つのPRに分けて出す（design.md §8）。** 本番は、新しいコードが先に動き、列は後からできる。

### 先のPR（枝 `release/translation-flagged-terms-column`）: 列だけ。アプリの動きは変えない

| ファイル | 何をする |
|---|---|
| migrations/20270101_100000_add_message_translations_flagged_terms.sql（新規） | 今ある会社の表に列を1つ足す |
| `scripts/run_all_migrations.sh` | `run_sql` の並びの最後に1行足す |
| `backend/app/services/tenant.py` | 新しい会社を作る型紙に同じ列を足す |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | 分類に1行足す・:3 のコメントの数を 1205 から 1206 に |
| `scripts/migration-guard/reference-allowlist.tsv` | 上のファイルの sha256 と decision_ref を直す |
| `docs/handoff/cloud-case-ai/stage1-column-class.tsv` | 同じ分類を1行足す |
| `backend/tests/ops/test_ai_cloud_views.py` | 直書きの行数 1205 を 1206 に |
| `backend/tests/conftest.py`・`backend/tests/test_outbound_draft_send.py` | 試験の土台の `message_translations` に列を足す |
| `backend/tests/test_tenant_loop_migration_guard.py` | 新しい試験を1件登録 |
| backend/tests/test_message_translations_flagged_terms_migration_pg.py（新規） | 移行の試験 |

### 後のPR（枝 `release/translation-review-mark`）: 本番に列ができたことを確かめてから合流する

| ファイル | 何をする |
|---|---|
| `backend/app/services/message_translator.py` | あやしい語の保存・読み出しと、判定の関数1つ |
| `backend/app/routers/leads.py` | 会話の一覧と、翻訳の受け口 |
| `frontend/api-contract/openapi.json` | §5 手順5 の命令で作り直す（手で書かない。差が無ければ commit に入らない） |
| `frontend/src/lib/messages.ts` | 型 |
| `frontend/src/pages/inbox/InboxMessageThread.tsx` | 印を出す |
| OutboundTranslationPreview.tsx（場所は git grep で確かめる） | あやしい語の一覧を下の共通の部品に置き換える。出る物は変えない |
| TranslationFlaggedTerms.tsx（新規。上と同じフォルダ） | あやしい語の一覧の共通の部品 |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 文言（両方に同じキー） |
| 試験（§3-5） | 受入条件を確かめる |

触らないもの: スマホ幅の画面（別の担当）・翻訳の指示文と `compose.py`・`secretary-codex/`・用語集・`backend/app/routers/translation.py`・`backend/app/services/translation_monitor.py`・`backend/app/routers/companies.py`・ADR と仕様書・`deploy.yml`・本番のデータ・CSS（足りない時は §4 のとおり聞く）。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 列（先のPR）

- 手本: `migrations/20261229_120000_add_orders_trouble_reason.sql`。`^tenant_\d+$` の部屋を回り、表が無い部屋は飛ばし、列が無い時だけ足し、説明が無い時だけ付ける。
- 列: `flagged_terms JSONB`。既定値も CHECK も付けない（送る側の下書きの表と同じ形）。空は「この列ができる前の訳」。
- 列の説明: `AIがあやしいと答えた語の並び（term・reason）。空は、この列ができる前の訳`。
- 冒頭の注釈も手本にそろえる（列の追加だけ・データは入れない・何度流しても同じ・戻し用は作らない）。列や表を消す文を書かない。
- 登録は `run_sql` の並びの最後（`20261231_200000_add_users_message_display.sql` の次）。末尾の「実行済みの記録の集計」より上。注釈は `# translation-growth PR2: …` の1行。
- 型紙: `tenant.py` の `{schema}.message_translations` の `original_language` の次に `flagged_terms jsonb,`。同じ説明を COMMENT で付ける（手本: 同じファイルの `orders.trouble_reason` の COMMENT）。
- 分類: `('tenant_*','message_translations',ARRAY['engine'],…)` の次の行に `('tenant_*','message_translations',ARRAY['flagged_terms'],'mask',''),`。お客さんの文の語が入るので伏せる。
- `stage1-column-class.tsv`: `message_translations` の `engine` の行の次に1行。列の型は `jsonb`。区切りは前後の行と同じタブ。
- `reference-allowlist.tsv`: 直した後の `sha256sum` の値を、そのファイルの行の2列目に入れる。4列目の末尾に ` / translation-growth card-2（分類1行追加: message_translations.flagged_terms）` を足す。ほかの行と列は変えない。
- 試験の土台: `conftest.py` の `tenant_001.message_translations`（PostgreSQL）に `confidence real, flagged_terms jsonb` を、`CONV_UNIFY_MESSAGE_TRANSLATIONS_DDL`（SQLite）と `test_outbound_draft_send.py` の `_MESSAGE_TRANSLATIONS_DDL`（SQLite）に `confidence REAL, flagged_terms TEXT` を足す。既にある列は二重に足さない。
- 移行の試験の手本: `backend/tests/test_orders_trouble_reason_migration_pg.py`。表の定義を写さず、型紙と本物の移行だけを使う。確かめること:
  - 列を外した部屋に2回流しても通り、型・空の可否・既定値・説明が型紙で作った部屋と同じになる。
  - 前からある訳の行は1文字も変わらず、`flagged_terms` は空のまま。
  - `message_translations` の無い部屋は飛ばす。
  - 使う会社番号は、`test_tenant_loop_migration_guard.py` に出てこない番号を選ぶ。

### 3-2. 保存と判定（後のPR・`message_translator.py`）

- `_save_translation` に `flagged_terms` を足し、入れる時も上書きの時も書く。形は `save_outbound_draft` と同じ `[{"term":…,"reason":…}]`。語が無い時は空の並びを書く（空の値にしない）。並びを文字にする処理は1つの関数にして、下書きの保存と共用する。
- `_save_translation` を呼ぶ2か所（会社の鍵・Gemini の道と、外の道）の両方で渡す。
- `_get_cached_translation` で `flagged_terms` も読み、`_cached_result` に渡す。保存済みの訳を返した時も、あやしい語が消えない。
- 読んだ値は、文字で返る時と並びで返る時の両方を受ける。空・壊れた形は、語なしとして扱う（会話の一覧を失敗させない）。この読み方も1つの関数にして、会話の一覧と共用する。
- 判定の関数を1つ置く。名前は `inbound_translation_mark(confidence, flagged_terms)`。返す物は `needs_review`（真偽）と `flagged_terms`（並び）。
  - `needs_review` は、自信が `CONF_THRESHOLD_RECEIVE` より低い時、**または**あやしい語が1つ以上の時に真。
  - 自信が空の時は、今の `_cached_result` と同じく 1.0 とみなす。基準値と同じ数は真にしない。
- `LegacyTranslationResult` に `needs_review` と `flagged_terms` を足し、`translate_message` がこの関数で埋める。
- 新しい訳し直し・AIの呼び出し・基準値の変更はしない。あやしい語を記録（ログ）に書かない。

### 3-3. 受け口（後のPR・`leads.py`）

- 会話の一覧（`GET /leads/{lead_id}/messages`）: 今の訳の読み取り1回に `confidence` と `flagged_terms` を足す。読み取りの回数は増やさない。
- `translations`（言語→文字）の形は変えない。新しい項目 `translation_marks` を、全部の文にいつも入れる。形は `{"ja": {"needs_review": true, "flagged_terms": [{"term":"…","reason":"…"}]}}`。印が要る言語だけを入れ、無ければ `{}`。
- 翻訳の受け口（`POST …/translate`）: 応答に `needs_review` と `flagged_terms` を足す。今ある3つの項目は変えない。
- どちらも判定は `inbound_translation_mark` だけを使う。画面や受け口で基準値と比べない。

### 3-4. 画面（後のPR）

- 出ている訳が AI の訳の時だけ、その言語の印を見る。「送る前に書いた文」（`source_text`）には印を出さない。
- 保存済みの訳は `translation_marks`、ボタンで出した訳は受け口の `needs_review` と `flagged_terms` を使う。表示の3通りのどれを選んだ人にも、訳が出ている時は同じ印が出る。訳を隠したら印も消える。
- 出す場所は、訳の文の下。`needs_review` が真なら印の文言、あやしい語があればその一覧を続ける。
- 印の見た目は今ある `outbound-translation-low-conf-badge`、一覧は今ある `outbound-translation-flags` 系のクラスを使う。新しい色・余白・CSS は作らない。
- 一覧は、送る側の画面にある今の書き方を共通の部品へ移し、両方で使う。送る側の画面に出る物は1つも変えない。
- 日本語の直書きは禁止。文言は全部 `t()`。一覧の見出しは今ある `translation.outbound.flaggedTermsTitle` を使う。

| 場所 | 日本語 | 英語 |
|---|---|---|
| 印 | 訳を確かめてください | Please check this translation |

### 3-5. 試験（後のPR）

- `backend/tests/test_message_translator.py`: 判定の4通り（自信の高低×語の有無）、自信が空、基準値と同じ数。保存に語が渡る（2つの道とも）。保存済みの訳を返す時に語が残る。今ある試験は、増えた引数と戻り値に合わせるだけにし、確かめている中身は弱めない。
- `backend/tests/test_message_display_pg.py`（本物の PostgreSQL）:
  - 4通りの行を入れ、会話の一覧の `translation_marks` が決まりどおり。`flagged_terms` が空の前からの行は、自信だけで決まる。
  - 本物の `_save_translation` で保存した語が、会話の一覧と、保存済みを返す翻訳の受け口で同じ答えになる。同じ文をもう一度保存すると、語も新しい物に替わる。
  - 別の会社の訳の印は出ない。
- `backend/tests/test_messages.py`: 今ある「訳の読み取りは1回」の試験が変更なしで通る。訳の無い文の `translation_marks` は `{}`。
- `frontend/src/pages/inbox/InboxMessageThread.savedTranslation.test.tsx`: 印と語が出る。自信が高くても語があれば出る。印が要らない訳には出ない。`source_text` には出ない。ボタンで出した訳にも出る。隠すと消える。今ある試験は変えずに全部通す。
- 送る側の画面の今ある試験を変えずに全部通す。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルは Write / Edit で書く。
- 消す命令は使わない。掃除は不要。Python は python3.12 を使う。
- SQL は試験の中だけで流す。つなぐのは使い捨ての localhost の DB だけ。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。
- 今回の依頼文が指した方のPRの分だけを作る。もう片方の分は作らない。

## 5. 手順

以下の「枝」は、依頼文が指した方の枝の名前に読み替える（§2）。

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh 枝 --claude
    cd 作業場所 && git merge origin/枝
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。`origin/枝` がまだ無ければ3行目は飛ばす。

手順2 前の点検と、基準からの変わり方を見る
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    cd 作業場所 && git diff --stat c4e02474a origin/main -- backend/app/routers/leads.py backend/app/services/message_translator.py backend/app/services/tenant.py frontend/src/pages/inbox migrations/20261024_100300_create_ai_cloud_views.sql
    期待する出力: 先のPRでは空。差分があれば記録して続ける。

手順3 先のPRなら §3-1 を作る。

手順4 後のPRなら §3-2・§3-3・§3-4・§3-5 を作る。

手順5 後のPRなら、API の形と型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python3.12 -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types

手順6 試験を流す（互いに独立した物は同時に流してよい）
    cd 作業場所/backend && python3.12 -m pytest tests/test_message_translations_flagged_terms_migration_pg.py tests/test_tenant_loop_migration_guard.py tests/ops/test_ai_cloud_views.py tests/test_messages.py tests/test_outbound_draft_send.py tests/test_conversation_unify_bin1.py tests/test_message_display_pg.py tests/test_message_translator.py tests/test_message_translator_usage_ledger.py -q
    期待する出力: 全部 passed。PostgreSQL が無くて skipped になったら、数と理由を報告に書いて続ける（GitHub の自動確認で確かめる）。
手順6の続き 後のPRだけ、次の2つも流す
    cd 作業場所/frontend && npx vitest run src/pages/inbox
    cd 作業場所/frontend && npx tsc --noEmit
    期待する出力: 全部 passed と exit 0。

手順7 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は、先のPRが `feat: 受信の訳にあやしい語を入れる列を足す`、後のPRが `feat: 自信が低い受信の訳に印を出す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main --numstat
    期待する出力: §2 の、その枝の表のファイルと本カードだけ。表に無いファイルがあれば、名前と理由を報告に書く。
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py diff origin/main HEAD --check 7
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py diff origin/main HEAD --check 8
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py repo
    期待する出力: 3つとも exit 0。sha256 の食い違いなら §3-1 のその項目をやり直す。

手順8 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin 枝
    期待する出力: 手順7 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 今ある会社と新しい会社の表に、同じ列ができる。前からの訳は変わらない | 本物の PostgreSQL の試験＋本番の読み取り |
| 自信が低い、またはあやしい語がある受信の訳に、印と語が出る（G3） | 自動試験（4通り）＋本番のテナント001の画面 |
| 会話の一覧と翻訳の受け口が同じ答えを返す | 本物の PostgreSQL の試験 |
| 印が要らない訳と、送る側の画面の見え方が今と同じ | 今ある画面の試験が変更なしで全部通る |
| 前からある訳を訳し直さない。AIは呼ばない | 受け口の試験 |
| 別の会社の印が出ない | 本物の PostgreSQL の試験 |
| 画面に直書きの文字と色が無い | 今ある自動確認 |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: scripts/run_all_migrations.sh, backend/app/services/tenant.py`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- 先のPRは `migrations/` を含むので、マージは GO の記録まで待つ（ADR-136・ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR2 を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR2（受信の印）の実行結果である」と、先後どちらのPRかを書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
