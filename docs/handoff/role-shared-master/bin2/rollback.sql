-- 写しの戻し（切り替えの反映の前だけ使える）。新しい表だけで変わった行が1件でもあれば止まる。
-- 共通ロールと標準の権限は消さない。古い表には触らない。
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $$
DECLARE t record; n int;
BEGIN
  PERFORM set_config('app.is_operator', 'true', true);
  IF EXISTS (SELECT 1 FROM public.role_permission_customizations) THEN RAISE EXCEPTION '自社用の印がある。戻さない'; END IF;
  IF EXISTS (SELECT 1 FROM public.staff_join_invites WHERE role_id >= 100001) THEN RAISE EXCEPTION '新しい番号の招待がある。戻さない'; END IF;
  FOR t IN SELECT id, 'tenant_' || lpad(id::text, 3, '0') AS s FROM public.tenants
            WHERE to_regclass('tenant_' || lpad(id::text, 3, '0') || '.user_roles') IS NOT NULL ORDER BY id LOOP
    PERFORM set_config('app.tenant_id', t.id::text, true);
    EXECUTE format('SELECT (SELECT count(*) FROM public.user_roles ur JOIN public.roles r ON r.id = ur.role_id WHERE ur.tenant_id = $1
                      AND NOT EXISTS (SELECT 1 FROM %I.user_roles ou JOIN %I.roles o ON o.id = ou.role_id WHERE ou.user_id = ur.user_id AND o.name = r.name))
                    + (SELECT count(*) FROM public.roles r WHERE r.tenant_id = $1 AND NOT EXISTS (SELECT 1 FROM %I.roles o WHERE o.name = r.name))',
                   t.s, t.s, t.s) INTO n USING t.id;
    IF n > 0 THEN RAISE EXCEPTION '会社%: 新しい表だけの行が%件ある。戻さない', t.id, n; END IF;
    DELETE FROM public.role_discord_links WHERE tenant_id = t.id;
    DELETE FROM public.user_roles WHERE tenant_id = t.id;
    DELETE FROM public.role_permissions WHERE tenant_id = t.id;
    DELETE FROM public.roles WHERE tenant_id = t.id;
  END LOOP;
END $$;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM public.user_roles) = 0 AND (SELECT count(*) FROM public.roles WHERE tenant_id IS NOT NULL) = 0
  AND (SELECT count(*) FROM public.role_discord_links) = 0 AND (SELECT count(*) FROM public.roles WHERE tenant_id IS NULL) = 7 THEN 1 ELSE 0 END) AS copied_rows_must_be_gone;
COMMIT;
