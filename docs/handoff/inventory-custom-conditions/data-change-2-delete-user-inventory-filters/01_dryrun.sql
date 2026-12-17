\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';
LOCK TABLE public.user_inventory_filters IN SHARE ROW EXCLUSIVE MODE;

DO $guard$
DECLARE before_rows integer; after_rows integer; deleted_rows integer;
BEGIN
  SELECT count(*) INTO before_rows FROM public.user_inventory_filters;
  DELETE FROM public.user_inventory_filters;
  GET DIAGNOSTICS deleted_rows = ROW_COUNT;
  SELECT count(*) INTO after_rows FROM public.user_inventory_filters;
  IF deleted_rows <> before_rows THEN RAISE EXCEPTION 'deleted row count % does not equal starting row count %', deleted_rows, before_rows; END IF;
  IF after_rows <> 0 THEN RAISE EXCEPTION 'user_inventory_filters must be empty after delete, found %', after_rows; END IF;
END $guard$;
ROLLBACK;
SELECT 'DRYRUN_OK';
