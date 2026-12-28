# 実装カード own-inventory-in-list 便1 直し1 — 移行の試験を、表の写しなしで書く

> この文書は何か：PR #5988 の CI「test-schema-dup gate」の赤を直す作業指示書です。

- 元のカード: `docs/handoff/own-inventory-in-list/card-bin1.md`。設計: `docs/handoff/own-inventory-in-list/design.md`。設計の範囲は変えない
- 担当: 実装 Sonnet（クラウド）は push まで。審査・マージは Opus
- 枝: `release/own-inventory-in-list`。`bash scripts/new-worktree.sh release/own-inventory-in-list` で作った場所で作業する（前に作った場所が残っていればそこでよい）。始める前に `git fetch origin` と `git merge --ff-only origin/release/own-inventory-in-list` で GitHub の先頭にそろえる
- 触るファイル（これ以外は触らない）: `backend/tests/test_inventory_sources_pg.py`

## 事実（CI の原文）

- 「テストに本番テーブル定義の新規コピーが増えています: backend/tests/test_inventory_sources_pg.py (0 -> 1)」（`scripts/check_test_schema_dup.py`、run 51793854711）
- 原因: `test_i_migration_is_repeatable_and_matches_the_new_tenant_definition` が `analysis_results` と `inventory` の仮の表を `CREATE TABLE IF NOT EXISTS public.{table} (id integer)` で作っている

## 変更1 本物の移行で表を作る

1. `for table in ("analysis_results", "inventory"):` の2行を消す
2. `bootstrap_tenant_schema(engine, _OTHER)` の直後に、本物の移行を2本流す

```python
            # 説明を付ける相手の2表は、本物の移行で作る（定義の写しを持たない）
            for filename in ("081_create_inventory.sql", "20260921_110000_pipeline_tables_public.sql"):
                await _apply_migration(engine, filename)
```

- 使える根拠: `backend/tests/test_translation_tenant_assignment_pg.py:55` が、同じ `bootstrap_tenant_schema` の後に `20260921_110000_pipeline_tables_public.sql` を流している。`migrations/081_create_inventory.sql` が指すのは `public.suppliers` だけで、`backend/tests/rls_bootstrap.py:21` の移行が作る
- 説明2本の確かめ（`feed`・`legacy`）と、ほかの assert は1つも消さない・弱めない
- 文字列の組み立てで点検をすり抜ける書き方をしない

## 確かめ（生の出力をファイルに残す）

- `BASE_SHA=$(git merge-base origin/main HEAD) HEAD_SHA=HEAD python3 scripts/check_test_schema_dup.py` が、commit の後で終了0
- `python3 scripts/tests/test_check_test_schema_dup.py` が終了0
- `python3 scripts/check_test_schema_dup.py --check-inventory docs/specs/process-hardening/pillar3-inventory.md HEAD` が終了0
- PostgreSQL 16 を相手に `backend/tests/test_inventory_sources_pg.py` の全件が合格し、skip が0件（前回と同じ起動の仕方）
- 提出前: `bash scripts/dev/check-before-submit.sh`
- commit（`--no-verify` は使わない）→ push（強制 push はしない）→ `git log origin/release/own-inventory-in-list -1 --oneline`

## 停止する条件（BLOCKED: で返す）

- 本物の移行2本のどちらかが、この使い捨て DB で流れない
- 触るファイル以外を変える必要が出た
- ほかの試験が落ちた

## 報告

- 1行目は DONE／BLOCKED: 理由／NEEDS_DECISION: 内容 のどれか
- 本文に: 点検と試験の生の出力の末尾・push した commit
