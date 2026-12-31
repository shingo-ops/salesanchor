-- translation-growth PR3: 翻訳の用語カードの表 2 つを作る（作るだけ。行は入れない。ADR-155・ADR-1007・ADR-1101）
-- 設計: docs/specs/inbox/translation-glossary/design.md §2-2。手順書: docs/handoff/translation-growth/card-3-term-card-tables.md §3
-- RLS: 2 表とも ENABLE と FORCE。方針は操作ごと。会社の番号も運営の印も無いときは 1 行も見えない
-- 冪等: 表と索引は IF NOT EXISTS。CHECK は表を作る文の中に書く。方針は DROP POLICY IF EXISTS の後に作る

BEGIN;

-- 用語カード（1 枚 = 1 つの意味）。tenant_id が空の行は全社共通
CREATE TABLE IF NOT EXISTS public.translation_term_cards (
    id BIGSERIAL PRIMARY KEY,
    tenant_id INTEGER NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    owner_key INTEGER GENERATED ALWAYS AS (COALESCE(tenant_id, 0)) STORED,
    kind TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'candidate',
    condition_definition_id INTEGER NULL REFERENCES public.condition_definitions(id),
    product_id INTEGER NULL REFERENCES public.products(id),
    note TEXT NULL,
    share_status TEXT NOT NULL DEFAULT 'none',
    created_by INTEGER NULL REFERENCES public.users(id) ON DELETE SET NULL,
    decided_by INTEGER NULL REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at TIMESTAMPTZ NULL,
    CONSTRAINT ck_translation_term_cards_kind CHECK (kind IN ('name', 'state')),
    CONSTRAINT ck_translation_term_cards_status CHECK (status IN ('candidate', 'approved', 'rejected', 'removed')),
    CONSTRAINT ck_translation_term_cards_share_status CHECK (share_status IN ('none', 'requested', 'approved', 'rejected')),
    CONSTRAINT ck_translation_term_cards_note CHECK (note IS NULL OR char_length(note) <= 200),
    CONSTRAINT ck_translation_term_cards_condition_definition_id
        CHECK (condition_definition_id IS NULL OR (kind = 'state' AND product_id IS NULL)),
    CONSTRAINT ck_translation_term_cards_product_id CHECK (product_id IS NULL OR kind = 'name'),
    CONSTRAINT ck_translation_term_cards_decided_at CHECK ((status = 'candidate') = (decided_at IS NULL)),
    CONSTRAINT ck_translation_term_cards_tenant_id CHECK (tenant_id IS NOT NULL OR share_status = 'none'),
    CONSTRAINT ck_translation_term_cards_shared_status CHECK (share_status = 'none' OR status = 'approved'),
    CONSTRAINT uq_translation_term_cards_id_owner_status UNIQUE (id, owner_key, status)
);
CREATE INDEX IF NOT EXISTS ix_translation_term_cards_tenant_status
    ON public.translation_term_cards (tenant_id, status, id);

-- カードに付く語。card_status と owner_key は外部キーでカードと必ず同じ値になる
CREATE TABLE IF NOT EXISTS public.translation_term_words (
    id BIGSERIAL PRIMARY KEY,
    card_id BIGINT NOT NULL,
    card_status TEXT NOT NULL,
    tenant_id INTEGER NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    owner_key INTEGER NOT NULL,
    lang TEXT NOT NULL,
    role TEXT NOT NULL,
    word TEXT NOT NULL,
    word_norm TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_translation_term_words_card_status CHECK (card_status IN ('candidate', 'approved', 'rejected', 'removed')),
    CONSTRAINT ck_translation_term_words_owner_key CHECK (owner_key = COALESCE(tenant_id, 0)),
    CONSTRAINT ck_translation_term_words_lang CHECK (lang IN ('ja', 'en', 'both')),
    CONSTRAINT ck_translation_term_words_role CHECK (role IN ('official', 'alias')),
    -- 空白だけは不可（chr(12288) は全角の空白）
    CONSTRAINT ck_translation_term_words_word
        CHECK (char_length(word) <= 100 AND btrim(word, ' ' || chr(9) || chr(10) || chr(13) || chr(12288)) <> ''),
    CONSTRAINT ck_translation_term_words_word_norm
        CHECK (char_length(word_norm) >= 2 AND word_norm ~ '[[:alpha:]]'),
    CONSTRAINT fk_translation_term_words_card FOREIGN KEY (card_id, owner_key, card_status)
        REFERENCES public.translation_term_cards (id, owner_key, status) ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT uq_translation_term_words_card_word UNIQUE (card_id, word_norm)
);
-- 認めた語は、持ち主ごとに同じ word_norm を 1 つだけ
CREATE UNIQUE INDEX IF NOT EXISTS uq_translation_term_words_approved_word
    ON public.translation_term_words (owner_key, word_norm) WHERE card_status = 'approved';
