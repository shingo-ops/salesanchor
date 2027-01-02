"""ADR-1101: 翻訳の用語カードと語を読み書きする（docs/specs/inbox/translation-glossary/design.md §2-2）。

用語の2表への書き込みの SQL はこのファイルにだけ書く。commit は呼ぶ側（受け口）がする。
持ち主は owner_key で表す（会社は会社の番号、全社共通は 0）。RLS に加えて WHERE でも owner_key を見る。
提案の確認（運営）だけは「会社の行で、提案されている物」を条件にする。
カードを変える動きは、最初に SELECT … FOR UPDATE で 1 枚を握る。語とメモはログに出さない。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.translation_terms import MAX_WORDS, TermCardIn, TermWordIn
from app.services.translation_terms import normalize_term

SHARED_OWNER = 0
_DUPLICATE_WORD_CONSTRAINTS = frozenset(
    {
        "uq_translation_term_words_approved_word",
        "uq_translation_term_words_card_word",
        "uq_translation_term_words_official_ja",
        "uq_translation_term_words_official_en",
    }
)


class TermError(Exception):
    """受け口が code を detail にして返す断り。"""

    code = "term_error"
    status_code = 409


class TermNotFound(TermError):
    code = "term_not_found"
    status_code = 404


class TermWrongStatus(TermError):
    code = "term_wrong_status"


class TermChanged(TermError):
    code = "term_changed"


class TermWordDuplicate(TermError):
    code = "term_word_duplicate"


class TermWordsIncomplete(TermError):
    code = "term_words_incomplete"


class TermMasterNotFound(TermError):
    code = "term_master_not_found"


class TermProductNotShared(TermError):
    code = "term_product_not_shared"


class TermInvalid(Exception):
    """中身の決まりに合わない（受け口は 422）。"""


@dataclass(frozen=True)
class Change:
    """監査の記録に残す、動きの前後の状態。語とメモは持たない。"""

    card_id: int
    before_status: str | None
    before_share_status: str | None
    status: str
    share_status: str


def constraint_name(exc: IntegrityError) -> str | None:
    cause = getattr(exc.orig, "__cause__", None)
    return getattr(cause, "constraint_name", None)


def conflict_code(exc: IntegrityError) -> str:
    """DB の断りを、制約の名前で理由コードにする。"""
    if constraint_name(exc) in _DUPLICATE_WORD_CONSTRAINTS:
        return TermWordDuplicate.code
    return "conflict_constraint"


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------

_CARD_COLUMNS = (
    "SELECT c.id, c.owner_key, c.kind, c.status, c.share_status, c.note, c.condition_definition_id, c.product_id, "
    "       c.created_at, c.decided_at, c.updated_at, "
    "       COALESCE(d.name, p.name) AS master_ja, COALESCE(d.name_en, p.name_en) AS master_en, "
    "       ((c.condition_definition_id IS NOT NULL AND NOT COALESCE(d.is_active, false)) "
    "        OR (c.product_id IS NOT NULL AND NOT COALESCE(p.is_active, false))) AS master_inactive "
    "FROM public.translation_term_cards c "
    "LEFT JOIN public.condition_definitions d ON d.id = c.condition_definition_id "
    "LEFT JOIN public.products p ON p.id = c.product_id AND (p.tenant_id IS NULL OR p.tenant_id = :owner_key) "
)
# 自社（持ち主）の全部と、全社共通の approved。持ち主が 0 の時は全社共通の全部
_VISIBLE = "(c.owner_key = :owner_key OR (c.owner_key = 0 AND c.status = 'approved'))"
_FILTER = (
    f"WHERE {_VISIBLE} "
    "AND (CAST(:status AS text) IS NULL OR c.status = CAST(:status AS text)) "
    "AND (CAST(:q AS text) IS NULL OR EXISTS (SELECT 1 FROM public.translation_term_words w "
    "     WHERE w.card_id = c.id AND strpos(w.word_norm, CAST(:q AS text)) > 0) "
    # つないだマスタの名前（日本語・英語）でも見つける。:name_q は単数にそろえていない打った字
    "  OR EXISTS (SELECT 1 FROM public.condition_definitions md WHERE md.id = c.condition_definition_id "
    "     AND (strpos(lower(md.name), lower(CAST(:name_q AS text))) > 0 "
    "          OR strpos(lower(md.name_en), lower(CAST(:name_q AS text))) > 0)) "
    "  OR EXISTS (SELECT 1 FROM public.products mp WHERE mp.id = c.product_id "
    "     AND (mp.tenant_id IS NULL OR mp.tenant_id = :owner_key) "
    "     AND (strpos(lower(mp.name), lower(CAST(:name_q AS text))) > 0 "
    "          OR strpos(lower(mp.name_en), lower(CAST(:name_q AS text))) > 0))) "
)
_SELECT_CARDS = text(f"{_CARD_COLUMNS}{_FILTER}ORDER BY c.created_at DESC, c.id DESC LIMIT :limit OFFSET :offset")
_COUNT_CARDS = text(f"SELECT count(*) FROM public.translation_term_cards c {_FILTER}")
_SELECT_CARD = text(f"{_CARD_COLUMNS}WHERE c.id = :card_id AND {_VISIBLE}")
_SELECT_WORDS = text(
    "SELECT id, card_id, lang, role, word FROM public.translation_term_words "
    "WHERE card_id = ANY(CAST(:ids AS bigint[])) AND (owner_key = :owner_key OR owner_key = 0) "
    "ORDER BY card_id, id"
)
_LOCK_CARD = text(
    "SELECT id, kind, status, share_status, condition_definition_id, product_id, updated_at "
    "FROM public.translation_term_cards WHERE id = :card_id AND owner_key = :owner_key FOR UPDATE"
)
_INSERT_CARD = text(
    "INSERT INTO public.translation_term_cards "
    "(tenant_id, kind, status, condition_definition_id, product_id, note, created_by) "
    "VALUES (:tenant_id, :kind, 'candidate', :condition_definition_id, :product_id, :note, :user_id) "
    "RETURNING id"
)
_INSERT_WORD = text(
    "INSERT INTO public.translation_term_words "
    "(card_id, card_status, tenant_id, owner_key, lang, role, word, word_norm) "
    "VALUES (:card_id, 'candidate', :tenant_id, :owner_key, :lang, :role, :word, :word_norm)"
)
_SELECT_CARD_WORDS = text(
    "SELECT id, lang, role, word FROM public.translation_term_words "
    "WHERE card_id = :card_id AND owner_key = :owner_key ORDER BY id"
)
_WIDEN_WORD = text(
    "UPDATE public.translation_term_words SET lang = 'both' "
    "WHERE id = :word_id AND card_id = :card_id AND owner_key = :owner_key"
)
_DELETE_WORD = text(
    "DELETE FROM public.translation_term_words "
    "WHERE id = :word_id AND card_id = :card_id AND owner_key = :owner_key RETURNING id"
)
_TOUCH_CARD = text(
    "UPDATE public.translation_term_cards SET updated_at = now() WHERE id = :card_id AND owner_key = :owner_key"
)
# 認める・断る・外す。外す時に提案も消えるよう、share_status は同じ 1 回で none にする
_SET_STATUS = text(
    "UPDATE public.translation_term_cards "
    "SET status = :status, share_status = 'none', decided_at = now(), decided_by = :user_id, updated_at = now() "
    "WHERE id = :card_id AND owner_key = :owner_key"
)
_SET_SHARE = text(
    "UPDATE public.translation_term_cards SET share_status = :share_status, updated_at = now() "
    "WHERE id = :card_id AND owner_key = :owner_key"
)
_SELECT_USABLE_CONDITION = text("SELECT 1 FROM public.condition_definitions WHERE id = :id AND is_active")
# 持ち主が 0（全社共通）の時は、共通の商品だけが当たる
_SELECT_USABLE_PRODUCT = text(
    "SELECT 1 FROM public.products WHERE id = :id AND is_active AND (tenant_id IS NULL OR tenant_id = :owner_key)"
)
_SELECT_SHARED_PRODUCT = text("SELECT 1 FROM public.products WHERE id = :id AND tenant_id IS NULL")

MASTER_OPTION_LIMIT = 50
# つなぐ相手の候補。使える条件は _SELECT_USABLE_CONDITION・_SELECT_USABLE_PRODUCT と同じ
_NAME_MATCHES = (
    "(CAST(:q AS text) IS NULL OR strpos(lower(name), lower(CAST(:q AS text))) > 0 "
    " OR strpos(lower(name_en), lower(CAST(:q AS text))) > 0)"
)
_SELECT_CONDITION_OPTIONS = text(
    "SELECT id, name AS name_ja, name_en FROM public.condition_definitions "
    f"WHERE is_active AND {_NAME_MATCHES} ORDER BY name, id LIMIT :limit"
)
_SELECT_PRODUCT_OPTIONS = text(
    "SELECT id, name AS name_ja, name_en FROM public.products "
    f"WHERE is_active AND (tenant_id IS NULL OR tenant_id = :owner_key) AND {_NAME_MATCHES} "
    "ORDER BY name, id LIMIT :limit"
)

# 提案の確認（運営）。会社の番号・人・メモは読まない
_PROPOSED = "c.owner_key <> 0 AND c.share_status = 'requested'"
_SELECT_PROPOSALS = text(
    "SELECT c.id, c.kind, c.condition_definition_id, c.product_id, c.updated_at, "
    "       COALESCE(d.name, p.name) AS master_ja, COALESCE(d.name_en, p.name_en) AS master_en "
    "FROM public.translation_term_cards c "
    "LEFT JOIN public.condition_definitions d ON d.id = c.condition_definition_id "
    "LEFT JOIN public.products p ON p.id = c.product_id AND p.tenant_id IS NULL "
    f"WHERE {_PROPOSED} ORDER BY c.updated_at, c.id LIMIT :limit OFFSET :offset"
)
_COUNT_PROPOSALS = text(f"SELECT count(*) FROM public.translation_term_cards c WHERE {_PROPOSED}")
_SELECT_PROPOSAL_WORDS = text(
    "SELECT w.card_id, w.lang, w.role, w.word FROM public.translation_term_words w "
    "JOIN public.translation_term_cards c ON c.id = w.card_id "
    f"WHERE w.card_id = ANY(CAST(:ids AS bigint[])) AND {_PROPOSED} ORDER BY w.card_id, w.id"
)
_LOCK_PROPOSAL = text(
    "SELECT c.kind, c.share_status, c.condition_definition_id, c.product_id, c.updated_at "
    "FROM public.translation_term_cards c "
    "WHERE c.id = :card_id AND c.owner_key <> 0 AND c.share_status <> 'none' FOR UPDATE"
)
_SELECT_PROPOSAL_CARD_WORDS = text(
    "SELECT w.lang, w.role, w.word FROM public.translation_term_words w "
    "JOIN public.translation_term_cards c ON c.id = w.card_id "
    f"WHERE w.card_id = :card_id AND {_PROPOSED} ORDER BY w.id"
)
# 会社の行に運営が書く列は、この 2 つだけ
_DECIDE_PROPOSAL = text(
    "UPDATE public.translation_term_cards SET share_status = :share_status, decided_at = now() "
    "WHERE id = :card_id AND owner_key <> 0 AND share_status = 'requested'"
)


# ---------------------------------------------------------------------------
# 読む
# ---------------------------------------------------------------------------


async def _views(db: AsyncSession, owner_key: int, rows) -> list[dict]:
    """カードの行に語を付ける。人の番号は持たせない。"""
    if not rows:
        return []
    words: dict[int, list[dict]] = {}
    params = {"ids": [row["id"] for row in rows], "owner_key": owner_key}
    for word in (await db.execute(_SELECT_WORDS, params)).mappings().all():
        words.setdefault(word["card_id"], []).append(
            {"id": word["id"], "lang": word["lang"], "role": word["role"], "word": word["word"]}
        )
    views = []
    for row in rows:
        view = dict(row)
        shared = view.pop("owner_key") == SHARED_OWNER
        view["scope"] = "shared" if shared else "company"
        # 会社から見た全社共通のカードは、提案の状態とメモを空にする
        if shared and owner_key != SHARED_OWNER:
            view["share_status"] = None
            view["note"] = None
        view["words"] = words.get(row["id"], [])
        views.append(view)
    return views


async def list_cards(
    db: AsyncSession, owner_key: int, *, status: str | None, q: str | None, limit: int, offset: int
) -> tuple[list[dict], int]:
    """持ち主のカードと全社共通の approved を新しい順に返す。

    q は、語にはそろえた形の部分一致、つないだマスタの名前には大文字小文字を区別しない部分一致。
    """
    typed = q.replace("\x00", "").strip() if q else ""
    needle = normalize_term(typed) if typed else ""
    params = {"owner_key": owner_key, "status": status, "q": needle or None, "name_q": typed or None}
    total = (await db.execute(_COUNT_CARDS, params)).scalar_one()
    rows = (await db.execute(_SELECT_CARDS, {**params, "limit": limit, "offset": offset})).mappings().all()
    return await _views(db, owner_key, rows), total


async def get_card(db: AsyncSession, owner_key: int, card_id: int) -> dict:
    params = {"card_id": card_id, "owner_key": owner_key}
    row = (await db.execute(_SELECT_CARD, params)).mappings().first()
    if row is None:
        raise TermNotFound()
    return (await _views(db, owner_key, [row]))[0]


async def list_master_options(db: AsyncSession, owner_key: int, *, master_type: str, q: str | None) -> list[dict]:
    """用語をつなぐ相手の候補。商品は数が多いので、q が空の時は返さない。"""
    typed = q.replace("\x00", "").strip() if q else ""
    params: dict = {"q": typed or None, "limit": MASTER_OPTION_LIMIT}
    if master_type == "condition":
        statement = _SELECT_CONDITION_OPTIONS
    else:
        if not typed:
            return []
        statement = _SELECT_PRODUCT_OPTIONS
        params["owner_key"] = owner_key
    return [dict(row) for row in (await db.execute(statement, params)).mappings().all()]


# ---------------------------------------------------------------------------
# 中身の決まり
# ---------------------------------------------------------------------------


def _merge_officials(words: list[TermWordIn]) -> list[TermWordIn]:
    """日本語と英語の正式な語が 1 文字も違わない時は、both の 1 行にする。"""
    merged: list[TermWordIn] = []
    for word in words:
        twin = next(
            (
                index
                for index, other in enumerate(merged)
                if word.role == other.role == "official"
                and {word.lang, other.lang} == {"ja", "en"}
                and word.word == other.word
            ),
            None,
        )
        if twin is None:
            merged.append(word)
        else:
            merged[twin] = TermWordIn(lang="both", role="official", word=word.word)
    return merged


async def _check_content(db: AsyncSession, owner_key: int, data: TermCardIn) -> None:
    condition_id, product_id = data.condition_definition_id, data.product_id
    if condition_id is not None and product_id is not None:
        raise TermInvalid("状態と商品の両方にはつなげません")
    if condition_id is not None and data.kind != "state":
        raise TermInvalid("状態につなぐ用語の種類は「状態」です")
    if product_id is not None and data.kind != "name":
        raise TermInvalid("商品につなぐ用語の種類は「名前」です")
    linked = condition_id is not None or product_id is not None
    if linked and any(word.role == "official" for word in data.words):
        raise TermInvalid("マスタにつないだ用語には、正式な語を入れられません（別名だけ）")
    if condition_id is not None:
        if (await db.execute(_SELECT_USABLE_CONDITION, {"id": condition_id})).first() is None:
            raise TermMasterNotFound()
    if product_id is not None:
        params = {"id": product_id, "owner_key": owner_key}
        if (await db.execute(_SELECT_USABLE_PRODUCT, params)).first() is None:
            raise TermMasterNotFound()


async def _check_complete(db: AsyncSession, owner_key: int, card) -> None:
    """認める前に、語がそろっているかを見る。"""
    params = {"card_id": card["id"], "owner_key": owner_key}
    words = (await db.execute(_SELECT_CARD_WORDS, params)).mappings().all()
    if card["condition_definition_id"] is not None or card["product_id"] is not None:
        if not any(word["role"] == "alias" for word in words):
            raise TermWordsIncomplete()
        return
    officials = {word["lang"] for word in words if word["role"] == "official"}
    if "both" not in officials and not {"ja", "en"} <= officials:
        raise TermWordsIncomplete()


# ---------------------------------------------------------------------------
# 書く
# ---------------------------------------------------------------------------


async def _lock(db: AsyncSession, owner_key: int, card_id: int, *statuses: str):
    """1 枚を握る。無ければ TermNotFound、状態が違えば TermWrongStatus。"""
    params = {"card_id": card_id, "owner_key": owner_key}
    row = (await db.execute(_LOCK_CARD, params)).mappings().first()
    if row is None:
        raise TermNotFound()
    if row["status"] not in statuses:
        raise TermWrongStatus()
    return row


def _tenant_of(owner_key: int) -> int | None:
    return None if owner_key == SHARED_OWNER else owner_key


async def _insert_word(db: AsyncSession, owner_key: int, card_id: int, word: TermWordIn) -> None:
    await db.execute(
        _INSERT_WORD,
        {
            "card_id": card_id,
            "tenant_id": _tenant_of(owner_key),
            "owner_key": owner_key,
            "lang": word.lang,
            "role": word.role,
            "word": word.word,
            "word_norm": normalize_term(word.word),
        },
    )


async def create_card(db: AsyncSession, owner_key: int, user_id: int, data: TermCardIn) -> Change:
    """案を出す。カードと語を 1 つの取引で作る。"""
    await _check_content(db, owner_key, data)
    params = {
        "tenant_id": _tenant_of(owner_key),
        "kind": data.kind,
        "condition_definition_id": data.condition_definition_id,
        "product_id": data.product_id,
        "note": data.note,
        "user_id": user_id,
    }
    card_id = (await db.execute(_INSERT_CARD, params)).scalar_one()
    for word in _merge_officials(data.words):
        await _insert_word(db, owner_key, card_id, word)
    return Change(card_id, None, None, "candidate", "none")


async def add_word(db: AsyncSession, owner_key: int, card_id: int, word: TermWordIn) -> Change:
    card = await _lock(db, owner_key, card_id, "candidate")
    linked = card["condition_definition_id"] is not None or card["product_id"] is not None
    if linked and word.role == "official":
        raise TermInvalid("マスタにつないだ用語には、正式な語を入れられません（別名だけ）")
    params = {"card_id": card_id, "owner_key": owner_key}
    words = (await db.execute(_SELECT_CARD_WORDS, params)).mappings().all()
    twin = next(
        (
            row
            for row in words
            if word.role == row["role"] == "official"
            and {word.lang, row["lang"]} == {"ja", "en"}
            and word.word == row["word"]
        ),
        None,
    )
    if twin is not None:
        await db.execute(_WIDEN_WORD, {**params, "word_id": twin["id"]})
    else:
        if len(words) >= MAX_WORDS:
            raise TermInvalid("語は1枚に20個までです")
        await _insert_word(db, owner_key, card_id, word)
    await db.execute(_TOUCH_CARD, params)
    return Change(card_id, "candidate", "none", "candidate", "none")


async def delete_word(db: AsyncSession, owner_key: int, card_id: int, word_id: int) -> Change:
    await _lock(db, owner_key, card_id, "candidate")
    params = {"card_id": card_id, "owner_key": owner_key}
    if (await db.execute(_DELETE_WORD, {**params, "word_id": word_id})).first() is None:
        raise TermNotFound()
    await db.execute(_TOUCH_CARD, params)
    return Change(card_id, "candidate", "none", "candidate", "none")


async def _set_status(db: AsyncSession, owner_key: int, card_id: int, user_id: int, card, status: str) -> Change:
    params = {"status": status, "user_id": user_id, "card_id": card_id, "owner_key": owner_key}
    await db.execute(_SET_STATUS, params)
    return Change(card_id, card["status"], card["share_status"], status, "none")


async def _approve(db: AsyncSession, owner_key: int, card_id: int, user_id: int, card) -> Change:
    await _check_complete(db, owner_key, card)
    return await _set_status(db, owner_key, card_id, user_id, card, "approved")


async def approve_card(
    db: AsyncSession, owner_key: int, card_id: int, user_id: int, expected_updated_at: datetime
) -> Change:
    """呼ぶ側が見た後にカードか語が変わっていたら TermChanged。"""
    card = await _lock(db, owner_key, card_id, "candidate")
    if card["updated_at"] != expected_updated_at:
        raise TermChanged()
    return await _approve(db, owner_key, card_id, user_id, card)


async def reject_card(db: AsyncSession, owner_key: int, card_id: int, user_id: int) -> Change:
    card = await _lock(db, owner_key, card_id, "candidate")
    return await _set_status(db, owner_key, card_id, user_id, card, "rejected")


async def remove_card(db: AsyncSession, owner_key: int, card_id: int, user_id: int) -> Change:
    card = await _lock(db, owner_key, card_id, "approved")
    return await _set_status(db, owner_key, card_id, user_id, card, "removed")


async def replace_card(
    db: AsyncSession, owner_key: int, card_id: int, user_id: int, data: TermCardIn
) -> tuple[Change, Change]:
    """直す。古い方を外してから、新しい 1 枚を作って認める。呼ぶ側が 1 つの取引で commit か rollback をする。"""
    removed = await remove_card(db, owner_key, card_id, user_id)
    created = await create_card(db, owner_key, user_id, data)
    card = await _lock(db, owner_key, created.card_id, "candidate")
    approved = await _approve(db, owner_key, created.card_id, user_id, card)
    return removed, approved


async def propose_card(db: AsyncSession, owner_key: int, card_id: int) -> Change:
    card = await _lock(db, owner_key, card_id, "approved")
    if card["share_status"] not in ("none", "rejected"):
        raise TermWrongStatus()
    if card["product_id"] is not None:
        if (await db.execute(_SELECT_SHARED_PRODUCT, {"id": card["product_id"]})).first() is None:
            raise TermProductNotShared()
    await db.execute(_SET_SHARE, {"share_status": "requested", "card_id": card_id, "owner_key": owner_key})
    return Change(card_id, "approved", card["share_status"], "approved", "requested")


async def withdraw_card(db: AsyncSession, owner_key: int, card_id: int) -> Change:
    card = await _lock(db, owner_key, card_id, "approved")
    if card["share_status"] != "requested":
        raise TermWrongStatus()
    await db.execute(_SET_SHARE, {"share_status": "none", "card_id": card_id, "owner_key": owner_key})
    return Change(card_id, "approved", "requested", "approved", "none")


# ---------------------------------------------------------------------------
# 提案の確認（運営の文脈で呼ぶ）
# ---------------------------------------------------------------------------


async def list_proposals(db: AsyncSession, *, limit: int, offset: int) -> tuple[list[dict], int]:
    total = (await db.execute(_COUNT_PROPOSALS)).scalar_one()
    rows = (await db.execute(_SELECT_PROPOSALS, {"limit": limit, "offset": offset})).mappings().all()
    words: dict[int, list[dict]] = {}
    if rows:
        params = {"ids": [row["id"] for row in rows]}
        for word in (await db.execute(_SELECT_PROPOSAL_WORDS, params)).mappings().all():
            words.setdefault(word["card_id"], []).append(
                {"lang": word["lang"], "role": word["role"], "word": word["word"]}
            )
    items = []
    for row in rows:
        item = dict(row)
        item["card_id"] = item.pop("id")
        item["words"] = words.get(item["card_id"], [])
        items.append(item)
    return items, total


async def _lock_proposal(db: AsyncSession, card_id: int):
    row = (await db.execute(_LOCK_PROPOSAL, {"card_id": card_id})).mappings().first()
    if row is None:
        raise TermNotFound()
    if row["share_status"] != "requested":
        raise TermWrongStatus()
    return row


async def approve_proposal(db: AsyncSession, card_id: int, user_id: int, expected_updated_at: datetime) -> int:
    """全社共通のカードを新しく作って認め、元の行の share_status を approved にする。新しい番号を返す。

    写すのは kind・状態の定義の番号・商品の番号・語だけ。会社・人・メモ・元の番号は写さない。
    """
    proposal = await _lock_proposal(db, card_id)
    if proposal["updated_at"] != expected_updated_at:
        raise TermChanged()
    words = (await db.execute(_SELECT_PROPOSAL_CARD_WORDS, {"card_id": card_id})).mappings().all()
    data = TermCardIn(
        kind=proposal["kind"],
        condition_definition_id=proposal["condition_definition_id"],
        product_id=proposal["product_id"],
        words=[TermWordIn(lang=w["lang"], role=w["role"], word=w["word"]) for w in words],
    )
    created = await create_card(db, SHARED_OWNER, user_id, data)
    card = await _lock(db, SHARED_OWNER, created.card_id, "candidate")
    await _approve(db, SHARED_OWNER, created.card_id, user_id, card)
    await db.execute(_DECIDE_PROPOSAL, {"share_status": "approved", "card_id": card_id})
    return created.card_id


async def reject_proposal(db: AsyncSession, card_id: int) -> None:
    await _lock_proposal(db, card_id)
    await db.execute(_DECIDE_PROPOSAL, {"share_status": "rejected", "card_id": card_id})
