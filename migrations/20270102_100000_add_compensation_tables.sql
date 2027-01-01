-- compensation-page card-1: 報酬の設定の履歴・支払いの固定・担当の記録・返金と返送の置き場所を作る
-- （設計 docs/handoff/compensation-page/design.md §4-2・§4-3。ADR-1102）
-- 列・表・守りだけ。値の行は1つも書かない（ADR-155）。何度流しても同じ。
-- 相手の表（leads・orders・order_items・order_commissions・order_purchase_details）が欠ける部屋は飛ばす。
-- もう在る物は実行しない（鍵を取らないため。ADR-1037）。

-- 1. 今ある表に足す列と守り・索引
DO $compensation_columns$
DECLARE
  schema_rec RECORD;
  item RECORD;
  tbl regclass;
  role_def text;
  role_check constant text :=
    'CHECK ((role = ANY (ARRAY[''sales''::text, ''order''::text, ''ship''::text, ''purchase''::text, ''trouble''::text, ''sales_acquired''::text, ''sales_current''::text])))';
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.leads', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.orders', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_commissions', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_purchase_details', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    FOR item IN SELECT * FROM (VALUES
      ('leads', 'acquired_by_user_id', 'INTEGER'),
      ('orders', 'cancelled_at', 'TIMESTAMPTZ'),
      ('orders', 'trouble_resolved_at', 'TIMESTAMPTZ'),
      ('order_commissions', 'assigned_by', 'INTEGER'),
      ('order_commissions', 'assigned_at', 'TIMESTAMPTZ')
    ) AS t(table_name, column_name, column_type) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = tbl AND attname = item.column_name AND NOT attisdropped
      ) THEN
        EXECUTE format('ALTER TABLE %s ADD COLUMN %I %s', tbl, item.column_name, item.column_type);
      END IF;
    END LOOP;

    FOR item IN SELECT * FROM (VALUES
      ('leads', 'acquired_by_user_id', 'leads_acquired_by_user_id_fkey'),
      ('order_commissions', 'assigned_by', 'order_commissions_assigned_by_fkey')
    ) AS t(table_name, column_name, constraint_name) LOOP
      tbl := format('%I.%I', schema_rec.nspname, item.table_name)::regclass;
      IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conrelid = tbl AND conname = item.constraint_name
      ) THEN
        EXECUTE format(
          'ALTER TABLE %s ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES public.users(id) ON DELETE SET NULL',
          tbl, item.constraint_name, item.column_name);
      END IF;
      IF to_regclass(format('%I.%I', schema_rec.nspname, 'idx_' || item.table_name || '_' || item.column_name)) IS NULL THEN
        EXECUTE format('CREATE INDEX %I ON %s (%I)',
          'idx_' || item.table_name || '_' || item.column_name, tbl, item.column_name);
      END IF;
    END LOOP;

    -- 役を5つから7つへ広げる（外すのと足すのは1つの文）
    tbl := format('%I.order_commissions', schema_rec.nspname)::regclass;
    SELECT pg_get_constraintdef(oid) INTO role_def FROM pg_constraint
      WHERE conrelid = tbl AND conname = 'order_commissions_role_check';
    IF role_def IS NULL THEN
      EXECUTE format('ALTER TABLE %s ADD CONSTRAINT order_commissions_role_check ', tbl) || role_check;
    ELSIF position('sales_acquired' IN role_def) = 0 OR position('sales_current' IN role_def) = 0 THEN
      EXECUTE format(
        'ALTER TABLE %s DROP CONSTRAINT order_commissions_role_check, ADD CONSTRAINT order_commissions_role_check ', tbl
      ) || role_check;
    END IF;

    -- 仕入れ送料の空を0円にしない（列と今ある値は残す）
    tbl := format('%I.order_purchase_details', schema_rec.nspname)::regclass;
    IF EXISTS (
      SELECT 1 FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'purchase_shipping' AND atthasdef AND NOT attisdropped
    ) THEN
      EXECUTE format('ALTER TABLE %s ALTER COLUMN purchase_shipping DROP DEFAULT', tbl);
    END IF;
  END LOOP;
END
$compensation_columns$;

