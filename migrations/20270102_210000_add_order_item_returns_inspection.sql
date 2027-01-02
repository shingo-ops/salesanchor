-- order-returns 便4a: 返品の検品の記録に、バラの印と取り消しの印を足す
-- （設計 docs/handoff/order-returns/design.md D3・D10）
-- 列・外部キー・守り・説明の追加だけ。データは入れない・直さない（ADR-155）。何度流しても同じ。
-- order_item_returns の無い部屋は飛ばす。もう在る物は実行しない（鍵を取らないため。ADR-1037）。戻し用の移行は作らない。

DO $order_item_returns_inspection$
DECLARE
  schema_rec RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    tbl := to_regclass(format('%I.order_item_returns', schema_rec.nspname));
    IF tbl IS NULL THEN
      CONTINUE;
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'is_loose' AND NOT attisdropped
    ) THEN
      EXECUTE format('ALTER TABLE %s ADD COLUMN is_loose BOOLEAN NOT NULL DEFAULT FALSE', tbl);
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'voided_at' AND NOT attisdropped
    ) THEN
      EXECUTE format('ALTER TABLE %s ADD COLUMN voided_at TIMESTAMPTZ', tbl);
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'voided_by' AND NOT attisdropped
    ) THEN
      EXECUTE format('ALTER TABLE %s ADD COLUMN voided_by INTEGER', tbl);
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_constraint WHERE conrelid = tbl AND conname = 'order_item_returns_voided_by_fkey'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %s ADD CONSTRAINT order_item_returns_voided_by_fkey '
        'FOREIGN KEY (voided_by) REFERENCES public.users(id) ON DELETE SET NULL',
        tbl
      );
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_constraint WHERE conrelid = tbl AND conname = 'chk_order_item_returns_void'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %s ADD CONSTRAINT chk_order_item_returns_void '
        'CHECK (voided_by IS NULL OR voided_at IS NOT NULL)',
        tbl
      );
    END IF;

    IF col_description(tbl, (
      SELECT attnum FROM pg_attribute WHERE attrelid = tbl AND attname = 'is_loose' AND NOT attisdropped
    )) IS NULL THEN
      EXECUTE format('COMMENT ON COLUMN %s.is_loose IS %L', tbl, '真なら数は1個の単位。偽ならまとめの単位');
    END IF;
    IF col_description(tbl, (
      SELECT attnum FROM pg_attribute WHERE attrelid = tbl AND attname = 'voided_at' AND NOT attisdropped
    )) IS NULL THEN
      EXECUTE format('COMMENT ON COLUMN %s.voided_at IS %L', tbl, '検品を取り消した時刻。行は消さない');
    END IF;
    IF col_description(tbl, (
      SELECT attnum FROM pg_attribute WHERE attrelid = tbl AND attname = 'voided_by' AND NOT attisdropped
    )) IS NULL THEN
      EXECUTE format('COMMENT ON COLUMN %s.voided_by IS %L', tbl, '取り消した人');
    END IF;
  END LOOP;
END
$order_item_returns_inspection$;
