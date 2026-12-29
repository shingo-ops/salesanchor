-- 会社独自の単位で、全社共通の単位と同じ語を登録させない（ADR-1099）
-- 設計: docs/handoff/tenant-unit-shared-word-block/design.md §3・§5-1
-- 関数3つと trigger 1つを足すだけ。既存の行は読まない・変えない。何度流しても同じ。

-- 「同じ語」の決め（ここが唯一の正本）: NFKC → 空白を消す → ひらがなをカタカナへ → 小文字。空は NULL。
CREATE OR REPLACE FUNCTION public.unit_word_norm(p_word text)
RETURNS text
LANGUAGE sql
IMMUTABLE
AS $unit_word_norm$
    SELECT NULLIF(
        lower(
            translate(
                regexp_replace(normalize(p_word, NFKC), '\s', '', 'g'),
                'ぁあぃいぅうぇえぉおかがきぎくぐけげこごさざしじすずせぜそぞただちぢっつづてでとどなにぬねのはばぱひびぴふぶぷへべぺほぼぽまみむめもゃやゅゆょよらりるれろゎわゐゑをんゔゕゖ',
                'ァアィイゥウェエォオカガキギクグケゲコゴサザシジスズセゼソゾタダチヂッツヅテデトドナニヌネノハバパヒビピフブプヘベペホボポマミムメモャヤュユョヨラリルレロヮワヰヱヲンヴヵヶ'
            )
        ),
        ''
    )
$unit_word_norm$;

-- 入力の語が、有効な全社共通の単位（名前・呼び方）と同じ語なら最初の1件を返す。
-- plpgsql にする: 表や列の確認を実行の時まで遅らせ、流す順に依らず作れるようにする。
CREATE OR REPLACE FUNCTION public.unit_shared_word_match(p_words text[])
RETURNS TABLE(word text, shared_unit text)
LANGUAGE plpgsql
STABLE
AS $unit_shared_word_match$
BEGIN
    RETURN QUERY
    SELECT w.input_word,
           COALESCE(NULLIF(u.name_ja, ''), u.canonical)::text
    FROM unnest(p_words) WITH ORDINALITY AS w(input_word, ord)
    JOIN public.line_units u ON u.tenant_id IS NULL AND u.is_active
    CROSS JOIN LATERAL (
        SELECT 0 AS alias_id, n.term
        FROM unnest(ARRAY[u.canonical::text, u.name_ja, u.name_en]) AS n(term)
        UNION ALL
        SELECT a.id, a.alias_text::text
        FROM public.line_unit_aliases a
        WHERE a.unit_id = u.id
    ) AS c
    WHERE public.unit_word_norm(w.input_word) = public.unit_word_norm(c.term)
    ORDER BY w.ord, u.id, c.alias_id
    LIMIT 1;
END
$unit_shared_word_match$;

CREATE OR REPLACE FUNCTION public.trg_line_units_shared_word()
RETURNS trigger
LANGUAGE plpgsql
AS $trg_line_units_shared_word$
DECLARE
    hit RECORD;
BEGIN
    IF NEW.tenant_id IS NULL OR NOT NEW.is_active THEN
        RETURN NEW;
    END IF;
    -- 名前とコードが変わらず、無効から有効にもしないなら照らさない
    IF TG_OP = 'UPDATE' THEN
        IF NEW.canonical IS NOT DISTINCT FROM OLD.canonical
           AND NEW.code IS NOT DISTINCT FROM OLD.code
           AND OLD.is_active THEN
            RETURN NEW;
        END IF;
    END IF;

    SELECT m.word, m.shared_unit INTO hit
    FROM public.unit_shared_word_match(ARRAY[NEW.canonical::text, NEW.code::text]) AS m;
    IF FOUND THEN
        RAISE EXCEPTION 'unit_shared_word_conflict'
            USING ERRCODE = 'check_violation',
                  CONSTRAINT = 'unit_shared_word',
                  DETAIL = hit.word,
                  HINT = hit.shared_unit;
    END IF;
    RETURN NEW;
END
$trg_line_units_shared_word$;

DROP TRIGGER IF EXISTS trg_line_units_shared_word ON public.line_units;
CREATE TRIGGER trg_line_units_shared_word
    BEFORE INSERT OR UPDATE ON public.line_units
    FOR EACH ROW
    EXECUTE FUNCTION public.trg_line_units_shared_word();
