ALTER TABLE public.tenant_settings
    ADD COLUMN IF NOT EXISTS inventory_hidden_columns JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS inventory_custom_conditions JSONB NOT NULL DEFAULT '[]'::jsonb;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = to_regclass('public.tenant_settings')
          AND conname = 'tenant_settings_inventory_custom_conditions_limit'
    ) THEN
        ALTER TABLE public.tenant_settings
            ADD CONSTRAINT tenant_settings_inventory_custom_conditions_limit
            CHECK (
                jsonb_typeof(inventory_custom_conditions) = 'array'
                AND jsonb_array_length(inventory_custom_conditions) <= 6
            );
    END IF;
END $$;

COMMENT ON COLUMN public.tenant_settings.inventory_hidden_columns IS '在庫表でテナント全体に非表示とする列キー';
COMMENT ON COLUMN public.tenant_settings.inventory_custom_conditions IS '在庫表のテナント共有カスタム条件。最大6件';
