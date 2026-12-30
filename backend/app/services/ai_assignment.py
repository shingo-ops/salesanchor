"""ADR-1058: AI の担当表を読む所（ここ1か所だけ。design.md §4-3）。

行が無ければ AiAssignmentMissing を上げる（既定値に逃げない）。
同期の接続を使う在庫の解析は get_ai_assignment_sync・read_line_extraction_model で読む（SQL は同じ）。
app.database は読まない（読むとエンジンを作るため。セッションは呼び手から受け取る）。
段2: 画面の一覧・切り替え・変えた記録もここに置く（担当表の SQL はこのファイルだけ）。確定（commit）は呼び手がする。
"""

from __future__ import annotations

from datetime import datetime
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

_SELECT_ASSIGNMENT_SQL = """
    SELECT c.provider, c.model
    FROM public.ai_job_assignments a
    JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    WHERE a.job_key = :job_key
"""


_SELECT_TENANT_ASSIGNMENT_SQL = """
    SELECT c.provider, c.model
    FROM public.ai_job_tenant_assignments a
    JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    WHERE a.tenant_id = :tenant_id AND a.job_key = :job_key
"""


class AiAssignment(NamedTuple):
    provider: str
    model: str


class AiAssignmentMissing(LookupError):
    """担当表に job_key の行が無い。"""


class AiProviderNotSupported(Exception):
    """担当の provider を、その仕事のコードが呼べない。"""


async def get_ai_assignment(db: AsyncSession, job_key: str, tenant_id: int | None = None) -> AiAssignment:
    """job_key の今の担当（provider・model）を返す。

    tenant_id を渡すと会社の行を先に読み、無ければ全社の行を読む（渡さなければ会社の行は読まない）。
    どちらにも行が無ければ AiAssignmentMissing。
    """
    row = None
    if tenant_id is not None:
        params = {"tenant_id": tenant_id, "job_key": job_key}
        row = (await db.execute(text(_SELECT_TENANT_ASSIGNMENT_SQL), params)).first()
    if row is None:
        row = (await db.execute(text(_SELECT_ASSIGNMENT_SQL), {"job_key": job_key})).first()
    if row is None:
        raise AiAssignmentMissing(job_key)
    return AiAssignment(provider=row[0], model=row[1])


def get_ai_assignment_sync(session: Session, job_key: str) -> AiAssignment:
    """get_ai_assignment の同期版（全社の行だけ）。行が無ければ AiAssignmentMissing。"""
    row = session.execute(text(_SELECT_ASSIGNMENT_SQL), {"job_key": job_key}).first()
    if row is None:
        raise AiAssignmentMissing(job_key)
    return AiAssignment(provider=row[0], model=row[1])


def read_line_extraction_model(session: Session) -> str:
    """在庫の解析で使う AI の名前。1つの仕事の初めに1回読み、下へ引数で渡す。

    解析は Gemini しか呼べないので、provider が gemini でなければ AiProviderNotSupported。
    """
    assignment = get_ai_assignment_sync(session, "line_extraction")
    if assignment.provider != "gemini":
        raise AiProviderNotSupported(f"line_extraction: provider={assignment.provider}")
    return assignment.model


# ---------------------------------------------------------------------------
# 段2: 画面（design.md §6・§6-1）
# ---------------------------------------------------------------------------

# 画面から全社の担当を切り替えられる仕事。在庫の解析と翻訳も担当表を読むが、ここには入れない（PUT は 409 not_wired）。
# 解析は選択肢が1つ。翻訳は、止めを外すと会社の行が無い会社を全社の設定で月額の ChatGPT に変えられる
# （docs/handoff/line-extraction-ai-ssot/design.md §5 の1）。
SWITCHABLE_JOB_KEYS: frozenset[str] = frozenset({"secretary_intent"})

_LIST_ASSIGNMENTS_SQL = """
    SELECT a.job_key, a.choice_id, c.provider, c.model
    FROM public.ai_job_assignments a
    JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    ORDER BY a.job_key
"""

