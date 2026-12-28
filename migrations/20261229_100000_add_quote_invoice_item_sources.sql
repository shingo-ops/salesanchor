-- invoice-order-link 便1-DB: 見積と請求書の商品行に、選んだ仕入元の控えを持つ表と列を足す
-- （設計 docs/handoff/invoice-order-link/design.md §3-1・§3-2・D8・D33・D47・D53・D58）
-- 表と列の追加だけ。データは入れない・直さない（ADR-155）。何度流しても同じ。
-- 相手の表（quotes・quote_items・invoices・invoice_items・own_inventory）が欠ける部屋は飛ばす。
-- もう在る物は実行しない（鍵を取らないため。ADR-1037）。戻し用の移行は作らない（設計 §8）。

-- 1. 今ある表に足す列と守り
DO $item_sources_columns$
DECLARE
  schema_rec RECORD;
  item RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.quotes', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.quote_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoices', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoice_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    FOR item IN SELECT * FROM (VALUES
      ('quotes', 'internal_note', 'TEXT'),
      ('invoices', 'internal_note', 'TEXT'),
      ('quote_items', 'bundle_size', 'INTEGER'),
      ('invoice_items', 'bundle_size', 'INTEGER')
    ) AS t(table_name, column_name, column_type) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = tbl AND attname = item.column_name AND NOT attisdropped
      ) THEN
        EXECUTE format('ALTER TABLE %s ADD COLUMN %I %s', tbl, item.column_name, item.column_type);
      END IF;
    END LOOP;

    FOR item IN SELECT * FROM (VALUES ('quote_items'), ('invoice_items')) AS t(table_name) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = tbl AND conname = format('chk_%s_bundle_size', item.table_name)
      ) THEN
        EXECUTE format(
          'ALTER TABLE %s ADD CONSTRAINT %I CHECK (bundle_size IS NULL OR bundle_size >= 2)',
          tbl, format('chk_%s_bundle_size', item.table_name)
        );
      END IF;
    END LOOP;
  END LOOP;
END
$item_sources_columns$;

-- 2. 新しい表 2 つ（quote_item_sources・invoice_item_sources）と索引・会社ごとの分離
DO $item_sources_tables$
DECLARE
  schema_rec RECORD;
  kind RECORD;
  idx_col text;
  src text;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.quotes', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.quote_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoices', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoice_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    FOR kind IN SELECT * FROM (VALUES
      ('quote_item_sources', 'quote_item_id', 'quote_items', 'quotes', 'quote_id'),
      ('invoice_item_sources', 'invoice_item_id', 'invoice_items', 'invoices', 'invoice_id')
    ) AS t(table_name, parent_column, parent_table, header_table, header_column) LOOP
      src := format('%I.%I', schema_rec.nspname, kind.table_name);

      IF to_regclass(src) IS NULL THEN
        EXECUTE format($f$
          CREATE TABLE %1$s (
            id SERIAL PRIMARY KEY,
            %3$I INTEGER NOT NULL CONSTRAINT %5$I REFERENCES %2$I.%4$I(id) ON DELETE CASCADE,
            source_kind VARCHAR(10) NOT NULL,
            supplier_id INTEGER CONSTRAINT %6$I REFERENCES public.suppliers(id) ON DELETE RESTRICT,
            own_inventory_id INTEGER CONSTRAINT %7$I REFERENCES %2$I.own_inventory(id) ON DELETE RESTRICT,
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
            CONSTRAINT %8$I CHECK (source_kind IN ('A_own','B_feed','C_manual')),
            CONSTRAINT %9$I CHECK (btrim(source_name) <> ''),
            CONSTRAINT %10$I CHECK (quantity >= 1),
            CONSTRAINT %11$I CHECK (unit_cost IS NULL OR unit_cost >= 0),
            CONSTRAINT %12$I CHECK (bundle_size IS NULL OR bundle_size >= 2),
            CONSTRAINT %13$I CHECK (
              (source_kind = 'A_own' AND own_inventory_id IS NOT NULL AND supplier_id IS NULL
                 AND feed_row_id IS NULL AND feed_posted_at IS NULL)
              OR (source_kind = 'B_feed' AND supplier_id IS NOT NULL AND feed_row_id IS NOT NULL
                 AND own_inventory_id IS NULL)
              OR (source_kind = 'C_manual' AND own_inventory_id IS NULL AND feed_row_id IS NULL
                 AND feed_posted_at IS NULL)
            )
          )
        $f$,
          src, schema_rec.nspname, kind.parent_column, kind.parent_table,
          kind.table_name || '_item_fkey',
          kind.table_name || '_supplier_fkey',
          kind.table_name || '_own_inventory_fkey',
          'chk_' || kind.table_name || '_kind',
          'chk_' || kind.table_name || '_name',
          'chk_' || kind.table_name || '_quantity',
          'chk_' || kind.table_name || '_unit_cost',
          'chk_' || kind.table_name || '_bundle_size',
          'chk_' || kind.table_name || '_ref'
        );
      END IF;

      FOREACH idx_col IN ARRAY ARRAY[kind.parent_column, 'supplier_id', 'own_inventory_id'] LOOP
        IF to_regclass(format('%I.%I', schema_rec.nspname, 'idx_' || kind.table_name || '_' || idx_col)) IS NULL THEN
          EXECUTE format('CREATE INDEX %I ON %s (%I)', 'idx_' || kind.table_name || '_' || idx_col, src, idx_col);
        END IF;
      END LOOP;

      IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(src)) THEN
        EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', src);
      END IF;

      IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = schema_rec.nspname
          AND tablename = kind.table_name
          AND policyname = 'tenant_isolation_' || kind.table_name
      ) THEN
        EXECUTE format($f$
          CREATE POLICY %1$I ON %2$s
            USING (EXISTS (
              SELECT 1 FROM %3$I.%4$I li
              JOIN %3$I.%5$I h ON h.id = li.%6$I
              WHERE li.id = %7$I.%8$I
                AND h.tenant_id = current_setting('app.tenant_id', true)::INTEGER
            ))
        $f$,
          'tenant_isolation_' || kind.table_name, src, schema_rec.nspname,
          kind.parent_table, kind.header_table, kind.header_column, kind.table_name, kind.parent_column
        );
      END IF;
    END LOOP;
  END LOOP;
