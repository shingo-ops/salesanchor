-- ADR-1012 守衛 便G1 の戻し（手動実行のみ・本番デプロイでは実行しない）。
-- 出来事の actor の決まりは戻さない（ops_guard の行があると狭めると失敗するため。値が 1 つ多く許されるだけで害は無い。前例 migrations/20261113_200001_add_ops_case_report_kind_down.sql）。
BEGIN;
DROP INDEX IF EXISTS public.ux_ops_incident_events_guard_step;
ALTER TABLE public.ops_incidents DROP CONSTRAINT IF EXISTS ops_incidents_guard_handed_count_check;
ALTER TABLE public.ops_incidents DROP COLUMN IF EXISTS guard_handed_count;
ALTER TABLE public.ops_incidents DROP COLUMN IF EXISTS guard_handed_at;
COMMIT;
