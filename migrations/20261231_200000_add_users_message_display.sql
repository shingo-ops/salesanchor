-- translation-growth PR1: メッセージの表示の選択（一人ずつ）。NULL は未選択で今の見え方のまま。
ALTER TABLE public.users ADD COLUMN IF NOT EXISTS message_display VARCHAR(10) CONSTRAINT ck_users_message_display CHECK (message_display IN ('ja','en','original'));

COMMENT ON COLUMN public.users.message_display IS 'メッセージの表示の選択（ja=日本語 / en=英語 / original=原文のまま）。NULL はまだ選んでいない';
