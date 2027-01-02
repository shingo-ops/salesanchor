---
mode: handoff
---

# 報告 便4a-API — NEEDS_DECISION で停止（手順2まで）

カード: [card-bin4a-api.md](card-bin4a-api.md)。手順1・2を実施した。手順3〜7は未実施。

## 1. 停止した理由

カード §1 の表に無いファイル `backend/tests/test_order_allocations_migration_pg.py` の2件が、足した3列で落ちる。カードの「表に無いファイルを直さないと通らない時は停止」に当たるので、直していない。

- `test_a_migration_is_repeatable_and_matches_the_new_tenant_definition`
- `test_b_rooms_with_the_old_guards_get_the_new_ones_beside_them`

原文（抜粋）: `('order_item_returns', 'voided_by', 'integer', False, '', None, ...)` / `tests/test_order_allocations_migration_pg.py:238: AssertionError`

原因: この試験は古い部屋に `20261229_110000` の移行だけを流し、`tenant.py` の新しい会社の形と比べる。`tenant.py` を移行と同じ形にする（§2-1）と、古い部屋に3列が足りない。

## 2. 決めてほしいこと

| 番号 | 内容 | 案（未検証） |
|---|---|---|
| 1 | 上の試験ファイルを直してよいか | `_migrate` で新しい移行も続けて流す。確かめる中身は減らさない |
| 2 | `scripts/run_all_migrations.sh` に新しい移行を1行登録してよいか。表に無い。登録が無いと本番に適用されず、`.github/workflows/migration-guard.yml` の登録確認が PR で落ちる | `run_sql migrations/20270102_210000_add_order_item_returns_inspection.sql` を集計の行より上に足す |
| 3 | 手順3で要る見込み: `backend/tests/test_order_sales_pg.py` の `_HIDING_CHECKED` に返品の受け口4つを足してよいか。返事に払い（`unit_cost`）を持つと `test_o_every_money_answer_is_accounted_for` が落ちる見込み（コードを読んだ推測。実行していない）。表の許可は「読む文が増えて落ちる分だけ」 | 4つを足し、k12 で隠れることを確かめる |

## 3. 流した命令と数

| 命令 | exit | 結果 |
|---|---|---|
| `bash scripts/new-worktree.sh release/order-returns-design` | 0 | 作成。`git switch -C` を1回流した（許可済みの手順） |
| `./scripts/dev/executor-preflight.sh` | 1 | FAIL は GitHub API と gh の2項目（クラウドで想定済み）。git の名前と origin/main は OK |
| 手順1: `pytest tests/test_order_flow_pg.py tests/test_order_sales_pg.py tests/test_own_inventory_pg.py -q` | 1 | 147 passed。exit 1 は一部だけ流した時の網羅率（32.23% < 60%）による |
| 移行と見張りの試験5ファイル（`--no-cov`） | 1 | 50 passed・3 failed（上の2件と、分類表の未登録1件。未登録は登録して解消） |
| 手順2の後の全部: `pytest tests -q --no-cov` | 1 | 11909 passed・3 failed・75 skipped・1 xfailed |
| `test_reextract_v6_with_v102_pg.py::test_help_runs` を仮想環境の PATH で単独実行 | 0 | 1 passed |

全部の試験の3件目 `test_help_runs` は、手元の環境の問題。子の `python3` が仮想環境を見ず `ModuleNotFoundError: No module named 'sqlalchemy'` になった。

## 4. §3 の試験の状況

- `backend/tests/test_order_returns_migration_pg.py` の4件（a: 2回流しても同じ・新しい会社と同じ形、b: 既存の記録が変わらない、c: 守りが効く、d: 表の無い部屋は飛ばす）: passed（全部の試験の中で実行）。
- `test_order_returns_pg.py`（k1〜k12・unit・prod・prev・places）: 未作成。
- k4・k6 をわざと壊して赤を見る確認: 未実施。

## 5. 変えたファイル（`git diff --stat dcf772b50`、この報告を除く）

- `migrations/20270102_210000_add_order_item_returns_inspection.sql`（新規）
- `backend/app/services/tenant.py`
- `backend/tests/test_order_returns_migration_pg.py`（新規）
- `backend/tests/test_tenant_loop_migration_guard.py`（登録だけ）

## 6. カードと違う作りにした所

無し。コードの commit は `e4484519247233c286a91db262325c5b951ac459`。
