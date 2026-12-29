# design — 在庫表で「同じ物」を条件で1行にまとめる（自社在庫も候補）

- 状態: PO 承認済み（2026-12-28 PO「1」= §9 A〜J をそのまま決定・3便で本番まで進める）。設計審査は §12。
- 現状の事実: docs/handoff/inventory-collapse-same-item/recon.md（同じフォルダ）。番号は recon の節。
- 発行名義: POの委任に基づくClaude Opus（ccopusgo）。

## 1. 目的と成功条件（KGI）

PO の依頼（2026-12-28）: 同じ状態の同じ商品が複数並ぶのを、カスタム条件で「一番安い仕入元だけ」「最安との差が○円以内で在庫が一番多い仕入元だけ」などに1行にしたい。自社在庫が条件に当たらないときも、自社在庫を出すか出さないかを選べるようにしたい。

| # | 成功条件（PO が画面で○×を付けられる形） |
|---|---|
| K1 | カスタム条件の編集画面に「同じ物をまとめる」の欄があり、選び方（まとめない／一番安い／値段の差○円以内で在庫が一番多い）・値段の差（円）・在庫の差（個）・自社在庫を別の行で出すか、を保存できる |
| K2 | 「一番安い」の条件を選ぶと、同じ物（§3）は在庫表で1行だけになり、その行は同じ物の中で一番安い |
| K3 | 「値段の差○円以内で在庫が一番多い」の条件を選ぶと、最安との差が○円以内で、在庫が最安より○個以上多い行のうち在庫が一番多い行が残る。当てはまる行が無ければ最安が残る |
| K4 | 単位かセット数が違う行は別の物として残る（例: RRRカードの1枚売りと束売りが両方残る） |
| K5 | 自社在庫の登録画面・一覧・取り込み表に「単位」「セットの数」がある。同じ商品・状態でも単位かセット数が違えば別の行で登録できる |
| K6 | 販売の状態が「有効」で売れる数が1以上の自社在庫が、在庫表に「自社在庫」として出る |
| K7 | まとめる条件で自社在庫が選ばれなかったとき、「別の行で出す」なら自社在庫の行も出て、「出さない」なら出ない |
| K8 | カスタム条件を選んでいないとき、在庫表の行は今と同じ（自社在庫の行が足されることを除く） |
| K9 | 最安・在庫最多の印は §3 の同じ物の中で比べる（1枚売りと束売りを比べない） |

## 2. 対象と対象外

- 対象: アプリの在庫表（GET /inventory と InventoryPage）、カスタム条件（保存の形と編集画面）、自社在庫（表の列・索引・登録画面・一覧・CSV）。
- 対象外:
  - GAS 在庫一覧（配信行 distribution_rows_parts は変えない。カスタム条件も自社在庫も GAS には無い。§9-H）。
  - 見積の下書きの選び方 public.inventory_aggregation_rules（変えない）。
  - 単位をそろえる仕組み（別セッション release/unit-unify-inventory-shaping）。
  - 会社の設定の使われていない3つの設定（tenant_settings.inventory_agg_filter ほか）の削除は次の便（§9-J）。
  - ADR-095 付録1-1（1注文で複数提供元から引くときの価格）は別の話。今回は決めない。

## 3. 決めたこと（PO の決定 2026-12-28）

- 「同じ物」= 商品・状態・在庫か予約か・セットの数・単位 の5つが全部同じ（PO「1」）。
- まとめる決まりはカスタム条件ごとに持つ。値段の差（円）と在庫の差（個）も条件として登録して切り替える（PO の文）。
- 自社在庫もまとめる候補に入れる（PO「1」）。単価は仕入れた値段として扱う（PO「1」）。
- セットは別物（PO の文）。単位が違えば別物（PO「1」）。
- 自社在庫に単位とセットの数の欄を足す（PO「1」・登録イメージを確認済み）。

## 4. 保存の形（DB・SSOT）

### 4-1. まとめる決まり（カスタム条件の JSON に足す）

public.tenant_settings.inventory_custom_conditions の各要素（backend/app/schemas/inventory_settings.py:11-37）に4項目を足す。列は増やさない（JSONB の中身の型を pydantic で守る）。

| 項目 | 型 | 既定 | 意味 |
|---|---|---|---|
| collapse_method | "none" \| "cheapest" \| "balanced" | "none" | まとめない／一番安い／値段の差○円以内で在庫が一番多い |
| collapse_price_diff | int 0〜10,000,000 | 0 | 値段の差（円）。balanced のときだけ使う |
| collapse_qty_diff | int 0〜1,000,000 | 0 | 在庫の差（個）。0 は「在庫の差の条件なし」（在庫が最安より多ければよい） |
| collapse_show_own | bool | true | 自社在庫が選ばれなかったとき、自社在庫を別の行で出す |

- 既存の保存済み条件は項目が無い → 既定値で読む（まとめない）。書き換えの移行は不要。
- 「何か1つは条件を入れる」検査（inventory_settings.py:35）に collapse_method != "none" も数える。

### 4-2. 自社在庫の単位とセットの数（各会社の部屋の own_inventory）

- 列を足す: unit text NULL（public.line_units.canonical の名前。空は単位なし）、bundle_size integer NULL（2 以上。空は1つ売り）。CHECK (bundle_size IS NULL OR bundle_size >= 2)。
- 単位は書き込むときにサーバーが public.line_units と照合する（状態と同じ形・ADR-099 追記 2026-12-23）。自社在庫用の単位の一覧は作らない。
- 一意の索引を (tenant_id, product_id, condition, unit, bundle_size) NULLS NOT DISTINCT に張り替える。名前は今の uq_own_inventory_product_condition のまま（仮の名前で5列の索引を作る → 古い索引を消す → 元の名前に改名。既に5列なら何もしない）。名前を残すのは、全件流し直し（scripts/run_all_migrations.sh の full）で古い移行 20261223_143700 がまた走っても `IF NOT EXISTS` で素通りさせ、3列の索引を作り直させないため（審査の指摘1）。backend/app/services/tenant.py:1230-1232 の新しい部屋の DDL も同じ名前・5列にする。手順は card-bin1.md §3-1。
- ADR-099 に追記: 自社在庫の1行は「会社×商品×状態×単位×セット数」で1つ。

## 5. 在庫表の計算（GET /inventory）

backend/app/routers/inventory_offers.py:283-347 の1文の中で行う（動的ビュー・ADR-099 §4。保存しない）。配信行の定義 distribution_rows_parts（tcg_distribution_svc.py:303-381）の SQL 文字列は1文字も変えない（GAS に出す行と、固定 SHA の試験 test_inventory_distribution_rows.py:276-286 を守る。§9-H）。

1. セットの数の取り方（審査の指摘3）: 配信行の最終 SELECT（tcg_distribution_svc.py:291-301）に bundle_size は無い。在庫表の側で `LEFT JOIN {_distribution.TCG_SCHEMA}.analysis_results arb ON arb.id = CAST(x.row_key AS uuid)` して（表の置き場は配信行と同じ TCG_SCHEMA から取る。`public.` と直書きすると、TCG_SCHEMA を tenant_901 に差し替える本物 PostgreSQL の試験（test_tcg_work_matching_integration.py:422-423）で別の表を読む。原文の受け口 inventory_offers.py:506-508 と同じ書き方。審査 第4回の指摘18） `arb.bundle_size` を取る（主キーの索引を使うため、列の側を文字にしない。審査 第3回の指摘14）。この結合は配信行の側（rows_main・rows_plain）だけに書き、自社在庫の row_key（`own:` で始まる）には掛けない。row_key は `ar.id::text`（同:342）で、analysis_results.id は UUID。同じ投稿をまとめた行の row_key は先頭の行の id で、まとめの鍵 gkey（同:347-349）に bundle_size が入っているので、まとめた行の中でセットの数は同じ。
2. 足す列と合流の位置（審査の指摘5）: 新しい段 rows_u（rows_main と rows_own の UNION ALL）を作り、rows_x（:300-303）は rows_u から作る（cond_block の窓関数より前に合流する）。同じ投稿をまとめる設定が真のときは、rows_plain にも同じ形で rows_own を足した rows_pu を作り、rows_xp（絞り込み候補の元）は rows_pu から作る。
   - 配信行の側に足す列: `'supplier'::text AS source`・`arb.bundle_size AS bundle_size`。
   - rows_own は rows_main と同じ列を同じ並び・同じ型で全部出し、最後に source・bundle_size を足す。型は rows_main の列に CAST でそろえる。列ごとの値:

| 列 | 自社在庫の値 |
|---|---|
| posted_at | `TO_CHAR(oi.updated_at AT TIME ZONE 'Asia/Tokyo', 'YYYY-MM-DD HH24:MI:SS')` |
| mark | `COALESCE(p.mark, '')` |
| japanese_title・english_title | bundle_title_sql()（同:262-280）をそのまま使う。oi を別名 ar で読み `oi.unit AS unit_canonical` を出す副問い合わせにし、lu は下の「単位の呼び名」の行 |
| condition | `oi.condition` |
| unit_price・quantity | `COALESCE(ROUND(oi.unit_price)::bigint::text, '')`・`COALESCE(oi.available_qty::text, '')` |
| note_ja | `COALESCE(oi.note_ja, '')` |
| status | `'In Stock'` |
| release_date・series | `COALESCE(p.release_date::text, '')`・`COALESCE(ser.name_ja, '')`（配信行と同じ結合） |
| provider | `''`（画面は source で「自社在庫」と出す） |
| search_keywords | 配信行と同じ式。式は tcg_distribution_svc.py に関数（例 `search_keywords_sql()`）として出し、配信行もその関数を使う（出来上がる配信行の文字列は変えない。固定 SHA の試験で確かめる）。関数に出すと distribution_rows_parts の本文から `public.product_search_keywords` が消え、表の一覧の試験（test_read_probe_tables.py:17-24 の INVENTORY_FUNCTIONS）が「余り」で落ちるので、同じ便でこの関数と `own_unit_label_join_sql()` を INVENTORY_FUNCTIONS に足す（READ_PROBE_TABLES は変えない。審査 第4回の指摘19） |
| ship_ja | `''` |
| posted_ts | `oi.updated_at` |
| row_key | `'own:'` と `oi.id::text` をつないだもの |
| product_id | `oi.product_id` |
| supplier_id | `NULL`（配信行の型に CAST） |
| unit_canonical | `COALESCE(oi.unit, '')` |
| price_num・qty_num | `CAST(oi.unit_price AS numeric)`・`CAST(oi.available_qty AS numeric)`（桁の指定なしの numeric。配信行の `NUMERIC(14,2)` に CAST すると、自社在庫で登録できる上限 `PRICE_MAX`（schemas/own_inventory.py:24・約10兆）が桁あふれして在庫表全体が500になるため。審査 第2回の指摘5） |
| merged_count | `1` |
| sort_ord | `(SELECT COALESCE(MAX(m.sort_ord), 0) FROM rows_main m) + ROW_NUMBER() OVER (ORDER BY oi.id)`（配信行の後ろ） |
| extraction_item_ids | 空の配列（配信行の型に CAST） |
| source・bundle_size | `'own'`・`oi.bundle_size` |

   - 単位の呼び名（審査 第3回の指摘9）: public.line_units は同じ canonical に複数の行があり得るので、そのまま結合すると行が増える。rows_own では次の1行だけを引く。
     `LEFT JOIN LATERAL (SELECT l.name_ja, l.name_en, l.canonical FROM public.line_units l WHERE l.canonical = oi.unit AND (l.tenant_id IS NULL OR l.tenant_id::text = current_setting('app.tenant_id', true)) ORDER BY (l.tenant_id IS NULL), l.id LIMIT 1) lu ON TRUE`
     - 並びは「自分の会社の行 → 共用の行 → id の小さい順」。is_active では絞らない（登録の後で名簿から外れた単位でも呼び名を出す）。
     - 会社は `current_setting('app.tenant_id', true)` で取る（在庫表の受け口に会社の番号の引数は無く、set_tenant_context が search_path と一緒に設定する・backend/app/auth/dependencies.py:307-322）。
     - この LATERAL の文字列は tcg_distribution_svc.py に関数（例 `own_unit_label_join_sql()`）として1か所に置く。card-bin1.md §3-2 の unit_options の label も、同じ並び（自分の会社 → 共用 → id）で name_ja を選ぶ。
     - bundle_title_sql()（同:262-280）は `ar.bundle_size`・`ar.unit_canonical`・`p`・`lu` の別名を前提にする。rows_own の副問い合わせは `oi.bundle_size AS bundle_size`・`oi.unit AS unit_canonical` を出して ar と名付け、上の lu と p（public.products）を結合してから bundle_title_sql() を使う。
   - 表の読み方（審査 第4回の指摘21）: `FROM own_inventory oi` と部屋の名前を付けずに書く（set_tenant_context が search_path をその会社の部屋にする・dependencies.py:306。own_inventory_svc.py:35 と同じ書き方）。条件に `oi.tenant_id = CAST(current_setting('app.tenant_id', true) AS integer)` も入れる（own_inventory_svc.py の全ての読み出しと同じく会社の番号でも絞る）。部屋の名前を付けないので、表の一覧の試験（test_read_probe_tables.py:28 の正規表現）には拾われず、READ_PROBE_TABLES（会社の部屋の表は持たない）も変えない。
   - 出す自社在庫: status='active' かつ available_qty >= 1（§9-E）。自社在庫は時間の枠（max_age_hours・24時間以内）で絞らない（仕入元の投稿の古さの決まりで、自社の持ち物には当たらないため）。
   - 配信の期間 max_age_hours が未設定なら、今と同じく在庫表は何も出さない（:387-392 の早い返却をそのまま。本番の値は 48 で設定済み・2026-12-28 reader 鍵で読んだ）。
3. 絞り込み（rows_f・:307）は今のまま両方の行に掛ける。提供者の絞り込み（審査の指摘4・§9-F）:
   - 受け口に `supplier_include_own`（bool・既定 false）を足す。`supplier_ids` は今の整数だけの形のまま。
   - 選ぶ側（:217-221）: supplier_include_own が偽なら、今と同じ `d.supplier_id IN (…)`（条件の文字列も params も今のまま。`:sel_own` は足さない。test_inventory_distribution_rows.py:356-357 の一致の試験がそのまま通る）。supplier_include_own が真のときだけ、整数があれば `(d.source = 'own' OR d.supplier_id IN (…))`、整数が無ければ `d.source = 'own'`（審査 第5回の指摘26）。
   - 非表示の側（:223-227）: `(d.supplier_id IS NULL OR d.supplier_id NOT IN (…))`。自社在庫は非表示の対象にならない。
   - 保存の形: カスタム条件（inventory_settings.py:11-37）に `supplier_include_own: bool = False` を足す。`supplier_ids: list[int]` は変えない。「何か1つは条件を入れる」検査（:35）にも数える。
   - 画面: InventoryConditionForm.tsx:194-203 の MultiSelect の候補の先頭に「自社在庫」（値 own）を足す。onChange で own を取り除いて supplier_include_own に、残りを Number にして supplier_ids に入れる（:202 の `ids.map(Number)` に own を通さない）。在庫表の絞り込みの欄も同じ。
   - カスタム条件と欄の重なり（審査 第2回の指摘7）: inventoryEffectiveFilters.ts:38 は今 `saved.supplier_ids` だけを重ねる。保存側の一覧を「supplier_include_own が真なら own を足した文字列の一覧」にしてから重なりを取る。送る直前（InventoryPage.tsx:242）に own を取り除いて `supplier_include_own=true` に、残りを `supplier_ids` に分ける。重なりが空なら今と同じく0件。
   - 例: 条件が「自社在庫だけ」で欄に仕入元Aを選ぶ → 重なりは空 → 0件（条件より広くならない）。
   - 概要（InventoryConditionForm.tsx:81 付近）: supplier_include_own が真なら提供者の並びの先頭に「自社在庫」と出す。
   - 保存できるかの検査（InventoryConditionForm.tsx:237 の hasFilter）: supplier_include_own と collapse_method（"none" 以外）も「条件が1つある」に数える（受け口 inventory_settings.py:35 の検査と同じにする）。
   - 絞り込み候補: facet の行に source を足す。仕入元の候補（InventorySupplierFacet、id は int のまま）は source='supplier' かつ supplier_id が空でない行だけから作る。応答に `has_own_stock: bool`（候補の元に自社在庫の行があるか）を足す。
   - 「自社在庫」の候補を出す決まり（在庫表の欄・カスタム条件の編集の両方で同じ。審査 第3回の指摘12）: `has_own_stock` が真、または今選んでいる・保存済みの値に own がある（supplier_include_own が真）ときに、候補の先頭に出す。どちらでもなければ出さない（選んだ値が候補から消えて外せなくなることを防ぐ）。上の MultiSelect の「先頭に足す」もこの決まりに従う。