# added_by_tenant_id が NULL の行（migration で足した）だけが全社のもの。会社の画面から足した行は混ぜない
_LIST_CHOICES_SQL = """
    SELECT id, job_key, provider, model
    FROM public.ai_job_choices
    WHERE added_by_tenant_id IS NULL
    ORDER BY job_key, id
"""

_LOCK_ASSIGNMENT_SQL = """
    SELECT choice_id
    FROM public.ai_job_assignments
    WHERE job_key = :job_key
    FOR UPDATE
"""

_CHOICE_OF_JOB_SQL = """
    SELECT provider
    FROM public.ai_job_choices
    WHERE id = :choice_id AND job_key = :job_key AND added_by_tenant_id IS NULL
"""

_UPDATE_ASSIGNMENT_SQL = """
    UPDATE public.ai_job_assignments
    SET choice_id = :choice_id, updated_by = :user_id, updated_at = now()
    WHERE job_key = :job_key
"""

_INSERT_HISTORY_SQL = """
    INSERT INTO public.ai_job_assignment_history (job_key, old_choice_id, new_choice_id, changed_by)
    VALUES (:job_key, :old_choice_id, :new_choice_id, :user_id)
"""

_LIST_HISTORY_SQL = """
    SELECT h.job_key,
           oc.provider AS old_provider, oc.model AS old_model,
           nc.provider AS new_provider, nc.model AS new_model,
           u.full_name AS changed_by_name, h.changed_by AS changed_by_id, h.changed_at,
           h.tenant_id, t.tenant_name
    FROM public.ai_job_assignment_history h
    JOIN public.ai_job_choices nc ON nc.id = h.new_choice_id
    LEFT JOIN public.ai_job_choices oc ON oc.id = h.old_choice_id
    LEFT JOIN public.users u ON u.id = h.changed_by
    LEFT JOIN public.tenants t ON t.id = h.tenant_id
    ORDER BY h.changed_at DESC, h.id DESC
    LIMIT :limit
"""

# ---- 会社ごとの翻訳（翻訳の3つをまとめて切り替える。design.md §3-4） ----

# 受信の和訳・受信の読み直し・送信の英訳。名前は便2a の表の CHECK と同じ。
TENANT_TRANSLATION_JOB_KEYS: tuple[str, ...] = (
    "translation_inbound",
    "translation_inbound_escalation",
    "translation_outbound",
)
TENANT_TRANSLATION_PROVIDERS: frozenset[str] = frozenset({"codex", "gemini", "openai"})
# チャット秘書の読み取り（会社ごとに選べる。ai-tenant-choice の design.md §4-1）
SECRETARY_JOB_KEY = "secretary_intent"
_SECRETARY_FEATURE_KEY = "secretary_chat"

# 会社の鍵でだけ動く AI。全社の担当には選べない（共通の鍵が無い）
_COMPANY_ONLY_PROVIDER = "openai"
# 月額の ChatGPT を使ってよい会社の印（tenant_features）
_CODEX_FEATURE_KEY = "codex_subscription"
# 切り替えと鍵の削除を会社ごとに1本ずつにする勧告ロックの1つ目の数（ADR-1096）
_TENANT_AI_LOCK_CLASS = 1096
_TENANT_AI_LOCK_SQL = "SELECT pg_advisory_xact_lock(CAST(:lock_class AS integer), CAST(:tenant_id AS integer))"

# 動いている会社を全部。担当の行が無い会社は job の欄が NULL の1行
_LIST_TENANT_ASSIGNMENTS_SQL = """
    SELECT t.id, t.tenant_name, a.job_key, c.provider, c.model
    FROM public.tenants t
    LEFT JOIN public.ai_job_tenant_assignments a ON a.tenant_id = t.id AND a.job_key = ANY(:job_keys)
    LEFT JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    WHERE t.is_active IS NOT FALSE
    ORDER BY t.id, a.job_key
"""

_ACTIVE_TENANT_SQL = "SELECT 1 FROM public.tenants WHERE id = :tenant_id AND is_active IS NOT FALSE"

_GLOBAL_TRANSLATION_SQL = """
    SELECT a.job_key, a.choice_id, c.provider, c.model
    FROM public.ai_job_assignments a
    JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    WHERE a.job_key = ANY(:job_keys)
"""

