-- 招待が持つ古いロールの番号を、役割の名前で新しい番号へ付け替える（切り替えの反映の直後に流す）。
-- 付け替え先が無い招待が1件でもあれば止まり、何も書かない。
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $$
DECLARE t record; n int;
BEGIN
  PERFORM set_config('app.is_operator', 'true', true);
  FOR t IN SELECT DISTINCT i.tenant_id AS id, 'tenant_' || lpad(i.tenant_id::text, 3, '0') AS s FROM public.staff_join_invites i WHERE i.role_id < 100001 LOOP
    PERFORM set_config('app.tenant_id', t.id::text, true);
    EXECUTE format('UPDATE public.staff_join_invites i SET role_id = r.id
                      FROM %I.roles o JOIN public.roles r ON (r.tenant_id IS NULL OR r.tenant_id = $1) AND r.name = o.name
                     WHERE i.tenant_id = $1 AND i.role_id = o.id AND i.role_id < 100001', t.s) USING t.id;
    GET DIAGNOSTICS n = ROW_COUNT;
    RAISE NOTICE '会社%: % 件を付け替え', t.id, n;
  END LOOP;
  IF EXISTS (SELECT 1 FROM public.staff_join_invites WHERE role_id < 100001) THEN
    RAISE EXCEPTION '付け替え先の無い招待がある';
  END IF;
END $$;
SELECT i.tenant_id, r.name AS role_name, i.status, count(*) FROM public.staff_join_invites i JOIN public.roles r ON r.id = i.role_id GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
