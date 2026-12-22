---
mode: handoff
---
# 実装カード 便1: 自社在庫の索引と受け口

親: [design.md](./design.md)（§3・§4・§5・§7）・[recon.md](./recon.md)

- 状態: PO 実装承認済み（2026-12-23 チャット「1」「PRマージ、デプロイまで完走させてくれ」）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready（Opus が作る） | ○ |
| 3 | 報告の宛先 | ○（§6） |
| 4 | 1便1目的（受け口だけ。画面は便2） | ○ |
| 5 | 起点の明示 | ○（手順1） |
| 6 | PR 欄の書式（PR は Opus） | ○ |
| 7 | 合格基準を出力まで縛る | ○ |
| 8 | 件数の停止に名前を出す手順を対で置く | ○（手順6） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§6） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のもの中心 | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・07-migration.md。

## 1. 目的

自社在庫を、同じ商品・同じ状態で2行に分けず、検索・追加・変更・削除・CSV の往復ができる受け口にする。画面は変えない。

## 2. 触るファイル（これ以外は触らない）

- `migrations/20261223_143700_add_own_inventory_unique.sql`・`migrations/20261223_143701_add_own_inventory_unique_down.sql`（新規）
- `scripts/run_all_migrations.sh`
- `backend/app/services/tenant.py`
- `backend/app/services/own_inventory_svc.py`（新規）
- `backend/app/routers/own_inventory.py`・`backend/app/schemas/own_inventory.py`
- `backend/app/realtime/topics.py`
- `backend/tests/test_own_inventory.py`・`backend/tests/test_own_inventory_pg.py`（新規）
- `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts`（生成だけ）
- `frontend/src/lib/apiErrorReason.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json`（理由コードの文だけ）
- 失敗の文の台帳や突き合わせの試験が赤になったときだけ、その検査が指すファイル。報告に理由を書く。

## 3. 作るもの（design.md が正）

### 3-1. 移行

- `DO` で `^tenant_\d+$` の部屋を回し、`to_regclass` で表が無い部屋は飛ばす。手本は `migrations/20261127_100000_add_calendar_team_share.sql`。
- 部屋ごとに次を流す。値は書き換えない。

      CREATE UNIQUE INDEX IF NOT EXISTS uq_own_inventory_product_condition
        ON %I.own_inventory (tenant_id, product_id, condition) NULLS NOT DISTINCT

- 同じ索引を `backend/app/services/tenant.py` の own_inventory の定義の直後にも足す。
- `scripts/run_all_migrations.sh` の `run_sql migrations/20261216_100000_add_inventory_shared_settings.sql` の後、`mr_report_summary` の説明行より上に、日本語の注釈と `run_sql` を1行足す。
- 戻す用のファイルは索引を外すだけ。並びには入れず「手動実行のみ」と注釈する。

### 3-2. 受け口

- design §4 の表の8つをそのとおりに作る。固定の道は番号の道より前に置く。取り込みの2つは `Depends(require_permission("products.create"))` と `Depends(require_permission("products.update"))` を並べる。
- 状態の選択肢は `public.line_conditions` から引く。条件は `is_active`、`not_excluded_condition_sql`（`backend/app/services/tcg_condition_review_svc.py`）、`canonical` が `FLAG_SINGLE` でない、`tenant_id` が NULL か自分の会社。重なりは1つにする。
- 商品名は `public.products` を結合して引く。実列名は先に model と移行で確かめる（product_name_ja は `name`、product_name_en は `name_en`、番号は `product_code` の見込み）。`products.unit_price`・`p.unit_price` の文字は書かない（別名は `prod` にする）。
- 追加・変更・取り込みの応答も、一覧と同じ項目（商品名つき）を返す。取り込みの確定の応答は件数だけでよい。
- `physical_qty` は int の範囲（0〜2147483647）、`unit_price` は NUMERIC(15,2) の範囲で先に断る。
- 重複は `IntegrityError` のうち索引名 `uq_own_inventory_product_condition` のものだけを 409 `duplicate:own_inventory` にする。商品が無い外部キーの誤りは 404 `not_found:product`。どちらも rollback のあと `reset_tenant_context`。ほかはそのまま上げる。
- 引当・解除・発送の3つと `inventory_reservation.py` は変えない。
- 既存の POST の reserved_qty は受け付けたままにする。