_TENANT_USES_PROVIDER_SQL = """
    SELECT 1
    FROM public.ai_job_tenant_assignments a
    JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    WHERE a.tenant_id = :tenant_id AND c.provider = :provider
    LIMIT 1
"""

_CODEX_TENANTS_SQL = """
    SELECT tenant_id FROM public.tenant_features WHERE feature_key = :feature_key AND enabled
"""

_LOCK_TENANT_ASSIGNMENTS_SQL = """
    SELECT job_key, choice_id
    FROM public.ai_job_tenant_assignments
    WHERE tenant_id = :tenant_id AND job_key = ANY(:job_keys)
    ORDER BY job_key
    FOR UPDATE
"""

_TENANT_FEATURE_SQL = """
    SELECT 1 FROM public.tenant_features
     WHERE tenant_id = :tenant_id AND feature_key = :feature_key AND enabled
"""

# 秘書の入口がある会社の今の担当（会社の行が無ければ全社の行）
_LIST_TENANT_SECRETARIES_SQL = """
    SELECT f.tenant_id,
           COALESCE(tc.provider, gc.provider) AS provider,
           COALESCE(tc.model, gc.model) AS model,
           a.choice_id IS NULL AS uses_global
    FROM public.tenant_features f
    LEFT JOIN public.ai_job_tenant_assignments a ON a.tenant_id = f.tenant_id AND a.job_key = :job_key
    LEFT JOIN public.ai_job_choices tc ON tc.id = a.choice_id AND tc.job_key = a.job_key
    LEFT JOIN public.ai_job_assignments g ON g.job_key = :job_key
    LEFT JOIN public.ai_job_choices gc ON gc.id = g.choice_id AND gc.job_key = g.job_key
    WHERE f.feature_key = :feature_key AND f.enabled
"""

_JOB_CHOICES_SQL = """
    SELECT provider, model FROM public.ai_job_choices
     WHERE job_key = :job_key AND added_by_tenant_id IS NULL ORDER BY id
"""

_CURATED_CODEX_SQL = """
    SELECT model FROM public.ai_job_choices
     WHERE job_key = ANY(:job_keys) AND provider = 'codex' AND added_by_tenant_id IS NULL
     GROUP BY model
    HAVING count(*) = :job_count
     ORDER BY min(id)
"""

# 会社の画面から足す（codex だけ。同じ AI を2社が同時に足しても1行）
_INSERT_TENANT_CODEX_CHOICE_SQL = """
    INSERT INTO public.ai_job_choices (job_key, provider, model, added_by_tenant_id)
    VALUES (:job_key, 'codex', :model, :tenant_id)
    ON CONFLICT (job_key, provider, model) DO NOTHING
"""

_CHOICE_ID_SQL = """
    SELECT id FROM public.ai_job_choices WHERE job_key = :job_key AND provider = :provider AND model = :model
"""

_GLOBAL_CHOICE_ID_SQL = "SELECT choice_id FROM public.ai_job_assignments WHERE job_key = :job_key"

# Gemini に戻す時は全社の行と同じ選択肢（全社の行が Gemini でなければ戻せない）
_GLOBAL_GEMINI_CHOICE_SQL = """
    SELECT c.id, c.model
    FROM public.ai_job_assignments a
    JOIN public.ai_job_choices c ON c.id = a.choice_id AND c.job_key = a.job_key
    WHERE a.job_key = :job_key AND c.provider = 'gemini'
"""

_PROVIDER_CHOICE_SQL = """
    SELECT id, model
    FROM public.ai_job_choices
    WHERE job_key = :job_key AND provider = :provider AND added_by_tenant_id IS NULL
    ORDER BY id DESC
    LIMIT 1
"""

_INSERT_TENANT_ASSIGNMENT_SQL = """
    INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id, updated_by)
    VALUES (:tenant_id, :job_key, :choice_id, :user_id)
"""