-- 1 枚に、日本語の正式な語と英語の正式な語は 1 つずつ（both は両方に数える）
CREATE UNIQUE INDEX IF NOT EXISTS uq_translation_term_words_official_ja
    ON public.translation_term_words (card_id) WHERE role = 'official' AND lang IN ('ja', 'both');
CREATE UNIQUE INDEX IF NOT EXISTS uq_translation_term_words_official_en
    ON public.translation_term_words (card_id) WHERE role = 'official' AND lang IN ('en', 'both');
CREATE INDEX IF NOT EXISTS ix_translation_term_words_tenant
    ON public.translation_term_words (tenant_id);

-- 列の説明（backend/AGENTS.md「書き方の決まり」: 新しい表は全部の列に COMMENT ON COLUMN）
COMMENT ON TABLE public.translation_term_cards IS '翻訳の用語カード。1 枚が 1 つの意味。tenant_id が空の行は全社共通（ADR-1101）';
COMMENT ON COLUMN public.translation_term_cards.id IS '番号';
COMMENT ON COLUMN public.translation_term_cards.tenant_id IS '会社の番号（public.tenants.id）。空は全社共通';
COMMENT ON COLUMN public.translation_term_cards.owner_key IS '持ち主の番号（tenant_id。全社共通は 0）。自動計算';
COMMENT ON COLUMN public.translation_term_cards.kind IS '種類: name=物の名前・state=状態や条件';
COMMENT ON COLUMN public.translation_term_cards.status IS '状態: candidate=案・approved=使う・rejected=断った・removed=外した';
COMMENT ON COLUMN public.translation_term_cards.condition_definition_id IS 'つなぐ状態の定義（public.condition_definitions.id）。state だけ';
COMMENT ON COLUMN public.translation_term_cards.product_id IS 'つなぐ商品（public.products.id）。name だけ';
COMMENT ON COLUMN public.translation_term_cards.note IS 'メモ（200 字まで）';
COMMENT ON COLUMN public.translation_term_cards.share_status IS '全社への提案: none=していない・requested=提案中・approved=運営が認めた・rejected=運営が断った';
COMMENT ON COLUMN public.translation_term_cards.created_by IS '作った人（public.users.id）。人が消えたら空になる';
COMMENT ON COLUMN public.translation_term_cards.decided_by IS '使う・断る・外すを決めた人（public.users.id）。人が消えたら空になる';
COMMENT ON COLUMN public.translation_term_cards.created_at IS '作った時刻';
COMMENT ON COLUMN public.translation_term_cards.updated_at IS '直した時刻';
COMMENT ON COLUMN public.translation_term_cards.decided_at IS '決めた時刻。案のあいだは空';
COMMENT ON TABLE public.translation_term_words IS '翻訳の用語カードに付く語（ADR-1101）';
COMMENT ON COLUMN public.translation_term_words.id IS '番号';
COMMENT ON COLUMN public.translation_term_words.card_id IS 'カードの番号（public.translation_term_cards.id）';
COMMENT ON COLUMN public.translation_term_words.card_status IS 'カードの状態の写し。外部キーでカードと同じ値になる';
COMMENT ON COLUMN public.translation_term_words.tenant_id IS '会社の番号（public.tenants.id）。空は全社共通';
COMMENT ON COLUMN public.translation_term_words.owner_key IS '持ち主の番号（tenant_id。全社共通は 0）';
COMMENT ON COLUMN public.translation_term_words.lang IS '語の言語: ja・en・both（両方で同じ綴り）';
COMMENT ON COLUMN public.translation_term_words.role IS '役目: official=正式な語・alias=別名';
COMMENT ON COLUMN public.translation_term_words.word IS '語（100 字まで）';
COMMENT ON COLUMN public.translation_term_words.word_norm IS '照合用にそろえた形（2 文字以上。数字と記号だけは不可）';
COMMENT ON COLUMN public.translation_term_words.created_at IS '足した時刻';

