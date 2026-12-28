-- invoice-order-link 便2-DB2: 注文をトラブルにした理由を残す列と守りを足す
-- （設計 docs/handoff/invoice-order-link/design.md §4-2・§4-4・§5）
-- 列・守り・説明の追加だけ。データは入れない・直さない（ADR-155）。何度流しても同じ。
-- orders の無い部屋は飛ばす。もう在る物は実行しない（鍵を取らないため。ADR-1037）。戻し用の移行は作らない。

DO $order_trouble_reason$
DECLARE
  schema_rec RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    tbl := to_regclass(format('%I.orders', schema_rec.nspname));
    IF tbl IS NULL THEN
      CONTINUE;
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'trouble_reason' AND NOT attisdropped
    ) THEN
      EXECUTE format('ALTER TABLE %s ADD COLUMN trouble_reason TEXT', tbl);
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_constraint WHERE conrelid = tbl AND conname = 'chk_orders_trouble_reason'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %s ADD CONSTRAINT chk_orders_trouble_reason '
        'CHECK (trouble_reason IS NULL OR (btrim(trouble_reason) <> '''' AND char_length(trouble_reason) <= 1000))',
        tbl
      );
    END IF;

    IF col_description(tbl, (
      SELECT attnum FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'trouble_reason' AND NOT attisdropped
    )) IS NULL THEN
      EXECUTE format('COMMENT ON COLUMN %s.trouble_reason IS %L', tbl, '注文をトラブルにした理由。解決しても消さない');
    END IF;
  END LOOP;
END
$order_trouble_reason$;