_UPDATE_TENANT_ASSIGNMENT_SQL = """
    UPDATE public.ai_job_tenant_assignments
    SET choice_id = :choice_id, updated_by = :user_id, updated_at = now()
    WHERE tenant_id = :tenant_id AND job_key = :job_key
"""

_INSERT_TENANT_HISTORY_SQL = """
    INSERT INTO public.ai_job_assignment_history (job_key, old_choice_id, new_choice_id, changed_by, tenant_id)
    VALUES (:job_key, :old_choice_id, :new_choice_id, :user_id, :tenant_id)
"""


class AiChoice(NamedTuple):
    choice_id: int
    provider: str
    model: str


class AiJobRow(NamedTuple):
    job_key: str
    choice_id: int
    provider: str
    model: str
    choices: tuple[AiChoice, ...]


class AiJobHistoryRow(NamedTuple):
    job_key: str
    old_provider: str | None
    old_model: str | None
    new_provider: str
    new_model: str
    changed_by_name: str | None
    changed_by_id: int | None
    changed_at: datetime
    tenant_id: int | None = None  # None は全社の担当
    tenant_name: str | None = None  # 会社が消えていれば None


class TenantJobAssignment(NamedTuple):
    job_key: str
    provider: str
    model: str


class TenantTranslationRow(NamedTuple):
    tenant_id: int
    tenant_name: str
    jobs: tuple[TenantJobAssignment, ...]
    uses_global: bool = False  # 会社の行が無い（全社の担当を使用中）

    @property
    def provider(self) -> str:
        """会社の今の担当。画面からは3つまとめて変えるので揃う。揃わない時は codex があれば codex。"""
        providers = {j.provider for j in self.jobs}
        return "codex" if "codex" in providers else next(iter(sorted(providers)))


class AiJobNotFound(LookupError):
    """担当表に job_key の行が無い（5つの仕事の外）。画面の API は 404 not_found。"""


class AiJobNotWired(Exception):
    """job_key は5つの中だが、今のコードが担当表を読まない仕事。画面の API は 409 not_wired。"""


class AiChoiceMismatch(ValueError):
    """choice_id がその job_key の選択肢ではない。画面の API は 422 choice_mismatch。"""


class AiSwitchNotAllowed(Exception):
    """会社の切り替えの条件を満たさない。code は key_missing・codex_not_allowed・secretary_not_enabled。画面の API は 409。"""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


async def lock_tenant_ai(db: AsyncSession, tenant_id: int) -> None:
    """会社ごとの勧告ロック（取引の終わりまで）。切り替えと鍵の削除が最初に取る。"""
    await db.execute(
        text(_TENANT_AI_LOCK_SQL), {"lock_class": _TENANT_AI_LOCK_CLASS, "tenant_id": int(tenant_id)}
    )


async def tenant_uses_provider(db: AsyncSession, tenant_id: int, provider: str) -> bool:
    """会社の担当の行のどれかが provider か（会社の行だけを見る。openai は全社の担当にならない）。"""
    params = {"tenant_id": int(tenant_id), "provider": provider}
    return (await db.execute(text(_TENANT_USES_PROVIDER_SQL), params)).first() is not None


async def codex_allowed_tenants(db: AsyncSession) -> frozenset[int]:
    """月額の ChatGPT を使ってよい会社。tenant_features は FORCE RLS なので運営の文脈で読む。"""
    rows = (await db.execute(text(_CODEX_TENANTS_SQL), {"feature_key": _CODEX_FEATURE_KEY})).all()
    return frozenset(row[0] for row in rows)


async def list_ai_jobs(db: AsyncSession) -> list[AiJobRow]:
    """担当表の全行（今の担当と、その仕事の選択肢）を job_key の順に返す。仕事の一覧はここから作る。

    会社の鍵でだけ動く openai は全社の担当に選べないので、選択肢に出さない。
    """
    choices: dict[str, list[AiChoice]] = {}
    for row in (await db.execute(text(_LIST_CHOICES_SQL))).all():
        if row[2] == _COMPANY_ONLY_PROVIDER:
            continue
        choices.setdefault(row[1], []).append(AiChoice(choice_id=row[0], provider=row[2], model=row[3]))
    return [
        AiJobRow(
            job_key=row[0],
            choice_id=row[1],
            provider=row[2],
            model=row[3],
            choices=tuple(choices.get(row[0], [])),
        )
        for row in (await db.execute(text(_LIST_ASSIGNMENTS_SQL))).all()
    ]