-- 行の見え方: カード。消す方針は作らない
ALTER TABLE public.translation_term_cards ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.translation_term_cards FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS translation_term_cards_select ON public.translation_term_cards;
CREATE POLICY translation_term_cards_select ON public.translation_term_cards FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
           OR (tenant_id IS NULL AND NULLIF(current_setting('app.tenant_id', true), '') IS NOT NULL)
           OR (current_setting('app.is_operator', true) = 'true'
               AND (tenant_id IS NULL OR share_status <> 'none')));

DROP POLICY IF EXISTS translation_term_cards_insert ON public.translation_term_cards;
CREATE POLICY translation_term_cards_insert ON public.translation_term_cards FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
                OR (current_setting('app.is_operator', true) = 'true' AND tenant_id IS NULL));

DROP POLICY IF EXISTS translation_term_cards_update ON public.translation_term_cards;
CREATE POLICY translation_term_cards_update ON public.translation_term_cards FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
           OR (current_setting('app.is_operator', true) = 'true'
               AND (tenant_id IS NULL OR share_status <> 'none')))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
                OR (current_setting('app.is_operator', true) = 'true'
                    AND (tenant_id IS NULL OR share_status <> 'none')));

-- 行の見え方: 語
ALTER TABLE public.translation_term_words ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.translation_term_words FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS translation_term_words_select ON public.translation_term_words;
CREATE POLICY translation_term_words_select ON public.translation_term_words FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
           OR (tenant_id IS NULL AND NULLIF(current_setting('app.tenant_id', true), '') IS NOT NULL)
           OR (current_setting('app.is_operator', true) = 'true'
               AND (tenant_id IS NULL
                    OR EXISTS (SELECT 1 FROM public.translation_term_cards c
                               WHERE c.id = translation_term_words.card_id AND c.share_status <> 'none'))));

DROP POLICY IF EXISTS translation_term_words_insert ON public.translation_term_words;
CREATE POLICY translation_term_words_insert ON public.translation_term_words FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
                OR (current_setting('app.is_operator', true) = 'true' AND tenant_id IS NULL));

DROP POLICY IF EXISTS translation_term_words_update ON public.translation_term_words;
CREATE POLICY translation_term_words_update ON public.translation_term_words FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
           OR (current_setting('app.is_operator', true) = 'true' AND tenant_id IS NULL))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
                OR (current_setting('app.is_operator', true) = 'true' AND tenant_id IS NULL));

DROP POLICY IF EXISTS translation_term_words_delete ON public.translation_term_words;
CREATE POLICY translation_term_words_delete ON public.translation_term_words FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::INTEGER
           OR (current_setting('app.is_operator', true) = 'true' AND tenant_id IS NULL));

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app') THEN
        GRANT SELECT, INSERT, UPDATE ON public.translation_term_cards TO salesanchor_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.translation_term_words TO salesanchor_app;
        GRANT USAGE, SELECT ON SEQUENCE public.translation_term_cards_id_seq, public.translation_term_words_id_seq TO salesanchor_app;
    END IF;
END $$;

COMMIT;