4. 印（審査の指摘7・§9-I・K9）: 新しい段 rows_b（rows_f から）で印を付ける。まとまりは §3 の5つ `PARTITION BY product_id, status, condition, COALESCE(bundle_size, 0), COALESCE(unit_canonical, '')`（:310-321 の3つを置き換える）。まとめる前に付けるので、1行にまとめた後も「同じ物の中で最安・在庫最多だった」印が残る。
5. 新しい段 rows_c（rows_b から）でまとめる。collapse_method='none' または条件未選択なら rows_c = rows_b。
   - まとまり: 印と同じ5つ。
   - 安い順: price_num ASC, COALESCE(qty_num,0) DESC, 自社在庫を先, provider ASC, row_key ASC（同点の扱い §9-D。数量が空は判定と同じく0として並べる。審査 第3回の指摘11）
   - cheapest: 安い順の先頭1行。
   - balanced: 「price_num − 最安 ≦ collapse_price_diff かつ COALESCE(qty_num,0) − COALESCE(最安のqty,0) ≧ collapse_qty_diff かつ COALESCE(qty_num,0) > COALESCE(最安のqty,0)」の行があれば、在庫の多い順（COALESCE(qty_num,0) DESC, price ASC, 自社在庫を先, provider, row_key）の先頭。無ければ最安。backend/app/services/inventory_aggregation.py:263-304 と同じ判定（数量が空は0として比べる）。
   - 値段が空の行（自社在庫だけが該当）は候補にしない。その行は自社在庫の扱い（collapse_show_own）に従う。
   - 自社在庫が選ばれず collapse_show_own=true なら、その自社在庫の行も残す。
6. 総数（:332）・ページ（:322-325）は rows_c から。rows_pg は rows_c を並べてページに切るだけにする（印は rows_b で付け済み）。
   - 列の並び（審査 第2回の指摘4）: q_total・q_page・q_facet は UNION ALL でつなぐ（:322-341）ので、rows_pg は `d.*` で出さず列を明示する。並びは今と同じ「行の列 → `__ord` → `__badge_cheapest` → `__badge_most_stock`」。rows_b・rows_c で足す作業用の列（まとまりの最安など）は rows_pg に出さない。rows_nx（型付きの空行）にも足さない。
   - 組み立て関数 `_build_inventory_view_sql` に足す引数（collapse など）には既定値を付ける（本物 PostgreSQL の試験が関数を直接呼ぶため）。既定値のときは rows_c = rows_b。
7. 次に時間の枠から外れるまでの秒数（:326-330）は、source='supplier' の行だけで計算する（自社在庫の古い更新日時で負の秒数を出さない。審査の指摘6）。
8. 受け口に問い合わせ値を足す: collapse（none|cheapest|balanced）・collapse_price_diff・collapse_qty_diff・collapse_show_own・supplier_include_own。画面はカスタム条件を選んだときに渡し、ほかの絞り込みを足しても保つ（#6000 の「カスタム条件＋足した条件」）。
9. 行の型（審査の指摘6）: InventoryRow の supplier_id を int | None に、unit_price を int | None にする（:172 の `row["price_num"] or 0` をやめ、値段の空は空のまま返す。今の配信行は price_normalized IS NOT NULL なので仕入元の行は変わらない）。stock_source（"supplier"|"own"・応答の名前を source にしない理由は2行下）と bundle_size を足す。画面は値段の空を「-」と出す。画面の行の型は手で直す（2行下）。原文タブ（extraction_item_ids）は自社在庫では空で、開く導線を出さない。
   - 具体（審査 第3回の指摘10）: 原文の受け口 inventory_offers.py:484 は ID を1件以上求めるので、自社在庫の行で開くと誤りになる。InventoryPage.tsx のスマホの原文ボタン列（:199 の `buildInventoryRawTextColumn({ t, onOpen: setDrawerRow })`）と PC の行のクリック（:745 の `onRowClick`）は、行の `stock_source === 'own'` のとき動かさない（押せない見た目にし、解析パネルも開かない）。vitest で、自社在庫の行を押しても原文の受け口を呼ばないことを確かめる（行番号は審査 第4回の指摘22で直した）。
   - 画面の行の型は手書き（frontend/src/features/inventory/inventoryColumns.tsx:24-45 の `InventoryRow`。生成の型ではない）。ここで `supplier_id: number | null`・`unit_price: number | null`・`stock_source: "supplier" | "own"`・`bundle_size: number | null` にする（審査 第4回の指摘22）。
   - 応答の列名は `source` でなく `stock_source` にする。schemas/inventory_offers.py には仕入れ情報の `source: InventorySource = "manual"`（:64）があり、InventoryRow の説明（:132）も「source は含めない」と書いているため、同じ名前で別の意味を持たせない。既定値は `"supplier"`（今の仕入元の行の作り方と、InventoryRow を直接作る既存の試験を変えずに済む）。自社在庫の行は必ず `"own"` を明示して作る。SQL の中の作業用の列名は `source` のままでよい（審査 第4回の指摘23）。

## 6. 画面（デザイントークン・金型だけ・i18n）

- カスタム条件の編集（frontend/src/pages/inventory/InventoryConditionForm.tsx）: 既存の Card variant="container" の並びに「同じ物をまとめる」Card を1つ足す。中身は既存の金型（Select・TextField・Checkbox 相当の既存部品）だけ。値段の差・在庫の差は balanced のときだけ出す。概要（InventoryConditionSummary）にも1行出す。
- 在庫表: 提供者の欄に自社在庫は「自社在庫」（i18n キー）。提供者の絞り込み候補にも「自社在庫」。
- 自社在庫の登録・編集（OwnInventoryFormFields.tsx）: 状態の下に「単位」Select（line_units の名簿・空を選べる）と「セットの数」TextField（空＝1つ売り）。一覧に2列。
- CSV: own_inventory_svc.py:39-42 の列に unit・bundle_size を condition の後ろに足す。古い列の表（2列なし）も読めるようにする（無ければ空として扱う）。取り込みの突き合わせの鍵も5つにする。
- 文言は ja.json / en.json の同じキー。直書き・色の直値は使わない（ADR-027・ADR-144）。

## 7. 受け入れ基準と検証方法

| 基準 | 検証方法 |
|---|---|
| K1 保存できる | pytest: 4項目の保存・既定・範囲外 422。vitest: 編集画面の欄の出し分けと保存の送信値 |
| K2 一番安いで1行 | pytest（本物 PostgreSQL）: 同じ物3行（値段違い）→1行・最安。本番: 試しの条件で MEGA 30th Box の行が1行（試しの条件はあとで消す） |
| K3 差○円以内 | pytest: inventory_aggregation._pick_best_offer と同じ入力で同じ行が選ばれる表（10通り以上、数量空を含む）。Python 側は数量の空を受け付けない（inventory_aggregation.py:86-88）ので、SQL に空を渡す行は Python には0を渡して比べる |
| K4 単位・セット違いは残る | pytest: 同じ商品・状態で単位違い・セット数違いが別に残る |
| K5 自社在庫の2欄 | pytest: 単位の照合・一意の索引（5つ）・CSV の新旧の列。vitest: 登録画面と一覧 |
| K6 自社在庫が出る | pytest: active かつ売れる数≧1 だけ出る。inactive・sold_out・0 は出ない |
| K7 別の行で出す | pytest: collapse_show_own の真偽で自社在庫の行の有無 |
| K8 条件なしは今と同じ | pytest（本物 PostgreSQL）: 自社在庫が0行のとき、新しい1文の総数・ページ・絞り込み候補が、今の試験の「前の3文」（test_inventory_distribution_rows_pg.py:310-382 の `_old_three_statements`）と同じ。own_inventory の表はその試験の部屋に空で作る。期待値を作り直す試験は下の一覧だけ（ほかの在庫表の試験は手を入れずに通る） |

K8 のために期待値を作り直す試験（審査 第2回の指摘3。作り直す理由を PR 本文に書く）:

- test_inventory_distribution_rows.py:100-107 `test_fresh_only_false_sql_is_identical_to_before`: 在庫表の1文全体の長さと SHA。1文が変わる便2・便3で `_VIEW_SQL_BEFORE` を作り直す。意味が同じことは上の本物 PostgreSQL の試験で示す。
- test_inventory_distribution_rows.py:352-362 `test_bin3_supplier_ids_filter_takes_integers_only`: 非表示の条件の文字列が `(d.supplier_id IS NULL OR d.supplier_id NOT IN (:hsid0))` に変わる（便2）。選ぶ側は自社在庫を選ばないとき今の `d.supplier_id IN (…)` のまま。
- test_inventory_distribution_rows_pg.py:349-355 の `__` で始まる列名の一覧: 便2で `__f_source` が増えるので、便2でこの一覧を直す（審査 第3回の指摘8）。便3で作業用の列は rows_pg に出さない（§5-6）ので、便3では直さない。
- 同じ試験の比べ方（:364-382・審査 第3回の指摘8）: 新しい行には `source` と `bundle_size` が増え、前の3文の行には無い。比べる前に、新しい行の全部で `source == 'supplier'` と `bundle_size is None`（試験の配信行はまとめ売りでない）を確かめてから、その2つを辞書から除いて比べる。`__f_source` も同じく値を確かめてから除く。
  - この「確かめてから除く」は1つの手伝いの関数（例 `_strip_new_columns(rows)`）にし、前の3文と比べる試験の全部で使う。前の3文 `_old_three_statements` を呼ぶ試験は2本ある: `test_single_statement_equals_the_previous_three_statements`（:364-382）と `test_fresh_window_inside_equals_the_previous_outer_filter_for_total_and_page`（:414-441。:434 の `_no_sort_ord` の前に通す）。facet の比べ（:441 `new_facets <= old_facets`）も、facet の行に source が増える便2で、source を確かめて除いてから比べる（審査 第4回の指摘17）。
