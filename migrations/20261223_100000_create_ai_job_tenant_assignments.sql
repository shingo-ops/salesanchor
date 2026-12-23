-- ADR-1058 追記・便2a: 会社ごとの AI の担当の表 public.ai_job_tenant_assignments を足し、翻訳の codex の選択肢3件と
-- テナント1・4の行（全社の担当と同じ選択肢）を入れる。変えた記録に tenant_id を足し、追記だけの見張りにも含める。
-- 読む側のコードはこの便では変えない（動きは変わらない）。
-- 設計: docs/handoff/inbox-translation-chatgpt/design.md §3-1・§4（便2a の行）。
-- 流し直しても壊れない理由（run_all_migrations.sh は migration を先頭から流し直すことがある）:
--   表と列は IF NOT EXISTS。制約は表を作る文の中で作る。関数は CREATE OR REPLACE。
--   初めの行は ON CONFLICT DO NOTHING なので、画面で変えた担当を上書きしない。GRANT と REVOKE は何度流しても同じ。
-- 前提（本番と同じ順で先に流れる）: 20261103_120000_create_ai_job_assignments.sql（選択肢・全社の担当・変えた記録の表と見張り）。
--
-- 戻し方（流すのは PO）: 先に便2b のコードを戻す。そのあと表を外す。会社の行が ChatGPT を指していても、
--   表を外せば全社の行（Gemini）に戻る。履歴の列 tenant_id と codex の選択肢は残してよい。
--   DROP TABLE IF EXISTS public.ai_job_tenant_assignments;

BEGIN;

-- 1. 会社ごとの担当（会社と仕事ごとに1行。選べるのは同じ仕事の選択肢だけ。翻訳の3つだけ）
CREATE TABLE IF NOT EXISTS public.ai_job_tenant_assignments (
    tenant_id INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    job_key TEXT NOT NULL,
    choice_id INTEGER NOT NULL,
    updated_by INTEGER NULL REFERENCES public.users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, job_key),
    CONSTRAINT ai_job_tenant_assignments_job_key_check CHECK (job_key IN ('translation_inbound', 'translation_inbound_escalation', 'translation_outbound')),
    CONSTRAINT ai_job_tenant_assignments_choice_fkey FOREIGN KEY (choice_id, job_key) REFERENCES public.ai_job_choices (id, job_key)
);

-- 2. 変えた記録に会社の番号を足す（空は全社の担当）。
--    外部キーは付けない。付けると、会社を消す時に記録の行を書き換え・消すことになり、追記だけの見張りが会社の削除を止める。
ALTER TABLE public.ai_job_assignment_history
    ADD COLUMN IF NOT EXISTS tenant_id INTEGER NULL;

-- 3. 追記だけの見張りに tenant_id の書き換え不可を足す（トリガーは今のまま）
CREATE OR REPLACE FUNCTION public.ai_job_assignment_history_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE'
       AND NEW.changed_by IS NULL
       AND OLD.changed_by IS NOT NULL
       AND NEW.id IS NOT DISTINCT FROM OLD.id
       AND NEW.job_key IS NOT DISTINCT FROM OLD.job_key
       AND NEW.old_choice_id IS NOT DISTINCT FROM OLD.old_choice_id
       AND NEW.new_choice_id IS NOT DISTINCT FROM OLD.new_choice_id
       AND NEW.changed_at IS NOT DISTINCT FROM OLD.changed_at
       AND NEW.tenant_id IS NOT DISTINCT FROM OLD.tenant_id THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'ai_job_assignment_history is append-only';
END;
$$;

-- 4. 翻訳の3つの仕事に codex の選択肢を足す
INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES
    ('translation_inbound', 'codex', 'gpt-5.6-terra'),
    ('translation_inbound_escalation', 'codex', 'gpt-5.6-terra'),
    ('translation_outbound', 'codex', 'gpt-5.6-terra')
ON CONFLICT DO NOTHING;

-- 5. テナント1と4の行。選択肢は全社の担当の値を写す。会社か全社の行が無ければ何も入らない。
--    すでに行がある会社・仕事は変えない（画面で変えた担当を戻さない）。
INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)
SELECT t.id, a.job_key, a.choice_id
FROM public.tenants t
JOIN public.ai_job_assignments a
  ON a.job_key IN ('translation_inbound', 'translation_inbound_escalation', 'translation_outbound')
WHERE t.id IN (1, 4)
ON CONFLICT (tenant_id, job_key) DO NOTHING;

-- 6. 権限（salesanchor_app がある時だけ）。新しい表には自動で4つ付くので、DELETE は明示して外す。
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app') THEN
        GRANT SELECT, INSERT, UPDATE ON public.ai_job_tenant_assignments TO salesanchor_app;
        REVOKE DELETE ON public.ai_job_tenant_assignments FROM salesanchor_app;
    END IF;
END $$;

COMMIT;
