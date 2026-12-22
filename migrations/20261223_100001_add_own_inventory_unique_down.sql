-- 戻す用（手動実行のみ・本番デプロイでは実行しない）。
-- 20261223_100000_add_own_inventory_unique.sql の索引を外すだけ。データは変えない。
DO $own_inv_unique_down$
DECLARE
  schema_rec RECORD;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    EXECUTE format('DROP INDEX IF EXISTS %I.uq_own_inventory_product_condition', schema_rec.nspname);
  END LOOP;
END
$own_inv_unique_down$;