- 同じ試験の部屋（fixture・:12-75 付近）: 在庫表の1文が会社の部屋の own_inventory を読むので、試験の部屋 `tenant_901`（test_tcg_work_matching_integration.py:35 の SCHEMA）に空の own_inventory（tenant.py:1210 付近の DDL と同じ列）を作る。在庫表の1文は own_inventory を部屋の名前なしで読み、会社の番号を `current_setting('app.tenant_id', true)` で取る。在庫表の1文を直接流す試験はこの試験のファイルに多数ある（`_new_single_statement`:339・`_view_items`:474・`test_work_code_comes_from_work_id_not_tcg_type`:499・`_expiry_s`:536・`_search_items`:644・`test_bin3_search_and_supplier_filters`:695・`_badge_rows`:736 など）。そこで1つずつ直さず、このファイルの `ids` fixture（:37）の最初で、試験ごとに作って捨てる DB（test_tcg_work_matching_integration.py:400-430 の pg）に `ALTER DATABASE <その DB 名> SET search_path TO tenant_901, public` と `ALTER DATABASE <その DB 名> SET app.tenant_id TO '901'` を流し、`pg[1].dispose()` で作り置きの接続を捨てる（以後の接続は全部この設定で始まる。本番の set_tenant_context と同じ形。審査 第4回の指摘21・第5回の指摘25）。DB 名は `pg[2].database` から取る。これで上の試験は1つも書き換えずに通る。
- 試験 DB の単位の表（審査 第6回の指摘28）: §5-2 の単位の呼び名は `public.line_units` の `tenant_id` を読むが、試験 DB の表（migrations/20260919_020000_master_ssot_public_tables.sql:62-70 の public.units）にはこの列が無い（本番は 20260920_030000_units_add_tenant_id.sql で足してある）。便2で test_tcg_work_matching_integration.py の `apply_bundle_sale_columns`（:248-269）を直す: line_units が実表の枝（:262-264）では `_has_columns(cursor, "public", "line_units", ["tenant_id"])` が偽なら `ALTER TABLE public.line_units ADD COLUMN IF NOT EXISTS tenant_id integer`。それ以外の枝（:265-269）では `CREATE VIEW` より前に、units に tenant_id が無ければ `ALTER TABLE public.units ADD COLUMN IF NOT EXISTS tenant_id integer` を流す（外部キーは付けない。試験 DB の作りに合わせる）。`line_units` が既に VIEW で tenant_id を持たないとき（先に古い形で作られた DB）は `CREATE OR REPLACE VIEW public.line_units AS SELECT * FROM public.units` で作り直す（足した列は末尾に付くので作り直せる）。今の列の確かめ（並列試験でロックを取らない作り・:253）は同じ形で守る。
- 配信行の SHA（test_inventory_distribution_rows.py:276-286）は作り直さない（§9-H。変われば作り方の誤り）。
| K9 印 | pytest: 1枚売りと束売りで印が別に付く |
| GAS は変わらない | pytest: distribution_rows_parts の SQL 文字列が変更前と同じ（既存試験）・GAS 配信の受け口の試験が通る |
| 移行の安全 | 本物 PostgreSQL で up→up（2回）・up のあと 20261223_143700 を流しても5列のまま（全件流し直しの再現）・down→down→up。本番の自社在庫は0行（2026-12-28）なので値の書き換えは無い |
| 提供者の絞り込み | pytest: 自社在庫だけ選ぶ→自社在庫の行だけ／仕入元だけ選ぶ→自社在庫は出ない／仕入元を非表示→自社在庫は残る |
| 1文が通る | pytest（本物 PostgreSQL）: 同じ投稿をまとめる設定の真偽の両方で、自社在庫の行がある状態の GET /inventory が 200（UNION の列と型がそろう） |

## 8. 弊害と対処

- 在庫表の1文がさらに重くなる → rows_c は窓関数1段。自社在庫は会社の部屋の表で行数が少ない。反映前後で GET /inventory の応答時間を本番で3回ずつ測る（基準値を先に取る）。
- 自社在庫の索引の張り替え → 新しい索引を先に作り、古い索引を後で消す。ロック待ち1秒（ADR-1037）の決まりに従う。
- 既存の保存済み条件 → 項目が無ければまとめないで読むので、見た目は変わらない。
- supplier_id が空の行が増える → 画面の提供者の表示・並び替え（:125 provider）・行の開閉の試験で空を扱う。

## 9. PO に一括で確かめたこと（2026-12-28 PO「1」で全部決定）

- A. カスタム条件の編集画面に「同じ物をまとめる」の欄を足す（§6・イメージのページ）。
- B. 絞り込み（値段・数量・状態・提供者・検索）に合う行の中から1行を選ぶ（#6000 の「カスタム条件＋足した条件に合うもの」と同じ考え）。
- C. 選び方の中身は、見積の下書きで使っている今の選び方と同じ（§5-3）。値段が空の行は候補にしない。数量が空の行は0として比べる。
- D. 値段も在庫も同じときは自社在庫を先に選ぶ（ADR-099 の表で自社在庫は「発注不要」、仕入元は「取り寄せが走る」）。仕入元同士は仕入元名の順。
- E. 在庫表に出る自社在庫は「有効」かつ売れる数が1以上。提供者の欄は「自社在庫」。提供日の欄は自社在庫を最後に直した日時。
- F. 提供者の絞り込みに「自社在庫」を足す。仕入元を選んで自社在庫を選ばないときは自社在庫を出さない。
- G. カスタム条件を選んでいないときは、まとめない（ADR-099 §5 の既定「①なし」）。自社在庫の行は出る。
- H. GAS 在庫一覧は変えない（カスタム条件も自社在庫も GAS には無いため）。
- I. 最安・在庫最多の印も同じ5つの中で比べる。
- J. 会社の設定画面にある、使われていない「集計フィルタ」の3つの設定は、次の便で消す（このあと別に確かめる）。

## 10. 分け方と順番・戻し方

| 便 | 中身 | 危険な道 | 戻し方 |
|---|---|---|---|
| 便1 | 自社在庫の単位・セット数（migration・tenant.py DDL・受け口・CSV・登録画面・一覧）・ADR-099 追記 | migrations/ あり → 委任 GO | コードだけを戻す PR を作る。移行ファイルと run_all_migrations.sh の登録行は消さない・書き換えない（記録済みの手順が消えると recorded-but-not-target で本番反映が止まる・scripts/run_all_migrations.sh:166-169）。列も消すときは、新しい前進の移行を作るか、手動実行の down を PO の判断で流す。tenant.py の新しい部屋の DDL（2列・5列の索引）も残す（戻している間に作った会社に2列が無いままになるため。移行は記録済みで再実行されない） |
| 便2 | 在庫表に自社在庫の行・提供者の候補・行の型 | なし | 在庫表の計算と画面だけを戻す。保存の形の `supplier_include_own` と「条件が1つある」検査に数える部分は残す（戻すと、自社在庫だけの保存済み条件が「条件なし」扱いになり、共有設定の読み出し schemas/inventory_settings.py:35-36・routers/inventory_settings.py:26 が500になるため。審査 第2回の指摘6） |
| 便3 | カスタム条件の4項目・まとめる段 rows_c・印の5つ・編集画面 | なし | まとめる段と画面だけを戻す。保存の形の4項目と検査に数える部分は残す（便2と同じ理由） |

- 便2の前の本番の確かめ（審査 第3回の指摘13）: 在庫表の1文が会社の部屋の own_inventory を読むので、表の無い会社があると在庫表が500になる（移行 20261223_143700:9 は表の無い部屋を飛ばす）。
  - 2026-12-28 reader 鍵で読んだ結果: 会社5社（tenant_001・003・004・005・006）の全部に own_inventory がある（生出力 ~/CC報告ファイル-keep/2026-12-28-inventory-collapse-unit/prod-read-own-inventory-tables.txt）。
  - 便2を合流する前に、便1の本番反映の後で、もう一度「全社に表があり、unit・bundle_size の2列がある」ことを reader 鍵で読む。欠けがあれば便2を止めて PO に伝える。
- 単位の無い自社在庫: 配信行は単位が分かった行だけ（tcg_distribution_svc.py:376 `unit_resolved = TRUE`）。単位を空で登録した自社在庫は仕入元の行と同じ物にならない。登録画面の単位の欄の説明に「空のままだと仕入元の行とはまとまりません」と出す（i18n キー。便1）。

