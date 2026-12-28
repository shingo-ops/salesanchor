---
mode: handoff
---
# 実装カード: AI の使い所の一覧と、会社ごとの選択

親: [design.md](./design.md) §3・§4・§5

- 状態: カード作成済み（2026-12-28 Opus）。
- PO の承認: 2026-12-28「1,」（翻訳と秘書を会社ごとに選べるようにする案）と「PRマージ、デプロイまで完走させてくれ」。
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

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md・07-migration.md（2026-12-28）。

## 1. 目的（変わること）

- 会社の「AI アカウント」の画面に、AI の使い所の表が出る。
- 会社の管理者が、翻訳と秘書の AI をその場で選べる。秘書の担当が会社ごとになる。
- 在庫の解析と秘書の声は表示だけ。どの会社の今の動きも、選ぶまでは変わらない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `migrations/` の新しい1つと `scripts/run_all_migrations.sh` の登録 | 設計 §3。`mr_report_summary` の直前に足す |
| `.github/workflows/migration-test.yml` | 新しい migration の前提（20260930_150000・20261103_120000・20261223_100000 の順）を先に流す段を、今ある段と同じ形で1つ足す |
| `backend/app/services/ai_assignment.py` | 設計 §4-1 |
| `backend/app/services/ai_credentials.py` | `is_registered` を足す（設計 §4-1）。ほかは変えない |
| `backend/app/services/codex_agent.py` | `/health` の読み方をここへ移す（設計 §4-2） |
| `backend/app/routers/ai_accounts.py` | 設計 §4-2。冒頭の説明も合わせる |
| `backend/app/routers/assistant.py` | `get_ai_assignment` に会社の番号を渡すだけ |
| `backend/app/routers/super_admin_ai_jobs.py` | 設計 §4-3 と、移した `/health` の読み方を使う |
| `backend/app/realtime/topics.py` | 新しい口の登録 |
| `backend/app/ops/tenant_rls_allowlist.py` | 担当の表と記録の表の理由文だけ。書く口に会社の管理者の口が増えたことを書く |
| `frontend/src/pages/integrations/AiAccountsPage.tsx` と、同じフォルダの新しい部品1つ | 設計 §5 |
| `frontend/src/pages/super-admin/components/AiJobsSection.tsx` | 会社の表に「チャット秘書」の列を1つ |
| `ja.json`・`en.json` | 両方に同じキー |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | 道具で作り直す。手で書かない |
| 関係する試験 | 足す。今ある確かめを弱めない |

触らないもの: `secretary-codex/`・`secretary-agent/`・在庫の解析・読み上げ・`ai_job_choices` の行・担当の行・`migrations/20261024_100300_create_ai_cloud_views.sql`。

## 3. 作るものの決まり

設計が正。取り違えやすい所だけ書く。

- `commit` すると会社の文脈が外れる。続けて読むなら `reset_tenant_context` で張り直す。
- 容器を待つ間は取引を開かない。`_chatgpt_state` は中で commit してから待つので、同じ `db` を同時に使わない。
- `_LIST_TENANT_ASSIGNMENTS_SQL` の仕事の条件は JOIN の側に置く。WHERE に置くと、行の無い会社が一覧から消える。
- `_TENANT_USES_PROVIDER_SQL` は絞らない。
- 制約の名前 `ai_job_tenant_assignments_job_key_check` は変えない。
- 翻訳のモデルを選ぶ規則は1つの関数にし、一覧と切り替えの両方で使う。
- モデル名・AI の一覧をコードや画面に直書きしない。表から読む。声の行だけは `google`・null。
- 断る時は rollback する。書きかけを残さない。
- `uses` は GET の時だけ入れる。鍵の口の答えでは null のまま。画面は書き込みの後に GET を取り直す。
- 画面の部品は `DataTable`・`Modal`・`Select`・`Button`・`Badge` など今ある金型だけ。色と寸法の直書きをしない。

## 4. 守ること（続行してよい時・止まって聞く時）

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品コードを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 本番・本番DB・通知・PR 作成・マージに触らない。本物の鍵・ログインを使わない。試験の鍵は作り物にする。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は `origin/main`。`bash scripts/new-worktree.sh release/ai-tenant-choice` で場所を作る。続けて `origin/release/ai-tenant-choice-design` をこの枝に取り込む（設計書・ADR の追記と実装を1つの PR に入れるため）。設計は docs/handoff/ai-tenant-choice/ を読む。
2. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
3. 試験を先に書き、不合格になることを確かめてから作る。
4. 試験を流す。失敗したら、失敗した試験の名前を全部出す。
   - 裏側: `cd backend && python -m pytest` に、触った試験と、担当・鍵・ログイン・秘書・運営の画面の今ある試験のファイル名を渡す。DB の試験は使い捨ての PostgreSQL 16 で流す。
   - 画面: `cd frontend` のあと、触った試験、型の確かめ、`npm run lint` を流す。
   - 契約: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`。
   - migration は使い捨ての DB に2回流し、2回目も成功して結果が同じことを見る。
5. commit して、この枝だけに push する。force push はしない。PR は Opus が ready で作る（`--draft` を付けない）。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の B1〜B12 | 設計の表の検証方法のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| 会社1の文脈で会社4の担当を変えられない | PUT に別の会社の番号を渡す道が無いことと、会社4の行が変わらないことを見る試験 | Sonnet |
| 画面の状態（管理者・権限なし・選べない・保存中・失敗・古い答え）が全部出る | 画面の試験 | Sonnet |
| 今ある試験が全部合格 | 試験の結果 | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カードを受領」と出す。
- 1行目は「使い所の一覧の報告」。先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
