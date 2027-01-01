-- role-shared-master 便1: ロールを全社1か所に置く表を6つ作る（作るだけ。行は入れない。ADR-1104・ADR-1007）
-- 設計: docs/handoff/role-shared-master/design.md。手順書: docs/handoff/role-shared-master/card-1-tables.md §3
-- RLS: 6 表とも ENABLE と FORCE。tenant_id が空の行は全社共通（書けるのは運営の印がある時だけ）。番号の行は自社だけ
-- 冪等: 表と索引は IF NOT EXISTS。決まりは表を作る文の中に書く。方針と引き金は DROP ... IF EXISTS の後に作る

BEGIN;

-- 番号は 100001 から。会社の区画の古いロールの番号と重ならないようにする
CREATE SEQUENCE IF NOT EXISTS public.roles_shared_id_seq AS INTEGER START WITH 100001;

CREATE TABLE IF NOT EXISTS public.roles (
    id          INTEGER PRIMARY KEY DEFAULT nextval('public.roles_shared_id_seq'),
    tenant_id   INTEGER REFERENCES public.tenants(id) ON DELETE CASCADE,
    code        VARCHAR(30),
    name        VARCHAR(100) NOT NULL,
    color       VARCHAR(7) DEFAULT '#6c757d',
    priority    INTEGER NOT NULL DEFAULT 0,
    description VARCHAR(500),
    is_system   BOOLEAN NOT NULL DEFAULT FALSE,
    system_key  TEXT,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_roles_code_shared_only CHECK ((tenant_id IS NULL) = (code IS NOT NULL)),
    CONSTRAINT uq_roles_tenant_name UNIQUE NULLS NOT DISTINCT (tenant_id, name)
);
ALTER SEQUENCE public.roles_shared_id_seq OWNED BY public.roles.id;
CREATE UNIQUE INDEX IF NOT EXISTS uq_roles_code ON public.roles (code) WHERE code IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_roles_tenant_system_key
    ON public.roles (tenant_id, system_key) NULLS NOT DISTINCT WHERE system_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.role_allowed_tenants (
    role_id   INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    tenant_id INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, tenant_id)
);

CREATE TABLE IF NOT EXISTS public.role_permissions (
    id            SERIAL PRIMARY KEY,
    role_id       INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    tenant_id     INTEGER REFERENCES public.tenants(id) ON DELETE CASCADE,
    permission_id INTEGER NOT NULL REFERENCES public.permissions(id) ON DELETE CASCADE,
    CONSTRAINT uq_role_permissions UNIQUE NULLS NOT DISTINCT (role_id, tenant_id, permission_id)
);

CREATE TABLE IF NOT EXISTS public.role_permission_customizations (
    tenant_id  INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    role_id    INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    updated_by INTEGER,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, role_id)
);

CREATE TABLE IF NOT EXISTS public.user_roles (
    id          SERIAL PRIMARY KEY,
    tenant_id   INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL,
    role_id     INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    assigned_at TIMESTAMPTZ DEFAULT now(),
    assigned_by INTEGER,
    CONSTRAINT uq_user_roles_tenant_user_role UNIQUE (tenant_id, user_id, role_id)
);
CREATE INDEX IF NOT EXISTS ix_user_roles_role_id ON public.user_roles (role_id);

CREATE TABLE IF NOT EXISTS public.role_discord_links (
    tenant_id       INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    role_id         INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    discord_role_id TEXT NOT NULL,
    PRIMARY KEY (tenant_id, role_id),
    CONSTRAINT uq_role_discord_links_tenant_discord_role UNIQUE (tenant_id, discord_role_id)
);

