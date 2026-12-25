---
mode: handoff
---
# 実装カード B: OpenAI の API と、会社ごとの切り替え

親: [design.md](./design.md) §2・§3-2・§3-3・§4-1・§4-3・§4-4・§4-5・§6

- 状態: カード作成済み（2026-12-25 Opus）。
- PO の承認: 2026-12-25「DBを設計して進めてくれ」「PRマージ、デプロイまで完走させてくれ」。範囲は審査に合格した設計の B。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR・マージ判断。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。
- 区分: A（`migrations/` を触るため）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作る（`--draft` を付けない）と明記 | ○（§5。PR は Opus が作る） |
| 3 | 報告の宛先（完了報告の本文に生出力を全文） | ○（§7） |
| 4 | 1便1目的 | ○ |
| 5 | 起点の明示 | ○（§5 手順1） |
| 6 | PR 欄の書式を良い例と禁止形で示す | 該当なし（実装役は PR を作らない） |
| 7 | 合格基準を出力まで縛る | ○（§6） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順4） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない（前後の文で探す） | ○ |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md・07-migration.md（2026-12-25）。

## 1. 目的（B で変わること）

- 会社の管理者が、OpenAI の鍵を画面から登録・確かめ・削除できる。
- スーパー管理者が、鍵のある会社の翻訳を OpenAI の API に切り替えられる。
- 月額の ChatGPT に切り替えられるのは会社1・4だけになる。
- B が出ただけでは、どの会社の翻訳の動きも変わらない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `migrations/` の新しいファイル（sdk の CHECK・provider の CHECK と選択肢3件・`codex_subscription`）と `scripts/run_all_migrations.sh` の末尾の登録 | 設計 §3-2・§3-3。sdk の CHECK は `migrations/20261117_100100_add_llm_usage_tts_characters.sql` と同じ作り直し方 |
| `.github/workflows/migration-test.yml` | 前提の表が足りない時だけ、今ある段の形で足す |
| `backend/app/services/llm_budget.py` | `USAGE_SDKS` と `USAGE_SDKS_BY_PROVIDER` に `openai-rest`（provider は openai）。料金表は変えない |
| backend/app/services/openai_translate.py（新規） | 設計 §4-3 |
| `backend/app/services/message_translator.py` | openai の道。`_codex_translate` と共通の部分を取り出して両方で使う |
| `backend/app/services/translation_errors.py` | OpenAI の失敗の対応（設計 §4-3 の表）。画面への合図は増やさない |
| backend/app/services/translation_prompts/ | 差し込みの処理（Python）。入力と期待の出力の表は、C が作った compose-cases.json があればそれに足し、2つ目を作らない。指示文の中身は変えない |
| `secretary-codex/server.test.mjs` | 同じ表を読む試験を足すだけ |
| `.github/workflows/secretary-containers-test.yml` | 表の置き場が変化の検知に入っていない時だけ足す |
| backend/app/services/ai_credentials.py | `credential_tenants`、OpenAI の確かめ、鍵の削除の条件とロック |
| backend/app/routers/ai_accounts.py | 鍵の口で openai を許す |
| `backend/app/services/ai_assignment.py`・`backend/app/routers/super_admin_ai_jobs.py` | 設計 §4-5（「全社の行の集計」は A で済み。変えない） |
| 連携の画面（A で作ったページ）と試験 | OpenAI のカード |
| `frontend/src/pages/super-admin/components/AiJobsSection.tsx` と試験 | 設計 §6-2 のうち、使う鍵の種類と、選べない理由。会社1と4の印の注意は D |
| `ja.json`・`en.json` | 両方に同じキー |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | 道具で作り直す。手で書かない |
| `backend/app/models.py` | 列や決まりの写しが要る時だけ |
| 関係する今ある試験 | 値の一覧と migration の一覧に足す |
| `frontend/scripts/loading-clear-baseline.json` | `AiJobsSection.tsx` の件数が減った時だけ、検査の出す数に合わせて減らす。増やさない |

触らないもの: `secretary-codex/server.mjs`・`secretary-codex/Dockerfile`・`.github/workflows/build-images.yml`・`backend/app/ops/`・LINE解析・読み上げ・秘書の動き。

## 3. 作るものの決まり

設計が正。取り違えやすい所だけ書く。

