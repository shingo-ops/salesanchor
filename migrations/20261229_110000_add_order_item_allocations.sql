-- invoice-order-link 便2-DB: 注文に仕入元の割り当てと返品の記録を持つ表と守りを足す
-- （設計 docs/handoff/invoice-order-link/design.md §3-1・§3-2・§4-3・D47・D53）
-- 表・列・守りの追加だけ。データは入れない・直さない（ADR-155）。何度流しても同じ。
-- 相手の表（invoices・invoice_items・orders・order_items・own_inventory）が欠ける部屋は飛ばす。
-- もう在る物は実行しない（鍵を取らないため。ADR-1037）。戻し用の移行は作らない（設計 §8）。

-- 1. 今ある表に足す列と守り
DO $order_alloc_columns$
DECLARE
  schema_rec RECORD;
  item RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.invoices', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoice_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.orders', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    FOR item IN SELECT * FROM (VALUES
      ('orders', 'reservation_timing', 'VARCHAR(20)'),
      ('order_items', 'bundle_size', 'INTEGER'),
      ('order_items', 'invoice_item_id', 'INTEGER')
    ) AS t(table_name, column_name, column_type) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = tbl AND attname = item.column_name AND NOT attisdropped
      ) THEN
        EXECUTE format('ALTER TABLE %s ADD COLUMN %I %s', tbl, item.column_name, item.column_type);
      END IF;
    END LOOP;

    -- この順に足す（後の守りが前の守りを使う）
    FOR item IN SELECT * FROM (VALUES
      (1, 'orders', 'chk_orders_reservation_timing',
       'CHECK (reservation_timing IS NULL OR reservation_timing IN (''on_issue'',''on_payment'',''on_purchase'',''none''))'),
      (2, 'order_items', 'chk_order_items_bundle_size', 'CHECK (bundle_size IS NULL OR bundle_size >= 2)'),
      (3, 'orders', 'uq_orders_order_number', 'UNIQUE (order_number)'),
      (4, 'orders', 'uq_orders_invoice_id', 'UNIQUE (invoice_id)'),
      (5, 'orders', 'orders_invoice_fkey',
       'FOREIGN KEY (invoice_id) REFERENCES %I.invoices(id) ON DELETE RESTRICT'),
      (6, 'invoice_items', 'uq_invoice_items_id_quantity_unit_price', 'UNIQUE (id, quantity, unit_price)'),
      (7, 'order_items', 'uq_order_items_invoice_item_id', 'UNIQUE (invoice_item_id)'),
      (8, 'order_items', 'order_items_invoice_item_fkey',
       'FOREIGN KEY (invoice_item_id, quantity, unit_price) REFERENCES %I.invoice_items (id, quantity, unit_price) ON DELETE RESTRICT')
    ) AS t(step, table_name, constraint_name, body) ORDER BY step LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conrelid = tbl AND conname = item.constraint_name
      ) THEN
        EXECUTE format(
          'ALTER TABLE %s ADD CONSTRAINT %I ', tbl, item.constraint_name
        ) || format(item.body, schema_rec.nspname);
      END IF;
    END LOOP;
  END LOOP;
END
$order_alloc_columns$;