各便: 実装はクラウドの Sonnet → Opus の審査役 APPROVE → 全チェック緑 → 確認済みのコメント → 合流 → 本番反映 → 本番で受け入れ基準を確かめる。

## 11. 外部・過去事例の参照と我々への応用

- 過去事例（社内）: 見積の下書きの選び方 inventory_aggregation.py:263-304 を同じ判定で使う（判定を2つ作らない）。own-inventory-menu（docs/handoff/own-inventory-menu/design.md）で「状態は正本の名簿で照合・自社用の一覧を作らない」を決めた形を単位にも使う。
- 外部事例: 比較サイトの「最安値のみ表示」は一般的な形だが、数値の根拠になる公開事例は今回の判断に使わない（判断は社内の実データ §recon-2 で行った）。該当事例を探さない理由: 選び方は PO が具体的に指定し、既存の社内実装と同じ判定にするため。

## 維持の仕組み

- 判定の正本は1つ: SQL の rows_c と Python の _pick_best_offer が同じ結果になる表の試験（K3）を CI で常に回す。
- 単位がそろったら（別セッション）、同じ物が自然に1行にまとまる。この設計の変更は要らない。
- ADR-099 に「集計フィルタはカスタム条件ごと」「自社在庫の1行の鍵」を追記する（便1・便3）。

## 12. 設計審査

- 第1回（2026-12-28・クラウドの審査役・読むだけ・HEAD 870747ddf）: REVISE。作る前に直す点7件。
  1. 全件流し直しで古い移行が3列の索引を作り直す → 索引の名前を残して中身だけ5列にする（§4-2・card-bin1 §3-1）。
  2. 便1の戻し方で移行ファイルを消すと本番反映が止まる → コードだけ戻す（§10・card-bin1 §3-1）。
  3. セットの数が配信行の最終 SELECT に無い → 在庫表の側で analysis_results を row_key で結合（§5-1。GAS の SQL は変えない）。
  4. 提供者の絞り込みで own が捨てられ、非表示の NOT IN が自社在庫を消す → supplier_include_own と NULL の扱い（§5-3）。
  5. rows_own の列が足りず、合流の位置が窓関数の後 → 全列の表と rows_u（§5-2）。
  6. 期限の秒数・値段の空・配信の期間が未設定 → 仕入元の行だけで計算・unit_price を空可に・未設定は今のまま何も出さない（本番は48で設定済み）（§5-2・§5-7・§5-9）。
  7. 1行にまとめると印が消える → まとめる前の段 rows_b で印を付ける（§5-4）。
  - 審査役が見ていない所: inventory_reservation.py:41-127・line_analysis_v102_svc.py:767-769。審査の返事の指摘7より後ろは記録が切れて読めなかった（第2回で全体を見直す）。
- 直し（2026-12-28・Opus）: 上の7件を §4-2・§5・§7・§10・card-bin1.md §3-1/§3-2/§3-5 に入れた。PO に見える振る舞いで新しく決めたこと: 自社在庫は時間の枠で絞らない（§5-2）・値段の空は「-」と出す（§5-9）。どちらも §9-E（有効かつ売れる数1以上を出す）から導いた。
- 第2回（2026-12-28・クラウドの審査役・読むだけ・HEAD bbf34f77e・cse_01HHUUpQPWj9mWs9ZH6A6hrA）: REVISE。第1回の7件は直ったと判定。inventory_reservation.py・line_analysis_v102_svc.py への影響なし。新しい指摘:
  3.【作れない】K8「既存の試験が全部通る」は成り立たない（固定 SHA と文字列一致の試験）→ §7 に作り直す試験の一覧と、本物 PostgreSQL で前の3文と比べる確かめ方。
  4.【直すとよい】rows_pg の列の並びが UNION とずれる → §5-6 に列を明示。新しい引数に既定値。
  5.【直すとよい】自社在庫の値段の上限が NUMERIC(14,2) を超える → §5-2 で桁の指定なしの numeric。
  6.【直すとよい】戻すと保存済み条件の読み出しが500 → §10 で保存の形と検査は残す。便1は tenant.py の DDL も残す。
  7.【作れない】画面の絞り込みの重なりに自社在庫が無い → §5-3 に重なりの取り方・概要・保存の検査。
  - 補足: 単位の無い自社在庫は仕入元の行とまとまらない → §10 の末尾と card-bin1 §3-3 に説明文。
  - 審査の返事は指摘7の途中から後ろ（約800字）が記録で切れて読めなかった。第3回で、切れた部分も含めて全体を見直す。
- 直し（2026-12-28・Opus）: 上を §5・§7・§10・card-bin1 に入れた。PO に見える振る舞いで新しく決めたことは無い（単位の説明文を足しただけ）。
- 第3回（2026-12-28・クラウドの審査役・読むだけ・HEAD fc9b8f210・cse_01HHUUpQW7r1FYX9ifzhFJ14）: REVISE。第2回の指摘4・5・6・7は直ったと判定、3は直り切っていない。新しい指摘:
  8.【作れない】K8 の比べ方が落ちる（新しい2列・`__` 一覧を直す便の誤り）→ §7 に比べ方・fixture・一覧は便2で直す。
  9.【作れない】単位の呼び名の SQL が決まらない（name_en・行の重複・会社の番号）→ §5-2 に LATERAL の式。
  10.【直すとよい】自社在庫の行を押すと原文の受け口が誤り → §5-9 で押せなくする。
  11.【直すとよい】数量が空の並びと判定が食い違う → §5-5 を COALESCE、§7 K3 に Python へ0。
  12.【直すとよい】「自社在庫」の候補を出す時が曖昧 → §5-3 に1つの決まり。
  13.【直すとよい】表の無い会社で500 → §10 に本番の確かめ（全5社にあり）と便2の前の再確認。
  14.【直すとよい】結合で索引が効かない → §5-1 を `CAST(x.row_key AS uuid)`。
  15.【直すとよい】古い CSV で二重登録 → card-bin1 §3-2。
  16.【直すとよい】便1の手順がクラウドの決まりとぶつかる → card-bin1 §5 手順1。返事は指摘16の途中（約440字）から後ろが記録で切れた。クラウドの決まり（scripts/agent-hooks/cloud/rules.md の「merge・pull は使わない」「git switch -C で push 済みの枝に合わせる」）と card の手順1の `git merge` が食い違う点として直した。第4回で、切れた部分を含めて見直す。
- 直し（2026-12-28・Opus）: 上を §5・§7・§10・card-bin1 に入れた。PO に見える振る舞いで新しく決めたこと: 自社在庫の行は押しても何も開かない（原文が無いため。§5-9）。
- 第4回（2026-12-28・クラウドの審査役・読むだけ・HEAD 61db70669・cse_01HHUUpQzUR9f6xB2kwG9SLb）: REVISE。第3回の指摘8〜16は直ったと判定。今回は指摘ごとの説明が記録に残らず、最後の表（番号・重さ・場所）だけが読めた。そこで Opus が場所を1件ずつ実物で読み直して中身を確かめた（17〜20は実物で成り立つことを確認、21〜24は実物を読んで直し方を決めた）:
  17.【作れない】前の3文と比べる試験がもう1本ある（test_inventory_distribution_rows_pg.py:414-441）→ §7 で1つの手伝いの関数を両方に使う・facet も同じ。
  18.【作れない】`public.analysis_results` の直書きは試験の部屋の差し替えで別の表を読む → §5-1 を TCG_SCHEMA から取る書き方に。
  19.【作れない】式を関数に出すと表の一覧の試験が落ちる → §5-2 で INVENTORY_FUNCTIONS に新しい関数を足す。
  20.【作れない】カードの差分の点検が main の新しい commit を拾う（枝が main より3つ後ろ）→ card-bin1 の手順6を `origin/main...HEAD` に。
  21.【直すとよい】own_inventory を部屋の名前なしで読むので、試験で search_path が要る → §5-2 に読み方・§7 に試験の設定。
  22.【直すとよい】§5-9 の行番号が逆・画面の行の型は手書き → §5-9 を直し、型の変更を書いた。
  23.【直すとよい】応答の source の既定値 → 既存の仕入れ情報の `source` と名前がぶつかるので、応答の名前を `stock_source`・既定値 "supplier" に（§5-9）。
  24.【直すとよい】lock_row と CSV の既存行の読み出しに単位・セットの数が無い → card-bin1 §3-2。
