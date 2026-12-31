---
mode: handoff
---
# 実装カード PR1: メッセージの表示を3通りから選べるようにする

親: `docs/specs/inbox/translation-glossary/design.md` §2-2「表示の3通り」・§3・§4（G13）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2026-12-31 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」＝「今の見え方のままで進める」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A（`migrations/` と `scripts/` と `frontend/api-contract/` を触るため。ADR-1015）。
- 着手の前提: なし。main の最新から作る。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（表示の3通りだけ） |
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

基準: origin/main 6db07adf7。

## 1. 目的（利用者に見える変化）

- 個人の設定に「メッセージの表示」の欄が1つ増える。選べるのは「日本語」「英語」「原文のまま」。
- 選ぶまでは、今とまったく同じ見え方のまま（PO決定）。
- 「日本語」を選ぶと、送った文の下に、送る前に書いた元の日本語が出る。
- 「英語」を選ぶと、受け取った文に保存済みの英語訳が出る。
- 「原文のまま」を選ぶと、訳は自動で出ない。「翻訳」ボタンは残る。

## 2. 触るファイル（これ以外は触らない）

**2つのPRに分けて出す（2026-12-31 追加。理由は design.md §8）。** 本番は、新しいコードが先に動き、列は後からできる。

- 先のPR（枝 `release/message-display-column`）: 列の移行・登録・分類と、その試験の土台（`backend/tests/rls_bootstrap.py`・`backend/tests/conftest.py`・`backend/tests/ops/test_ai_cloud_views.py`）。アプリのコードは入れない。
- 後のPR（枝 `release/message-display-choice`）: 残り全部。本番に列ができたことを読み取りで確かめてから合流する。

| ファイル | 何をする |
|---|---|
| migrations/20261231_200000_add_users_message_display.sql（新規） | `public.users` に列を1つ足す |
| `scripts/run_all_migrations.sh` | `run_sql` の並びの最後に1行足す |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | 列の分類に1行足す・:3 のコメントの数を1つ増やす |
| `scripts/migration-guard/reference-allowlist.tsv` | 上のファイルの sha256 と decision_ref を直す |
| `backend/app/schemas/staff.py` | 応答に `message_display` |
| `backend/app/routers/staff.py` | 読む関数と、変える受け口 |
| `backend/app/realtime/topics.py` | 新しい受け口を1行登録 |
| `backend/app/routers/leads.py` | 会話の一覧の受け口だけ |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | §5 手順5 の命令で作り直す（手で書かない）。後の1つは git の対象外（`.gitignore`）なので commit には入らない |
| `frontend/src/contexts/UiPrefsContext.tsx` | 選んだ表示を配る |
| `frontend/src/pages/account-settings/PreferencesSection.tsx` | 選ぶ欄 |
| `frontend/src/lib/messages.ts` | 型 |
| `frontend/src/pages/inbox/InboxMessageThread.tsx` | 出し分け |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 文言（両方に同じキー） |
| `backend/tests/rls_bootstrap.py`・`backend/tests/conftest.py` | 試験の users に列を足す |
| 試験（§3-5） | 受入条件を確かめる |

`InboxMessageThread.tsx` の訳の欄の見た目に CSS が要る時は、今ある `msg-translation` 系のクラスを使う。新しい色・余白・部品は作らない。

触らないもの: スマホ幅の画面（別の担当）・翻訳の指示文と `compose.py`・`secretary-codex/`・`message_translator.py`・用語集・`frontend/src/contexts/LocaleContext.tsx`・ADR と仕様書・`deploy.yml`・本番のデータ。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 列

