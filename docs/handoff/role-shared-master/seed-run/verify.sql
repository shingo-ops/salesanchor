-- 投入の結果の確かめ（読み取りだけ）。数が違えばゼロ除算で止まる。
-- 権限の想定 = オーナー N + システム管理者 N-1 + マネージャー43 + 営業31 + CS15 + 仕入16 + 発送11 = 2N+115（N は権限の鍵の数）
SELECT set_config('app.is_operator', 'true', false);
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.roles WHERE tenant_id IS NULL)=7
  AND (SELECT count(*) FROM public.roles WHERE tenant_id IS NOT NULL)=0 THEN 1 ELSE 0 END) AS shared_roles_must_be_7;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.role_permissions WHERE tenant_id IS NULL)=(SELECT 2*count(*)+115 FROM public.permissions)
  AND (SELECT count(*) FROM public.role_permissions WHERE tenant_id IS NOT NULL)=0 THEN 1 ELSE 0 END) AS role_permissions_must_be_2n_plus_115;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.role_allowed_tenants a JOIN public.roles r ON r.id=a.role_id WHERE r.code='admin' AND a.tenant_id IN (1,4))=2
  AND (SELECT count(*) FROM public.role_allowed_tenants)=2 THEN 1 ELSE 0 END) AS admin_only_for_tenants_1_and_4;
SELECT r.id, r.code, r.name, r.priority, r.is_system, r.system_key, count(rp.permission_id) AS permissions_n
  FROM public.roles r LEFT JOIN public.role_permissions rp ON rp.role_id=r.id GROUP BY r.id ORDER BY r.priority DESC;
