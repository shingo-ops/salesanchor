-- 新旧を全件で比べる。永続の表には書かない（一時の表だけを作り、取引の最後に消える）。
-- 決めた違い（会社1と3の営業13件・CS 6件・廃止済みの menu. の権限）以外が1件でもあれば最後の行が止まる。
-- オーナーとシステム管理者の古い側は、アプリと同じ計算（全部／system.manage 以外の全部）を足して比べる
-- （backend/app/auth/system_roles.py compute_permission_keys。古い表の行は128と127のまま止まっていて、実際の権限より11件少ない）。
SELECT set_config('app.is_operator', 'true', true) AS operator_on;
CREATE TEMP TABLE cmp (side text, kind text, tid int, k1 text, k2 text) ON COMMIT DROP;
CREATE TEMP TABLE not_usable (tid int, role_name text) ON COMMIT DROP;
-- 増えると決めた権限（recon.md「本番5社の違い」の13件と6件を、会社1と3に）
CREATE TEMP TABLE allowed ON COMMIT DROP AS
  SELECT t.tid, v.role_name, v.key FROM (VALUES (1), (3)) t(tid) CROSS JOIN (
    SELECT '営業' AS role_name, unnest(ARRAY['invoices.create','invoices.view','products.view','purchase_orders.create','purchase_orders.view',
      'quotes.create','quotes.update','quotes.view','shipping.calculate','shipping.view','staff_reports.create','staff_reports.view_own','suppliers.view']) AS key
    UNION ALL
    SELECT 'CS', unnest(ARRAY['invoices.view','products.view','quotes.view','shipping.view','staff_reports.create','staff_reports.view_own'])) v;
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT id, 'tenant_' || lpad(id::text, 3, '0') AS s FROM public.tenants
            WHERE to_regclass('tenant_' || lpad(id::text, 3, '0') || '.user_roles') IS NOT NULL ORDER BY id LOOP
    PERFORM set_config('app.tenant_id', t.id::text, true);
    -- 使える会社を限るロール（システム管理者）が、その会社では使えない組
    EXECUTE format('INSERT INTO not_usable SELECT $1, o.name FROM %I.roles o JOIN public.roles r ON r.tenant_id IS NULL AND r.name = o.name
                    WHERE EXISTS (SELECT 1 FROM public.role_allowed_tenants a WHERE a.role_id = r.id)
                      AND NOT EXISTS (SELECT 1 FROM public.role_allowed_tenants a WHERE a.role_id = r.id AND a.tenant_id = $1)', t.s) USING t.id;
    -- 古い側
    EXECUTE format('INSERT INTO cmp SELECT ''old'', ''role'', $1, concat_ws(''/'', o.name, o.priority, COALESCE(o.is_system, FALSE), o.system_key), NULL FROM %I.roles o', t.s) USING t.id;
    EXECUTE format('INSERT INTO cmp SELECT ''old'', ''user_role'', $1, ur.user_id::text, o.name FROM %I.user_roles ur JOIN %I.roles o ON o.id = ur.role_id', t.s, t.s) USING t.id;
    EXECUTE format('INSERT INTO cmp SELECT ''old'', ''role_perm'', $1, o.name, p.key FROM %I.role_permissions rp JOIN %I.roles o ON o.id = rp.role_id
                    JOIN public.permissions p ON p.id = rp.permission_id
                    UNION SELECT ''old'', ''role_perm'', $1, o.name, p.key FROM %I.roles o JOIN public.permissions p
                      ON o.system_key = ''owner'' OR (o.system_key = ''admin'' AND p.key <> ''system.manage'')', t.s, t.s, t.s) USING t.id;
    EXECUTE format('INSERT INTO cmp SELECT ''old'', ''user_perm'', $1, ur.user_id::text, p.key FROM %I.user_roles ur JOIN %I.role_permissions rp ON rp.role_id = ur.role_id
                    JOIN public.permissions p ON p.id = rp.permission_id
                    UNION SELECT ''old'', ''user_perm'', $1, ur.user_id::text, p.key FROM %I.user_roles ur JOIN %I.roles o ON o.id = ur.role_id JOIN public.permissions p
                      ON o.system_key = ''owner'' OR (o.system_key = ''admin'' AND p.key <> ''system.manage'')', t.s, t.s, t.s, t.s) USING t.id;
    EXECUTE format('INSERT INTO cmp SELECT ''old'', ''discord'', $1, o.name, o.discord_role_id FROM %I.roles o WHERE o.discord_role_id IS NOT NULL', t.s) USING t.id;
    -- 新しい側
    INSERT INTO cmp SELECT 'new', 'role', t.id, concat_ws('/', r.name, r.priority, r.is_system, r.system_key), NULL
      FROM public.roles r WHERE r.tenant_id IS NULL OR r.tenant_id = t.id;
    INSERT INTO cmp SELECT 'new', 'user_role', t.id, ur.user_id::text, r.name
      FROM public.user_roles ur JOIN public.roles r ON r.id = ur.role_id WHERE ur.tenant_id = t.id;
    INSERT INTO cmp SELECT 'new', 'role_perm', t.id, r.name, p.key
      FROM public.roles r JOIN public.role_permissions rp ON rp.role_id = r.id AND rp.tenant_id IS NOT DISTINCT FROM
           (CASE WHEN r.tenant_id IS NOT NULL OR EXISTS (SELECT 1 FROM public.role_permission_customizations c WHERE c.tenant_id = t.id AND c.role_id = r.id) THEN t.id END)
      JOIN public.permissions p ON p.id = rp.permission_id WHERE r.tenant_id IS NULL OR r.tenant_id = t.id;
    INSERT INTO cmp SELECT DISTINCT 'new', 'user_perm', t.id, ur.user_id::text, p.key
      FROM public.user_roles ur JOIN public.roles r ON r.id = ur.role_id AND (r.tenant_id IS NULL OR r.tenant_id = ur.tenant_id)
      JOIN public.role_permissions rp ON rp.role_id = r.id AND rp.tenant_id IS NOT DISTINCT FROM
           (CASE WHEN r.tenant_id IS NOT NULL OR EXISTS (SELECT 1 FROM public.role_permission_customizations c WHERE c.tenant_id = ur.tenant_id AND c.role_id = r.id) THEN ur.tenant_id END)
      JOIN public.permissions p ON p.id = rp.permission_id WHERE ur.tenant_id = t.id;
    INSERT INTO cmp SELECT 'new', 'discord', t.id, r.name, l.discord_role_id
      FROM public.role_discord_links l JOIN public.roles r ON r.id = l.role_id WHERE l.tenant_id = t.id;
  END LOOP;
END $$;
CREATE TEMP TABLE diff ON COMMIT DROP AS
  SELECT 'only_old' AS side, a.* FROM (SELECT kind, tid, k1, k2 FROM cmp WHERE side = 'old' EXCEPT ALL SELECT kind, tid, k1, k2 FROM cmp WHERE side = 'new') a
  UNION ALL
  SELECT 'only_new', b.* FROM (SELECT kind, tid, k1, k2 FROM cmp WHERE side = 'new' EXCEPT ALL SELECT kind, tid, k1, k2 FROM cmp WHERE side = 'old') b;
\echo '== 件数（会社ごと・種類ごと）'
SELECT kind, tid, count(*) FILTER (WHERE side = 'old') AS old_n, count(*) FILTER (WHERE side = 'new') AS new_n FROM cmp GROUP BY 1, 2 ORDER BY 1, 2;
\echo '== その会社では使えない共通ロール（想定: 会社3・5・6 のシステム管理者、付いている人は0）'
SELECT n.tid, n.role_name, (SELECT count(*) FROM cmp c WHERE c.side = 'old' AND c.kind = 'user_role' AND c.tid = n.tid AND c.k2 = n.role_name) AS assigned_old FROM not_usable n ORDER BY 1;
\echo '== 違いのまとめ'
SELECT kind, tid, side, k1 AS role_or_user, COALESCE(k2 LIKE 'menu.%', FALSE) AS is_menu, count(*) FROM diff GROUP BY 1, 2, 3, 4, 5 ORDER BY 1, 2, 3, 4, 5;
\echo '== 決めた違いの外（0件のはず）'
CREATE TEMP TABLE bad ON COMMIT DROP AS
  SELECT d.* FROM diff d
   WHERE NOT (d.kind IN ('role_perm', 'user_perm') AND d.k2 LIKE 'menu.%')
     AND NOT (d.side = 'only_new' AND d.kind = 'role_perm' AND EXISTS (SELECT 1 FROM allowed w WHERE w.tid = d.tid AND w.role_name = d.k1 AND w.key = d.k2))
     AND NOT (d.side = 'only_new' AND d.kind = 'user_perm' AND EXISTS (SELECT 1 FROM allowed w JOIN cmp c ON c.side = 'new' AND c.kind = 'user_role' AND c.tid = w.tid AND c.k2 = w.role_name
                WHERE w.tid = d.tid AND w.key = d.k2 AND c.k1 = d.k1))
     AND NOT (d.kind = 'role_perm' AND EXISTS (SELECT 1 FROM not_usable n WHERE n.tid = d.tid AND n.role_name = d.k1));
SELECT * FROM bad ORDER BY kind, tid, k1, k2 LIMIT 100;
\echo '== 増えると決めた権限（会社1と3に 営業13・CS 6 のはず）'
CREATE TEMP TABLE added ON COMMIT DROP AS
  SELECT d.tid, d.k1 AS role_name, count(*) AS n FROM diff d JOIN allowed w ON w.tid = d.tid AND w.role_name = d.k1 AND w.key = d.k2
   WHERE d.side = 'only_new' AND d.kind = 'role_perm' GROUP BY 1, 2;
SELECT * FROM added ORDER BY 1, 2;
SELECT 1 / (CASE WHEN (SELECT count(*) FROM bad) = 0
                  AND (SELECT count(*) FROM added WHERE (role_name = '営業' AND n = 13) OR (role_name = 'CS' AND n = 6)) = 4
                 THEN 1 ELSE 0 END) AS no_unexpected_difference;