-- 2. 新しい表 7 つと索引・会社ごとの分離・説明
DO $compensation_tables$
DECLARE
  schema_rec RECORD;
  item RECORD;
  rel text;
  tid integer;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.leads', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.orders', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_items', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_commissions', schema_rec.nspname)) IS NULL
       OR to_regclass(format('%I.order_purchase_details', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;
    tid := substring(schema_rec.nspname FROM '\d+$')::integer;

    rel := format('%I.tenant_commission_setting_versions', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          rates JSONB NOT NULL,
          include_tax_refund BOOLEAN NOT NULL DEFAULT TRUE,
          created_by INTEGER CONSTRAINT tenant_commission_setting_versions_created_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT tenant_commission_setting_versions_rates_check CHECK (jsonb_typeof(rates) = 'object')
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    rel := format('%I.tenant_supplier_tax_settings', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          supplier_id INTEGER NOT NULL CONSTRAINT tenant_supplier_tax_settings_supplier_id_fkey REFERENCES public.suppliers(id) ON DELETE CASCADE,
          price_excludes_tax BOOLEAN NOT NULL DEFAULT FALSE,
          partial_refund BOOLEAN NOT NULL DEFAULT FALSE,
          updated_by INTEGER CONSTRAINT tenant_supplier_tax_settings_updated_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT tenant_supplier_tax_settings_supplier_id_key UNIQUE (supplier_id)
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    rel := format('%I.commission_payouts', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          user_id INTEGER NOT NULL CONSTRAINT commission_payouts_user_id_fkey REFERENCES public.users(id) ON DELETE RESTRICT,
          period_month DATE NOT NULL,
          total_amount NUMERIC(14,0) NOT NULL,
          paid_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          paid_by INTEGER CONSTRAINT commission_payouts_paid_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT commission_payouts_period_month_check CHECK (EXTRACT(DAY FROM period_month) = 1),
          CONSTRAINT commission_payouts_total_amount_check CHECK (total_amount >= 0),
          CONSTRAINT commission_payouts_user_id_period_month_key UNIQUE (user_id, period_month)
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    rel := format('%I.commission_payout_lines', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          payout_id INTEGER NOT NULL CONSTRAINT commission_payout_lines_payout_id_fkey REFERENCES %2$I.commission_payouts(id) ON DELETE CASCADE,
          order_id INTEGER NOT NULL CONSTRAINT commission_payout_lines_order_id_fkey REFERENCES %2$I.orders(id) ON DELETE RESTRICT,
          role TEXT NOT NULL,
          basis TEXT NOT NULL,
          basis_amount NUMERIC(14,0),
          rate NUMERIC(7,6) NOT NULL,
          fixed_amount NUMERIC(14,0) NOT NULL,
          amount NUMERIC(14,0) NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT commission_payout_lines_role_check CHECK (role IN ('sales_acquired','sales_current','order','purchase','ship','trouble')),
          CONSTRAINT commission_payout_lines_basis_check CHECK (basis IN ('sales','gross')),
          CONSTRAINT commission_payout_lines_rate_check CHECK (rate >= 0 AND rate <= 1),
          CONSTRAINT commission_payout_lines_fixed_amount_check CHECK (fixed_amount >= 0),
          CONSTRAINT commission_payout_lines_amount_check CHECK (amount >= 0),
          CONSTRAINT commission_payout_lines_order_id_role_key UNIQUE (order_id, role)
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    rel := format('%I.order_refunds', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          order_id INTEGER NOT NULL CONSTRAINT order_refunds_order_id_fkey REFERENCES %2$I.orders(id) ON DELETE RESTRICT,
          order_item_id INTEGER CONSTRAINT order_refunds_order_item_id_fkey REFERENCES %2$I.order_items(id) ON DELETE RESTRICT,
          quantity INTEGER,
          amount_jpy NUMERIC(14,0) NOT NULL,
          refunded_on DATE NOT NULL,
          reason_code TEXT NOT NULL,
          reason_note TEXT,
          created_by INTEGER CONSTRAINT order_refunds_created_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT order_refunds_quantity_check CHECK (quantity IS NULL OR (quantity >= 1 AND order_item_id IS NOT NULL)),
          CONSTRAINT order_refunds_amount_jpy_check CHECK (amount_jpy >= 1),
          CONSTRAINT order_refunds_reason_code_check CHECK (reason_code IN ('damaged','wrong_item','not_received','defective','customer_request','other')),
          CONSTRAINT order_refunds_reason_note_check CHECK (reason_code <> 'other' OR (reason_note IS NOT NULL AND btrim(reason_note) <> ''))
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    rel := format('%I.order_return_shipments', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          order_id INTEGER NOT NULL CONSTRAINT order_return_shipments_order_id_fkey REFERENCES %2$I.orders(id) ON DELETE RESTRICT,
          carrier VARCHAR(20),
          tracking_number VARCHAR(100),
          return_fee_jpy NUMERIC(14,0),
          label_file_id TEXT,
          customs_invoice_file_id TEXT,
          created_by INTEGER CONSTRAINT order_return_shipments_created_by_fkey REFERENCES public.users(id) ON DELETE SET NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT order_return_shipments_carrier_check CHECK (((carrier IS NULL) OR carrier IN ('elogi', 'fedex', 'dhl', 'yamato', 'other'))),
          CONSTRAINT order_return_shipments_return_fee_jpy_check CHECK (return_fee_jpy IS NULL OR return_fee_jpy >= 0)
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    rel := format('%I.order_return_shipment_items', schema_rec.nspname);
    IF to_regclass(rel) IS NULL THEN
      EXECUTE format($f$
        CREATE TABLE %1$s (
          id SERIAL PRIMARY KEY,
          tenant_id INTEGER NOT NULL DEFAULT %3$s,
          return_shipment_id INTEGER NOT NULL CONSTRAINT order_return_shipment_items_return_shipment_id_fkey REFERENCES %2$I.order_return_shipments(id) ON DELETE CASCADE,
          order_item_id INTEGER NOT NULL CONSTRAINT order_return_shipment_items_order_item_id_fkey REFERENCES %2$I.order_items(id) ON DELETE RESTRICT,
          quantity INTEGER NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT order_return_shipment_items_quantity_check CHECK (quantity >= 1),
          CONSTRAINT order_return_shipment_items_shipment_id_order_item_id_key UNIQUE (return_shipment_id, order_item_id)
        )
      $f$, rel, schema_rec.nspname, tid);
    END IF;

    -- 外部キーの列の索引（一意の守りの先頭の列には付けない）と、設定の版を新しい順に引く索引
    FOR item IN SELECT * FROM (VALUES
      ('tenant_commission_setting_versions', 'idx_tenant_commission_setting_versions_effective_from', 'effective_from DESC, id DESC'),
      ('tenant_commission_setting_versions', 'idx_tenant_commission_setting_versions_created_by', 'created_by'),
      ('tenant_supplier_tax_settings', 'idx_tenant_supplier_tax_settings_updated_by', 'updated_by'),
      ('commission_payouts', 'idx_commission_payouts_paid_by', 'paid_by'),
      ('commission_payout_lines', 'idx_commission_payout_lines_payout_id', 'payout_id'),
      ('order_refunds', 'idx_order_refunds_order_id', 'order_id'),
      ('order_refunds', 'idx_order_refunds_order_item_id', 'order_item_id'),
      ('order_refunds', 'idx_order_refunds_created_by', 'created_by'),
      ('order_return_shipments', 'idx_order_return_shipments_order_id', 'order_id'),
      ('order_return_shipments', 'idx_order_return_shipments_created_by', 'created_by'),
      ('order_return_shipment_items', 'idx_order_return_shipment_items_order_item_id', 'order_item_id')
    ) AS t(table_name, index_name, columns) LOOP
      IF to_regclass(format('%I.%I', schema_rec.nspname, item.index_name)) IS NULL THEN
        EXECUTE format('CREATE INDEX %I ON %I.%I (', item.index_name, schema_rec.nspname, item.table_name)
          || item.columns || ')';
      END IF;
    END LOOP;

    FOR item IN SELECT * FROM (VALUES
      ('tenant_commission_setting_versions', '報酬の設定の履歴。発送した時に有効だった行を使う。ADR-1102'),
      ('tenant_supplier_tax_settings', '仕入先ごとの消費税の印（税抜き・還付が一部だけ）。ADR-1102'),
      ('commission_payouts', '支払い済みにした報酬（月と人ごと）。ADR-1102'),
      ('commission_payout_lines', '支払い済みにした時に固定した報酬の明細。ADR-1102'),
      ('order_refunds', 'お客様への返金の記録。ADR-1102'),
      ('order_return_shipments', 'お客様から返送される荷物の記録。ADR-1102'),
      ('order_return_shipment_items', '返送した商品と数。ADR-1102')
    ) AS t(table_name, body) LOOP
      rel := format('%I.%I', schema_rec.nspname, item.table_name);
      IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(rel)) THEN
        EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', rel);
      END IF;
      IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = schema_rec.nspname AND tablename = item.table_name
          AND policyname = 'tenant_isolation_' || item.table_name
      ) THEN
        EXECUTE format($f$
          CREATE POLICY %1$I ON %2$s
            USING (tenant_id = current_setting('app.tenant_id', true)::INTEGER)
            WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::INTEGER)
        $f$, 'tenant_isolation_' || item.table_name, rel);
      END IF;
      IF obj_description(to_regclass(rel), 'pg_class') IS DISTINCT FROM item.body THEN
        EXECUTE format('COMMENT ON TABLE %s IS %L', rel, item.body);
      END IF;
    END LOOP;
  END LOOP;
END
$compensation_tables$;

-- 3. 会社ごとの設定（消費税の還付を受けるか）
ALTER TABLE public.tenant_settings
    ADD COLUMN IF NOT EXISTS receives_tax_refund BOOLEAN NOT NULL DEFAULT TRUE;