- 順番は、読む物を全部読む → commit → 呼ぶ → 別の取引で記録 → 会社の文脈を張り直す → 保存。鍵も commit の前に1回だけ読む。
- 会社の担当が openai の時、共通の鍵も Gemini も使わない。鍵が無ければ `not_ready` で、OpenAI を呼ばない。
- openai の使用の記録は、いつも `billed_to='tenant'`・cost_usd は空。予算を見ない・足さない。鍵が無くて呼ばなかった行も同じ。
- 頼みの中身に必ず `store: false` を入れる。リダイレクトは追わない。ログと例外の文に、鍵・本文・応答の本文を入れない。
- 429 は、答えの `error.code` か `error.type` が `insufficient_quota` の時だけ `quota`。読めない時は `busy`。
- 途切れ（`status` が completed でない）と断り（`refusal`）は失敗にする。空の訳も失敗にする。
- `translation_prompts` の JS と Python は、同じ JSON の表で1文字まで比べる。表には、日本語・英語の両方向、相手の文0通と3通、差し込みの印と同じ文字列を含む本文を入れる。
- 一覧と切り替えの口は、運営の文脈を張ってから読む。張る・外す場所は設計 §4-5 のとおり。前例は `backend/app/routers/super_admin_llm_budget.py`。失敗の時も、返した後の接続に文脈を残さない。
- 切り替えと鍵の削除は、会社ごとの `pg_advisory_xact_lock` を最初に取る。鍵の名前（数）は1か所で決め、両方で使う。
- 行が無い会社の切り替えは、3行を同じ取引で作る。選んだ物が今の全社の担当と3つとも同じなら、行も記録も作らない。
- 全社の切り替えの口は openai を 422 `choice_mismatch` で断り、選択肢の一覧にも出さない。
- 会社の一覧は、動いている会社を全部出す。担当の行が無い会社は「全社の担当を使用中」と分かる値を返す。
- 選べない理由は、合図（`key_missing`・`codex_not_allowed`）で返し、画面が文にする。
- 会社1・4の番号をコードに書かない。`tenant_features` の行だけで決める。番号を書くのは印の migration だけ。
- 画面の切り替えは、今の「反対側へ替える」形から、選ぶ欄（今ある金型の `Select`）に変える。選べない物は理由つきで選べなくする。

## 4. 守ること（続行してよい時・止まって聞く時）

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品コードを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 本番・本番DB・通知・PR 作成・マージに触らない。本物の鍵・ログインを使わない。試験の鍵は作り物にする。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は `origin/main`。A と C が main に入っていることを確かめる（backend/app/services/ai_credentials.py と backend/app/services/translation_prompts/ がある）。無ければ `BLOCKED:`。 `bash scripts/new-worktree.sh release/ai-tenant-accounts-b-openai` で場所を作る。
2. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
3. 試験を先に書き、不合格になることを確かめてから作る。
4. 試験を流す。失敗したら、失敗した試験の名前を全部出す。
   - 裏側: `cd backend && python -m pytest` に、触った試験のファイル名を渡す。DB の試験は使い捨ての PostgreSQL 16 で流す。
   - 画面: `cd frontend` のあと、触った試験、型の確かめ、`npm run lint` を流す。
   - 契約: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`。
   - migration を足した時は使い捨ての DB に2回流し、2回目も成功して結果が同じことを見る。
5. commit して、この枝だけに push する。force push はしない。PR は Opus が ready で作る（`--draft` を付けない）。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の A6・A7・A15・A16・A17・A18 | 設計の表の検証方法のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| 設計の A3・A4・A8〜A10 が openai の鍵でも成り立つ | 同じ形の試験を openai で足す | Sonnet |
| 使用の記録が unknown の行は、全社の行の失敗の数に残る | 本物の PostgreSQL の試験 | Sonnet |
| 全社の担当を openai にできず、選択肢にも出ない | 口の試験 | Sonnet |
| 行が無い会社は、3行ができる場合と作らない場合の両方が設計どおり | 本物の PostgreSQL の試験 | Sonnet |
| `codex_subscription` の行が会社1・4だけにでき、会社が無い DB でも失敗しない | migration を2つの DB で2回ずつ流す | Sonnet |
| 今ある翻訳・秘書・担当の切り替えの試験が全部合格 | 試験の結果 | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カード B を受領」と出す。
- 1行目は「B の報告」。先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
