-- ADR-1012 守衛 便G1: 守衛に件を渡した時刻と回数の列、出来事の actor に ops_guard、守衛の出来事を段ごとに 1 行にする索引。
-- 値の書き込みはしない（ADR-155）。過去の行は時刻が空・回数 0 のまま。冪等。

-- 1. 守衛に渡した時刻と回数
ALTER TABLE public.ops_incidents ADD COLUMN IF NOT EXISTS guard_handed_at timestamptz;
ALTER TABLE public.ops_incidents ADD COLUMN IF NOT EXISTS guard_handed_count integer NOT NULL DEFAULT 0;

-- 決まり: guard_handed_count は 0〜2（初回 1 回と渡し直し 1 回）
ALTER TABLE public.ops_incidents DROP CONSTRAINT IF EXISTS ops_incidents_guard_handed_count_check;
ALTER TABLE public.ops_incidents
    ADD CONSTRAINT ops_incidents_guard_handed_count_check
    CHECK (guard_handed_count BETWEEN 0 AND 2) NOT VALID;
ALTER TABLE public.ops_incidents VALIDATE CONSTRAINT ops_incidents_guard_handed_count_check;

-- 2. 出来事の actor に ops_guard を足す（今の 4 値＋ops_guard）
DO $$
DECLARE
    def TEXT;
BEGIN
    SELECT pg_get_constraintdef(con.oid) INTO def
    FROM pg_constraint con
    WHERE con.conrelid = 'public.ops_incident_events'::regclass
      AND con.conname = 'ops_incident_events_actor_check';

    IF def IS NULL OR def NOT LIKE '%ops_guard%' THEN
        ALTER TABLE public.ops_incident_events DROP CONSTRAINT IF EXISTS ops_incident_events_actor_check;
        ALTER TABLE public.ops_incident_events
            ADD CONSTRAINT ops_incident_events_actor_check
            CHECK (actor IN ('alertmanager', 'ops_token', 'super_admin', 'case_agent', 'ops_guard')) NOT VALID;
    END IF;
END $$;
ALTER TABLE public.ops_incident_events VALIDATE CONSTRAINT ops_incident_events_actor_check;

-- 3. 守衛の出来事は 1 件につき段ごとに 1 行（調べを頼む・まとめを書く の 2 回目を DB で止める）
CREATE UNIQUE INDEX IF NOT EXISTS ux_ops_incident_events_guard_step
    ON public.ops_incident_events (incident_id, (detail->>'guard_step'))
    WHERE actor = 'ops_guard';

COMMENT ON COLUMN public.ops_incidents.guard_handed_at IS '守衛に最後に渡した時刻（空＝まだ渡していない）';
COMMENT ON COLUMN public.ops_incidents.guard_handed_count IS '守衛に渡した回数（0〜2。初回 1 回と渡し直し 1 回）';
