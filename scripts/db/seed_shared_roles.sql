-- role-shared-master: 全社共通のロール・標準の権限・使える会社の、標準の値の元（ADR-1104・ADR-1007）
--
-- * 標準の値の元はこのファイルだけ（backend/app/services/tenant.py の DEFAULT_ROLES と同じ値）。
-- * 最初の1回だけ効く。共通のロールが1件でもあれば何もしない（画面で直した標準を上書きしないため）。
-- * 更新の自動の流れ（scripts/run_all_migrations.sh・.github/workflows/deploy.yml）から呼ばない。
--
-- 全部を1つの DO にまとめる（プログラムからも1回の実行で流せるようにするため）。

DO $$
DECLARE
    prev_operator TEXT := COALESCE(current_setting('app.is_operator', true), '');
    defs JSONB := $defs$[
        {"code": "owner", "name": "オーナー", "color": "#6366f1", "priority": 1000, "is_system": true,
         "system_key": "owner", "permissions": "ALL",
         "description": "テナントの全権限を持つシステムロール"},
        {"code": "admin", "name": "システム管理者", "color": "#a855f7", "priority": 900, "is_system": true,
         "system_key": "admin", "permissions": "ALL_EXCEPT_SYSTEM_MANAGE",
         "description": "システム設定以外の全機能を管理する管理者"},
        {"code": "manager", "name": "マネージャー", "color": "#3b82f6", "priority": 500, "is_system": false,
         "system_key": "manager",
         "permissions": [
             "dashboard.view", "reports.view", "reports.export",
             "customers.view", "customers.update",
             "leads.view", "leads.create", "leads.update", "leads.delete", "leads.convert",
             "leads.discord_invite", "leads.discord_resync", "leads.discord_remove_channel", "leads.discord_kick", "leads.discord_ban",
             "deals.view", "deals.update",
             "orders.view", "orders.confirm_purchase", "orders.view_cost",
             "teams.view", "teams.manage_members",
             "products.view",
             "quotes.view", "quotes.update", "quotes.approve",
             "invoices.view", "invoices.update",
             "shipping.view", "shipping.calculate",
             "suppliers.view",
             "purchase_orders.view", "purchase_orders.create", "purchase_orders.update", "purchase_orders.receive",
             "notifications.view",
             "staff_reports.view_own", "staff_reports.view_team", "staff_reports.create", "staff_reports.review",
             "archive.view",
             "goals.view", "goals.edit"
         ],
         "description": "チーム単位でリードや案件を統括するマネージャー"},
        {"code": "sales", "name": "営業", "color": "#22c55e", "priority": 300, "is_system": false,
         "system_key": null,
         "permissions": [
             "dashboard.view", "reports.view",
             "customers.view", "customers.create", "customers.update",
             "leads.view", "leads.create", "leads.update", "leads.convert",
             "leads.discord_invite", "leads.discord_resync",
             "deals.view", "deals.create", "deals.update",
             "orders.view", "orders.create", "orders.update",
             "products.view",
             "quotes.view", "quotes.create", "quotes.update",
             "invoices.view", "invoices.create",
             "shipping.view", "shipping.calculate",
             "suppliers.view",
             "purchase_orders.view", "purchase_orders.create",
             "staff_reports.view_own", "staff_reports.create",
             "goals.view"
         ],
         "description": "顧客獲得から受注までを担当する営業担当者"},
        {"code": "cs", "name": "CS", "color": "#f97316", "priority": 300, "is_system": false,
         "system_key": null,
         "permissions": [
             "dashboard.view", "reports.view",
             "customers.view", "customers.update",
             "leads.view",
             "deals.view",
             "orders.view",
             "teams.view",
             "products.view",
             "quotes.view",
             "invoices.view",
             "shipping.view",
             "staff_reports.view_own", "staff_reports.create",
             "goals.view"
         ],
         "description": "顧客からの問い合わせ対応を担当するカスタマーサポート"},
        {"code": "purchasing", "name": "仕入れ", "color": "#06b6d4", "priority": 450, "is_system": false,
         "system_key": null,
         "permissions": [
             "dashboard.view", "reports.view",
             "orders.view", "orders.confirm_purchase", "orders.view_cost",
             "products.view",
             "suppliers.view", "suppliers.create", "suppliers.update",
             "purchase_orders.view", "purchase_orders.create",
             "purchase_orders.update", "purchase_orders.receive",
             "staff_reports.view_own", "staff_reports.create",
             "goals.view"
         ],
         "description": "仕入先管理と発注業務を担当する仕入れ担当者"},
        {"code": "shipping", "name": "発送", "color": "#84cc16", "priority": 350, "is_system": false,
         "system_key": null,
         "permissions": [
             "dashboard.view", "reports.view",
             "products.view",
             "orders.view", "orders.update",
             "shipping.view", "shipping.calculate", "shipping.manage",
             "staff_reports.view_own", "staff_reports.create",
             "goals.view"
         ],
         "description": "受注後の梱包・出荷・配送を担当する発送担当者"}
    ]$defs$::JSONB;
    def JSONB;
    new_role_id INTEGER;
    admin_role_id INTEGER;
    wanted TEXT[];
    missing TEXT;
    added INTEGER;
    role_count INTEGER := 0;
    permission_count INTEGER := 0;
    allowed_count INTEGER := 0;
