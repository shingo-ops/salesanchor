-- 戻す用（手動実行のみ・本番デプロイでは実行しない）。
-- 20261225_150000_add_own_inventory_source_kind.sql が足した列を外すだけ。
-- AI 用の窓が列を使っているので、次の順で流す。順を守らないと止まる。
--   1. 窓を外す2本: 20261024_100200 → 20261017_125900
--   2. このファイル
--   3. 窓を作る2本: 20261017_130100 → 20261024_100300
DO $own_inv_source_kind_down$
DECLARE
  schema_rec RECORD;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    IF to_regclass(format('%I.own_inventory', schema_rec.nspname)) IS NULL THEN
      CONTINUE;
    END IF;
    EXECUTE format('ALTER TABLE %I.own_inventory DROP COLUMN IF EXISTS source_kind', schema_rec.nspname);
  END LOOP;
END
$own_inv_source_kind_down$;
