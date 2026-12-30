-- 20261231_100000_add_ai_job_choice_added_by.sql の戻し（手動実行のみ・本番の反映では流さない・PO の確認が要る）。
-- 注意:
--   1. 先にコードを戻す（今のコードは added_by_tenant_id を読む）。
--   2. 列を消すと、会社が足した行と、質を確かめた行の区別が無くなる。会社が足した行は、担当と履歴が
--      参照するので消さない。流す前に次で数を確かめ、1件でもあれば流さずに PO に相談する。
--        SELECT count(*) FROM public.ai_job_choices WHERE added_by_tenant_id IS NOT NULL;
--   3. 伏せたビュー（ai_cloud）がこの表を参照している間は列を消せない。ビューを外してから流す
--      （外し方と作り直しは scripts/run_all_migrations.sh の先頭と末尾と同じ）。

ALTER TABLE public.ai_job_choices DROP CONSTRAINT IF EXISTS ai_job_choices_added_by_codex_check;
ALTER TABLE public.ai_job_choices DROP COLUMN IF EXISTS added_by_tenant_id;