### 3-3. CSV

- design §5 をそのとおりに。解析・判定・書き出しは `own_inventory_svc.py` に置き、下見と確定で同じ関数を使う。
- 確定: 指紋の照合 → 対象の会社の既存行を id 順に `FOR UPDATE` → 判定 → 誤りがあれば rollback して 422 → 違う行だけ追加・更新 → 監査記録 → commit → `reset_tenant_context`。応答は inserted・updated・unchanged。
- 商品・既存行・状態はまとめて引き、行ごとに問い合わせない。

### 3-4. 理由コードの文

- design §4 の理由コードを `apiErrorReason.ts` と ja/en の `apiError` に足す。文は「起きたこと＋次にすること」。例: 「同じ商品・同じ状態の在庫がすでにあります。一覧でその在庫を開いて数を直してください。」

### 3-5. 試験

- `test_own_inventory_pg.py` は `backend/tests/test_channel_masters_shared_pg.py` の型（使い捨ての DB・`tests.rls_bootstrap`）に合わせる。会社番号は他の試験とぶつからないものを選ぶ。
- 確かめること: (1) 移行を2回流せる・表の無い部屋で落ちない (2) 同じ商品×状態の2件目は 409、状態が NULL 同士でも索引が断る (3) 同時の登録2つで1行 (4) 正本に無い状態・FLAG_SINGLE・配信対象外を断る (5) 数の変更・引当済みより小さい数の拒否・引当済みの行の削除の拒否・削除 (6) CSV の往復で全行 unchanged・updated_at も同じ。メモは `=1+1`・`'=1+1`・`''x`・カンマ・改行・空、単価は空と小数を含める (7) 誤り1行と正しい行の混在で行番号とコードが返り、確定は 422、表の中身が前と同じ (8) CSV に無い行が残り、数が置き換わる (9) 指紋違いは 409 (10) 会社2つで、一覧・書き出し・変更・削除に相手の行が出ない (11) products.create だけの人は取り込めない (12) 検索の `%` は文字として扱う。
- `backend/tests/test_own_inventory.py` の既存の試験は緑のまま。

## 4. 守ること

- 担当は sleep しない。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のとき: 本番への接続・`main` への push・`--force`・ファイルの削除が要るとき／§2 に無いファイルを直さないと通らないとき／design.md どおりに作れないとき。
- 行番号のずれは記録して続行する。
- PR を作らない。マージしない。GO 記録に書かない。本番に接続しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を作らない。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 作業場所を作り、設計の枝を取り込む（以後は毎回、出た作業場所へ cd する）
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/own-inventory-menu
    cd 作業場所 && git merge --no-edit origin/release/own-inventory-menu
    期待する出力: design.md と card-bin1.md が作業場所にある。ぶつかったら停止。

手順2 §3-1〜§3-4 を作る。

手順3 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    期待する出力: 差分は own-inventory の分だけ。

手順4 §3-5 の試験を書き、使い捨ての PostgreSQL（localhost）で流す
    cd 作業場所/backend && python -m pytest tests/test_own_inventory.py tests/test_own_inventory_pg.py tests/test_realtime_topics.py tests/test_api_error_reason_sync.py -q
    期待する出力: 全部 passed、skipped 0。PostgreSQL を立てられないときは飛ばさず報告に書く。

手順5 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/lib src/lib/query/batch3cPages.test.tsx
    期待する出力: どれも exit 0。

手順6 commit と点検
    git add で §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: own inventory uniqueness, edit, delete and CSV round-trip API`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main --numstat
    期待する出力: §2 のファイルと設計の docs・台帳だけ。ほかがあれば名前を報告して停止。

手順7 push
    cd 作業場所 && git push -u origin release/own-inventory-menu
    cd 作業場所 && git ls-remote origin release/own-inventory-menu
    期待する出力: 手順6 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 便1 を受領」と1行書く。
- 完了報告の冒頭に「本報告はカード 便1（自社在庫の受け口）の実行結果である」と書き、手順3〜7 の生出力を本文に全文含める。§3-5 の(1)〜(12)と試験の名前の対応表を書く。
- 止まったときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
