\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';
LOCK TABLE public.permissions IN SHARE ROW EXCLUSIVE MODE;

DO $guard$
DECLARE before_total integer; after_total integer; deleted_rows integer; key_rows integer;
BEGIN
  SELECT count(*) INTO before_total FROM public.permissions;
  DELETE FROM public.permissions
   WHERE key = 'inventory.settings.manage' AND resource = 'inventory' AND action = 'settings_manage'
     AND description = '在庫表の共有設定を管理' AND category = '在庫';
  GET DIAGNOSTICS deleted_rows = ROW_COUNT;
  SELECT count(*) INTO after_total FROM public.permissions;
  SELECT count(*) INTO key_rows FROM public.permissions WHERE key = 'inventory.settings.manage';
  IF deleted_rows <> 1 THEN RAISE EXCEPTION 'must delete exactly one permission row, deleted %', deleted_rows; END IF;
  IF after_total <> before_total - 1 THEN RAISE EXCEPTION 'permission total did not decrease by one (% -> %)', before_total, after_total; END IF;
  IF key_rows <> 0 THEN RAISE EXCEPTION 'permission key remains after rollback: % rows', key_rows; END IF;
END $guard$;
ROLLBACK;
SELECT 'ROLLBACK_DRYRUN_OK';
