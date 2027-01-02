-- 便2の写し（1回だけ）。会社の区画の古い3表から、全社1か所の表へ写す。古い表は読むだけで変えない。
-- 途中で1つでも前提が違えば例外で止まり、何も書かない。この後ろに compare.sql が続く（run.sh がつなぐ）。
BEGIN ISOLATION LEVEL REPEATABLE READ;
SET LOCAL lock_timeout = '5s';
DO $$
DECLARE t record; n int;
BEGIN
  PERFORM set_config('app.is_operator', 'true', true);
  IF EXISTS (SELECT 1 FROM public.user_roles) OR EXISTS (SELECT 1 FROM public.roles WHERE tenant_id IS NOT NULL)
     OR EXISTS (SELECT 1 FROM public.role_discord_links) OR EXISTS (SELECT 1 FROM public.role_permission_customizations) THEN
    RAISE EXCEPTION '写しは1回だけ: 新しい表に会社の行が既にある';
  END IF;
  IF (SELECT count(*) FROM public.roles WHERE tenant_id IS NULL) <> 7 THEN
    RAISE EXCEPTION '共通ロールが7件でない';
  END IF;
  FOR t IN SELECT id, 'tenant_' || lpad(id::text, 3, '0') AS s FROM public.tenants
            WHERE to_regclass('tenant_' || lpad(id::text, 3, '0') || '.user_roles') IS NOT NULL ORDER BY id LOOP
    PERFORM set_config('app.tenant_id', t.id::text, true);
    EXECUTE format('SELECT count(*) FROM %I.roles o JOIN public.roles r ON r.tenant_id IS NULL
                    AND (r.name = o.name OR r.system_key = o.system_key)
                    WHERE r.name <> o.name OR r.system_key IS DISTINCT FROM o.system_key', t.s) INTO n;
    IF n > 0 THEN RAISE EXCEPTION '会社%: 名前と目印の組が共通ロールと合わない行が%件', t.id, n; END IF;
    -- 会社だけのロール（共通に同じ名前が無い物）
    EXECUTE format('INSERT INTO public.roles (tenant_id, name, color, priority, description, is_system, system_key, created_at, updated_at)
                    SELECT $1, o.name, o.color, o.priority, o.description, COALESCE(o.is_system, FALSE), o.system_key,
                           COALESCE(o.created_at, now()), COALESCE(o.updated_at, now())
                      FROM %I.roles o
                     WHERE NOT EXISTS (SELECT 1 FROM public.roles r WHERE r.tenant_id IS NULL AND r.name = o.name)
                     ORDER BY o.id', t.s) USING t.id;
    EXECUTE format('INSERT INTO public.role_permissions (role_id, tenant_id, permission_id)
                    SELECT r.id, $1, rp.permission_id FROM %I.role_permissions rp JOIN %I.roles o ON o.id = rp.role_id
                      JOIN public.roles r ON r.tenant_id = $1 AND r.name = o.name', t.s, t.s) USING t.id;
    EXECUTE format('INSERT INTO public.user_roles (tenant_id, user_id, role_id, assigned_at, assigned_by)
                    SELECT $1, ur.user_id, r.id, ur.assigned_at, ur.assigned_by FROM %I.user_roles ur JOIN %I.roles o ON o.id = ur.role_id
                      JOIN public.roles r ON (r.tenant_id IS NULL OR r.tenant_id = $1) AND r.name = o.name
                     ORDER BY ur.id', t.s, t.s) USING t.id;
    EXECUTE format('INSERT INTO public.role_discord_links (tenant_id, role_id, discord_role_id)
                    SELECT $1, r.id, o.discord_role_id FROM %I.roles o
                      JOIN public.roles r ON (r.tenant_id IS NULL OR r.tenant_id = $1) AND r.name = o.name
                     WHERE o.discord_role_id IS NOT NULL', t.s) USING t.id;
  END LOOP;
END $$;