async def change_ai_assignment(db: AsyncSession, job_key: str, choice_id: int, user_id: int | None) -> bool:
    """担当を変え、履歴を1行書く（同じ取引。確定は呼び手）。変えた時 True、今と同じ choice_id なら何も書かず False。

    判定の順は 404 → 409 → 422 で、どれも書き込みより前（design.md §6-1）。
    今の行を FOR UPDATE で押さえてから old_choice_id を読む（2人が同時に変えても履歴の old がずれない）。
    """
    current = (await db.execute(text(_LOCK_ASSIGNMENT_SQL), {"job_key": job_key})).first()
    if current is None:
        raise AiJobNotFound(job_key)
    found = (await db.execute(text(_CHOICE_OF_JOB_SQL), {"choice_id": choice_id, "job_key": job_key})).first()
    # openai は共通の鍵が無いので、切り替えられる仕事かどうかより先に断る（ADR-1096）
    if found is not None and found[0] == _COMPANY_ONLY_PROVIDER:
        raise AiChoiceMismatch(choice_id)
    if job_key not in SWITCHABLE_JOB_KEYS:
        raise AiJobNotWired(job_key)
    if found is None:
        raise AiChoiceMismatch(choice_id)
    old_choice_id = current[0]
    if old_choice_id == choice_id:
        return False
    params = {"job_key": job_key, "choice_id": choice_id, "user_id": user_id}
    await db.execute(text(_UPDATE_ASSIGNMENT_SQL), params)
    await db.execute(
        text(_INSERT_HISTORY_SQL),
        {"job_key": job_key, "old_choice_id": old_choice_id, "new_choice_id": choice_id, "user_id": user_id},
    )
    return True


async def list_ai_job_history(db: AsyncSession, limit: int) -> list[AiJobHistoryRow]:
    """変えた記録を新しい順に limit 件。名前は users.full_name だけ（メール・username は読まない。K4）。"""
    rows = (await db.execute(text(_LIST_HISTORY_SQL), {"limit": limit})).all()
    return [AiJobHistoryRow(*row) for row in rows]


async def _global_translation(db: AsyncSession) -> dict[str, tuple[int, str, str]]:
    """翻訳の3つの全社の担当（job_key → 選択肢の番号・provider・model）。"""
    params = {"job_keys": list(TENANT_TRANSLATION_JOB_KEYS)}
    rows = (await db.execute(text(_GLOBAL_TRANSLATION_SQL), params)).all()
    return {row[0]: (row[1], row[2], row[3]) for row in rows}


async def list_tenant_translations(db: AsyncSession) -> list[TenantTranslationRow]:
    """動いている会社を全部、会社の番号の順に返す。行が無い会社は全社の担当を使用中として返す。"""
    grouped: dict[int, tuple[str, list[TenantJobAssignment]]] = {}
    translation_keys = {"job_keys": list(TENANT_TRANSLATION_JOB_KEYS)}
    for row in (await db.execute(text(_LIST_TENANT_ASSIGNMENTS_SQL), translation_keys)).all():
        jobs = grouped.setdefault(row[0], (row[1], []))[1]
        if row[2] is not None:
            jobs.append(TenantJobAssignment(row[2], row[3], row[4]))
    fallback = tuple(
        TenantJobAssignment(job_key, found[1], found[2])
        for job_key, found in sorted((await _global_translation(db)).items())
    )
    out: list[TenantTranslationRow] = []
    for tenant_id, (name, jobs) in grouped.items():
        if jobs:
            out.append(TenantTranslationRow(tenant_id, name, tuple(jobs)))
        elif fallback:
            out.append(TenantTranslationRow(tenant_id, name, fallback, uses_global=True))
    return out