- 直し（2026-12-28・Opus）: 上を §5・§7・card-bin1 に入れた。PO に見える振る舞いで新しく決めたことは無い。
- 第5回（2026-12-28・クラウドの審査役・読むだけ・HEAD b68f8f048・cse_01HHUUpTezjRWUGzaPRia7GV）: REVISE。指摘17〜20・22〜24は直ったと判定。21は直し不足。今回は指摘の文が記録に残った:
  25.【作れない】search_path の設定が `_new_single_statement` だけで、1文を直接流すほかの試験が落ちる → §7 で `ids` fixture が試験用の DB ごと設定する。
  26.【直すとよい】提供者の選ぶ側の式が §5-3 と §7 で食い違う → §5-3 を「自社在庫を選ばないときは今の式のまま」に。
  27.【直すとよい】CSV の辞書の鍵を4つにすると、状態の照合（own_inventory_svc.py:349・:355 の `(product_id, condition) not in existing`）が常に真になる → card-bin1 §3-2 でこの2か所は商品×状態の一覧を見ると書いた。
- 直し（2026-12-28・Opus）: 上を §5-3・§7・card-bin1 に入れた。PO に見える振る舞いで新しく決めたことは無い。
- 第6回（2026-12-28・クラウドの審査役・読むだけ・HEAD b788bc243・cse_01HHUUpQJoxBzMp9JQDG3BHA。1回目 cse_01HHUUpRqJnoP7ATd18bYRdr は審査役の検索語が見張りに止まりやり直し）: REVISE。指摘25〜27は直ったと判定:
  28.【作れない】§5-2 の単位の呼び名が `line_units.tenant_id` を読むが、試験 DB の単位の表にこの列が無く、本物 PostgreSQL の在庫表の試験が落ちる → §7 に `apply_bundle_sale_columns` で列を足すと書いた。同じ原因で、便1 の `unit_options` の試験（test_own_inventory_pg.py の `_setup_database`）にも line_units が無いので、card-bin1 §3-5 に試験の表の作り方を足した（Opus が実物で確かめて広げた）。
- 直し（2026-12-28・Opus）: 上を §7・card-bin1 に入れた。PO に見える振る舞いで新しく決めたことは無い。
- 第7回（2026-12-28・クラウドの審査役・読むだけ・HEAD 5eb633994・cse_01HHUUpQRL7oBFQ3A6U859fA）: APPROVE。指摘28は直ったと判定。【作れない】は無し。便1 のカードに【直すとよい】3件:
  29.【直すとよい】単位の `""` が NULL と別の値として保存され、同じ物が2行できる → card-bin1 §3-2 で `""`・空白を None に直すと書き、§3-5 に (11)。
  30.【直すとよい】変更の受け口の `_UPDATABLE` に2列を足すことが書かれていない → card-bin1 §3-2 に書き、§3-5 に (12)。
  31.【直すとよい】取り込みの並べ順に空の鍵が混ざると 500 → 並べ順は `unit or ""`・`bundle_size or 0` と書き、§3-5 に (13)。「5つの鍵」の書き違いも4つに直した。
- 直し（2026-12-28・Opus）: 上を card-bin1 に入れた。Opus が実物（own_inventory_svc.py:407・routers/own_inventory.py:59・:327・card-bin1.md:62 の索引）で3件とも成り立つことを確かめた。設計の中身は変えていない。PO に見える振る舞いで新しく決めたことは無い。設計審査はここで合格とし、便1 の実装へ進む。

## 13. 先に入った「自社在庫を在庫表に出す」作りとの照合と、便2・便3の作り直し（2026-12-30・Opus）

便1の後、別の仕事 own-inventory-in-list（PR #5988・2026-12-28 17:06 JST 合流・本番反映済み）が、自社在庫の行を在庫表に混ぜて出す作りを先に入れた。この設計の recon の土台（19f94e3c2）より後なので、recon.md:27「在庫表に自社在庫は出ていない」は今は成り立たない。便2・便3は、今の main（6fc1a21d1）の作りの上に作り直す。今の作りの決め事は docs/handoff/own-inventory-in-list/design.md §4。

### 13-1. 照合の表（実物は origin/main 6fc1a21d1）

| この設計の項目 | 今の作り（file:line） | 扱い |
|---|---|---|
| 自社の行を在庫表に出す（§5-2・K6） | backend/app/services/inventory_sources.py:16-59 `own_inventory_rows_select`・backend/app/routers/inventory_offers.py:325-373・:509-515 | 済み。今の作りを正にする。列の名前は `source_kind`（`A_own`/`B_feed`）・`own_inventory_id`、行の番号は `own-` で始まる。§5-2 の rows_u・`source`・`stock_source`・`own:` は使わない |
| 自社の行の並び | inventory_offers.py:333-351（同じ商品・状態のまとまりで自社が先頭） | 今の作りを正にする（§5-2 の「配信行の後ろ」はやめる。PO の決め事ではなかった） |
| 提供者の欄で「自社在庫」を選ぶ（§9-F） | inventory_offers.py:240-252（札 `own`）・frontend/src/pages/inventory/InventoryPage.tsx:418 | 在庫表の欄は済み。受け口に `supplier_include_own` は足さず、今の札 `own` を使う |
| 仕入元を隠しても自社は消えない（§5-3） | inventory_offers.py:254-260 | 済み |
| 値段の空は空のまま・supplier_id は空可（§5-9） | inventory_offers.py:172-193・frontend/src/features/inventory/inventoryColumns.tsx:39-42 | 済み |
| 自社の行を押したとき（§5-9） | frontend/src/features/inventory/InventoryRowDrawer.tsx:208（自社在庫の中身を読むだけで開く。原文は読まない） | 済み。今の作りを正にする（§12 第3回の「押しても何も開かない」より、中身が見える方が役に立つ） |
| 期限の秒数を仕入元の行だけで（§5-7） | inventory_sources.py:43（自社の posted_ts は NULL で、MIN が無視する） | 今は済み。13-2 (2) で自社に日時を入れるので、そこで仕入元の行だけに絞る |
| 印に自社の行も入れて比べる | inventory_offers.py:385-396（3つのまとまり） | 比べる中身は済み。まとまりを5つにするのは便3 |
| 提供日の欄に自社在庫を最後に直した日時（§9-E・PO 決定） | inventory_sources.py:24・:43（空と NULL）・inventoryColumns.tsx:203-205（印だけで日時なし） | **まだ**。便2で直す |
| 自社の行の商品名にセット数と単位（§5-2・ADR-1027 の bundle_title_sql） | inventory_sources.py:27-28（`p.name`・`p.name_en` だけ） | **まだ**。便2で直す。直さないと、同じ商品・状態の1枚売りと3個セットが同じ名前に見える（K4・K5 が画面で確かめられない） |
| 検索ワードの式を1か所に（§5-2） | 同じ式が2か所: backend/app/services/tcg_distribution_svc.py:337-342 と inventory_sources.py:36-41 | **まだ**。便2で1つの関数にする（配線の SSOT） |
| セット数を1文の中の列に（§5-1） | 1文には無い。ページの後で別に引く（inventory_offers.py:548-563 `load_bundle_sizes`） | **まだ**。便3の印とまとめに要るので便2で列に足す。`load_bundle_sizes` は便2で消し、呼ぶ4か所は1文の列を読む（13-2 (3)。取り元を1つにする・第1回審査の指摘4） |
| カスタム条件で自社在庫を選ぶ（§5-3・§9-F） | backend/app/schemas/inventory_settings.py:24（`supplier_ids: list[int]` だけ）・InventoryPage.tsx:417 のコメント「共有の条件は仕入元の番号で持つので足さない」 | **まだ**。便2で足す（PO 決定 §9-F の範囲。今の作りの決め事「仕入元を選ぶ共有の条件では自社は出ない」は、`supplier_include_own` が偽のときにそのまま守られる） |
| 試験 DB の単位の表に tenant_id（§7・§12 指摘28） | backend/tests/test_tcg_work_matching_integration.py:248-269（tenant_id を足していない） | **まだ**。便2で直す（13-2 (2) の単位の呼び名が tenant_id を読むため） |
| まとめる段 rows_c・4項目・編集画面・印の5つ（§4-1・§5-4〜6・§6） | 無い | 便3 |

PO に見える振る舞いで、12/28 に PO が決めたこと（§9 A〜J）と今の作りが食い違う点は、上の「まだ」の2つ（提供日・商品名）と「カスタム条件で自社在庫を選ぶ」だけ。どれも §9 の決定どおりに直すので、新しく PO に聞くことは無い。今の作りで AI が決めた振る舞い（自社が先頭・押すと中身が開く）は、§9 のどれとも食い違わないのでそのまま使う。

今の作りの設計（own-inventory-in-list design.md §5「時刻は出さない」「共有の条件を作る画面の仕入元の選択肢には足さない」）は、PO が「2」（同じ一覧に混ぜて出す）を選んだ後に AI が決めた形（同 design.md 冒頭の状態の行）。その後の 12/28 に PO が §9-E（提供日は最後に直した日時）と §9-F（提供者の絞り込みに自社在庫）を決めたので、§9 を正にして便2で直す。これを守っている試験2つ（13-2 (2)・(5) に書いた）は、§9 の決定に合わせて書き直す。

