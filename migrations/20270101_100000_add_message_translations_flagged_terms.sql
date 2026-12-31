-- translation-growth PR2: 受信の訳に、AIがあやしいと答えた語を残す列を足す
-- （設計 docs/specs/inbox/translation-glossary/design.md §2-2・§8）
-- 列・説明の追加だけ。データは入れない・直さない（ADR-155）。何度流しても同じ。
-- message_translations の無い部屋は飛ばす。もう在る物は実行しない（鍵を取らないため。ADR-1037）。戻し用の移行は作らない。

DO $message_translation_flagged_terms$
DECLARE
  schema_rec RECORD;
  tbl regclass;
BEGIN
  FOR schema_rec IN SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_\d+$' LOOP
    tbl := to_regclass(format('%I.message_translations', schema_rec.nspname));
    IF tbl IS NULL THEN
      CONTINUE;
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'flagged_terms' AND NOT attisdropped
    ) THEN
      EXECUTE format('ALTER TABLE %s ADD COLUMN flagged_terms JSONB', tbl);
    END IF;

    IF col_description(tbl, (
      SELECT attnum FROM pg_attribute
      WHERE attrelid = tbl AND attname = 'flagged_terms' AND NOT attisdropped
    )) IS NULL THEN
      EXECUTE format('COMMENT ON COLUMN %s.flagged_terms IS %L', tbl, 'AIがあやしいと答えた語の並び（term・reason）。空は、この列ができる前の訳');
    END IF;
  END LOOP;
END
$message_translation_flagged_terms$;
