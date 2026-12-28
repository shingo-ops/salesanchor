-- ADR-1096・ADR-1058 追記: 会社ごとの AI の担当に、チャット秘書（secretary_intent）の行を入れられるようにする。
--   public.ai_job_tenant_assignments の job_key の CHECK に secretary_intent を足す。制約の名前は変えない
--   （20261024_100300_create_ai_cloud_views.sql が名前で参照する）。
-- 選択肢・担当の行は足さない・変えないので、流しても、どの会社の動きも変わらない。
-- 流し直しても壊れない理由: 定義に secretary_intent が無い時だけ作り直す（後の移行が足した値を消さないため）。
-- 前提（本番と同じ順で先に流れる）: 20261223_100000_create_ai_job_tenant_assignments.sql。
-- 戻し方: コードを戻す。広げた CHECK は残してよい（読むコードが無ければ使われない）。
-- 設計: docs/handoff/ai-tenant-choice/design.md §3。

DO $$
DECLARE
    job_key_def TEXT;
BEGIN
    SELECT pg_get_constraintdef(con.oid) INTO job_key_def
    FROM pg_constraint con
    WHERE con.conrelid = 'public.ai_job_tenant_assignments'::regclass
      AND con.conname = 'ai_job_tenant_assignments_job_key_check';

    IF job_key_def IS NULL OR job_key_def NOT LIKE '%secretary_intent%' THEN
        ALTER TABLE public.ai_job_tenant_assignments DROP CONSTRAINT IF EXISTS ai_job_tenant_assignments_job_key_check;
        ALTER TABLE public.ai_job_tenant_assignments
            ADD CONSTRAINT ai_job_tenant_assignments_job_key_check
            CHECK (job_key IN ('translation_inbound', 'translation_inbound_escalation', 'translation_outbound', 'secretary_intent'));
    END IF;
END $$;
