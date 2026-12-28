-- inventory-collapse-same-item 便1: 自社在庫に単位とセットの数を足し、1行の鍵を5つにする
-- （設計 docs/handoff/inventory-collapse-same-item/design.md §4-2・card-bin1.md §3-1）
-- 鍵: 会社×商品×状態×単位×セット数（NULL 同士も同じとみなす = NULLS NOT DISTINCT）。
-- 索引の名前は今のまま uq_own_inventory_product_condition（全件流し直しで古い移行 20261223_143700 が
-- また走っても IF NOT EXISTS で素通りし、3列の索引を作り直さないため）。
-- 値は書き換えない。own_inventory が無い部屋は飛ばす。何度流しても同じ。
DO $own_inv_unit_bundle$
DECLARE
  schema_rec RECORD;
  key_count INTEGER;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;

    EXECUTE format('ALTER TABLE %I.own_inventory ADD COLUMN IF NOT EXISTS unit VARCHAR(50)', schema_rec.nspname);
    EXECUTE format('ALTER TABLE %I.own_inventory ADD COLUMN IF NOT EXISTS bundle_size INTEGER', schema_rec.nspname);

    IF NOT EXISTS (
      SELECT 1 FROM pg_constraint
       WHERE conname = 'chk_own_inventory_bundle_size'
         AND conrelid = to_regclass(format('%I.own_inventory', schema_rec.nspname))
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.own_inventory ADD CONSTRAINT chk_own_inventory_bundle_size
           CHECK (bundle_size IS NULL OR bundle_size >= 2)',
        schema_rec.nspname
      );
    END IF;

    key_count := NULL;
    SELECT i.indnatts INTO key_count
      FROM pg_index i
      JOIN pg_class c ON c.oid = i.indexrelid
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = schema_rec.nspname AND c.relname = 'uq_own_inventory_product_condition';

    IF key_count = 5 THEN
      EXECUTE format('DROP INDEX IF EXISTS %I.uq_own_inventory_pcub_tmp', schema_rec.nspname);
      CONTINUE;
    END IF;

    -- 仮の名前で新しい索引を作る → 古い索引を消す → 元の名前に改名する（この順を変えない）
    EXECUTE format(
      'CREATE UNIQUE INDEX IF NOT EXISTS uq_own_inventory_pcub_tmp
         ON %I.own_inventory (tenant_id, product_id, condition, unit, bundle_size) NULLS NOT DISTINCT',
      schema_rec.nspname
    );
    EXECUTE format('DROP INDEX IF EXISTS %I.uq_own_inventory_product_condition', schema_rec.nspname);
    EXECUTE format(
      'ALTER INDEX %I.uq_own_inventory_pcub_tmp RENAME TO uq_own_inventory_product_condition',
      schema_rec.nspname
    );
  END LOOP;
END
$own_inv_unit_bundle$;