async def translation_targets(db: AsyncSession, provider: str) -> dict[str, tuple[int, str]] | None:
    """翻訳の3つで provider を選んだ時に入る選択肢（job_key → 番号・モデル）。1つでも無ければ None。

    一覧の表示と切り替えの両方がこれを使う（表示と違うモデルを入れないため）。
    gemini は全社の担当（gemini でない仕事があれば None）、ほかは最新の選択肢。
    """
    targets: dict[str, tuple[int, str]] = {}
    for job_key in TENANT_TRANSLATION_JOB_KEYS:
        if provider == "gemini":
            found = (await db.execute(text(_GLOBAL_GEMINI_CHOICE_SQL), {"job_key": job_key})).first()
        else:
            params = {"job_key": job_key, "provider": provider}
            found = (await db.execute(text(_PROVIDER_CHOICE_SQL), params)).first()
        if found is None:
            return None
        targets[job_key] = (found[0], found[1])
    return targets


async def list_job_choices(db: AsyncSession, job_key: str) -> list[AiAssignment]:
    """job_key の選択肢の全部（追加した順）。"""
    rows = (await db.execute(text(_JOB_CHOICES_SQL), {"job_key": job_key})).all()
    return [AiAssignment(provider=row[0], model=row[1]) for row in rows]


class CodexModel(NamedTuple):
    """容器の一覧の1件（ログインで使える AI）。"""

    model: str
    name: str
    hidden: bool


class CodexOption(NamedTuple):
    model: str
    name: str
    verified: bool  # わが社が訳の質を確かめて migration で入れた


def codex_options(
    listed: list[CodexModel] | None, curated: list[str], curated_when_unlisted: list[str]
) -> list[CodexOption]:
    """選べる codex の AI を決める唯一の所（表示の口と切り替えの口の両方が使う）。

    一覧が取れた: hidden でない物の全部 ＋ 質を確かめた行のうち一覧にある物（hidden でも可）。
    取れない（None）: 質を確かめた行だけ。
    """
    if listed is None:
        return [CodexOption(model=m, name=m, verified=True) for m in curated_when_unlisted]
    verified = set(curated)
    return [
        CodexOption(model=m.model, name=m.name, verified=m.model in verified)
        for m in listed
        if not m.hidden or m.model in verified
    ]


async def curated_codex_models(db: AsyncSession, job_keys: tuple[str, ...]) -> list[str]:
    """job_keys の全部に質を確かめた codex の行がある AI（追加した順）。"""
    params = {"job_keys": list(job_keys), "job_count": len(job_keys)}
    return [row[0] for row in (await db.execute(text(_CURATED_CODEX_SQL), params)).all()]


async def ensure_tenant_codex_choices(
    db: AsyncSession, tenant_id: int, job_keys: tuple[str, ...] | list[str], model: str
) -> None:
    """選んだ codex の AI が選択肢に無い仕事に、会社の行として足す（切り替えと同じ取引。確定は呼び手）。"""
    for job_key in job_keys:
        await db.execute(
            text(_INSERT_TENANT_CODEX_CHOICE_SQL), {"job_key": job_key, "model": model, "tenant_id": int(tenant_id)}
        )


async def codex_switch_test_model(db: AsyncSession, tenant_id: int) -> str | None:
    """運営の画面が会社の翻訳を codex にする前に試すモデル。試さなくてよい時は None。

    None: 月額の印が無い（切り替えが断る）・選択肢が無い・もう3つとも同じ。
    """
    if tenant_id not in await codex_allowed_tenants(db):
        return None
    targets = await translation_targets(db, "codex")
    if targets is None:
        return None
    current = {}
    for job_key in TENANT_TRANSLATION_JOB_KEYS:
        current[job_key] = await get_company_assignment(db, job_key, tenant_id)
    if all(c is not None and (c.provider, c.model) == ("codex", targets[k][1]) for k, c in current.items()):
        return None
    return targets["translation_inbound"][1]


async def get_company_assignment(db: AsyncSession, job_key: str, tenant_id: int) -> AiAssignment | None:
    """会社の行だけを読む。無ければ None（全社の設定で動いている）。"""
    params = {"tenant_id": tenant_id, "job_key": job_key}
    row = (await db.execute(text(_SELECT_TENANT_ASSIGNMENT_SQL), params)).first()
    return None if row is None else AiAssignment(provider=row[0], model=row[1])


