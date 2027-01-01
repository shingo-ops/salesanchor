-- translation-growth PR3b: 用語カードの行を消す許可を、アプリの役割 salesanchor_app から外す（許可を 1 つ外すだけ）
-- 理由: 新しい表には SELECT・INSERT・UPDATE・DELETE の4つが自動で付く
--       （20260605_030000_create_salesanchor_app_role.sql）。表を作る移行は足す文だけで、外す文が無かった
-- 設計: docs/specs/inbox/translation-glossary/design.md §2-2。手順書: docs/handoff/translation-growth/card-3b-term-card-grants.md
-- 冪等: 何度流しても同じ（付いていない許可を外しても何も起きない）
-- 戻し方: GRANT DELETE ON public.translation_term_cards TO salesanchor_app;

BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app') THEN
        REVOKE DELETE ON public.translation_term_cards FROM salesanchor_app;
    END IF;
END $$;

COMMIT;
