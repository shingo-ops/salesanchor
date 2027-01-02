-- 投入の前に付ける文。この後ろに scripts/db/seed_shared_roles.sql がそのまま続く（run.sh がつなぐ）。
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL app.is_operator = 'true';
