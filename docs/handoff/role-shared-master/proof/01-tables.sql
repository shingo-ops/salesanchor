-- 便1 の移行の文の元（設計の確かめ用。migrations/ にはまだ置かない）。値は1行も入れない
BEGIN;
CREATE SEQUENCE IF NOT EXISTS public.roles_shared_id_seq AS INTEGER START WITH 100001;
CREATE TABLE IF NOT EXISTS public.roles (
    id          INTEGER PRIMARY KEY DEFAULT nextval('public.roles_shared_id_seq'),
    tenant_id   INTEGER REFERENCES public.tenants(id),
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
    CONSTRAINT roles_code_shared_only CHECK ((tenant_id IS NULL) = (code IS NOT NULL)),
    CONSTRAINT uq_roles_tenant_name UNIQUE NULLS NOT DISTINCT (tenant_id, name)
);
ALTER SEQUENCE public.roles_shared_id_seq OWNED BY public.roles.id;
CREATE UNIQUE INDEX IF NOT EXISTS uq_roles_code ON public.roles (code) WHERE code IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_roles_tenant_system_key
    ON public.roles (tenant_id, system_key) NULLS NOT DISTINCT WHERE system_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS public.role_allowed_tenants (
    role_id   INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    tenant_id INTEGER NOT NULL REFERENCES public.tenants(id),
    PRIMARY KEY (role_id, tenant_id)
);
CREATE TABLE IF NOT EXISTS public.role_permissions (
    id            SERIAL PRIMARY KEY,
    role_id       INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    tenant_id     INTEGER REFERENCES public.tenants(id),
    permission_id INTEGER NOT NULL REFERENCES public.permissions(id) ON DELETE CASCADE,
    CONSTRAINT uq_role_permissions UNIQUE NULLS NOT DISTINCT (role_id, tenant_id, permission_id)
);
CREATE TABLE IF NOT EXISTS public.role_permission_customizations (
    tenant_id  INTEGER NOT NULL REFERENCES public.tenants(id),
    role_id    INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    updated_by INTEGER,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, role_id)
);
CREATE TABLE IF NOT EXISTS public.user_roles (
    id          SERIAL PRIMARY KEY,
    tenant_id   INTEGER NOT NULL REFERENCES public.tenants(id),
    user_id     INTEGER NOT NULL,
    role_id     INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    assigned_at TIMESTAMPTZ DEFAULT now(),
    assigned_by INTEGER,
    UNIQUE (tenant_id, user_id, role_id)
);
CREATE TABLE IF NOT EXISTS public.role_discord_links (
    tenant_id       INTEGER NOT NULL REFERENCES public.tenants(id),
    role_id         INTEGER NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    discord_role_id TEXT NOT NULL,
    PRIMARY KEY (tenant_id, role_id),
    UNIQUE (tenant_id, discord_role_id)
);
-- 守り: 空=全員が読め、運営だけが書く。番号=その会社だけ
DO $$
DECLARE t TEXT; own TEXT; rd TEXT; wr TEXT;
BEGIN
  own := 'tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::INTEGER';
  FOREACH t IN ARRAY ARRAY['roles','role_permissions','role_permission_customizations',
                           'user_roles','role_discord_links','role_allowed_tenants'] LOOP
    IF t = 'role_allowed_tenants' THEN
      rd := 'true'; wr := 'current_setting(''app.is_operator'', true) = ''true''';
    ELSIF t IN ('roles','role_permissions') THEN
      rd := 'tenant_id IS NULL OR ' || own;
      wr := 'CASE WHEN tenant_id IS NULL THEN current_setting(''app.is_operator'', true) = ''true'' ELSE ' || own || ' END';
    ELSE rd := own; wr := own; END IF;
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY %I ON public.%I FOR SELECT USING (%s)', t||'_select', t, rd);
    EXECUTE format('CREATE POLICY %I ON public.%I FOR INSERT WITH CHECK (%s)', t||'_insert', t, wr);
    EXECUTE format('CREATE POLICY %I ON public.%I FOR UPDATE USING (%s) WITH CHECK (%s)', t||'_update', t, wr, wr);
    EXECUTE format('CREATE POLICY %I ON public.%I FOR DELETE USING (%s)', t||'_delete', t, wr);
  END LOOP;
END $$;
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
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['role_permissions','role_permission_customizations','user_roles','role_discord_links'] LOOP
    EXECUTE format('CREATE TRIGGER trg_role_usable BEFORE INSERT OR UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.assert_role_usable_by_tenant()', t);
  END LOOP;
END $$;
COMMIT;