-- 列の説明
COMMENT ON TABLE public.roles IS 'ロール。tenant_id が空の行は全社共通、番号の行はその会社だけ（ADR-1104）';
COMMENT ON COLUMN public.roles.id IS '番号（100001 から）';
COMMENT ON COLUMN public.roles.tenant_id IS '会社の番号（public.tenants.id）。空は全社共通';
COMMENT ON COLUMN public.roles.code IS '共通ロールの記号（owner・admin など）。共通だけが持ち、変えない';
COMMENT ON COLUMN public.roles.name IS 'ロールの名前';
COMMENT ON COLUMN public.roles.color IS '画面の色';
COMMENT ON COLUMN public.roles.priority IS '順位（大きいほど上）';
COMMENT ON COLUMN public.roles.description IS '説明';
COMMENT ON COLUMN public.roles.is_system IS 'システムのロールか';
COMMENT ON COLUMN public.roles.system_key IS '計算で使う目印（オーナー・システム管理者・マネージャー）';
COMMENT ON COLUMN public.roles.is_active IS '使っているか';
COMMENT ON COLUMN public.roles.created_at IS '作った時刻';
COMMENT ON COLUMN public.roles.updated_at IS '直した時刻';
COMMENT ON TABLE public.role_allowed_tenants IS '使える会社を限るロールの一覧。行があるロールはその会社だけが使える';
COMMENT ON COLUMN public.role_allowed_tenants.role_id IS 'ロールの番号（public.roles.id）';
COMMENT ON COLUMN public.role_allowed_tenants.tenant_id IS '使える会社の番号（public.tenants.id）';
COMMENT ON TABLE public.role_permissions IS 'ロールの権限。tenant_id が空の行は標準、番号の行はその会社の分';
COMMENT ON COLUMN public.role_permissions.id IS '番号';
COMMENT ON COLUMN public.role_permissions.role_id IS 'ロールの番号（public.roles.id）';
COMMENT ON COLUMN public.role_permissions.tenant_id IS '会社の番号（public.tenants.id）。空は標準';
COMMENT ON COLUMN public.role_permissions.permission_id IS '権限の番号（public.permissions.id）';
COMMENT ON TABLE public.role_permission_customizations IS 'この会社はこのロールの権限を自社で決めている、という印';
COMMENT ON COLUMN public.role_permission_customizations.tenant_id IS '会社の番号（public.tenants.id）';
COMMENT ON COLUMN public.role_permission_customizations.role_id IS 'ロールの番号（public.roles.id）';
COMMENT ON COLUMN public.role_permission_customizations.updated_by IS '直した人の番号';
COMMENT ON COLUMN public.role_permission_customizations.updated_at IS '直した時刻';
COMMENT ON TABLE public.user_roles IS '人とロールの割当';
COMMENT ON COLUMN public.user_roles.id IS '番号';
COMMENT ON COLUMN public.user_roles.tenant_id IS '会社の番号（public.tenants.id）';
COMMENT ON COLUMN public.user_roles.user_id IS '人の番号';
COMMENT ON COLUMN public.user_roles.role_id IS 'ロールの番号（public.roles.id）';
COMMENT ON COLUMN public.user_roles.assigned_at IS '付けた時刻';
COMMENT ON COLUMN public.user_roles.assigned_by IS '付けた人の番号';
COMMENT ON TABLE public.role_discord_links IS '共通ロールを会社ごとの Discord のロールにつなぐ';
COMMENT ON COLUMN public.role_discord_links.tenant_id IS '会社の番号（public.tenants.id）';
COMMENT ON COLUMN public.role_discord_links.role_id IS 'ロールの番号（public.roles.id）';
COMMENT ON COLUMN public.role_discord_links.discord_role_id IS 'Discord のロールの番号';

-- 行の見え方: roles（空の行は全員が読め、運営だけが書く。番号の行は自社だけ）
ALTER TABLE public.roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.roles FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS roles_select ON public.roles;
CREATE POLICY roles_select ON public.roles FOR SELECT
    USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS roles_insert ON public.roles;
CREATE POLICY roles_insert ON public.roles FOR INSERT
    WITH CHECK (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                     ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END);

DROP POLICY IF EXISTS roles_update ON public.roles;
CREATE POLICY roles_update ON public.roles FOR UPDATE
    USING (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END)
    WITH CHECK (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                     ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END);

DROP POLICY IF EXISTS roles_delete ON public.roles;
CREATE POLICY roles_delete ON public.roles FOR DELETE
    USING (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END);

-- 行の見え方: role_permissions（roles と同じ）
ALTER TABLE public.role_permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.role_permissions FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS role_permissions_select ON public.role_permissions;
CREATE POLICY role_permissions_select ON public.role_permissions FOR SELECT
    USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_permissions_insert ON public.role_permissions;
CREATE POLICY role_permissions_insert ON public.role_permissions FOR INSERT
    WITH CHECK (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                     ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END);

DROP POLICY IF EXISTS role_permissions_update ON public.role_permissions;
CREATE POLICY role_permissions_update ON public.role_permissions FOR UPDATE
    USING (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END)
    WITH CHECK (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                     ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END);

DROP POLICY IF EXISTS role_permissions_delete ON public.role_permissions;
CREATE POLICY role_permissions_delete ON public.role_permissions FOR DELETE
    USING (CASE WHEN tenant_id IS NULL THEN current_setting('app.is_operator', true) = 'true'
                ELSE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER END);

-- 行の見え方: role_permission_customizations（自社だけ）
ALTER TABLE public.role_permission_customizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.role_permission_customizations FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS role_permission_customizations_select ON public.role_permission_customizations;
CREATE POLICY role_permission_customizations_select ON public.role_permission_customizations FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_permission_customizations_insert ON public.role_permission_customizations;
CREATE POLICY role_permission_customizations_insert ON public.role_permission_customizations FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_permission_customizations_update ON public.role_permission_customizations;
CREATE POLICY role_permission_customizations_update ON public.role_permission_customizations FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_permission_customizations_delete ON public.role_permission_customizations;
CREATE POLICY role_permission_customizations_delete ON public.role_permission_customizations FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

