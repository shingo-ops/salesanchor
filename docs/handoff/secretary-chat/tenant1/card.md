---
mode: handoff
---
# 実装カード: テナント1に秘書チャットの入口の行を足す

親: [design.md](./design.md)

- PO の依頼: 2026-12-23「テナント001にチャット機能が実装されていないので実装してくれ」。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR・マージ判断。
- 区分: A（`migrations/`・`scripts/` を触る）。
- 起点: 枝 `release/secretary-tenant1-enable`。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md・07-migration.md。
- 受領確認: 始めに「カード受領」と 1 行で報告してから進む。

## 1. 触るファイル（この 3 つだけ）

| ファイル | 何をする |
|---|---|
| `migrations/20261223_110000_enable_secretary_chat_tenant1.sql`（新規） | `migrations/20261101_120000_enable_secretary_chat_tenant4.sql` と同じ形。番号を 1 にし、先頭の説明を「ADR-1056 段5: チャット秘書の会社の入口にテナント 1 を足す（冪等。既にある行は上書きしない）」にする |
| `scripts/run_all_migrations.sh` | `run_sql migrations/20261216_100000_add_inventory_shared_settings.sql` の下、`# 実行済みの記録の集計` の上に、説明 1 行と `run_sql migrations/20261223_110000_enable_secretary_chat_tenant1.sql` を足す |
| `backend/tests/test_rls_secretary_resolve.py` | 下の試験を足す。今ある試験は変えない |

足す試験（どちらも入口の表を用意する手順を先に流す。1 つの取引の中で流し、最後に取り消して、共有の DB に行を残さない）:

- T1: 新しい手順を 2 回流しても失敗せず、テナント 1 の `secretary_chat` の行が 1 つで `enabled` が true。始めに行があると確かめにならないので、取引の中で先に、その 1 行だけを除く。
- T2: `enabled=false` の行がある状態で流しても、`enabled` は false のまま。

## 2. 触らないもの

上の 3 つ以外の全部（画面・裏側のコード・容器・設計文書・ほかの migration）。

## 3. 止まる条件（停止したときの報告）

- 停止するときは、最後の報告の 1 行目を `BLOCKED:` か `NEEDS_DECISION:` で始め、理由と出た文をそのまま書く。
- 触るファイルを増やさないと通らない自動の確かめがあるときは、commit せず `NEEDS_DECISION:` で報告する。
- 本番には触らない。PR は作らない。

## 4. 合格の基準

- PostgreSQL で上の試験ファイルが全部通る（skip は合格に数えない）。
- `bash -n scripts/run_all_migrations.sh` と ruff の指摘が 0 件。
- `git diff --name-only` が上の 3 つだけ。
- commit して同じ枝へ送り、先頭の SHA と試験の結果の行を報告する。

END OF CARD
