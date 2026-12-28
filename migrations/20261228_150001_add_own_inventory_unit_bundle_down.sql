-- 手動実行のみ（本番デプロイの並び scripts/run_all_migrations.sh には入れない）
-- 20261228_150000_add_own_inventory_unit_bundle.sql を戻す。何度流しても同じ。
-- 単位かセットの数に値が入った行がある部屋では、止める（3列の索引が作れなくなるため）。
-- 本番で戻すときはコードだけを戻すのが原則（card-bin1.md §3-1）。
DO $own_inv_unit_bundle_down$
DECLARE
  schema_rec RECORD;
  key_count INTEGER;
  column_count INTEGER;
  has_value BOOLEAN;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    SELECT count(*) INTO column_count
      FROM pg_attribute
     WHERE attrelid = to_regclass(format('%I.own_inventory', schema_rec.nspname))
       AND attname IN ('unit', 'bundle_size')
       AND NOT attisdropped;
    IF column_count < 2 THEN
      CONTINUE;
    END IF;

    EXECUTE format(
      'SELECT EXISTS (SELECT 1 FROM %I.own_inventory WHERE unit IS NOT NULL OR bundle_size IS NOT NULL)',
      schema_rec.nspname
    ) INTO has_value;
    IF has_value THEN
      RAISE EXCEPTION '%.own_inventory has rows with unit or bundle_size; rollback stopped', schema_rec.nspname;
    END IF;

    key_count := NULL;
    SELECT i.indnatts INTO key_count
      FROM pg_index i
      JOIN pg_class c ON c.oid = i.indexrelid
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = schema_rec.nspname AND c.relname = 'uq_own_inventory_product_condition';

    IF key_count IS DISTINCT FROM 3 THEN
      EXECUTE format(
        'CREATE UNIQUE INDEX IF NOT EXISTS uq_own_inventory_pc_tmp
           ON %I.own_inventory (tenant_id, product_id, condition) NULLS NOT DISTINCT',
        schema_rec.nspname
      );
      EXECUTE format('DROP INDEX IF EXISTS %I.uq_own_inventory_product_condition', schema_rec.nspname);
      EXECUTE format(
        'ALTER INDEX %I.uq_own_inventory_pc_tmp RENAME TO uq_own_inventory_product_condition',
        schema_rec.nspname
      );
    END IF;

    EXECUTE format(
      'ALTER TABLE %I.own_inventory DROP CONSTRAINT IF EXISTS chk_own_inventory_bundle_size',
      schema_rec.nspname
    );
    EXECUTE format('ALTER TABLE %I.own_inventory DROP COLUMN IF EXISTS unit', schema_rec.nspname);
    EXECUTE format('ALTER TABLE %I.own_inventory DROP COLUMN IF EXISTS bundle_size', schema_rec.nspname);
  END LOOP;
END
$own_inv_unit_bundle_down$;