- 手本: `migrations/20261117_100000_add_users_secretary_voice.sql`。
- `ALTER TABLE public.users ADD COLUMN IF NOT EXISTS message_display VARCHAR(10) CONSTRAINT ck_users_message_display CHECK (message_display IN ('ja','en','original'));` の1文と `COMMENT ON COLUMN`。既定値は付けない。空は「まだ選んでいない」。
- 戻し用のファイルは作らない（手本と同じ）。ファイルに列を消す文を書かない。
- 2回流しても失敗しないこと。
- 登録は `scripts/run_all_migrations.sh` の `run_sql` の並びの最後。末尾の「実行済みの記録の集計」より上。
- 分類: `create_ai_cloud_views.sql` の `('public','users',ARRAY['locale'],…)` の次の行に `('public','users',ARRAY['message_display'],'allow','値の決まり ck_users_message_display で値が限られる'),` を足す。
- 分類の sha256: 直した後の `sha256sum` の値を、`reference-allowlist.tsv` のその行の2列目に入れる。4列目の末尾に ` / translation-growth card-1（分類1行追加: users.message_display）` を足す。ほかの行と列は変えない。

### 3-2. 個人の設定の受け口

- 読む: `_fetch_locale` と同じ形で `message_display` を読み、`_compose` で応答に入れる。型は「ja・en・original か空」。空は null で返す。
- 変える: `PATCH /staff/me/message-display`。本文は `{"message_display": "ja"}`。手本は `PATCH /staff/me/locale`。
  - 許す値は ja・en・original だけ。ほかの値と、値が無い時は 400（日本語の文）。null に戻す道は作らない。
  - 書けるのは本人の行だけ（トークンの本人の id と会社で絞る。本文の id は見ない）。
  - 書いた行が1でなければ、commit せず巻き戻して 404。手本は `backend/app/services/secretary_voice.py` の `save_voice`。
  - commit の後に、会社の文脈が要る読み書きをしない（ADR-072）。
- `backend/app/realtime/topics.py` の `("PATCH", "/api/v1/staff/me/locale"): _PENDING,` の並びに、新しい受け口を1行足す。

### 3-3. 会話の一覧の受け口（`GET /leads/{lead_id}/messages`）

- ログインしている本人の `message_display` を1回読む。
- 空 と original の時: 今と同じ応答。受け取った文だけ `translations` を読む。
- ja と en の時: 送った文も `translations` を読む（direction の条件を外す。`message_id` ありの条件は残す）。
- ja の時だけ: 送った文に、送る前に書いた文を付ける。
  - `outbound_translation_drafts` を、この画面に返す文の id の並びで1回だけ読む（1件ずつ読まない）。条件は `lead_id` と `meta_message_id`。同じ文に2件以上あれば id の大きい方。
  - 応答の新しい項目: `source_text`（文字か null）と `source_edited`（真偽。`is_edited` の値。空なら false）。
  - 会社の絞りは、同じ関数の `message_translations` の読み方とそろえる。
- 項目は全部の文にいつも入れる。当てはまらない文は `source_text` が null、`source_edited` が false。
- 読めなかった時に黙って空にしない。今の `translations` の読み方と同じ扱いにする。
- AIは呼ばない。書き込みもしない。

### 3-4. 画面

- `UiPrefsContext` に `messageDisplay`（"ja"・"en"・"original"・null）と、それだけを変える関数を足す。値は今の `/staff/me` の読み取りから取る。新しい読み取りを増やさない。取得前・失敗・Provider の外は null（＝今と同じ見え方）。
- 設定の欄: `PreferencesSection` の言語の欄の次。部品は言語の欄と同じ `SelectControl`。
  - 選んでいない人には「選んでいません（今の見え方のまま）」を出す。1度選んだら、この選択肢は出さない。
  - 保存に失敗したら元の値に戻し、失敗の文を出す。手本は同じファイルの秘書の声の欄。
  - 欄の下に説明を1行: 「受信箱で、受け取った文と送った文に何を添えるかを選びます。」今ある説明文のクラスが無ければ、説明は付けずに報告する。
- 出し分けは `InboxMessageThread.tsx` の `getSavedTranslation` 1か所で決める。