### 13-2. 便2（作り直し）: 自社の行の見え方・式の1か所化・セット数の列・カスタム条件の自社在庫

危険な道（migrations/・deploy.yml・本番 scripts/）は触らない。GAS の配信行の文字列は1文字も変えない。

(1) 検索ワードの式を1つの関数へ
- tcg_distribution_svc.py に `search_keywords_sql() -> str` を足し、:337-342 の `COALESCE((SELECT string_agg(psk.keyword, ' | ' ORDER BY psk.position, psk.id) FROM public.product_search_keywords psk WHERE psk.product_id = p.id), '')` の文字列（改行と空白も今と同じ）を返す。配信行はこの関数の戻り値を埋め込む。
- 出来上がる配信行の文字列が今と同じことは、固定の長さと SHA の試験（backend/tests/test_inventory_distribution_rows.py:100-117 `test_fresh_only_false_sql_is_identical_to_before` の `_VIEW_SQL_BEFORE`）が直さずに通ることで確かめる。`_VIEW_SQL_BEFORE` は便2では作り直さない。
- inventory_sources.py:36-41 も同じ関数を使う（自社の行の文字列の空白が変わってよい）。
- backend/tests/test_read_probe_tables.py の INVENTORY_FUNCTIONS（:17-25）に `("backend/app/services/tcg_distribution_svc.py", "search_keywords_sql")` を足す（§12 指摘19 と同じ理由）。

(2) 自社の行（inventory_sources.py `own_inventory_rows_select`）
- 商品名: `bundle_title_sql()`（tcg_distribution_svc.py:262-278）をそのまま使う。前提の別名に合わせ、`FROM own_inventory oi CROSS JOIN LATERAL (SELECT oi.bundle_size AS bundle_size, oi.unit AS unit_canonical) ar` とし、`p`（public.products）と下の `lu` を結合してから式を使う。式の文字列は書き写さない。
- 単位の呼び名 `lu`: `LEFT JOIN LATERAL (SELECT l.name_ja, l.name_en, l.canonical FROM public.line_units l WHERE l.canonical = oi.unit AND (l.tenant_id IS NULL OR l.tenant_id = :own_tenant_id) ORDER BY (l.tenant_id IS NULL), l.id LIMIT 1) lu ON TRUE`。並び「自分の会社 → 共用 → id の小さい順」は登録画面の選択肢（backend/app/services/own_inventory_svc.py:140-154 `unit_options`）と同じ。is_active では絞らない（登録の後で外れた単位でも呼び名を出す）。会社の番号は今の bind `:own_tenant_id` を使う。この LATERAL は inventory_sources.py の中の1か所だけに置く。
- 提供日: `posted_at` は `TO_CHAR(oi.updated_at AT TIME ZONE 'Asia/Tokyo', 'YYYY-MM-DD HH24:MI:SS')`（配信行 tcg_distribution_svc.py:324-325 と同じ形）、`posted_ts` は `oi.updated_at`（migrations/20260604_140000_create_own_inventory.sql:43 で NOT NULL）。
- 期限の秒数（inventory_offers.py:401-405）: `own_select` があるときは `WHERE d.source_kind = 'B_feed'` を付け、仕入元の行だけで計算する（自社の古い更新日時で負の秒数を出さない）。`own_select` が無いときの文字列は今のまま。
- 新しさの絞り込み（fresh_only）は配信行の計算の内側で絞る（inventory_offers.py:474-480）ので、自社の行には効かない（今の作りの決め事と同じ）。提供日の並び替え（`_SORT_COLUMNS["offered_at"] = "d.posted_ts"`）では自社の行も日時で並ぶ。
- 列の最後に `oi.bundle_size AS bundle_size` を足す（`own_inventory_id` の後）。
- 書き直す既存の試験（第1回審査の指摘1。今は「自社の行に時刻なし」を固定している）:
  - backend/tests/test_inventory_sources_pg.py:146: `row["offered_at"]` と `row["posted_at"]` の `None` をやめ、`offered_at` と `posted_at` がその行の own_inventory.updated_at と同じ時刻であることを確かめる（応答の2つは `posted_ts` から作る・inventory_offers.py:196-197。文字の `posted_at` 列は応答に出ない）（`own_inventory_id`・`supplier_id` の確かめはそのまま）。
  - frontend/src/pages/inventory/InventoryPage.ownstock.test.tsx:118-122 の (l): 固定値（:31 の `offered_at: null, posted_at: null`）に日時を入れ、自社の行にも日時が出ることを確かめる形に変える（印と「-」の確かめはそのまま）。試験の名前の「without a time」も直す。

(3) 仕入元の行のセット数（inventory_offers.py `_with_own_rows`・`_merged_rows_main`）
- `_with_own_rows` の仕入元の側を `SELECT f.*, 'B_feed'::text AS source_kind, NULL::integer AS own_inventory_id, arb.bundle_size AS bundle_size FROM (...) f LEFT JOIN {_distribution.TCG_SCHEMA}.analysis_results arb ON arb.id = CAST(f.row_key AS uuid)` にする（表の置き場は TCG_SCHEMA から取る・§12 指摘18。列の側を文字にしない・指摘14）。
- `_merged_rows_main` の外の列に `u.bundle_size` を足す。
- `own_select` が無いときの1文は今のまま（上の SHA の試験で確かめる）。
- セット数の取り元を1つにする（第1回審査の指摘4）: `load_bundle_sizes`（inventory_offers.py:548-563）を消し、呼ぶ4か所は行の `bundle_size` を読む。inventory_offers.py:633-634 は `_project_inventory_rows` が `row.get("bundle_size")` を入れる形に（他の列と同じ `.get`。鍵の無い辞書を渡す既存の試験 backend/tests/test_inventory_distribution_rows.py:400-404 を直さずに通すため・第2回審査の指摘7）、:706・:729 は `row.bundle_size`（同じ投影から）、:844-847 は `row.get("bundle_size")`、backend/app/services/item_sources.py:165-178 は `row.get("bundle_size")`。本番の1文は `read_inventory_view`（inventory_offers.py:514）でいつも `own_select` を渡すので、この4か所の行には必ず列がある。値が前と同じことは、見積・請求の候補の既存の試験（backend/tests/test_item_candidates_pg.py）が直さずに通ることと、上の L6 で確かめる。
- 本物 PostgreSQL の試験 backend/tests/test_inventory_sources_pg.py:191-203 `_view` の `skip` に `"bundle_size"` を足す（前の文には無い列）。別に、仕入元の行の `bundle_size` が analysis_results の値と同じ・自社の行が own_inventory の値と同じことを確かめる試験を足す。

(4) 画面の提供日（frontend/src/features/inventory/inventoryColumns.tsx:203-205）
- 自社の行も、印の下に仕入元の行と同じ `<div className="inventory-cell__sub">{fmtOfferedAt(it.offered_at ?? "")}</div>` を出す。新しい色・文字・部品は使わない。

(5) カスタム条件で自社在庫を選ぶ
- 保存の形: backend/app/schemas/inventory_settings.py `InventoryCustomCondition` に `supplier_include_own: bool = Field(default=False, ...)` を足す。「何か1つは条件を入れる」検査（:35-36）にも数える。画面の型（frontend/src/pages/inventory/InventoryConditionForm.tsx:28 付近）には省略できる項目 `supplier_include_own?: boolean` として足し、読むところは全部 `=== true` で読む（前に保存された条件には無い値で、受け口の既定と同じく偽に読む）。初期値（:35）には `false` を入れる。省略できる形なので、型付きの既存の固定値（inventoryEffectiveFilters.test.ts:8・InventoryPage.settings.test.tsx:80・:112・:194・InvoiceCreatePage.test.tsx:568）は直さずに型の検査を通る（第1回審査の指摘6）。
- 受け口の形の写し: 保存の形に項目を足すと frontend/api-contract/openapi.json がずれ、CI の「API contract is up to date」（.github/workflows/api-contract-check.yml:34-58）が落ちる。`cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json` で作り直し、同じ commit に入れる（第2回審査の指摘8）。便3で受け口に4項目を足すときも同じ。
- 編集画面: :195-203 の提供者の候補の先頭に、在庫表の欄（InventoryPage.tsx:418）と同じ `{ value: "own", label: t("inventory.ownInventory") }` を足す。selected は `supplier_include_own` が真なら `"own"` を先頭に足す。onChange は `"own"` を取り除いて `supplier_include_own` に、残りを `Number` にして `supplier_ids` に入れる。
- 概要（:81-84）: `supplier_include_own` が真なら提供者の並びの先頭に `t("inventory.ownInventory")` を出す。
- 保存できるかの検査（:235-237 `hasFilter`）: `draft.supplier_include_own` も数える。
- 重なり（frontend/src/pages/inventory/inventoryEffectiveFilters.ts:38）: 保存側の一覧を `[...(saved.supplier_include_own ? ["own"] : []), ...saved.supplier_ids.map(String)]` にしてから今の `mergeList` で重ねる。在庫表の欄は今も札 `own` を持つので、送る形（`supplier_ids` の CSV に `own`）は今のまま。受け口は変えない。
- InventoryPage.tsx:417 のコメントは、カスタム条件でも自社在庫を選べる、に直す。
- 書き直す既存の試験: InventoryPage.ownstock.test.tsx:147-155 の (m)「the shared condition form offers suppliers only」は、編集画面に「自社在庫」の候補が無いことを固定している。§9-F に合わせ、候補 `inventory-condition-suppliers-option-own` が出ることを確かめる形に変え、名前も直す。
- 見積・請求の候補（frontend/src/pages/quote-create/useItemCandidates.ts:78-87 は保存した条件を `buildEffectiveFilters` で重ねる）: 上の重なりの直しで、自社在庫を選んだ条件は候補にも自社在庫を含めて渡る（候補の受け口は札 `own` を受け付ける・inventory_offers.py:756）。絞り込みの意味が在庫表と同じになるだけで、新しい振る舞いではない。
- 戻し方（§10 と同じ考え）: 戻すときも保存の形の `supplier_include_own` と検査に数える部分は残す。

