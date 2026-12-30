-- ADR-1096・ADR-1058 追記: 会社の管理者が、ログインした ChatGPT で使える AI を選択肢に足せるようにする。
--   public.ai_job_choices に added_by_tenant_id を足す。
--     NULL   = migration で足した（わが社が質を確かめて入れた）。今ある行は全部 NULL のまま。
--     番号   = その会社の画面から足した。全社の選択肢・provider の既定には使わない。
--   足せるのは provider が codex の行だけ（CHECK）。
-- 選択肢・担当の行は足さない・変えないので、流しても、どの会社の動きも変わらない。
-- 流し直しても壊れない理由: 列は IF NOT EXISTS。制約は pg_constraint に名前が無い時だけ足す。
-- 前提（本番と同じ順で先に流れる）: 20261103_120000_create_ai_job_assignments.sql。
-- 戻し方: コードを戻す。列は残してよい。ただし会社が足した行がある状態で古いコードに戻すと、
--   古いコードは番号の大きい行を provider の既定にするため、足した AI が既定になりうる。
--   列ごと戻す時は 20261231_100001_add_ai_job_choice_added_by_down.sql（手動実行のみ）の先頭の注意を読むこと。
-- 設計: docs/handoff/chatgpt-model-select/design.md §3。

ALTER TABLE public.ai_job_choices ADD COLUMN IF NOT EXISTS added_by_tenant_id INTEGER NULL;

COMMENT ON COLUMN public.ai_job_choices.added_by_tenant_id IS
    'この選択肢を画面から足した会社の番号。NULL は migration で足した（質を確かめて入れた）選択肢';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.ai_job_choices'::regclass
          AND conname = 'ai_job_choices_added_by_codex_check'
    ) THEN
        ALTER TABLE public.ai_job_choices
            ADD CONSTRAINT ai_job_choices_added_by_codex_check
            CHECK (added_by_tenant_id IS NULL OR provider = 'codex');
    END IF;
END $$;