| 選んだ物 | 受け取った文 | 送った文 |
|---|---|---|
| null | 今と同じ（画面の言語の保存済みの訳） | 何も出さない |
| ja | `translations.ja` | `source_text`。無ければ `translations.ja` |
| en | `translations.en` | `translations.en` |
| original | 何も出さない | 何も出さない |

- 原文と同じ文は出さない（今の決まりのまま。`source_text` にも当てはめる）。
- 「英語ならそのまま」は、保存済みの英語訳が無い時に何も出さないことで満たす。言語を見分ける処理は足さない。
- `source_text` を出す時は「AI翻訳」の印を付けない。代わりに「送る前に書いた文」と出す。`source_edited` が真なら「送る時に直しました」も出す。
- 「翻訳」ボタンは、今出ている所に全部残す。隠す・出し直すの動きも今と同じ。`source_text` も同じボタンで隠せる。
- ボタンを押した時の訳の言語: ja と en は選んだ言語。null と original は画面の言語（今と同じ）。
- original の人が押した訳は、その場だけ見せる。会話を開き直すと原文だけに戻る。
- `messages.ts` の `translations` の注釈「受信文だけに入る」を、今回の動きに合わせて直す。
- 日本語の直書きは禁止。文言は全部 `t()` で出し、ja.json と en.json の両方に入れる。

文言（キーの名前は今の並びに合わせてよい）:

| 場所 | 日本語 | 英語 |
|---|---|---|
| 欄の名前 | メッセージの表示 | Message display |
| 未選択 | 選んでいません（今の見え方のまま） | Not set (keep the current view) |
| 選択肢 | 日本語／英語／原文のまま | Japanese / English / Original only |
| 説明 | 受信箱で、受け取った文と送った文に何を添えるかを選びます。 | Choose what to show with received and sent messages in the inbox. |
| 保存の失敗 | 表示の設定を保存できませんでした。もう一度選んでください。 | Could not save the display setting. Please choose it again. |
| 送った文の印 | 送る前に書いた文 | Text before sending |
| 直した印 | 送る時に直しました | Edited before sending |

### 3-5. 試験

- backend/tests/test_message_display_pg.py（新規。手本 `backend/tests/test_secretary_voice_pg.py`。本物の PostgreSQL）:
  - migration を2回流しても通る。CHECK が ja・en・original と空を入れ、ほかの値を断る。
  - 本人の行だけが変わる。同じ会社の別の人と、別の会社の人の行は変わらない。
  - `GET /staff/me` が、空なら null、選んだ後はその値を返す。
  - 会話の一覧: null と original では送った文に `translations` も `source_text` も入らない。ja では `source_text` と `source_edited` が入る。en では送った文の保存済みの英語訳が入り、`source_text` は null。
  - 下書きが無い送った文は `source_text` が null。下書きが2件ある時は新しい方。別の会社の下書きは出ない。
- 許さない値・値なしで 400（既存の locale の試験と同じ場所か、上のファイル）。
- `backend/tests/ops/test_ai_cloud_views.py`: `message_display` の分類が allow で1行あること。手本は同じファイルの `test_t10_secretary_rules_columns_are_classified_on_bootstrapped_db`。同じファイルに直書きの行数 1204 があるので 1205 に直す。
- `frontend/src/pages/inbox/InboxMessageThread.savedTranslation.test.tsx`: 今ある試験は変えずに全部通す。足すのは、3通り×受信と送信の6つ、null で送った文に何も出ない、直した印、`source_text` に「AI翻訳」が付かない、ボタンで頼む言語が4通りとも表のとおり、original で押した訳が開き直しで消える。
- `frontend/src/pages/account-settings/PreferencesSection.test.tsx`: 未選択の表示、選ぶと受け口に送る、失敗で元に戻り文が出る。
- `backend/tests/rls_bootstrap.py` と `backend/tests/conftest.py`（SQLite）の users に `message_display` を足す。会話の一覧を通る既存の試験（`backend/tests/test_messages.py`・`backend/tests/test_message_send.py`・`backend/tests/test_discord_inbox.py` ほか）が、読み取りが1回増えたことで落ちたら、試験の土台だけを直す。確かめている中身は弱めない。直した試験の名前と理由を報告に書く。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）は使わない。ファイルは Write / Edit で書く。
- 消す命令は使わない。掃除は不要。
- SQL は試験の中だけで流す。つなぐのは使い捨ての localhost の DB だけ。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

