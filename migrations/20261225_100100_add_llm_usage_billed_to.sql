-- 使用の記録に「誰のアカウントで動かしたか」の列を足す（docs/handoff/ai-tenant-accounts/design.md §3-2・便 A）。冪等。
-- 既にある行と、列を書かないコードの行は platform（わが社の鍵・ログイン）になる。
-- 戻し方: コードを戻す。列は残してよい（既定は platform）。

BEGIN;

ALTER TABLE public.llm_usage_events ADD COLUMN IF NOT EXISTS billed_to TEXT NOT NULL DEFAULT 'platform';

COMMENT ON COLUMN public.llm_usage_events.billed_to IS 'その1回を誰のアカウントで動かしたか: platform=全社共通・tenant=会社の物・unknown=分からない。tenant と unknown の行は cost_usd を空にする';

-- 値の決まり: 無いときだけ足す
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.llm_usage_events'::regclass AND conname = 'llm_usage_events_billed_to_check'
    ) THEN
        ALTER TABLE public.llm_usage_events
            ADD CONSTRAINT llm_usage_events_billed_to_check CHECK (billed_to IN ('platform', 'tenant', 'unknown'));
    END IF;
END $$;

COMMIT;
