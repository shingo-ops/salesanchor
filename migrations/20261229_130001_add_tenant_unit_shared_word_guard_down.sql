-- 手動実行のみ（本番デプロイの並びには入れない）
-- 20261229_130000_add_tenant_unit_shared_word_guard.sql の戻し。trigger と関数だけを消す（データは変わらない）。

DROP TRIGGER IF EXISTS trg_line_units_shared_word ON public.line_units;
DROP FUNCTION IF EXISTS public.trg_line_units_shared_word();
DROP FUNCTION IF EXISTS public.unit_shared_word_match(text[]);
DROP FUNCTION IF EXISTS public.unit_word_norm(text);
