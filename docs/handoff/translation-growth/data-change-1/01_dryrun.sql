-- 権限の一覧に translation.terms.manage を1行足す DRY-RUN。01_apply.sql と同じ中身。件数を表示してから必ず ROLLBACK。
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL app.is_operator = 'true';

INSERT INTO public.permissions (key, resource, action, description, category) VALUES
    ('translation.terms.manage', 'translation', 'terms_manage', '翻訳の用語を認める・直す・外す・全社共通に提案する', 'メッセージ')
ON CONFLICT (key) DO NOTHING;

-- 件数ガード: 違えば RAISE EXCEPTION（ON_ERROR_STOP で止まり、先へ進まない）
DO $guard$
DECLARE
    n_total integer;
    n_new   integer;
BEGIN
    SELECT count(*) INTO n_total FROM public.permissions;
    SELECT count(*) INTO n_new FROM public.permissions WHERE resource = 'translation';
    IF n_new <> 1 THEN RAISE EXCEPTION 'new keys must be 1 but was %', n_new; END IF;
    IF n_total <> 139 THEN RAISE EXCEPTION 'total must be 139 but was %', n_total; END IF;
END
$guard$;

SELECT key, resource, action, category, description FROM public.permissions
 WHERE resource = 'translation' ORDER BY key;
ROLLBACK;
SELECT 'DRYRUN_OK';
