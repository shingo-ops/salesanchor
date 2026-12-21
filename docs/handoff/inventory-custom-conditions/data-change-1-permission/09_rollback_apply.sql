\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';
SET LOCAL row_security = off;
LOCK TABLE public.permissions IN SHARE ROW EXCLUSIVE MODE;
SELECT set_config('dc1.expected_linked', :'expected_linked', true);

DO $guard$
DECLARE before_total integer; after_total integer; deleted_rows integer; key_rows integer;
  key_id public.permissions.id%TYPE;
  fk record; cnt bigint; linked_before bigint := 0; linked_after bigint := 0;
BEGIN
  SELECT count(*) INTO before_total FROM public.permissions;
  SELECT id INTO key_id FROM public.permissions
   WHERE key = 'inventory.settings.manage' AND resource = 'inventory' AND action = 'settings_manage'
     AND description = '在庫表の共有設定を管理' AND category = '在庫';
  IF key_id IS NULL THEN RAISE EXCEPTION 'permission key row not found'; END IF;

  FOR fk IN
    SELECT c.conrelid::regclass::text AS tbl, a.attname AS col, ra.attname AS refcol, cardinality(c.conkey) AS ncols
      FROM pg_constraint c
      JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
      JOIN pg_attribute ra ON ra.attrelid = c.confrelid AND ra.attnum = c.confkey[1]
     WHERE c.confrelid = 'public.permissions'::regclass AND c.contype = 'f'
     ORDER BY 1, 2
  LOOP
    IF fk.ncols <> 1 OR fk.refcol <> 'id' THEN
      RAISE EXCEPTION 'unsupported foreign key on % (columns %, referenced %)', fk.tbl, fk.ncols, fk.refcol;
    END IF;
    EXECUTE format('SELECT count(*) FROM %s WHERE %I = $1', fk.tbl, fk.col) INTO cnt USING key_id;
    RAISE NOTICE 'LINKED % %', fk.tbl, cnt;
    linked_before := linked_before + cnt;
  END LOOP;
  RAISE NOTICE 'LINKED_ROWS %', linked_before;
  IF linked_before <> current_setting('dc1.expected_linked')::bigint THEN
    RAISE EXCEPTION 'LINKED_ROWS % differs from dry-run %', linked_before, current_setting('dc1.expected_linked');
  END IF;

  DELETE FROM public.permissions
   WHERE key = 'inventory.settings.manage' AND resource = 'inventory' AND action = 'settings_manage'
     AND description = '在庫表の共有設定を管理' AND category = '在庫';
  GET DIAGNOSTICS deleted_rows = ROW_COUNT;
  SELECT count(*) INTO after_total FROM public.permissions;
  SELECT count(*) INTO key_rows FROM public.permissions WHERE key = 'inventory.settings.manage';
  IF deleted_rows <> 1 THEN RAISE EXCEPTION 'must delete exactly one permission row, deleted %', deleted_rows; END IF;
  IF after_total <> before_total - 1 THEN RAISE EXCEPTION 'permission total did not decrease by one (% -> %)', before_total, after_total; END IF;
  IF key_rows <> 0 THEN RAISE EXCEPTION 'permission key remains after rollback: % rows', key_rows; END IF;

  FOR fk IN
    SELECT c.conrelid::regclass::text AS tbl, a.attname AS col
      FROM pg_constraint c
      JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
     WHERE c.confrelid = 'public.permissions'::regclass AND c.contype = 'f'
     ORDER BY 1, 2
  LOOP
    EXECUTE format('SELECT count(*) FROM %s WHERE %I = $1', fk.tbl, fk.col) INTO cnt USING key_id;
    linked_after := linked_after + cnt;
  END LOOP;
  IF linked_after <> 0 THEN RAISE EXCEPTION 'linked rows remain after delete: %', linked_after; END IF;
END $guard$;
COMMIT;
SELECT 'ROLLBACK_APPLY_OK';
