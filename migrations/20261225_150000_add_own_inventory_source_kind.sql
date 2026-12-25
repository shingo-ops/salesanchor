-- own-inventory-in-list 便1: 在庫の出どころを DB で分かるようにする（設計 docs/handoff/own-inventory-in-list/design.md §3・§5）
-- 各会社の部屋の own_inventory に列 source_kind（自社在庫は常に A_own）を足し、在庫の3つの表に説明を付ける。
-- own_inventory が無い部屋は飛ばす。何度流しても同じ。
-- 列の追加と説明付けは別の塊（列の追加で取る強い鍵を、説明付けの間も握らないため）。
DO $own_inv_source_kind$
DECLARE
  schema_rec RECORD;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;
    EXECUTE format(
      'ALTER TABLE %I.own_inventory
         ADD COLUMN IF NOT EXISTS source_kind VARCHAR(10) NOT NULL DEFAULT ''A_own''
         CONSTRAINT chk_own_inventory_source_kind CHECK (source_kind = ''A_own'')',
      schema_rec.nspname
    );
  END LOOP;
END
$own_inv_source_kind$;

DO $inventory_comments$
DECLARE
  schema_rec RECORD;
  own_table CONSTANT text := '自社在庫（A在庫）の正本。会社ごと。仕入元の在庫は LINE 解析の結果（public.analysis_results）にあり、ここには入れない。source_kind は常に A_own';
  own_column CONSTANT text := '在庫の出どころ。A_own=自社在庫。仕入元側は B_feed';
  feed_table CONSTANT text := '仕入元の在庫（B在庫）の正本。LINE の投稿の解析結果。在庫表へは tcg_distribution_svc.distribution_rows_parts を通して出す。自社在庫は各社の own_inventory';
  legacy_table CONSTANT text := '旧い仕入元オファーの表（B在庫）。在庫表の正本ではない。見積・請求の商品行だけが読む';
  rel regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    rel := to_regclass(format('%I.own_inventory', schema_rec.nspname));
    IF rel IS NULL THEN
      CONTINUE;
    END IF;
    IF obj_description(rel, 'pg_class') IS DISTINCT FROM own_table THEN
      EXECUTE format('COMMENT ON TABLE %I.own_inventory IS %L', schema_rec.nspname, own_table);
    END IF;
    IF col_description(rel, (SELECT attnum FROM pg_attribute WHERE attrelid = rel AND attname = 'source_kind'))
       IS DISTINCT FROM own_column THEN
      EXECUTE format('COMMENT ON COLUMN %I.own_inventory.source_kind IS %L', schema_rec.nspname, own_column);
    END IF;
  END LOOP;
  rel := to_regclass('public.analysis_results');
  IF rel IS NOT NULL AND obj_description(rel, 'pg_class') IS DISTINCT FROM feed_table THEN
    EXECUTE format('COMMENT ON TABLE public.analysis_results IS %L', feed_table);
  END IF;
  rel := to_regclass('public.inventory');
  IF rel IS NOT NULL AND obj_description(rel, 'pg_class') IS DISTINCT FROM legacy_table THEN
    EXECUTE format('COMMENT ON TABLE public.inventory IS %L', legacy_table);
  END IF;
END
$inventory_comments$;
