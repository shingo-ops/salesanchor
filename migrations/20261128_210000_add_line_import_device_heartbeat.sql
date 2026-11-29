-- 端末の定期点検が「新規ゼロでも動いている」と伝える合図の時刻。
-- マイグレーションは毎デプロイ全件再実行されるため冪等に書く。
ALTER TABLE public.line_import_devices
    ADD COLUMN IF NOT EXISTS last_heartbeat_at TIMESTAMPTZ;
COMMENT ON COLUMN public.line_import_devices.last_heartbeat_at IS
    '端末の定期点検が最後に合図を送った時刻。取り込みの有無に関係なく更新される';