BEGIN
    IF EXISTS (SELECT 1 FROM public.roles WHERE tenant_id IS NULL) THEN
        RAISE NOTICE '共通のロールが既にあるため、何もしません';
        RETURN;
    END IF;

    PERFORM set_config('app.is_operator', 'true', true);

    -- 一覧の鍵が public.permissions に無い時は、無い鍵を全部出し、ある分だけを入れる
    SELECT string_agg(DISTINCT k.key, ', ' ORDER BY k.key) INTO missing
    FROM jsonb_array_elements(defs) AS d
    CROSS JOIN LATERAL jsonb_array_elements_text(
        CASE WHEN jsonb_typeof(d -> 'permissions') = 'array' THEN d -> 'permissions' ELSE '[]'::JSONB END
    ) AS k(key)
    WHERE NOT EXISTS (SELECT 1 FROM public.permissions p WHERE p.key = k.key);
    IF missing IS NOT NULL THEN
        RAISE WARNING 'public.permissions に無い権限の鍵: %', missing;
    END IF;

    FOR def IN SELECT * FROM jsonb_array_elements(defs) LOOP
        INSERT INTO public.roles (tenant_id, code, name, color, priority, description, is_system, system_key)
        VALUES (
            NULL, def ->> 'code', def ->> 'name', def ->> 'color', (def ->> 'priority')::INTEGER,
            def ->> 'description', (def ->> 'is_system')::BOOLEAN, def ->> 'system_key'
        )
        RETURNING id INTO new_role_id;
        role_count := role_count + 1;
        IF def ->> 'code' = 'admin' THEN
            admin_role_id := new_role_id;
        END IF;

        IF def -> 'permissions' = '"ALL"'::JSONB THEN
            INSERT INTO public.role_permissions (role_id, tenant_id, permission_id)
            SELECT new_role_id, NULL, p.id FROM public.permissions p;
        ELSIF def -> 'permissions' = '"ALL_EXCEPT_SYSTEM_MANAGE"'::JSONB THEN
            INSERT INTO public.role_permissions (role_id, tenant_id, permission_id)
            SELECT new_role_id, NULL, p.id FROM public.permissions p WHERE p.key <> 'system.manage';
        ELSE
            wanted := ARRAY(SELECT jsonb_array_elements_text(def -> 'permissions'));
            INSERT INTO public.role_permissions (role_id, tenant_id, permission_id)
            SELECT new_role_id, NULL, p.id FROM public.permissions p WHERE p.key = ANY(wanted);
        END IF;
        GET DIAGNOSTICS added = ROW_COUNT;
        permission_count := permission_count + added;
    END LOOP;

    -- システム管理者を使える会社は、会社1と会社4だけ
    INSERT INTO public.role_allowed_tenants (role_id, tenant_id)
    SELECT admin_role_id, t.id FROM public.tenants t WHERE t.id IN (1, 4);
    GET DIAGNOSTICS allowed_count = ROW_COUNT;

    PERFORM set_config('app.is_operator', prev_operator, true);

    RAISE NOTICE '入れた数: ロール % 件・権限 % 件・使える会社 % 件', role_count, permission_count, allowed_count;
END $$;
