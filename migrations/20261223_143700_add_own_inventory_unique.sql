-- own-inventory-menu 便1: 自社在庫は「同じ商品・同じ状態」を 1 行にする（設計 docs/handoff/own-inventory-menu/design.md §3）
-- 各会社の部屋の own_inventory に一意の索引を張る。状態が NULL 同士も同じとみなす（NULLS NOT DISTINCT、PostgreSQL 15 以降）。
-- 値は書き換えない。own_inventory が無い部屋は飛ばす。何度流しても同じ。
DO $own_inv_unique$
DECLARE
  schema_rec RECORD;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;
    EXECUTE format(
      'CREATE UNIQUE INDEX IF NOT EXISTS uq_own_inventory_product_condition
         ON %I.own_inventory (tenant_id, product_id, condition) NULLS NOT DISTINCT',
      schema_rec.nspname
    );
  END LOOP;
END
$own_inv_unique$;
