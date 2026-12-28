"""ADR-1058: 担当の AI の容器を呼ぶ共通の部分（秘書と受信箱の翻訳で同じ）。

容器の宛先の配線はここ1か所（design.md §5-3）。容器は DB を持たない。失敗は理由（reason）の文字列で返し、
画面への番号や合図への読み替えは呼び手がする。本文と答えはここで記録しない。

会社ごとの ChatGPT のログイン（ADR-1096）の口（/accounts…）を呼ぶのもここ。
"""

from __future__ import annotations

import os

import httpx

from app.services.llm_budget import BILLED_TO_PLATFORM, BILLED_TO_TENANT

SECRETARY_AGENT_URL = os.getenv("SECRETARY_AGENT_URL", "http://secretary-agent:8090")
SECRETARY_CODEX_URL = os.getenv("SECRETARY_CODEX_URL", "http://secretary-codex:8090")

# 会社の番号を付けた頼みに、容器が返す「どのアカウントで動いたか」
ACCOUNT_TENANT = "tenant"
ACCOUNT_SHARED = "shared"
# 使用の記録で「誰のアカウントか分からない」値（番号を付けたのに account が返らない）
BILLED_TO_UNKNOWN = "unknown"
# 容器の /health を待つ上限（画面の一覧が容器を待って遅くならないように）
HEALTH_TIMEOUT_SECONDS = 2.0


class AgentCallError(Exception):
    """容器の呼び出しの失敗。reason は timeout / not_ready / busy / auth_failed / cli_failed / tool_used / unreadable。

    account は容器が失敗の答えに付けた値（tenant / shared）。付いていなければ None。
    """

    def __init__(self, reason: str, account: str | None = None) -> None:
        self.reason = reason
        self.account = account
        super().__init__(reason)


def account_of(body: object) -> str | None:
    """答えの account。tenant / shared でなければ None（推測しない）。"""
    value = body.get("account") if isinstance(body, dict) else None
    return value if value in (ACCOUNT_TENANT, ACCOUNT_SHARED) else None


def billed_to_for(account: str | None) -> str:
    """会社の番号を付けた頼みの billed_to（design.md §3-2）。番号を付けない頼みはこれを使わず platform。"""
    if account == ACCOUNT_TENANT:
        return BILLED_TO_TENANT
    if account == ACCOUNT_SHARED:
        return BILLED_TO_PLATFORM
    return BILLED_TO_UNKNOWN


def agent_url(provider: str) -> str | None:
    """ADR-1058 段3: 担当表の provider → 容器の宛先（配線の正本はここ1か所。design.md §5-3）。

    ここに無い provider は容器が無いので None（呼び手は not_ready にする）。
    呼ぶたびにこのモジュールの値を読む（試験で宛先を差し替えられるように）。
    """
    return {"claude": SECRETARY_AGENT_URL, "codex": SECRETARY_CODEX_URL}.get(provider)


def _json_or_none(resp: httpx.Response) -> object:
    try:
        return resp.json()
    except ValueError:
        return None


async def agent_health(url: str, timeout_seconds: float = HEALTH_TIMEOUT_SECONDS) -> dict | None:
    """容器の /health を読む。200 で JSON の dict なら返す。返らない・届かない・形が違えば None。"""
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            res = await client.get(f"{url}/health")
        body = res.json() if res.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
    return body if isinstance(body, dict) else None


async def post_to_agent(url: str, path: str, payload: bytes, timeout_seconds: float) -> dict:
    """容器の path へ payload（JSON のバイト列）を送り、200 の JSON を返す。失敗は AgentCallError。"""
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.post(
                f"{url}{path}",
                content=payload,
                headers={"Content-Type": "application/json"},
            )
    except httpx.TimeoutException:
        raise AgentCallError("timeout") from None
    except httpx.HTTPError:
        # 届かない・接続拒否など
        raise AgentCallError("not_ready") from None

    if resp.status_code == 200:
        try:
            return resp.json()
        except ValueError:
            raise AgentCallError("unreadable") from None
    body = _json_or_none(resp)
    account = account_of(body)
    if resp.status_code == 503:
        raise AgentCallError("not_ready", account)
    if resp.status_code == 429:
        raise AgentCallError("busy", account)
    if resp.status_code == 504:
        raise AgentCallError("timeout", account)
    if resp.status_code == 502:
        agent_code = body.get("code") if isinstance(body, dict) else None
        if agent_code in ("auth_failed", "cli_failed", "tool_used"):
            raise AgentCallError(agent_code, account)
    raise AgentCallError("unreadable", account)


async def call_accounts(
    method: str,
    path: str,
    *,
    timeout_seconds: float,
    json_body: dict | None = None,
    params: dict | None = None,
) -> tuple[int, dict]:
    """ChatGPT の容器のログインの口（と /health）を呼ぶ。返り値は (状態の番号, JSON の dict)。

    届かない・時間切れは AgentCallError。応答の中身（コード・アドレス）はここで記録しない。
    """
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.request(method, f"{SECRETARY_CODEX_URL}{path}", json=json_body, params=params)
    except httpx.TimeoutException:
        raise AgentCallError("timeout") from None
    except httpx.HTTPError:
        raise AgentCallError("not_ready") from None
    body = _json_or_none(resp)
    return resp.status_code, body if isinstance(body, dict) else {}


__all__ = [
    "ACCOUNT_SHARED",
    "ACCOUNT_TENANT",
    "BILLED_TO_UNKNOWN",
    "AgentCallError",
    "HEALTH_TIMEOUT_SECONDS",
    "SECRETARY_AGENT_URL",
    "SECRETARY_CODEX_URL",
    "account_of",
    "agent_health",
    "agent_url",
    "billed_to_for",
    "call_accounts",
    "post_to_agent",
]
