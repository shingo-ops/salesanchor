---
mode: handoff
---
# 実装カード 便1b: 自社在庫の受け口の審査指摘の直し

親: [design.md](./design.md)（§3・§4・§7）・[card-bin1.md](./card-bin1.md)

- 状態: PO 実装承認済み（2026-12-23。便1と同じ範囲の直し）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・マージ判断。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md。

## 1. 目的

PR 5961 のマージ前審査で出た指摘を直す。会社から見えない商品では登録できないようにし、足りない試験を足す。

## 2. 触るファイル（これ以外は触らない）

- `backend/app/routers/own_inventory.py`
- `backend/app/services/own_inventory_svc.py`
- `backend/tests/test_own_inventory_pg.py`
- `backend/tests/test_own_inventory.py`（今の試験が §3-1 の変更で赤になったときだけ。確かめる内容は弱めない）

## 3. 作るもの

### 3-1. 新規登録の前に商品を確かめる

- `create_own_inventory` で、状態の照合の後・INSERT の前に、`public.products` を id で1回引く。会社の見え方の制限（RLS）が効くこの接続のまま引く。
- 見つからなければ 404、理由コードは既存の `not_found:product`。
- 引く関数は `own_inventory_svc.py` に置く。外部キーの失敗を 404 にする今の処理は残す。

### 3-2. 取り込みの追加の順番をそろえる

- `build_plan` の最後で `plan.inserts` を商品 id・状態の順に並べる。2つの取り込みが同時に来たとき、互いに待ち合って片方が失敗するのを防ぐ。理由を日本語の注釈で1行書く。
- 誤りの一覧（`plan.errors`）の並びは変えない。

### 3-3. 試験（`test_own_inventory_pg.py` に足す。本物の PostgreSQL で流す）

1. 会社 B だけの商品（`tenant_id` が B）の id を会社 A が POST すると 404 `not_found:product`、在庫は0行。会社 B が POST すると 201。存在しない id も 404。
2. 引当と編集の同時実行: 在庫5に対し、引当4と、在庫数を3にする編集を `asyncio.gather` で同時に流す。どちらが先でも、終わった後に「引当済みの数 ≦ 在庫数」で、500 が無い。
3. 引当と削除の同時実行: 終わった後は「行が無く引当は失敗」か「行が残り削除は 409」のどちらかで、500 が無い。
4. 下見の後に引当が増えた場合: 在庫5の行を2に減らす CSV を下見（誤り0件）→ 引当4 → 確定は 422 `own_inventory_csv_has_errors`、行は変わらない。
5. 確定の途中で失敗した場合: 2行を追加する CSV で、2行目の書き込みだけが一意の索引にぶつかる状況を作り、確定が 409、CSV による行が1つも残らないことを確かめる。作り方の例は、`build_plan` を包み、計画ができた後に管理用の接続で同じ組の行を先に入れる形。
6. 逆の順に並んだ同じ2商品の CSV を2つ同時に確定する: 500 が無く、同じ商品・同じ状態の行が1つずつ。

## 4. 守ること

- 設計どおりに作れない、推測でしか決められない、§2 に無いファイルが要るときは、変えずに `BLOCKED:` か `NEEDS_DECISION:` で報告する。
- 試験を弱めない・飛ばさない。見張りに止められたら言い換えて通さない。
- 本番に触らない。PR・マージはしない。台帳は commit しない。

## 5. 手順

手順1 §3-1・§3-2 を直し、§3-3 の試験を足す

手順2 使い捨ての PostgreSQL（localhost）で流す
    cd 作業場所/backend && python -m pytest tests/test_own_inventory.py tests/test_own_inventory_pg.py tests/test_realtime_topics.py tests/test_api_error_reason_sync.py -q
    期待する出力: 全部 passed、skipped 0。

手順3 API の型が変わらないことを確かめる
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所 && git status --short
    期待する出力: `frontend/api-contract/openapi.json` が出ない。

手順4 commit と点検
    §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `fix: reject invisible products and order import inserts`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && bash scripts/dev/check-before-submit.sh
    期待する出力: §2 のファイルだけ。落ちた検査0件。

手順5 push
    cd 作業場所 && git push -u origin release/own-inventory-menu
    cd 作業場所 && git ls-remote origin release/own-inventory-menu
    期待する出力: 手順4 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 便1b を受領」と1行書く。
- §3-3 の1〜6と試験の名前の対応、手順2〜5 の結果、設計と違えた所、未確認を書く。
- 停止したときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