-- 2. 新しい表 2 つ（order_item_allocations・order_item_returns）と索引・会社ごとの分離
DO $order_alloc_tables$
DECLARE
  schema_rec RECORD;
  idx RECORD;
  alloc text;
  ret text;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.invoices', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoice_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.orders', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    alloc := format('%I.order_item_allocations', schema_rec.nspname);
    ret := format('%I.order_item_returns', schema_rec.nspname);

    IF to_regclass(alloc) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          order_item_id INTEGER NOT NULL CONSTRAINT order_item_allocations_item_fkey REFERENCES %2$I.order_items(id) ON DELETE RESTRICT,
          source_kind VARCHAR(10) NOT NULL,
          supplier_id INTEGER CONSTRAINT order_item_allocations_supplier_fkey REFERENCES public.suppliers(id) ON DELETE RESTRICT,
          own_inventory_id INTEGER CONSTRAINT order_item_allocations_own_inventory_fkey REFERENCES %2$I.own_inventory(id) ON DELETE RESTRICT,
          source_name VARCHAR(255) NOT NULL,
          quantity INTEGER NOT NULL,
          unit_cost INTEGER,
          feed_row_id UUID,
          feed_posted_at TIMESTAMPTZ,
          unit VARCHAR(50),
          bundle_size INTEGER,
          sort_order INTEGER NOT NULL DEFAULT 0,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          subtotal BIGINT GENERATED ALWAYS AS (unit_cost::bigint * quantity) STORED,
          reserved_qty INTEGER NOT NULL DEFAULT 0,
          shipped_qty INTEGER NOT NULL DEFAULT 0,
          confirmed_at TIMESTAMPTZ,
          confirmed_by INTEGER CONSTRAINT order_item_allocations_confirmed_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          CONSTRAINT chk_order_item_allocations_kind CHECK (source_kind IN ('A_own','B_feed','C_manual')),
          CONSTRAINT chk_order_item_allocations_name CHECK (btrim(source_name) <> ''),
          CONSTRAINT chk_order_item_allocations_quantity CHECK (quantity >= 1),
          CONSTRAINT chk_order_item_allocations_unit_cost CHECK (unit_cost IS NULL OR unit_cost >= 0),
          CONSTRAINT chk_order_item_allocations_bundle_size CHECK (bundle_size IS NULL OR bundle_size >= 2),
          CONSTRAINT chk_order_item_allocations_ref CHECK (
            (source_kind = 'A_own' AND own_inventory_id IS NOT NULL AND supplier_id IS NULL
               AND feed_row_id IS NULL AND feed_posted_at IS NULL)
            OR (source_kind = 'B_feed' AND supplier_id IS NOT NULL AND feed_row_id IS NOT NULL
               AND own_inventory_id IS NULL)
            OR (source_kind = 'C_manual' AND own_inventory_id IS NULL AND feed_row_id IS NULL
               AND feed_posted_at IS NULL)
          ),
          CONSTRAINT chk_order_item_allocations_reserved_qty CHECK (
            reserved_qty >= 0 AND reserved_qty <= quantity AND (reserved_qty = 0 OR source_kind = 'A_own')
          ),
          CONSTRAINT chk_order_item_allocations_shipped_qty CHECK (
            shipped_qty >= 0 AND shipped_qty <= quantity AND (shipped_qty = 0 OR source_kind = 'A_own')
          ),
          CONSTRAINT chk_order_item_allocations_confirmed CHECK (confirmed_by IS NULL OR confirmed_at IS NOT NULL)
        )
      $f$, alloc, schema_rec.nspname);
    END IF;

    IF to_regclass(ret) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          allocation_id INTEGER NOT NULL CONSTRAINT order_item_returns_allocation_fkey REFERENCES %2$I.order_item_allocations(id) ON DELETE RESTRICT,
          quantity INTEGER NOT NULL,
          disposition VARCHAR(20) NOT NULL,
          restock_condition VARCHAR(50),
          restock_own_inventory_id INTEGER CONSTRAINT order_item_returns_restock_fkey REFERENCES %2$I.own_inventory(id) ON DELETE RESTRICT,
          inspected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          inspected_by INTEGER CONSTRAINT order_item_returns_inspected_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          note TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT chk_order_item_returns_quantity CHECK (quantity >= 1),
          CONSTRAINT chk_order_item_returns_disposition CHECK (disposition IN ('as_is','changed_condition','discard')),
          CONSTRAINT chk_order_item_returns_restock CHECK (
            (disposition = 'discard' AND restock_own_inventory_id IS NULL AND restock_condition IS NULL)
            OR (disposition = 'as_is' AND restock_own_inventory_id IS NOT NULL)
            OR (disposition = 'changed_condition' AND restock_own_inventory_id IS NOT NULL
               AND restock_condition IS NOT NULL AND btrim(restock_condition) <> '')
          )
        )
      $f$, ret, schema_rec.nspname);
    END IF;

    FOR idx IN SELECT * FROM (VALUES
      ('order_item_allocations', 'order_item_id'),
      ('order_item_allocations', 'supplier_id'),
      ('order_item_allocations', 'own_inventory_id'),
      ('order_item_returns', 'allocation_id'),
      ('order_item_returns', 'restock_own_inventory_id')
    ) AS t(table_name, column_name) LOOP
      IF to_regclass(format('%I.%I', schema_rec.nspname, 'idx_' || idx.table_name || '_' || idx.column_name)) IS NULL THEN
        EXECUTE format('CREATE INDEX %I ON %I.%I (%I)',
          'idx_' || idx.table_name || '_' || idx.column_name, schema_rec.nspname, idx.table_name, idx.column_name);
      END IF;
    END LOOP;

    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(alloc)) THEN
      EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', alloc);
    END IF;
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(ret)) THEN
      EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', ret);
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_policies
      WHERE schemaname = schema_rec.nspname AND tablename = 'order_item_allocations'
        AND policyname = 'tenant_isolation_order_item_allocations'
    ) THEN
      EXECUTE format($f$
        CREATE POLICY tenant_isolation_order_item_allocations ON %1$s
          USING (EXISTS (
            SELECT 1 FROM %2$I.order_items li
            JOIN %2$I.orders h ON h.id = li.order_id
            WHERE li.id = order_item_allocations.order_item_id
              AND h.tenant_id = current_setting('app.tenant_id', true)::INTEGER
          ))
      $f$, alloc, schema_rec.nspname);
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_policies
      WHERE schemaname = schema_rec.nspname AND tablename = 'order_item_returns'
        AND policyname = 'tenant_isolation_order_item_returns'
    ) THEN
      EXECUTE format($f$
        CREATE POLICY tenant_isolation_order_item_returns ON %1$s
          USING (EXISTS (
            SELECT 1 FROM %2$I.order_item_allocations a
            JOIN %2$I.order_items li ON li.id = a.order_item_id
            JOIN %2$I.orders h ON h.id = li.order_id
            WHERE a.id = order_item_returns.allocation_id
              AND h.tenant_id = current_setting('app.tenant_id', true)::INTEGER
          ))
      $f$, ret, schema_rec.nspname);
    END IF;
  END LOOP;
