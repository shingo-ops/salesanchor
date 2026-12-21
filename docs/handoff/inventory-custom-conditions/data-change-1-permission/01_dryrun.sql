\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';
LOCK TABLE public.permissions IN SHARE ROW EXCLUSIVE MODE;

DO $guard$
DECLARE before_total integer; after_total integer; key_rows integer;
BEGIN
  SELECT count(*) INTO before_total FROM public.permissions;
  SELECT count(*) INTO key_rows FROM public.permissions WHERE key = 'inventory.settings.manage';
  IF key_rows <> 0 THEN RAISE EXCEPTION 'inventory.settings.manage must be absent before apply, found %', key_rows; END IF;
  INSERT INTO public.permissions (key, resource, action, description, category)
  VALUES ('inventory.settings.manage', 'inventory', 'settings_manage', '在庫表の共有設定を管理', '在庫');
  SELECT count(*) INTO after_total FROM public.permissions;
  SELECT count(*) INTO key_rows FROM public.permissions WHERE key = 'inventory.settings.manage'
    AND resource = 'inventory' AND action = 'settings_manage' AND description = '在庫表の共有設定を管理' AND category = '在庫';
  IF after_total <> before_total + 1 THEN RAISE EXCEPTION 'permission total did not increase by one (% -> %)', before_total, after_total; END IF;
  IF key_rows <> 1 THEN RAISE EXCEPTION 'exact new permission row must be one, found %', key_rows; END IF;
END $guard$;
SELECT key, resource, action, description, category FROM public.permissions WHERE key = 'inventory.settings.manage';
ROLLBACK;
SELECT 'DRYRUN_OK';
