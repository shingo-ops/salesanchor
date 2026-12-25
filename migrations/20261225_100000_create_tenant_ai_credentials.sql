-- 会社ごとの AI の API の鍵の表（docs/handoff/ai-tenant-accounts/design.md §3-1・便 A。ADR-1096）。作るだけ。行は入れない。
-- RLS: ENABLE と FORCE。読む・書くとも「自社の会社文脈 OR 運営文脈」（migrations/20261113_100000_create_secretary_rules.sql と同じ形）。
-- 冪等: 表は IF NOT EXISTS。CHECK は表を作る文の中に書く。方針は DROP POLICY IF EXISTS の後に作る。
-- 戻し方: コードを戻す。表は残してよい（読むコードが無くなるだけ）。

BEGIN;

CREATE TABLE IF NOT EXISTS public.tenant_ai_credentials (
    tenant_id INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    api_key_encrypted TEXT NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL,
    updated_by INTEGER NULL REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, provider),
    CONSTRAINT tenant_ai_credentials_provider_check CHECK (provider IN ('gemini', 'openai')),
    CONSTRAINT tenant_ai_credentials_key_not_empty CHECK (api_key_encrypted <> '')
);

COMMENT ON TABLE public.tenant_ai_credentials IS '会社ごとの AI の API の鍵。1社1つの AI に鍵は1つ（ADR-1096）';
COMMENT ON COLUMN public.tenant_ai_credentials.tenant_id IS '会社の番号（public.tenants.id）';
COMMENT ON COLUMN public.tenant_ai_credentials.provider IS '使う AI: gemini・openai';
COMMENT ON COLUMN public.tenant_ai_credentials.api_key_encrypted IS '鍵の暗号文（backend/app/services/encryption.py の Fernet）。平文は入れない';
COMMENT ON COLUMN public.tenant_ai_credentials.verified_at IS '最後に鍵の確かめが通った時刻';
COMMENT ON COLUMN public.tenant_ai_credentials.updated_by IS '最後に登録した人（public.users.id）。人が消えたら空になる';
COMMENT ON COLUMN public.tenant_ai_credentials.created_at IS '最初に登録した時刻';
COMMENT ON COLUMN public.tenant_ai_credentials.updated_at IS '最後に変えた時刻';

ALTER TABLE public.tenant_ai_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tenant_ai_credentials FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_ai_credentials_tenant ON public.tenant_ai_credentials;
CREATE POLICY tenant_ai_credentials_tenant ON public.tenant_ai_credentials FOR ALL
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
           OR current_setting('app.is_operator', true) = 'true')
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
                OR current_setting('app.is_operator', true) = 'true');

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.tenant_ai_credentials TO salesanchor_app;
    END IF;
END $$;

COMMIT;
