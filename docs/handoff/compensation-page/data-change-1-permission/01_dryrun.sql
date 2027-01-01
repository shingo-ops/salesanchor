\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';
LOCK TABLE public.permissions IN SHARE ROW EXCLUSIVE MODE;

DO $guard$
DECLARE before_total integer; after_total integer; key_rows integer;
BEGIN
  SELECT count(*) INTO before_total FROM public.permissions;
  SELECT count(*) INTO key_rows FROM public.permissions WHERE key = 'compensation.manage';
  IF key_rows <> 0 THEN RAISE EXCEPTION 'compensation.manage must be absent before apply, found %', key_rows; END IF;
  INSERT INTO public.permissions (key, resource, action, description, category)
  VALUES ('compensation.manage', 'compensation', 'manage', '報酬の設定・全員分の表示・支払い状況の変更', '報酬');
  SELECT count(*) INTO after_total FROM public.permissions;
  SELECT count(*) INTO key_rows FROM public.permissions WHERE key = 'compensation.manage'
    AND resource = 'compensation' AND action = 'manage' AND description = '報酬の設定・全員分の表示・支払い状況の変更' AND category = '報酬';
  IF after_total <> before_total + 1 THEN RAISE EXCEPTION 'permission total did not increase by one (% -> %)', before_total, after_total; END IF;
  IF key_rows <> 1 THEN RAISE EXCEPTION 'exact new permission row must be one, found %', key_rows; END IF;
END $guard$;
SELECT key, resource, action, description, category FROM public.permissions WHERE key = 'compensation.manage';
ROLLBACK;
SELECT 'DRYRUN_OK';
