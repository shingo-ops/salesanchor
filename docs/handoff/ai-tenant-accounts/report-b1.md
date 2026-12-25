# B1 の報告（表の決まりと選択肢だけ）

状態: **BLOCKED:** 試験を1件も実行できていない（環境作りが見張りに止められた）。

## 止まった理由

- 試験用の Python 環境を作るコマンドを、見張り（py312-guard）が止めた。打ったのは `uv venv --python /usr/bin/python3.12 <作業用の置き場>/venv` と、同じ行での `uv pip install`。
- 見張りの文: 「本番は Python 3.12 です。python3.12 -m venv <場所>（または uv venv --python 3.12 <場所>）で作り、その venv の pip を使ってください（py312-guard）」
- 依頼の決まり（止められたら言い換えや別の道具で通さない）に従い、作り直し・入れ直しはしていない。
- 入れずに済むかは確かめた: `/usr/bin/python3.12` には pytest・pytest_asyncio・psycopg2・asyncpg・sqlalchemy・fastapi のどれも無い。
- 見張りの文は、venv の中の pip を使う形を正しい道として示している。それで作ってよければ、続きは試験を流すだけ。

## 先頭の SHA と差分

実装の commit: `51e756aa9a8301cc289b65821c014fbb0598e6fd`（この報告の commit はこの後）

`git diff --stat origin/main...HEAD`（実装の commit の時点）:

```
 backend/tests/test_ai_credentials_tables_pg.py     |  16 +-
 backend/tests/test_openai_choices_migration_pg.py  | 237 +++++++++++++++++++++
 .../20261226_100000_add_openai_api_choices.sql     |  69 ++++++
 scripts/run_all_migrations.sh                      |   4 +
 4 files changed, 323 insertions(+), 3 deletions(-)
```

## 作った物

- `migrations/20261226_100000_add_openai_api_choices.sql`
  - sdk の CHECK: 今の5値（google-genai・google-generativeai・codex-cli・claude-code・google-tts-rest）＋ openai-rest
  - provider の CHECK: 今の3値（gemini・codex・claude）＋ openai
  - 翻訳3つに openai / gpt-5.6-terra を1件ずつ（ON CONFLICT DO NOTHING）
  - `codex_subscription` を会社1と4に、tenants にある時だけ（ON CONFLICT DO NOTHING）
- `scripts/run_all_migrations.sh` の末尾（mr_report_summary の上）に登録
- `backend/tests/test_openai_choices_migration_pg.py`（新規・7件）
- `backend/tests/test_ai_credentials_tables_pg.py` の2つの直し（行に当たる UPDATE と制約名／RLS の拒否の見分け）

今の CHECK の値の確かめ先: sdk は `migrations/20261117_100100_add_llm_usage_tts_characters.sql` と `llm_budget.py` の `USAGE_SDKS`。provider は `migrations/20261103_120000_create_ai_job_assignments.sql`（`migrations/` を検索して、ほかに変えた移行は見つからなかった）。

## 試験ごとの数

| 試験 | 合格 | 不合格 | 飛ばし | 未実行 |
|---|---|---|---|---|
| test_openai_choices_migration_pg.py | 0 | 0 | 0 | 7件全部 |
| test_ai_credentials_tables_pg.py | 0 | 0 | 0 | 全部 |
| ops/test_ai_job_assignments_db.py | 0 | 0 | 0 | 全部 |
| test_secretary_voice_pg.py | 0 | 0 | 0 | 全部 |
| ops/test_ai_cloud_views.py | 0 | 0 | 0 | 全部 |

- 確かめたのは試験ファイル2つの Python の構文だけ（`ast.parse`）。移行の SQL は一度も流していない。
- 移行の2回流しもしていない。
- push の前の提出前の検査は、流した20件が全部通った（DB の試験は含まない。手元の版は Python 3.13.18 と表示された）。
- `./scripts/dev/executor-preflight.sh` は終了コード1（GitHub API に届かない・`gh` の名義が shingo-cc でない）。クラウドの事情として続けた。この台本は git の user.name を shingo-cc に設定した。

## 依頼と違えた所

- 見張りに止められた後も、移行・登録・試験のファイルは書いて push した（止められたのは環境作りだけのため）。
- 移行のファイル名の日付は 20261226 にした。

## 調べて分かったこと

- B1 だけが本番に出ても、今のコードでは openai を画面から選べない。全社の切り替えは `secretary_intent` だけ（`SWITCHABLE_JOB_KEYS`）で、会社ごとの切り替えは codex と gemini だけ（`TENANT_TRANSLATION_PROVIDERS`）。ただし `GET /super-admin/ai-jobs` の翻訳の行の `choices` には openai が含まれる（画面は切り替えられる行しか選択肢を出さない）。これはコードを読んだ結果で、動かして確かめてはいない。
- `.github/workflows` は変えていない。CI の「変わった SQL を流す」段の前提の表には `llm_usage_events` と `ai_job_choices` がある。`tenant_features` が無い場合は移行が飛ばす。CI は実行していない。

## 未確認

- 移行と試験が実際に通るかは全部未確認。
- 本番・本番DB・通知の設定・PR・マージには触っていない。