(6) 試験 DB の単位の表（§12 指摘28 のまま）
- test_tcg_work_matching_integration.py の `apply_bundle_sale_columns`（:248-269）で、line_units が実表なら tenant_id が無いとき `ALTER TABLE public.line_units ADD COLUMN IF NOT EXISTS tenant_id integer`。それ以外は `CREATE VIEW` より前に units に tenant_id が無ければ `ALTER TABLE public.units ADD COLUMN IF NOT EXISTS tenant_id integer`。既に VIEW で tenant_id を持たないときは `CREATE OR REPLACE VIEW public.line_units AS SELECT * FROM public.units`。列の確かめ（:254 のロックを取らない作り）は同じ形で守る。

受け入れ基準（便2）

| 基準 | 検証方法 |
|---|---|
| L1 GAS の配信行と、自社の行を足さない1文が1文字も変わらない | test_inventory_distribution_rows.py の SHA の試験を直さずに通す |
| L2 自社在庫が0件の会社の在庫表は今と同じ | test_inventory_sources_pg.py の (d) が通る（skip に bundle_size を足しただけ） |
| L3 自社の行の商品名にセット数と単位が付く（セット数が空なら今と同じ商品名） | 本物 PostgreSQL の試験: 3個セット・単位「パック」の自社在庫で `商品名 3パックセット` と英語名 `name 3 Pack Set`。セット数が空なら `p.name` |
| L4 単位の呼び名は自分の会社の行が共用より先 | 同じ canonical の共用と自社の行を作り、自社の name_ja が出る。行が増えない |
| L5 自社の行の提供日は最後に直した日時。期限の秒数は仕入元の行だけで決まる | 本物 PostgreSQL の試験で posted_at と `__expiry_s` を確かめる |
| L6 1文の行に bundle_size があり、仕入元・自社とも元の列と同じ | 本物 PostgreSQL の試験 |
| L7 カスタム条件で「自社在庫」を選んで保存でき、選ぶと自社の行だけ出る。自社在庫を選ばず仕入元を選んだ条件では自社の行は出ない | pytest（保存の形）・vitest（編集画面・重なり）・本番で PO の目視 |
| L8 本番の在庫表で、自社の行に提供日が出て、セット売りの自社在庫の名前にセット数が付く | 本番反映の後、Chrome で在庫表を見る（読むだけ） |

### 13-3. 便3（作り直し）: 印の5つ・まとめる段・4項目・編集画面

§4-1・§5-4・§5-5・§5-6・§6 の中身はそのまま使う。今の作りに合わせて次を読み替える。
- 列の名前: §5 の `source = 'own'` は `source_kind = 'A_own'`、`source = 'supplier'` は `source_kind = 'B_feed'`。行の番号は `own-`。
- 同じ物の5つ: `PARTITION BY d.product_id, d.status, d.condition, COALESCE(d.bundle_size, 0), COALESCE(d.unit_canonical, '')`。`bundle_size` は便2で1文の列になっている。`own_select` が無い組み立ての扱いは下の項目のとおり。
- 同点のとき自社在庫を先（§9-D）: 安い順の「自社在庫を先」は `(d.source_kind = 'A_own') DESC`。
- 受け口に足す問い合わせ値は collapse・collapse_price_diff・collapse_qty_diff・collapse_show_own の4つ（§5-8 の `supplier_include_own` は受け口に足さない。札 `own` で足りる）。
- `own_select` が無い組み立て（第1回審査の指摘2）: 本番の道はいつも `own_select` を渡す（inventory_offers.py:514）。渡さないのは試験の手伝い `_new_single_statement`（test_inventory_distribution_rows_pg.py:339）だけで、その1文には `source_kind` も `bundle_size` も無い。そこで `own_select` が無いときは印のまとまりを今の3つのまま、まとめる段を作らない（rows_c = rows_b）。`own_select` が無い1文は便3でも変えない（`_VIEW_SQL_BEFORE` は作り直さない）。
- まとめる対象（第1回審査の指摘3）: §2 の対象どおり、まとめるのはアプリの在庫表（GET /inventory と InventoryPage）だけ。見積・請求の候補（inventory_offers.py:754-844 と useItemCandidates.ts）には collapse の4項目を渡さず、候補は今のまま全部の仕入元の行を出す（候補は仕入元を選び直すための一覧で、既定の値段は §2 の対象外の inventory_aggregation_rules が決める）。§9 で PO が決めた範囲の中のことで、新しい決定ではない。
- 古くなった記述（第1回審査の指摘5）: §5-3 の受け口の `supplier_include_own`・`d.source = 'own'`・`has_own_stock`・facet の source は使わない（札 `own` と今の facet で足りる）。§7 の「期待値を作り直す試験」の一覧のうち、非表示の文字列（:352-362）・`__f_source`・`source` を除く比べ方は、今の作りでは当たらない。便3で作り直すのは、まとめる段と印の5つに触れる試験だけで、便3のカードに一覧を書く。
- 画面の型（第2回審査の指摘9）: collapse の4項目は画面の型で省略できる項目（`collapse?:` など）として足し、無いときは §4-1 の既定で読む。型付きの既存の固定値（inventoryEffectiveFilters.test.ts:8-11 など）を直さずに型の検査を通すため。
- 便3のカードは便2の本番反映の後に、その時の main で行番号を取り直して作る。

### 13-4. 分け方と順番（§10 の読み替え）

| 便 | 中身 | 危険な道 | 戻し方 |
|---|---|---|---|
| 便1 | 済み（PR #6016・本番反映済み） | — | — |
| 便2 | 13-2 | なし | 13-2 の (1)〜(4)・(6) を戻す（`load_bundle_sizes` も戻す）。(5) は保存の形と検査を残し、画面だけ戻す |
| 便3 | 13-3 | なし | §10 のまま |

- 便2の合流の前に、reader 鍵で全社の own_inventory に unit・bundle_size の2列があることを読み直す（§10 のまま）。

### 13-5. §13 の設計審査

- 第1回（2026-12-30・クラウドの審査役・読むだけ・HEAD cddbd84c3・cse_01HHUUpQMALdt7sDxmCZo6YX）: REVISE。指摘1〜6（【作れない】1・2、【直すとよい】3〜6）。中身と直し方は recon.md §7 追記2。§13-1 の表は実物と合う、§13-2 の SQL に壊れる所は無い、L1 は守れると判定。
- 直し（2026-12-30・Opus・483142f62）: 6件を §13-1〜13-4 に入れた。PO に見える振る舞いで新しく決めたことは無い。
- 第2回（2026-12-30・クラウドの審査役・読むだけ・HEAD 483142f62・cse_01HHUUpU69pMqGEcXwa96AU4）: APPROVE。第1回の6件は直ったと判定。§9 との食い違い無し。【作れない】は無し。【直すとよい】3件:
  7. `row["bundle_size"]` だと、鍵の無い辞書を渡す既存の試験（backend/tests/test_inventory_distribution_rows.py:400-404）が落ちる → 13-2 (3) を `row.get("bundle_size")` に直した。Opus が試験の :400-402 に `bundle_size` の鍵が無いことを実物で確かめた。
  8. 保存の形に項目を足すと openapi.json がずれ CI が落ちる → 13-2 (5) に作り直しの手順を足した。Opus が .github/workflows/api-contract-check.yml:34-58 で確かめた。
  9. 便3の4項目を画面の型で必須にすると既存の固定値が型の検査で落ちる → 13-3 に「省略できる項目」を足した。Opus が inventoryEffectiveFilters.test.ts:8-11 で確かめた。
- §13 の設計審査はここで合格とし、便2のカードを作る。設計の中身（PO に見える振る舞い）は変えていない。
