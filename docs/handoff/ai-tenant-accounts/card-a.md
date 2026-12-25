---
mode: handoff
---
# 実装カード A: 会社ごとの API の鍵の登録と、Gemini での使用

親: [design.md](./design.md) §2・§3-1・§3-2・§4-1・§4-2・§5-3・§6-1

- 状態: カード作成済み（2026-12-25 Opus）。
- PO の承認: 2026-12-25「DBを設計して進めてくれ」「PRマージ、デプロイまで完走させてくれ」。範囲は審査に合格した設計の A。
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

## 1. 目的（A で変わること）

- 会社の管理者が、Gemini の鍵を画面から登録・確かめ・削除できる。
- Gemini の会社は、自社の鍵があればそれだけで翻訳する。無ければ今と1つも変わらない。
- OpenAI の鍵の口とカードは B。A では provider が gemini 以外なら 404 `not_found` を返す（表の CHECK は最初から openai も許す）。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `migrations/` の新しい2つ（表・使用の記録の列）と `scripts/run_all_migrations.sh` の末尾の登録 | 設計 §3-1・§3-2（`openai-rest` は B） |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | `llm_usage_events.billed_to` の分類の行を、`sdk` の行と同じ形で足すだけ（`backend/tests/ops/test_ai_cloud_views.py` の決まり）。新しい表の `provider` に行が要るかは同じ試験で確かめ、要る時だけ伏せる側で足す |
| `.github/workflows/migration-test.yml` | 前提の表が足りない時だけ、今ある段の形で足す |
| backend/app/services/ai_credentials.py（新規） | 設計 §4-1。表に触るのはここだけ |
| `backend/app/services/gemini_route.py`・`backend/app/services/message_translator.py` | 設計 §4-2 |
| `backend/app/services/llm_budget.py` | `billed_to` の列。`billed_to` が tenant と unknown の時は費用を空にする。`USAGE_SDKS`・`USAGE_SDKS_BY_PROVIDER` は変えない（B） |
| `backend/app/services/translation_errors.py`・`frontend/src/pages/inbox/translationError.ts` | 理由 `key_rejected` と `quota`、使用の記録の値への対応（設計 §4-3） |
| backend/app/routers/ai_accounts.py（新規）と、口の登録（`backend/app/main.py`） | 設計 §5-3 のうち GET `/integrations/ai` と keys の3つ。chatgpt の口は D |
| `backend/app/routers/super_admin_ai_jobs.py` | `_USAGE_STATS_SQL` の6か所に `AND e.billed_to <> 'tenant'` を足すだけ（設計 §4-5）。`_TENANT_USAGE_STATS_SQL` は変えない |
| `backend/app/realtime/topics.py` | 書き込みの口の登録 |
| `backend/app/models.py` | 表と列の写しが要る時だけ |
| frontend/src/pages/integrations/ の新しいページと試験 | 設計 §6-1 のうち Gemini のカード1枚。OpenAI は B、ChatGPT は D |
| `frontend/src/App.tsx`・`frontend/src/pages/management-center/ManagementCenterPage.tsx`・`frontend/src/constants/menuPermissions.ts` と試験 | ページの道・メニュー・権限 |
| `ja.json`・`en.json` | 両方に同じキー |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | 道具で作り直す。手で書かない |
| 表の一覧を持つ試験（`backend/tests/ops/test_ops_case_db.py`・`backend/tests/conftest.py`）と、関係する試験 | 新しい表・列を足す |

触らないもの: `secretary-codex/`・`.github/workflows/build-images.yml`・`backend/app/ops/`・LINE解析・読み上げ・`ai_job_choices`・担当の切り替え（§2 の、全社の行の集計に条件を足す所だけは触る）。

## 3. 作るものの決まり

設計が正。取り違えやすい所だけ書く。