async def list_tenant_secretaries(db: AsyncSession) -> dict[int, tuple[str, str, bool]]:
    """秘書の入口がある会社の今の担当（provider・model・全社の設定か）。運営の文脈で読む。"""
    params = {"job_key": SECRETARY_JOB_KEY, "feature_key": _SECRETARY_FEATURE_KEY}
    rows = (await db.execute(text(_LIST_TENANT_SECRETARIES_SQL), params)).all()
    return {row[0]: (row[1], row[2], bool(row[3])) for row in rows if row[1] is not None}


async def tenant_has_feature(db: AsyncSession, tenant_id: int, feature_key: str) -> bool:
    """会社の印（tenant_features は FORCE RLS。運営かその会社の文脈で読む）。"""
    params = {"tenant_id": int(tenant_id), "feature_key": feature_key}
    return (await db.execute(text(_TENANT_FEATURE_SQL), params)).first() is not None


async def change_tenant_secretary(
    db: AsyncSession, tenant_id: int, provider: str, model: str, user_id: int | None
) -> bool:
    """1社のチャット秘書の担当を変え、履歴を1行書く（同じ取引。確定は呼び手）。変えた時 True。

    会社の行が無く、選んだ物が全社の担当と同じ時と、会社の行と同じ時は何も書かず False。
    """
    await lock_tenant_ai(db, tenant_id)
    if (await db.execute(text(_ACTIVE_TENANT_SQL), {"tenant_id": tenant_id})).first() is None:
        raise AiJobNotFound(tenant_id)
    if not await tenant_has_feature(db, tenant_id, _SECRETARY_FEATURE_KEY):
        raise AiSwitchNotAllowed("secretary_not_enabled")
    if provider == "codex" and not await tenant_has_feature(db, tenant_id, _CODEX_FEATURE_KEY):
        raise AiSwitchNotAllowed("codex_not_allowed")
    wanted = {"job_key": SECRETARY_JOB_KEY, "provider": provider, "model": model}
    found = (await db.execute(text(_CHOICE_ID_SQL), wanted)).first()
    if found is None:
        raise AiChoiceMismatch(model)
    choice_id = found[0]

    locked = {"tenant_id": tenant_id, "job_keys": [SECRETARY_JOB_KEY]}
    row = (await db.execute(text(_LOCK_TENANT_ASSIGNMENTS_SQL), locked)).first()
    old_choice_id = None if row is None else row[1]
    fallback = (await db.execute(text(_GLOBAL_CHOICE_ID_SQL), {"job_key": SECRETARY_JOB_KEY})).scalar()
    if choice_id == (fallback if old_choice_id is None else old_choice_id):
        return False
    params = {"tenant_id": tenant_id, "job_key": SECRETARY_JOB_KEY, "user_id": user_id}
    sql = _INSERT_TENANT_ASSIGNMENT_SQL if old_choice_id is None else _UPDATE_TENANT_ASSIGNMENT_SQL
    await db.execute(text(sql), {**params, "choice_id": choice_id})
    await db.execute(
        text(_INSERT_TENANT_HISTORY_SQL),
        # 記録の「前」は、会社の行が無ければ全社の担当
        {**params, "old_choice_id": fallback if old_choice_id is None else old_choice_id, "new_choice_id": choice_id},
    )
    return True


