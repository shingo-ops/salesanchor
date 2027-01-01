-- 戻しの本実行。1 行を消し、件数ガードが通ったときだけ COMMIT。各社の role_permissions は ON DELETE CASCADE で一緒に消える。
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';

-- 消した件数と残りの件数を確かめる。違えば RAISE EXCEPTION（ON_ERROR_STOP で止まり、COMMIT に進まない）
DO $guard$
DECLARE
    n_deleted integer;
    n_total   integer;
BEGIN
    DELETE FROM public.permissions
     WHERE key = 'translation.terms.manage';
    GET DIAGNOSTICS n_deleted = ROW_COUNT;
    SELECT count(*) INTO n_total FROM public.permissions;
    IF n_deleted <> 1 THEN RAISE EXCEPTION 'deleted rows must be 1 but was %', n_deleted; END IF;
    IF n_total <> 138 THEN RAISE EXCEPTION 'total must be 138 but was %', n_total; END IF;
END
$guard$;

SELECT 'COMMIT_NEXT';
COMMIT;
SELECT 'COMMIT_DONE';