- 会社の鍵を読んだ後に `commit` すると会社の文脈が外れる。鍵は翻訳1回につき1回だけ読み、値を引数で渡す。
- 「登録が無い」と「見えない」を分ける。文脈が違う時は例外。共通の鍵で動かさない。
- 会社の鍵で動く時は `reset_monthly_if_needed`・`check_budget`・`record_cost` を呼ばない。使用の記録だけ `billed_to='tenant'` で書く。失敗の時も `record_usage_isolated` で1行書く（設計 §4-2）。
- 鍵の確かめは設計 §4-1 の4つの結果の表のとおり。全部で20秒まで、1つの道は8秒まで。確かめるモデルは §4-1 の1つだけ。場所の理由の 400 は、同じ鍵でもう一方の道を1回試す。
- 本物の PostgreSQL の試験の準備は、設計「試験の準備」のとおり（migration の一覧と会社の文脈）。
- 鍵を確かめる間は取引を閉じる。確かめた後に会社の文脈を張り直してから保存する。
- 鍵の欄の検証エラーは、入力値を含まない決まった文で返す。FastAPI の既定の 422 は入力値を返すので、そのまま使わない。
- 例外の文・ログに Google の応答の本文も鍵も入れない。鍵の形の確かめは設計 §4-1 のとおり、保存する時と読む時の両方で行う。
- 会社の鍵の時は、`gemini_route.py` の切り替えのログも `message_translator.py` の失敗のログも、例外の種類と状態の番号だけにする。共通の鍵の時は今のまま。
- 会社の鍵の「そのほかの失敗」の error_code は設計 §4-2 の3つ（`timeout`・`http_error`・`unreadable`）に分ける。
- 模擬の DB を使う今ある翻訳の試験には、設計「試験の準備」の fixture だけを足す。確かめの文は変えない。
- `credential_tenants`（設計 §4-1）は B で使う。A では作らない。
- 画面の部品は PayPal のページと同じ金型だけ。色と寸法の直書きをしない。文はすべて `t()` を通す。

## 4. 守ること（続行してよい時・止まって聞く時）

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品コードを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 本番・本番DB・通知・PR 作成・マージに触らない。本物の鍵・ログインを使わない。試験の鍵は作り物にする。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は `origin/main`。`bash scripts/new-worktree.sh release/ai-tenant-accounts-a-keys` で場所を作る。設計は `origin/release/ai-tenant-accounts` の設計書を読む。
2. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
3. 試験を先に書き、不合格になることを確かめてから作る。
4. 試験を流す。失敗したら、失敗した試験の名前を全部出す。
   - 裏側: `cd backend && python -m pytest` に、触った試験のファイル名を渡す。DB の試験は使い捨ての PostgreSQL 16 で流す。
   - 画面: `cd frontend` のあと、触った試験、型の確かめ、`npm run lint` を流す。
   - 契約: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`。
   - migration は使い捨ての DB に2回流し、2回目も成功して結果が同じことを見る。
5. commit して、この枝だけに push する。force push はしない。PR は Opus が ready で作る（`--draft` を付けない）。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の A1〜A5（A4b を含む）・A8〜A10（gemini の分。unknown は D） | 設計の表の検証方法のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| 取り直しと道の切り替えでも会社の鍵だけが使われる | 共通の鍵に目印を入れ、Client に渡った鍵を全部集めて比べる試験 | Sonnet |
| 画面の状態（自社の鍵・共通の鍵・権限なし・断られた・モデルを使えない・届かない）が全部出る | 画面の試験 | Sonnet |
| 会社の鍵の失敗の行が最後にあっても、全社の行の `login_ok` と回数が変わらない | 本物の PostgreSQL の試験 | Sonnet |
| 会社の鍵の失敗のログに、応答の文と鍵の目印が出ない | 目印を入れて全部のログを調べる試験 | Sonnet |
| migration を2回流せる | 2回の結果を報告に書く | Sonnet |
| 今ある翻訳・秘書・権限表の試験が全部合格 | 試験の結果 | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カード A を受領」と出す。
- 1行目は「A の報告」。先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