-- 行の見え方: user_roles（自社だけ）
ALTER TABLE public.user_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_roles FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS user_roles_select ON public.user_roles;
CREATE POLICY user_roles_select ON public.user_roles FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS user_roles_insert ON public.user_roles;
CREATE POLICY user_roles_insert ON public.user_roles FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS user_roles_update ON public.user_roles;
CREATE POLICY user_roles_update ON public.user_roles FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS user_roles_delete ON public.user_roles;
CREATE POLICY user_roles_delete ON public.user_roles FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

-- 行の見え方: role_discord_links（自社だけ）
ALTER TABLE public.role_discord_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.role_discord_links FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS role_discord_links_select ON public.role_discord_links;
CREATE POLICY role_discord_links_select ON public.role_discord_links FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_discord_links_insert ON public.role_discord_links;
CREATE POLICY role_discord_links_insert ON public.role_discord_links FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_discord_links_update ON public.role_discord_links;
CREATE POLICY role_discord_links_update ON public.role_discord_links FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

DROP POLICY IF EXISTS role_discord_links_delete ON public.role_discord_links;
CREATE POLICY role_discord_links_delete ON public.role_discord_links FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER);

-- 行の見え方: role_allowed_tenants（全員が読め、運営だけが書く）
ALTER TABLE public.role_allowed_tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.role_allowed_tenants FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS role_allowed_tenants_select ON public.role_allowed_tenants;
CREATE POLICY role_allowed_tenants_select ON public.role_allowed_tenants FOR SELECT
    USING (true);

DROP POLICY IF EXISTS role_allowed_tenants_insert ON public.role_allowed_tenants;
CREATE POLICY role_allowed_tenants_insert ON public.role_allowed_tenants FOR INSERT
    WITH CHECK (current_setting('app.is_operator', true) = 'true');

DROP POLICY IF EXISTS role_allowed_tenants_update ON public.role_allowed_tenants;
CREATE POLICY role_allowed_tenants_update ON public.role_allowed_tenants FOR UPDATE
    USING (current_setting('app.is_operator', true) = 'true')
    WITH CHECK (current_setting('app.is_operator', true) = 'true');

DROP POLICY IF EXISTS role_allowed_tenants_delete ON public.role_allowed_tenants;
CREATE POLICY role_allowed_tenants_delete ON public.role_allowed_tenants FOR DELETE
    USING (current_setting('app.is_operator', true) = 'true');

-- 外部キーは表の守りを通らない。その会社で使えるロールかは、この引き金で止める
CREATE OR REPLACE FUNCTION public.assert_role_usable_by_tenant() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
  IF NEW.tenant_id IS NULL THEN
    IF NOT EXISTS (SELECT 1 FROM public.roles r WHERE r.id = NEW.role_id AND r.tenant_id IS NULL) THEN
      RAISE EXCEPTION 'role_not_shared' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.roles r
    WHERE r.id = NEW.role_id AND (r.tenant_id IS NULL OR r.tenant_id = NEW.tenant_id)
      AND (NOT EXISTS (SELECT 1 FROM public.role_allowed_tenants a WHERE a.role_id = r.id)
           OR EXISTS (SELECT 1 FROM public.role_allowed_tenants a WHERE a.role_id = r.id AND a.tenant_id = NEW.tenant_id))
  ) THEN
    RAISE EXCEPTION 'role_not_usable_by_tenant' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_role_usable ON public.role_permissions;
CREATE TRIGGER trg_role_usable BEFORE INSERT OR UPDATE ON public.role_permissions
    FOR EACH ROW EXECUTE FUNCTION public.assert_role_usable_by_tenant();
DROP TRIGGER IF EXISTS trg_role_usable ON public.role_permission_customizations;
CREATE TRIGGER trg_role_usable BEFORE INSERT OR UPDATE ON public.role_permission_customizations
    FOR EACH ROW EXECUTE FUNCTION public.assert_role_usable_by_tenant();
DROP TRIGGER IF EXISTS trg_role_usable ON public.user_roles;
CREATE TRIGGER trg_role_usable BEFORE INSERT OR UPDATE ON public.user_roles
    FOR EACH ROW EXECUTE FUNCTION public.assert_role_usable_by_tenant();
DROP TRIGGER IF EXISTS trg_role_usable ON public.role_discord_links;
CREATE TRIGGER trg_role_usable BEFORE INSERT OR UPDATE ON public.role_discord_links
    FOR EACH ROW EXECUTE FUNCTION public.assert_role_usable_by_tenant();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            public.roles, public.role_permissions, public.role_permission_customizations,
            public.user_roles, public.role_discord_links, public.role_allowed_tenants
            TO salesanchor_app;
        GRANT USAGE, SELECT ON SEQUENCE
            public.roles_shared_id_seq, public.role_permissions_id_seq, public.user_roles_id_seq
            TO salesanchor_app;
    END IF;
END $$;

COMMIT;
