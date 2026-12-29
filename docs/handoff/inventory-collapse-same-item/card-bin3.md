---
mode: handoff
---
# 実装カード 便3: 同じ物を1行にまとめる（印の5つ・まとめる段・カスタム条件の4項目・編集画面）

親: [design.md](./design.md)（§4-1・§5-4〜§5-6・§6・§7・§13-3 が正・§13-5 の審査）・[recon.md](./recon.md)

- 状態: PO 実装承認済み（2026-12-28 チャット「1」= design §9 を決定・3便で本番まで。「PRマージ、デプロイまで完走させてくれ」。2026-12-30 PO「1」= まとめる仕組みの設計から本番まで）。§13 の設計審査は第2回で APPROVE（design §13-5）。便2（PR #6059）は 2026-12-30 06:53 JST 本番反映済み。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。
- 土台: origin/main b4144a452（便2 合流後の main）。枝 release/inventory-collapse-bin3（このカードの commit が先頭）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は Opus が作る | ○ |
| 3 | 報告の宛先 | ○（§6） |
| 4 | 1便1目的（在庫表で同じ物を1行にまとめるだけ） | ○ |
| 5 | 起点の明示 | ○（手順1） |
| 6 | PR 欄の書式（PR は Opus） | ○ |
| 7 | 合格基準を出力まで縛る | ○ |
| 8 | 件数の停止に名前を出す手順を対で置く | ○（手順6） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§6） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のもの中心 | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

## 1. 目的

カスタム条件に「同じ物をまとめる」（まとめない／一番安い／値段の差○円以内で在庫が一番多い）を足す。その条件を選んだとき、在庫表（GET /inventory と在庫表の画面）で同じ物（商品・区分・状態・セット数・単位の5つが同じ）を1行にする。最安・在庫最多の印も同じ5つで比べる。見積・請求の候補と GAS は変えない。

## 2. 触るファイル（これ以外は触らない）

