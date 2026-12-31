# 実装カード2: 試験の用意の直し（アプリのコードは変えない）

- 親: `docs/handoff/alias-csv-all-or-nothing/design.md`（正）。状態: PO 実装承認済み（2027-01-01）。担当はクラウドの Sonnet。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/02-db.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 別名の CSV 取り込み 試験の用意」と報告する。

## なぜ

GitHub の自動確認で、本物の DB の試験13件が `permission denied for table suppliers` で赤になった。本番ではアプリの役割が仕入元の表を読める（2027-01-01 に本番の権限を読んで確かめた）。足りないのは試験の用意だけ。もう1件は、分類表への記入漏れ。

## 触るファイル（これ以外は触らない）

- `backend/tests/test_supplier_alias_import_pg.py`
- `backend/tests/test_shared_db_cleanup_lock_guard.py`（`_REVIEWED` に1件足すだけ）

## やること

1. `test_supplier_alias_import_pg.py`
   - `pg` の import 元を `tests.test_tcg_work_matching_integration` に変える（同じ物。分類表の決まりがこの書き方を求める）。`MIGRATIONS` も同じ所から import する。
   - `_world`: `_prepare_aliases` の後に、`MIGRATIONS / "20261016_020000_add_suppliers_rls.sql"` を流し、`GRANT SELECT ON public.suppliers TO salesanchor_app` を流す。本番と同じ形（行の制限があり、アプリの役割で読める）にするため、と英語で1行書く。
   - K1: 200 を見た後、`inserted` と、DB に残った語の一覧を、1つの組で比べる。例: `assert (resp.json()["inserted"], [r[1] for r in _rows(cur)]) == (3, ["fake a", "fake b", "fake c"])`。その後に、今ある登録元の比べ方を残す。直す前のコードで流した時に、件数と実物の食い違いが1行に写るため。
   - K3: `_assert_rejected_at` の前に、`assert (resp.status_code, _rows(cur)) == (400, []), resp.text` を置く。後ろの `_rows(cur) == []` は重なるので消す。
   - ほかの試験は変えない。
2. `_REVIEWED` に、次の1件を足す。文はこのとおりに写す。行番号は書かない。

```python
    "test_supplier_alias_import_pg.py::test_k6_exported_csv_imports_into_empty_table": (
        "own_database",
        "pg fixture（test_tcg_work_matching_integration）が作る使い捨て DB。行を外す cur も同じ DB への接続",
    ),
```

試験の中にある、行を外す SQL の文は、命令にも検索語にも書かない。書くと、読むだけの検索でもクラウドの見張りが止める（手引き guards/02-db.md の「危険語を grep のパターンに書く」）。ファイルは Read で読み、Edit で直す。直す行にその文は無い。

`skip`・`xfail` を足さない。試験を消さない。

## 確かめ（`backend/`）

- `uv venv --python 3.12 /tmp/aliasenv`、`uv pip install --python /tmp/aliasenv/bin/python -r requirements.txt -r requirements-dev.txt`。
- `/tmp/aliasenv/bin/python -m pytest tests/test_supplier_alias_rules.py tests/test_supplier_alias_import_pg.py tests/test_shared_db_cleanup_lock_guard.py -q -p no:cacheprovider --no-cov`。本物の DB の試験は skip でよい（GitHub が流す）。印を手で付けて skip を外さない。PostgreSQL を自分で立てない。
- 触った2ファイルの `ruff check`。
- `git diff --stat` に、上の2ファイルのほかが無い。

## 終わったら

commit 1つにして push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。PR は作らない。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