async def change_tenant_translation(
    db: AsyncSession, tenant_id: int, provider: str, user_id: int | None, model: str | None = None
) -> bool:
    """1社の翻訳の3つをまとめて provider へ変え、変えた仕事の数だけ履歴を書く（同じ取引。確定は呼び手）。

    どれか1つでも失敗したら例外を出す（呼び手は確定しないので全部戻る）。1つでも変えた時 True。
    呼び手は運営の文脈か、その会社の文脈を張っておく（印と鍵の表は FORCE RLS）。
    会社の行が無い会社は3行を作る。ただし選んだ物が今の全社の担当と3つとも同じなら何も書かない。
    model は codex の時だけ使う（無ければ質を確かめた既定。gemini と openai は指定できない決め方のまま）。
    """
    from app.services import ai_credentials  # noqa: PLC0415  (ai_credentials がこのモジュールを読むため)

    if provider not in TENANT_TRANSLATION_PROVIDERS:
        raise AiChoiceMismatch(provider)
    await lock_tenant_ai(db, tenant_id)
    if (await db.execute(text(_ACTIVE_TENANT_SQL), {"tenant_id": tenant_id})).first() is None:
        raise AiJobNotFound(tenant_id)
    if provider == "codex" and tenant_id not in await codex_allowed_tenants(db):
        raise AiSwitchNotAllowed("codex_not_allowed")
    if provider == _COMPANY_ONLY_PROVIDER:
        if not await ai_credentials.is_registered(db, tenant_id, _COMPANY_ONLY_PROVIDER):
            raise AiSwitchNotAllowed("key_missing")

    locked = {"tenant_id": tenant_id, "job_keys": list(TENANT_TRANSLATION_JOB_KEYS)}
    rows = (await db.execute(text(_LOCK_TENANT_ASSIGNMENTS_SQL), locked)).all()
    current = {row[0]: row[1] for row in rows}
    fallback = await _global_translation(db)

    if provider == "codex" and model is not None:
        targets = {}
        for job_key in TENANT_TRANSLATION_JOB_KEYS:
            wanted = {"job_key": job_key, "provider": provider, "model": model}
            chosen = (await db.execute(text(_CHOICE_ID_SQL), wanted)).first()
            if chosen is None:
                raise AiChoiceMismatch(model)
            targets[job_key] = chosen[0]
    else:
        found = await translation_targets(db, provider)
        if found is None:
            raise AiChoiceMismatch(provider)
        targets = {job_key: choice[0] for job_key, choice in found.items()}

    if not current and all(targets[k] == fallback.get(k, (None,))[0] for k in TENANT_TRANSLATION_JOB_KEYS):
        return False

    changed = False
    for job_key, choice_id in targets.items():
        old_choice_id = current.get(job_key)
        if old_choice_id == choice_id:
            continue
        params = {"tenant_id": tenant_id, "job_key": job_key, "user_id": user_id}
        sql = _INSERT_TENANT_ASSIGNMENT_SQL if old_choice_id is None else _UPDATE_TENANT_ASSIGNMENT_SQL
        await db.execute(text(sql), {**params, "choice_id": choice_id})
        if old_choice_id is None:
            old_choice_id = fallback.get(job_key, (None,))[0]  # 記録の「前」は全社の担当
        await db.execute(
            text(_INSERT_TENANT_HISTORY_SQL),
            {**params, "old_choice_id": old_choice_id, "new_choice_id": choice_id},
        )
        changed = True
    return changed


__all__ = [
    "CodexModel",
    "CodexOption",
    "codex_options",
    "codex_switch_test_model",
    "curated_codex_models",
    "ensure_tenant_codex_choices",
    "SECRETARY_JOB_KEY",
    "SWITCHABLE_JOB_KEYS",
    "change_tenant_secretary",
    "get_company_assignment",
    "list_job_choices",
    "list_tenant_secretaries",
    "tenant_has_feature",
    "translation_targets",
    "TENANT_TRANSLATION_JOB_KEYS",
    "TENANT_TRANSLATION_PROVIDERS",
    "TenantJobAssignment",
    "TenantTranslationRow",
    "change_tenant_translation",
    "list_tenant_translations",
    "AiSwitchNotAllowed",
    "codex_allowed_tenants",
    "lock_tenant_ai",
    "tenant_uses_provider",
    "AiAssignment",
    "AiAssignmentMissing",
    "AiProviderNotSupported",
    "get_ai_assignment_sync",
    "read_line_extraction_model",
    "AiChoice",
    "AiChoiceMismatch",
    "AiJobHistoryRow",
    "AiJobNotFound",
    "AiJobNotWired",
    "AiJobRow",
    "change_ai_assignment",
    "get_ai_assignment",
    "list_ai_job_history",
    "list_ai_jobs",
]