**2つのPRの分担（§2）。** 手順3 の列・登録・分類は、先のPRの枝で行う。手順4・5 は後のPRの枝で行う。後のPRの枝は、先のPRが合流した後の main を取り込む。

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin main
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/message-display-choice --claude
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。

手順2 前の点検と、基準からの変わり方を見る
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    cd 作業場所 && git diff --stat 6db07adf7 origin/main -- backend/app/routers/leads.py backend/app/routers/staff.py backend/app/realtime/topics.py frontend/src/pages/inbox/InboxMessageThread.tsx frontend/src/contexts/UiPrefsContext.tsx migrations/20261024_100300_create_ai_cloud_views.sql
    期待する出力: 空。差分があれば記録して続ける。

手順3 §3-1 の列・登録・分類を作る（先のPRの枝 `release/message-display-column`）。

手順4 §3-2・§3-3 の受け口と、§3-4 の画面と、§3-5 の試験を書く（後のPRの枝 `release/message-display-choice`）。

手順5 API の形と型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types

手順6 試験を流す（互いに独立した物は同時に流してよい）
    cd 作業場所/backend && python -m pytest tests/test_message_display_pg.py tests/test_secretary_voice_pg.py tests/test_messages.py tests/test_message_send.py tests/test_discord_inbox.py tests/test_outbound_draft_send.py tests/test_realtime_topics.py tests/test_staff_me.py tests/test_staff_avatar.py tests/ops/test_ai_cloud_views.py -q
    期待する出力: 全部 passed。PostgreSQL が無くて skipped になったら、数と理由を報告に書いて続ける。
    cd 作業場所/frontend && npx vitest run src/pages/inbox src/pages/account-settings src/contexts
    cd 作業場所/frontend && npx tsc --noEmit
    期待する出力: 全部 passed と exit 0。

手順7 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目 `feat: メッセージの表示を3通りから選べるようにする`、末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main --numstat
    期待する出力: §2 の表と §3-5 のうち、その枝の分のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。
    cd 作業場所 && python3 scripts/check-migration-value-writes.py diff origin/main HEAD --check 7
    cd 作業場所 && python3 scripts/check-migration-value-writes.py diff origin/main HEAD --check 8
    cd 作業場所 && python3 scripts/check-migration-value-writes.py repo
    期待する出力: 3つとも exit 0。sha256 の食い違いなら §3-1 の最後の項目をやり直す。

手順8 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/message-display-choice
    期待する出力: 手順7 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 3通り×受信と送信の6つが、§3-4 の表のとおりに出る | 画面の試験＋本番のテナント001の画面 |
| 選んでいない人の見え方が、今と同じ | 今ある画面の試験が変更なしで全部通る＋受け口の試験 |
| 送った文に、送る前の元の文が出る。AIは呼ばない | 受け口の試験（下書きから読む） |
| 自分の設定だけが変わる | 本物の PostgreSQL の試験 |
| 3つ以外の値は入らない | 本物の PostgreSQL の試験＋受け口の試験 |
| 別の会社の下書きが出ない | 本物の PostgreSQL の試験 |
| 保存に失敗したら元に戻り、文が出る | 画面の試験 |
| 画面に直書きの文字と色が無い | 今ある自動確認 |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: scripts/run_all_migrations.sh, backend/app/routers/staff.py`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- `migrations/` を含むので、マージは GO の記録まで待つ（ADR-136・ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR1 を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR1（メッセージの表示）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