- `backend/app/routers/inventory_offers.py`
- `backend/app/schemas/inventory_settings.py`
- `backend/tests/test_inventory_sources_pg.py`・`backend/tests/test_inventory_shared_settings.py`・`backend/tests/test_inventory_collapse_pg.py`（新規）
- `frontend/api-contract/openapi.json`（生成だけ）と、`npm run generate:api-types` が書き換える生成の型
- `frontend/src/pages/inventory/InventoryConditionForm.tsx`・`frontend/src/pages/inventory/inventoryRowsQuery.ts`・`frontend/src/pages/inventory/InventoryPage.tsx`
- `frontend/src/pages/inventory/inventoryRowsQuery.test.ts`・`frontend/src/pages/inventory/InventoryPage.settings.test.tsx`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`（`inventory.customConditions.` の下に足すだけ）
- 突き合わせの試験や検査が赤になったときだけ、その検査が指すファイル。報告に理由を書く。
- `migrations/`・`deploy.yml`・`scripts/`・`backend/app/services/tcg_distribution_svc.py`・`backend/app/services/inventory_aggregation.py`・`backend/app/services/inventory_sources.py` は触らない。

## 3. 作るもの（design.md が正。ここは要点）

### 3-1. 保存の形（§4-1・inventory_settings.py の `InventoryCustomCondition`）

- 足す4項目:
  - `collapse_method: Literal["none", "cheapest", "balanced"] = "none"`
  - `collapse_price_diff: int = Field(default=0, ge=0, le=10_000_000)`
  - `collapse_qty_diff: int = Field(default=0, ge=0, le=1_000_000)`
  - `collapse_show_own: bool = True`
- 「何か1つは条件を入れる」検査（今の `if not any((...))`）に `self.collapse_method != "none"` を足す。
- 前に保存した条件（4項目なし）は既定で読む。移行は作らない。

### 3-2. 受け口の問い合わせ値（GET /inventory だけ・`list_inventory_view`）

- 足す4つ:
  - `collapse: str = Query(default="none", pattern="^(none|cheapest|balanced)$")`
  - `collapse_price_diff: int = Query(default=0, ge=0, le=10_000_000)`
  - `collapse_qty_diff: int = Query(default=0, ge=0, le=1_000_000)`
  - `collapse_show_own: bool = Query(default=True)`
- 値は `read_inventory_view` に同じ名前のキーワード引数（既定は上と同じ）で渡し、そこから `_build_inventory_view_sql` に渡す。
- 見積・請求の候補（`list_item_candidates` と、その中の `read_inventory_view` の呼び出し）には足さない。既定のままにする（design §13-3「まとめる対象」）。
- 数は bind（`:collapse_price_diff`・`:collapse_qty_diff`・`:collapse_show_own`）で渡す。選び方は SQL の組み立てで分ける。その分け方は、決まった3つの値の対応表から選ぶ。利用者の文字列を SQL に埋め込まない。

### 3-3. 1文の組み立て（`_build_inventory_view_sql`）

引数を足す: `collapse: str = "none"`。数の3つは params で渡すので引数にしない。既定値なので、関数を直接呼ぶ試験はそのまま通る。

**(A) `own_select is None` のとき**: 今の文字列を1文字も変えない。印は今の3つ、rows_pg は今の `SELECT d.*, ... FROM rows_f d`、総数は rows_f のまま。`test_inventory_distribution_rows.py` の `_VIEW_SQL_BEFORE` は**直さずに**通す。

**(B) `own_select` があるとき**（本番の道）:

- 同じ物の5つ: `G = "d.product_id, d.status, d.condition, COALESCE(d.bundle_size, 0), COALESCE(d.unit_canonical, '')"`。`b.` 版や `s.` 版が要るなら、別名だけ違う同じ式にする。
- 安い順: `CHEAP = "d.price_num ASC NULLS LAST, COALESCE(d.qty_num, 0) DESC, (d.source_kind = 'A_own') DESC, d.provider ASC, d.row_key ASC"`
- `rows_b AS (SELECT d.*, <badge_cheapest の5つ版>, <badge_most_stock の5つ版>, MIN(d.price_num) OVER (PARTITION BY G) AS __min_p, FIRST_VALUE(COALESCE(d.qty_num, 0)) OVER (PARTITION BY G ORDER BY CHEAP) AS __min_q, ROW_NUMBER() OVER (PARTITION BY G ORDER BY CHEAP) AS __cheap_rank FROM rows_f d)`
  - 印の式は今の式の `PARTITION BY d.product_id, d.status, d.condition` を `PARTITION BY G` に替えるだけ（ROUND・COUNT≧2・MIN<MAX の形は同じ）。
- collapse が "balanced" のとき、その次に `rows_s` を作る。`rows_s AS (SELECT b.*, BOOL_OR(E) OVER (PARTITION BY Gb) AS __has_elig, ROW_NUMBER() OVER (PARTITION BY Gb ORDER BY E DESC, COALESCE(b.qty_num, 0) DESC, b.price_num ASC, (b.source_kind = 'A_own') DESC, b.provider ASC, b.row_key ASC) AS __stock_rank FROM rows_b b)`
  - E = `COALESCE(b.price_num IS NOT NULL AND b.price_num - b.__min_p <= :collapse_price_diff AND COALESCE(b.qty_num, 0) - b.__min_q >= :collapse_qty_diff AND COALESCE(b.qty_num, 0) > b.__min_q, FALSE)`
- rows_c（選ぶ段）:
  - none: `rows_c AS (SELECT * FROM rows_b)`
  - cheapest: `rows_c AS (SELECT * FROM rows_b d WHERE (d.price_num IS NOT NULL AND d.__cheap_rank = 1) OR (CAST(:collapse_show_own AS boolean) AND d.source_kind = 'A_own'))`
  - balanced: `rows_c AS (SELECT * FROM rows_s d WHERE (d.price_num IS NOT NULL AND CASE WHEN d.__has_elig THEN d.__stock_rank = 1 ELSE d.__cheap_rank = 1 END) OR (CAST(:collapse_show_own AS boolean) AND d.source_kind = 'A_own'))`
  - 値段が空の行は選ばれない。自社の行で値段が空なら、collapse_show_own が真のときだけ残る。
  - none のときは `:collapse_*` の bind を文に入れない。params に余分なキーがあっても害は無い。
- rows_pg は rows_c から作り、列を明示する（§5-6）。列の並びは rows_x と同じ順。
  - 順は `_ROW_COLUMNS_BEFORE_SORT`、続いて `sort_ord`・`extraction_item_ids`・`source_kind`・`own_inventory_id`・`bundle_size`・`work_code`・`category`・`cond_block`。
  - この並びはモジュールの定数として1か所に置く。
  - 形: `rows_pg AS (SELECT <d.列…>, ROW_NUMBER() OVER ({order_by}) AS __ord, d.__badge_cheapest, d.__badge_most_stock FROM rows_c d {order_by} LIMIT :limit OFFSET :offset)`。
  - `__min_p` など作業用の列は rows_pg にも rows_nx にも出さない。
- q_total の件数は `(SELECT COUNT(*) FROM rows_c)`。facet（rows_x / rows_xp から）と期限の秒数は今のまま。
- この判定は `backend/app/services/inventory_aggregation.py` の `_pick_best_offer` と同じ。値段の差は最安の値段、在庫の差は最安の行の数量と比べる。最安が同じ値段で複数あれば、数量の多い行が最安になる。`inventory_aggregation.py` は変えない。

### 3-4. 画面（§6・金型だけ・i18n）

- `InventoryConditionForm.tsx`:
  - 型 `InventoryCustomCondition` に、省略できる項目として4つ足す: `collapse_method?: "none" | "cheapest" | "balanced"`、`collapse_price_diff?: number`、`collapse_qty_diff?: number`、`collapse_show_own?: boolean`。読むときは `?? "none"`・`?? 0`・`?? 0`・`!== false` で既定にする。
  - `emptyConditionDraft` に既定値を入れる（none・0・0・true）。
  - 「並び替え」の section の前に section を1つ足す。中に `Card variant="container" density="compact"` を1つ置き、次の3つを入れる。
    - `ChoiceCardGroup appearance="pill"`。値は none/cheapest/balanced。name は `inventory-condition-collapse`。
    - balanced のときだけ、値段の差と在庫の差を出す。`TextFieldControl` を2つ使い、`inventory-settings__field`・`__label`・`__unit` の既存の class で並べる。testid は `inventory-condition-collapse-price`・`inventory-condition-collapse-qty`。入力は `toNonNegInt` で数にし、`Math.min` で上限 10,000,000／1,000,000 に収める。空欄は 0 にする。
    - none 以外のとき、`Checkbox` で「自社在庫が選ばれなかったときも別の行で出す」を出す。testid は `inventory-condition-collapse-own`。
  - 新しい色・余白の直値・新しい CSS は使わない。
  - 概要（`summarize`）: none 以外のとき1つ足す。cheapest は「まとめる: 一番安い」。balanced は「まとめる: 値段の差◯円以内で在庫が一番多い」、在庫の差が1以上なら「（在庫の差◯個以上）」も付ける。`collapse_show_own` が偽なら「・自社在庫は別に出さない」を付ける。金額は今の `amount` で書く。
  - `blockedReason` の hasFilter に `(draft.collapse_method ?? "none") !== "none"` を足す。
- `inventoryRowsQuery.ts`: `InventoryRowsQueryArgs` に `collapse?: { method: "cheapest" | "balanced"; priceDiff: number; qtyDiff: number; showOwn: boolean } | null` を足す。
  - あるときだけ次を set する: `collapse`、`collapse_price_diff`（balanced のとき）、`collapse_qty_diff`（balanced のとき）、`collapse_show_own`（"true"/"false"）。
  - 無いとき、今の問い合わせ文字列は1文字も変わらない。
- `InventoryPage.tsx`: `load` で `activeCondition` の `collapse_method` が none 以外なら、`collapse` を作って `buildInventoryRowsParams` に渡す。none・条件なしなら渡さない。依存の並びは今の `activeCondition` で足りる。
- `ja.json`・`en.json`: 同じキーを両方に足す。
  - 見出し・説明・3つの選び方・2つの欄名・自社在庫の欄・概要の文。
  - 日本語の例: 見出し「同じ物をまとめる」、説明「商品・状態・単位・セット数が同じ行を1行にします」、選び方「まとめない」「一番安い」「値段の差の中で在庫が一番多い」、欄名「値段の差（以内）」「在庫の差（以上）」。
  - 英語は同じ意味で書く。キーを直書きしない。

### 3-5. 試験

- 足す（本物 PostgreSQL・新規 `backend/tests/test_inventory_collapse_pg.py`）。部屋と行の作り方は `test_inventory_sources_pg.py` の `mixed`・`_own`・`_feed`・`_add_row`・`_get` の型に合わせ、import して使ってよい。受け口の `_get` で GET /inventory を叩く。
  - K2: 同じ物で値段違いの仕入元3行を作る。`collapse=cheapest` で1行・最安の行になる。`collapse=none`（省略）では3行。
  - K3: `_pick_best_offer` と同じ選び方になることを確かめる。10通り以上を表にする。
    - 入れる例: 差の内に在庫の多い行がある／差の外だけ／在庫の差の条件 0 と 5／最安が同じ値段で複数／数量の空を含む。
    - 1通りずつ SQL の選んだ行の値段と数量を、`_pick_best_offer(offers, AggregationRule(condition=..., price_tolerance=..., stock_tolerance=...))` の選んだ行と比べる。数量が空の行は、Python に 0 を渡す。
    - 仕入元の名前はすべて違う名前にする。同点の最後の順（row_key と index）に頼る組み合わせは作らない。
  - K4: 同じ商品・状態で単位違い・セット数違いの行は、cheapest でも別の行で残る。
  - K7: 自社の行が最安でないとき、`collapse_show_own=true` なら自社の行が残り、`false` なら残らない。
    - 自社の行が最安と同じ値段・同じ数量なら、自社の行が選ばれる（§9-D）。
    - 値段の空の自社の行は、true なら残り、false なら残らない。
  - K8: `collapse=none` の本番の道の応答（total・items の row_key 順・badge）が、同じデータで `collapse` を渡さないときと同じ。
  - K9: 1枚売りとセット売り（`bundle_size` 違い）で、印が別々に付く。
  - 総数: `collapse=cheapest` の `total` がまとめた後の行数と同じ。
- 足す（受け口の形・`test_inventory_shared_settings.py`）:
  - 4項目の保存と既定。省いた条件が none・0・0・true で読める。
  - 範囲外（price_diff 10,000,001・qty_diff -1・method "x"）が 422。
  - `collapse_method` だけ none 以外の条件を保存できる。
- 足す（画面）:
  - `inventoryRowsQuery.test.ts`: collapse ありで4つの値が付く。cheapest では差の2つが付かない。無いときは今の文字列と同じ。
  - `InventoryPage.settings.test.tsx`（または今の条件の編集の試験）: balanced を選ぶと差の2欄が出る。none では出ない。保存の送信値に4項目が入る。collapse だけの条件で保存ボタンが押せる。
- 既存の試験は緑のまま。次は**直さずに**通す。
  - `test_inventory_distribution_rows.py` の SHA の試験
  - `test_inventory_distribution_rows_pg.py` の印の試験（own_select なしの3つのまま）
  - `test_inventory_sources_pg.py` の `test_d_without_own_rows_the_list_is_the_same_as_before`
  - `test_item_candidates_pg.py`

## 4. 守ること

- 担当は sleep しない。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- フックや自動判定に止められたら、言い換えて再試行しない。止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のとき:
  - 本番への接続・`main` への push・`--force`・ファイルの削除が要るとき
  - §2 に無いファイルを直さないと通らないとき
  - design.md どおりに作れないとき
  - §3-5 の「直さずに通す」試験を直さないと通らないとき
- 行番号のずれは記録して続行する。
- PR を作らない。マージしない。GO 記録に書かない。本番に接続しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を作らない。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 作業場所を作り、このカードの枝（push 済み）の先頭に合わせる（以後は毎回、出た作業場所へ cd する）
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/inventory-collapse-bin3
    cd 作業場所 && git switch -C release/inventory-collapse-bin3 origin/release/inventory-collapse-bin3
    cd 作業場所 && git rev-parse HEAD
    cd 作業場所 && git rev-parse origin/release/inventory-collapse-bin3
    期待する出力: 2つの rev-parse が同じ値で、card-bin3.md が作業場所にある。違えば停止。
    - merge・pull・rebase・reset・force は使わない（scripts/agent-hooks/cloud/rules.md）。push が fast-forward でないと断られたら、直さずに停止する。

手順2 Python 3.12 の試験の場所を作る
    uv venv --python 3.12 /var/tmp/venv-bin3
    cd 作業場所/backend && /var/tmp/venv-bin3/bin/pip install -q -r requirements.txt
    （requirements の試験用ファイルが別にあれば、それも同じ形で入れる）

手順3 §3-1〜§3-4 を作る。

手順4 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test /var/tmp/venv-bin3/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    cd 作業場所 && git diff --stat -- frontend/api-contract
    期待する出力: openapi.json の差分は collapse の4項目と4つの問い合わせ値の分だけ。

手順5 §3-5 の試験を書き、流す。使い捨ての PostgreSQL を localhost に立てられれば、`GITHUB_ACTIONS=true` を付けて PG の試験も流す。
    cd 作業場所/backend && /var/tmp/venv-bin3/bin/python -m pytest tests/test_inventory_distribution_rows.py tests/test_read_probe_tables.py tests/test_inventory_shared_settings.py -q
    cd 作業場所/backend && /var/tmp/venv-bin3/bin/python -m pytest tests/test_inventory_collapse_pg.py tests/test_inventory_sources_pg.py tests/test_item_candidates_pg.py tests/test_inventory_distribution_rows_pg.py -q
    期待する出力: 1行目は全部 passed。2行目は、PostgreSQL があれば全部 passed で skipped 0。立てられないときは、skipped の数をそのまま報告に書く（PR の CI で確かめる）。

手順6 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/pages/inventory src/features/inventory src/pages/quote-create
    期待する出力: どれも exit 0。

手順7 commit と点検
    git add で §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: collapse same items in the inventory table by custom condition`、末尾 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`）。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main...HEAD --numstat
    期待する出力: §2 のファイルと card-bin3.md・active-work.d の札だけ。ほかがあれば名前を報告して停止。

手順8 push
    cd 作業場所 && git push -u origin release/inventory-collapse-bin3
    cd 作業場所 && git ls-remote origin release/inventory-collapse-bin3
    期待する出力: 手順7 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 便3 を受領」と1行書く。
- 完了報告の冒頭に「本報告はカード 便3（同じ物を1行にまとめる）の実行結果である」と書く。
  - 手順4〜8 の生出力の要点（passed・failed・skipped の数、exit の値、commit 番号）を本文に含める。
  - §3-5 の K2・K3・K4・K7・K8・K9・総数・保存・画面と、試験の名前の対応表を書く。
- 止まったときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

## 7. 戻し方（design §10・§13-4）

まとめる段と画面だけを戻す PR を作る。保存の形の4項目と「条件が1つある」検査に数える部分は残す。戻すと、collapse だけの保存済み条件が「条件なし」扱いになり、共有設定の読み出しが500になるため。

END OF CARD
