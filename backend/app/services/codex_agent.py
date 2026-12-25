"""ADR-1058: 担当の AI の容器を呼ぶ共通の部分（秘書と受信箱の翻訳で同じ）。

容器の宛先の配線はここ1か所（design.md §5-3）。容器は DB を持たない。失敗は理由（reason）の文字列で返し、
画面への番号や合図への読み替えは呼び手がする。本文と答えはここで記録しない。
"""

from __future__ import annotations

import os

import httpx

SECRETARY_AGENT_URL = os.getenv("SECRETARY_AGENT_URL", "http://secretary-agent:8090")
SECRETARY_CODEX_URL = os.getenv("SECRETARY_CODEX_URL", "http://secretary-codex:8090")


class AgentCallError(Exception):
    """容器の呼び出しの失敗。reason は timeout / not_ready / busy / auth_failed / cli_failed / tool_used / unreadable。"""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def agent_url(provider: str) -> str | None:
    """ADR-1058 段3: 担当表の provider → 容器の宛先（配線の正本はここ1か所。design.md §5-3）。

    ここに無い provider は容器が無いので None（呼び手は not_ready にする）。
    呼ぶたびにこのモジュールの値を読む（試験で宛先を差し替えられるように）。
    """
    return {"claude": SECRETARY_AGENT_URL, "codex": SECRETARY_CODEX_URL}.get(provider)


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
    if resp.status_code == 503:
        raise AgentCallError("not_ready")
    if resp.status_code == 429:
        raise AgentCallError("busy")
    if resp.status_code == 504:
        raise AgentCallError("timeout")
    if resp.status_code == 502:
        agent_code = None
        try:
            body = resp.json()
            if isinstance(body, dict):
                agent_code = body.get("code")
        except ValueError:
            pass
        if agent_code in ("auth_failed", "cli_failed", "tool_used"):
            raise AgentCallError(agent_code)
    raise AgentCallError("unreadable")


__all__ = ["AgentCallError", "SECRETARY_AGENT_URL", "SECRETARY_CODEX_URL", "agent_url", "post_to_agent"]
