-- 便2b の「権限の決まり方」の1つの文
SELECT DISTINCT p.key
FROM public.user_roles ur
JOIN public.roles r ON r.id = ur.role_id AND (r.tenant_id IS NULL OR r.tenant_id = ur.tenant_id)
JOIN public.role_permissions rp ON rp.role_id = r.id
 AND rp.tenant_id IS NOT DISTINCT FROM (
   CASE WHEN r.tenant_id IS NOT NULL
          OR EXISTS (SELECT 1 FROM public.role_permission_customizations c
                     WHERE c.tenant_id = ur.tenant_id AND c.role_id = r.id)
        THEN ur.tenant_id END)
JOIN public.permissions p ON p.id = rp.permission_id
WHERE ur.tenant_id = :tid AND ur.user_id = :uid
