-- ADR-1096 便B1: OpenAI の API を使う前の、表の決まりと選択肢と印（docs/handoff/ai-tenant-accounts/design.md §3-2・§3-3）。
--   1. 使用の記録 llm_usage_events の sdk の CHECK に openai-rest を足す。
--   2. 選択肢 ai_job_choices の provider の CHECK に openai を足し、翻訳の3つに openai / gpt-5.6-terra を足す（計3件）。
--   3. 月額 ChatGPT を使ってよい会社の印 codex_subscription を、会社1と4にだけ入れる。
-- 担当の表（ai_job_assignments・ai_job_tenant_assignments）は変えないので、どの会社の翻訳の動きも変わらない。
-- 流し直しても壊れない理由: CHECK は定義に目的の値が無い時だけ作り直す（後の移行が足した値を消さないため）。
--   行は ON CONFLICT DO NOTHING なので、すでにある行（enabled = false を含む）は上書きしない。
-- 前提（本番と同じ順で先に流れる）: 20261103_120000_create_ai_job_assignments.sql・
--   20261117_100100_add_llm_usage_tts_characters.sql（今の sdk と provider の値の正本）。
-- 戻し方: コードを戻す。広げた CHECK・選択肢の行・印の行は残してよい（読むコードが無ければ使われない）。

SELECT set_config('app.is_operator', 'true', false);

-- sdk の値の決まり: 定義に openai-rest が無いときだけ作り直す
DO $$
DECLARE
    sdk_def TEXT;
BEGIN
    SELECT pg_get_constraintdef(con.oid) INTO sdk_def
    FROM pg_constraint con
    WHERE con.conrelid = 'public.llm_usage_events'::regclass
      AND con.conname = 'llm_usage_events_sdk_check';

    IF sdk_def IS NULL OR sdk_def NOT LIKE '%openai-rest%' THEN
        ALTER TABLE public.llm_usage_events DROP CONSTRAINT IF EXISTS llm_usage_events_sdk_check;
        ALTER TABLE public.llm_usage_events
            ADD CONSTRAINT llm_usage_events_sdk_check
            CHECK (sdk IN ('google-genai', 'google-generativeai', 'codex-cli', 'claude-code', 'google-tts-rest', 'openai-rest'));
    END IF;
END $$;

-- provider の値の決まり: 定義に openai が無いときだけ作り直す
DO $$
DECLARE
    provider_def TEXT;
BEGIN
    SELECT pg_get_constraintdef(con.oid) INTO provider_def
    FROM pg_constraint con
    WHERE con.conrelid = 'public.ai_job_choices'::regclass
      AND con.conname = 'ai_job_choices_provider_check';

    IF provider_def IS NULL OR provider_def NOT LIKE '%openai%' THEN
        ALTER TABLE public.ai_job_choices DROP CONSTRAINT IF EXISTS ai_job_choices_provider_check;
        ALTER TABLE public.ai_job_choices
            ADD CONSTRAINT ai_job_choices_provider_check
            CHECK (provider IN ('gemini', 'codex', 'claude', 'openai'));
    END IF;
END $$;

-- 翻訳の3つの仕事に openai の選択肢を足す
INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES
    ('translation_inbound', 'openai', 'gpt-5.6-terra'),
    ('translation_inbound_escalation', 'openai', 'gpt-5.6-terra'),
    ('translation_outbound', 'openai', 'gpt-5.6-terra')
ON CONFLICT DO NOTHING;

-- 月額 ChatGPT の印。会社が tenants にある時だけ入れる
DO $$
BEGIN
    IF to_regclass('public.tenant_features') IS NULL THEN
        RAISE NOTICE 'codex_subscription: tenant_features 表が無いので飛ばす';
        RETURN;
    END IF;
    INSERT INTO public.tenant_features (tenant_id, feature_key, enabled)
    SELECT t.id, 'codex_subscription', true
    FROM public.tenants t
    WHERE t.id IN (1, 4)
    ON CONFLICT (tenant_id, feature_key) DO NOTHING;
END $$;
