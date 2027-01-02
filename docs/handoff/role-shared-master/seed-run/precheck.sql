-- 標準の値の投入 precheck（読み取りだけ）。前提が違えばゼロ除算で止まる。
SELECT set_config('app.is_operator', 'true', false);
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.roles)=0
  AND (SELECT count(*) FROM public.role_permissions)=0
  AND (SELECT count(*) FROM public.role_allowed_tenants)=0
  AND (SELECT count(*) FROM public.role_permission_customizations)=0
  AND (SELECT count(*) FROM public.user_roles)=0
  AND (SELECT count(*) FROM public.role_discord_links)=0 THEN 1 ELSE 0 END) AS six_tables_must_be_empty;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.tenants WHERE id IN (1,4))=2 THEN 1 ELSE 0 END) AS tenants_1_and_4_must_exist;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.permissions WHERE key='system.manage')=1 THEN 1 ELSE 0 END) AS system_manage_must_exist;
SELECT count(*) AS permissions_n, 2*count(*)+115 AS expected_role_permissions FROM public.permissions;