END
$order_alloc_tables$;

-- 3. 会社ごとの表と列の説明（同じ文なら飛ばす）
DO $order_alloc_comments$
DECLARE
  schema_rec RECORD;
  item RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.invoices', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoice_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.orders', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    FOR item IN SELECT * FROM (VALUES
      ('order_item_allocations', '注文の商品行ごとの仕入元の割り当て。請求書の控えから初期値を作り、仕入れ中ページで確定する。お客様の用紙には載せない。ADR-1098'),
      ('order_item_returns', '返品を検品した結果。検品した人が選んだとおりに自社在庫へ戻す。ADR-1098')
    ) AS t(table_name, body) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF obj_description(tbl, 'pg_class') IS DISTINCT FROM item.body THEN
        EXECUTE format('COMMENT ON TABLE %s IS %L', tbl, item.body);
      END IF;
    END LOOP;

    FOR item IN SELECT * FROM (VALUES
      ('order_item_allocations', 'source_kind', 'A_own=自社在庫、B_feed=在庫表の仕入元の行、C_manual=在庫表の行を選ばずに入れた仕入元'),
      ('order_item_allocations', 'unit_cost', '1つあたりの払い（円）。自社在庫の行は、自社在庫の単価＝仕入れた値段'),
      ('order_item_allocations', 'feed_row_id', '選んだ在庫表の行の番号の控え。在庫の行は入れ替わるので外部キーにしない'),
      ('order_item_allocations', 'subtotal', '払いの小計（円）。1つあたりの払い×数。自動で計算する'),
      ('order_item_allocations', 'reserved_qty', 'この行が自社在庫から取り置いている数。自社在庫の行だけに入る'),
      ('order_item_allocations', 'shipped_qty', '発送で自社在庫から引いた数。自社在庫の行だけに入る'),
      ('order_item_returns', 'disposition', 'as_is=そのまま戻す、changed_condition=状態を変えて戻す、discard=戻さない'),
      ('orders', 'reservation_timing', '請求書を発行した時の、取り置きのタイミングの設定の控え'),
      ('order_items', 'bundle_size', 'まとめの数。空はまとめ無し。数量はまとめ1つを1と数える。ADR-1027'),
      ('order_items', 'invoice_item_id', '元の請求書の商品行。数と単価も一緒に結び、ずれを DB が断る')
    ) AS t(table_name, column_name, body) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF col_description(tbl, (
        SELECT attnum FROM pg_attribute
        WHERE attrelid = tbl AND attname = item.column_name AND NOT attisdropped
      )) IS DISTINCT FROM item.body THEN
        EXECUTE format('COMMENT ON COLUMN %s.%I IS %L', tbl, item.column_name, item.body);
      END IF;
    END LOOP;
  END LOOP;
END
$order_alloc_comments$;

-- 4. 会社ごとの設定（自社在庫を取り置くタイミング。最初は請求書の発行）
ALTER TABLE public.tenant_settings
    ADD COLUMN IF NOT EXISTS reservation_timing VARCHAR(20) NOT NULL DEFAULT 'on_issue'
        CONSTRAINT tenant_settings_reservation_timing_check
        CHECK (reservation_timing IN ('on_issue','on_payment','on_purchase','none'));

DO $order_alloc_setting_comments$
BEGIN
    IF col_description(to_regclass('public.tenant_settings'), (
        SELECT attnum FROM pg_attribute
        WHERE attrelid = to_regclass('public.tenant_settings') AND attname = 'reservation_timing'
    )) IS DISTINCT FROM '自社在庫を取り置くタイミング。on_issue=請求書の発行、on_payment=支払いの受け取り、on_purchase=仕入れの確定、none=取り置きをしない' THEN
        COMMENT ON COLUMN public.tenant_settings.reservation_timing IS '自社在庫を取り置くタイミング。on_issue=請求書の発行、on_payment=支払いの受け取り、on_purchase=仕入れの確定、none=取り置きをしない';
    END IF;
END
$order_alloc_setting_comments$;