END
$item_sources_tables$;

-- 3. 会社ごとの表と列の説明（同じ文なら飛ばす）
DO $item_sources_comments$
DECLARE
  schema_rec RECORD;
  item RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.quotes', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.quote_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoices', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.invoice_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    FOR item IN SELECT * FROM (VALUES
      ('quote_item_sources', '見積の商品行ごとに選んだ仕入元の控え。お客様の用紙には載せない。ADR-1098'),
      ('invoice_item_sources', '請求書の商品行ごとに選んだ仕入元の控え。発行した時点の選択をそのまま残す。お客様の用紙には載せない。ADR-1098')
    ) AS t(table_name, body) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF obj_description(tbl, 'pg_class') IS DISTINCT FROM item.body THEN
        EXECUTE format('COMMENT ON TABLE %s IS %L', tbl, item.body);
      END IF;
    END LOOP;

    FOR item IN SELECT * FROM (VALUES
      ('quote_item_sources', 'source_kind', 'A_own=自社在庫、B_feed=在庫表の仕入元の行、C_manual=在庫表の行を選ばずに入れた仕入元'),
      ('invoice_item_sources', 'source_kind', 'A_own=自社在庫、B_feed=在庫表の仕入元の行、C_manual=在庫表の行を選ばずに入れた仕入元'),
      ('quote_item_sources', 'unit_cost', '1つあたりの払い（円）。自社在庫の行は、自社在庫の単価＝仕入れた値段'),
      ('invoice_item_sources', 'unit_cost', '1つあたりの払い（円）。自社在庫の行は、自社在庫の単価＝仕入れた値段'),
      ('quote_item_sources', 'feed_row_id', '選んだ在庫表の行の番号の控え。在庫の行は入れ替わるので外部キーにしない'),
      ('invoice_item_sources', 'feed_row_id', '選んだ在庫表の行の番号の控え。在庫の行は入れ替わるので外部キーにしない'),
      ('quotes', 'internal_note', '備考（社内用）。お客様の用紙には載せない'),
      ('invoices', 'internal_note', '備考（社内用）。お客様の用紙には載せない'),
      ('quote_items', 'bundle_size', 'まとめの数。空はまとめ無し。数量はまとめ1つを1と数える。ADR-1027'),
      ('invoice_items', 'bundle_size', 'まとめの数。空はまとめ無し。数量はまとめ1つを1と数える。ADR-1027'),
      ('own_inventory', 'unit_price', '仕入れた値段（円）。売る値段ではない')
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
$item_sources_comments$;

-- 4. 会社ごとの設定（仕入元名の表示。最初は表示）
ALTER TABLE public.tenant_settings
    ADD COLUMN IF NOT EXISTS invoice_show_supplier_names BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS orders_show_supplier_names BOOLEAN NOT NULL DEFAULT TRUE;

DO $item_sources_setting_comments$
BEGIN
    IF col_description(to_regclass('public.tenant_settings'), (
        SELECT attnum FROM pg_attribute
        WHERE attrelid = to_regclass('public.tenant_settings') AND attname = 'invoice_show_supplier_names'
    )) IS DISTINCT FROM '見積と請求書の作成画面で仕入元名を出すか' THEN
        COMMENT ON COLUMN public.tenant_settings.invoice_show_supplier_names IS '見積と請求書の作成画面で仕入元名を出すか';
    END IF;
    IF col_description(to_regclass('public.tenant_settings'), (
        SELECT attnum FROM pg_attribute
        WHERE attrelid = to_regclass('public.tenant_settings') AND attname = 'orders_show_supplier_names'
    )) IS DISTINCT FROM '受注管理で仕入元名を出すか' THEN
        COMMENT ON COLUMN public.tenant_settings.orders_show_supplier_names IS '受注管理で仕入元名を出すか';
    END IF;
END
$item_sources_setting_comments$;
