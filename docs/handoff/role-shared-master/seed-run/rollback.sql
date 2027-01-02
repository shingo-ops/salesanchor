-- 戻し（便2の写しを流す前だけ使える）。人の割当・会社のロール・自社用の印が1件でもあれば止まる。
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL app.is_operator = 'true';
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.user_roles)=0
  AND (SELECT count(*) FROM public.roles WHERE tenant_id IS NOT NULL)=0
  AND (SELECT count(*) FROM public.role_permission_customizations)=0
  AND (SELECT count(*) FROM public.role_discord_links)=0 THEN 1 ELSE 0 END) AS nothing_may_use_shared_roles;
DELETE FROM public.role_allowed_tenants WHERE role_id IN (SELECT id FROM public.roles WHERE tenant_id IS NULL);
DELETE FROM public.role_permissions WHERE tenant_id IS NULL;
DELETE FROM public.roles WHERE tenant_id IS NULL;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.roles)=0 AND (SELECT count(*) FROM public.role_permissions)=0 THEN 1 ELSE 0 END) AS must_be_empty;
COMMIT;
