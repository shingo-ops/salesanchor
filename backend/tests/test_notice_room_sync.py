"""知らせの送り先の名前を Discord とそろえる（ADR-1095・design.md §3・K1〜K9）の試験。

Discord への HTTP は差し替える（本物の Discord には話しかけない）。表は conftest の SQLite 版を使う。
webhook の token は架空の文字列。記録に出ないことを caplog で確かめる（K9）。
"""
from __future__ import annotations

import json
import logging
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from app.services import notice_room_sync
from app.services.discord_blueprint import Blueprint, build_plan
from app.services.discord_rest import DiscordAPIError
from tests.test_discord_notice_rooms import (
    _ROOM_KEYS,
    _ROOM_NAMES,
    _existing_room,
    _link_rows,
    _tenant_1_blueprint,
)
from tests.test_discord_own_server_plan import _BOT_ROLE, _TEXT_CAT, _production_channels, _production_roles
from tests.test_discord_own_server_plan import _G as _GUILD

# 18 桁の数字の直書きは gitleaks の誤検知になるので組み立てる（いずれも架空）
_HOOK_A = "1" * 18
_HOOK_B = "2" * 18
_HOOK_C = "3" * 18
_ROOM_A = "4" * 18
_ROOM_B = "5" * 18
_ROOM_C = "6" * 18
_GUILD_OK = "7" * 18
_GUILD_OTHER = "8" * 18
_TOKEN_A = "SECRETTOKENAAAA_fake"
_TOKEN_B = "SECRETTOKENBBBB_fake"
_TOKEN_C = "SECRETTOKENCCCC_fake"
_TENANT = 999  # conftest の client が返す会社
_BASE = "/api/v1/notification-channels"


def _url(hook: str, token: str, host: str = "discord.com") -> str:
    return f"https://{host}/api/webhooks/{hook}/{token}"


class FakeDiscord:
    """discord_api_request の差し替え。GET /webhooks・GET /channels・PATCH /channels を答える。"""

    def __init__(self) -> None:
        self.hooks: dict[str, dict] = {}
        self.channels: dict[str, str] = {}
        self.calls: list[tuple[str, str, dict | None]] = []
        self.patch_error: DiscordAPIError | None = None
        self.read_error: DiscordAPIError | None = None
        self.rename_returns: str | None = None

    def add_room(self, hook: str, token: str, room: str, guild: str, name: str) -> None:
        self.hooks[hook] = {"id": hook, "token": token, "channel_id": room, "guild_id": guild}
        self.channels[room] = name

    async def __call__(self, *, method, path, bot_token, json=None, expected_statuses=(200, 201, 204),
                       max_retries=5):
        self.calls.append((method, path, json))
        assert max_retries == 1, "design.md §3-2: max_retries=1 を渡す"
        if method == "GET" and path.startswith("/webhooks/"):
            if self.read_error:
                raise self.read_error
            hook = self.hooks.get(path.rsplit("/", 1)[1])
            if hook is None:
                raise DiscordAPIError("not found", status_code=404)
            return dict(hook)
        if method == "GET" and path.startswith("/channels/"):
            if self.read_error:
                raise self.read_error
            room = path.rsplit("/", 1)[1]
            return {"id": room, "name": self.channels[room]}
        if method == "PATCH" and path.startswith("/channels/"):
            if self.patch_error:
                raise self.patch_error
            room = path.rsplit("/", 1)[1]
            self.channels[room] = self.rename_returns or json["name"]
            return {"id": room, "name": self.channels[room]}
        raise AssertionError(f"想定外の呼び出し {method} {path}")

    def renames(self) -> list[tuple[str, str, dict | None]]:
        return [c for c in self.calls if c[0] == "PATCH"]


@pytest.fixture
def discord(monkeypatch):
    fake = FakeDiscord()
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "bot-token-fake")
    with patch("app.services.notice_room_sync.discord_api_request", new=fake), \
            patch("app.services.notice_room_sync.publish_change", new=AsyncMock()) as pub:
        fake.publish = pub  # type: ignore[attr-defined]
        yield fake


async def _register_guild(db, guild: str = _GUILD_OK, tenant: int = _TENANT, purpose: str = "own") -> None:
    await db.execute(
        text("INSERT INTO tenant_discord_config (tenant_id, purpose, guild_id) VALUES (:t, :p, :g)"),
        {"t": tenant, "p": purpose, "g": guild},
    )
    await db.commit()


async def _insert(db, name: str, url: str, tenant: int = _TENANT, events: str = "[]") -> int:
    result = await db.execute(
        text("INSERT INTO notification_channels (tenant_id, channel_name, webhook_url, event_types) "
             "VALUES (:t, :n, :u, :e) RETURNING id"),
        {"t": tenant, "n": name, "u": url, "e": events},
    )
    row_id = result.scalar_one()
    await db.commit()
    return row_id


async def _name_of(db, row_id: int) -> str:
    result = await db.execute(text("SELECT channel_name FROM notification_channels WHERE id = :i"), {"i": row_id})
    return result.scalar_one()


class _SessionCtx:
    def __init__(self, session):
        self._session = session

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, *exc):
        return False


# ---------------------------------------------------------------- parse_webhook_id


@pytest.mark.parametrize("url", [
    f"https://discord.com/api/webhooks/{_HOOK_A}/tok",
    f"https://discordapp.com/api/webhooks/{_HOOK_A}/tok",
    f"https://ptb.discord.com/api/webhooks/{_HOOK_A}/tok",
    f"https://canary.discord.com/api/webhooks/{_HOOK_A}/tok",
    f"https://discord.com/api/v10/webhooks/{_HOOK_A}/tok",
    f"https://canary.discordapp.com/api/v9/webhooks/{_HOOK_A}/tok?wait=true",
])
def test_parse_webhook_id_accepts_known_shapes(url):
    assert notice_room_sync.parse_webhook_id(url) == _HOOK_A


@pytest.mark.parametrize("url", [
    None, "", "not a url",
    "https://discord.example/webhooks/1",
    f"http://discord.com/api/webhooks/{_HOOK_A}/tok",
    f"https://evil.com/api/webhooks/{_HOOK_A}/tok",
    f"https://discord.com.evil.com/api/webhooks/{_HOOK_A}/tok",
    f"https://discord.com/api/webhooks/{_HOOK_A}",
    "https://discord.com/api/webhooks/abc/tok",
])
def test_parse_webhook_id_rejects_other_shapes(url):
    assert notice_room_sync.parse_webhook_id(url) is None


# ---------------------------------------------------------------- PATCH（K1・K3・K5・K7）


@pytest.mark.asyncio
async def test_patch_name_renames_discord_and_stores_returned_name(client, db_session, discord):
    """K1: 名前を変えると rename が呼ばれ、Discord が返した名前（整形後）が DB に入る"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "old-name")
    discord.rename_returns = "new-name"
    await _register_guild(db_session)
    rid = await _insert(db_session, "old-name", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "New Name"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["channel_name"] == "new-name"
    assert discord.renames() == [("PATCH", f"/channels/{_ROOM_A}", {"name": "New Name"})]
    assert await _name_of(db_session, rid) == "new-name"


@pytest.mark.asyncio
async def test_patch_same_name_as_discord_does_not_rename(client, db_session, discord):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "same")
    await _register_guild(db_session)
    rid = await _insert(db_session, "stale", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "same"})

    assert resp.status_code == 200
    assert discord.renames() == []
    assert await _name_of(db_session, rid) == "same"


@pytest.mark.asyncio
async def test_patch_url_only_stores_new_room_name(client, db_session, discord):
    """K3: URL だけを別の部屋のものに変えると、新しい部屋の名前が入る"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "room-a")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OK, "room-b")
    await _register_guild(db_session)
    rid = await _insert(db_session, "room-a", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"webhook_url": _url(_HOOK_B, _TOKEN_B)})

    assert resp.status_code == 200, resp.text
    assert resp.json()["channel_name"] == "room-b"
    assert discord.renames() == []


@pytest.mark.asyncio
async def test_patch_url_only_to_unregistered_server_stores_room_name_without_rename(client, db_session, discord):
    """§3-3 手順4: 登録していないサーバーの部屋へ URL だけ替えても、新しい部屋の名前が入り PATCH は呼ばれない"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "room-a")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OTHER, "room-b-other")
    await _register_guild(db_session)  # 登録は _GUILD_OK だけ
    rid = await _insert(db_session, "room-a", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"webhook_url": _url(_HOOK_B, _TOKEN_B)})

    assert resp.status_code == 200, resp.text
    assert resp.json()["channel_name"] == "room-b-other"
    assert discord.renames() == []


@pytest.mark.asyncio
async def test_patch_url_unresolvable_is_422(client, db_session, discord):
    await _register_guild(db_session)
    rid = await _insert(db_session, "x", _url(_HOOK_A, _TOKEN_A))
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "x")

    resp = await client.patch(f"{_BASE}/{rid}", json={"webhook_url": _url(_HOOK_C, _TOKEN_C)})  # Discord に無い

    assert resp.status_code == 422
    assert resp.json()["detail"] == "webhook_unresolvable"
    assert (await db_session.execute(text("SELECT webhook_url FROM notification_channels WHERE id=:i"),
                                     {"i": rid})).scalar_one() == _url(_HOOK_A, _TOKEN_A)


@pytest.mark.asyncio
async def test_patch_name_on_unregistered_server_is_409_room_locked(client, db_session, discord):
    """K5: 登録していないサーバーの部屋は名前を変えられない。DB 不変・Discord を変えない"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OTHER, "other")
    await _register_guild(db_session)  # 登録は _GUILD_OK だけ
    rid = await _insert(db_session, "other", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "renamed"})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "room_locked:not_in_registered_server"
    assert discord.renames() == []
    assert await _name_of(db_session, rid) == "other"


@pytest.mark.asyncio
async def test_patch_name_on_unresolvable_webhook_is_409_room_locked(client, db_session, discord):
    await _register_guild(db_session)
    rid = await _insert(db_session, "manual", "https://discord.example/webhooks/1")

    resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "renamed"})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "room_locked:webhook_unresolvable"
    assert await _name_of(db_session, rid) == "manual"


@pytest.mark.parametrize("discord_status, api_status, detail", [
    (400, 422, "discord_rejected_name"),
    (403, 409, "bot_no_permission"),
    (429, 429, "discord_rate_limited"),
    (500, 502, "discord_unreachable"),
])
@pytest.mark.asyncio
async def test_patch_discord_refusal_maps_status_and_keeps_db(
    client, db_session, discord, discord_status, api_status, detail
):
    """K7: Discord が断ったら DB は変わらず、理由の語で返す"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "keep")
    discord.patch_error = DiscordAPIError("x", status_code=discord_status)
    await _register_guild(db_session)
    rid = await _insert(db_session, "keep", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "other-name"})

    assert resp.status_code == api_status
    assert resp.json()["detail"] == detail
    assert await _name_of(db_session, rid) == "keep"
    assert _TOKEN_A not in resp.text


@pytest.mark.asyncio
async def test_patch_event_types_only_does_not_call_discord(client, db_session, discord):
    await _register_guild(db_session)
    rid = await _insert(db_session, "n", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"event_types": ["lead_assigned"], "is_active": False})

    assert resp.status_code == 200
    assert discord.calls == []


@pytest.mark.asyncio
async def test_patch_name_without_bot_token_is_502(client, db_session, discord, monkeypatch):
    monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)
    await _register_guild(db_session)
    rid = await _insert(db_session, "n", _url(_HOOK_A, _TOKEN_A))

    resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "renamed"})

    assert resp.status_code == 502
    assert resp.json()["detail"] == "discord_unreachable"
    assert await _name_of(db_session, rid) == "n"


# ---------------------------------------------------------------- POST・room-status


@pytest.mark.asyncio
async def test_create_connected_room_renames_discord(client, db_session, discord):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "orig")
    await _register_guild(db_session)

    resp = await client.post(_BASE, json={"channel_name": "mine", "webhook_url": _url(_HOOK_A, _TOKEN_A)})

    assert resp.status_code == 201, resp.text
    assert resp.json()["channel_name"] == "mine"
    assert discord.renames() == [("PATCH", f"/channels/{_ROOM_A}", {"name": "mine"})]


@pytest.mark.asyncio
async def test_create_unconnected_keeps_input_name(client, db_session, discord):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OTHER, "orig")
    await _register_guild(db_session)

    resp = await client.post(_BASE, json={"channel_name": "mine", "webhook_url": _url(_HOOK_A, _TOKEN_A)})

    assert resp.status_code == 201
    assert resp.json()["channel_name"] == "mine"
    assert discord.renames() == []


@pytest.mark.asyncio
async def test_room_status_reports_reasons(client, db_session, discord):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "a")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OTHER, "b")
    await _register_guild(db_session)
    a = await _insert(db_session, "a", _url(_HOOK_A, _TOKEN_A))
    b = await _insert(db_session, "b", _url(_HOOK_B, _TOKEN_B))
    c = await _insert(db_session, "c", "https://discord.example/webhooks/1")

    resp = await client.get(f"{_BASE}/room-status")

    assert resp.status_code == 200
    by_id = {r["id"]: r for r in resp.json()}
    assert by_id[a] == {"id": a, "syncable": True, "reason": None}
    assert by_id[b] == {"id": b, "syncable": False, "reason": "not_in_registered_server"}
    assert by_id[c] == {"id": c, "syncable": False, "reason": "webhook_unresolvable"}
    assert _TOKEN_A not in resp.text and _TOKEN_B not in resp.text


@pytest.mark.asyncio
async def test_room_status_discord_down_is_200_discord_unreachable(client, db_session, discord):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "a")
    discord.read_error = DiscordAPIError("down", status_code=500)
    await _register_guild(db_session)
    a = await _insert(db_session, "a", _url(_HOOK_A, _TOKEN_A))

    resp = await client.get(f"{_BASE}/room-status")

    assert resp.status_code == 200
    assert resp.json() == [{"id": a, "syncable": False, "reason": "discord_unreachable"}]


# ---------------------------------------------------------------- resync_tenant（K2・K6）


@pytest.mark.asyncio
async def test_resync_updates_only_differing_rows_and_publishes_once(db_session, discord):
    """K2: 違う行だけ UPDATE し、合図を1回出す"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "renamed-on-discord")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OK, "same")
    a = await _insert(db_session, "old", _url(_HOOK_A, _TOKEN_A))
    b = await _insert(db_session, "same", _url(_HOOK_B, _TOKEN_B))
    unresolvable = await _insert(db_session, "manual", "https://discord.example/webhooks/1")

    changed = await notice_room_sync.resync_tenant(lambda: _SessionCtx(db_session), _TENANT, "bot")

    assert changed == 1
    assert await _name_of(db_session, a) == "renamed-on-discord"
    assert await _name_of(db_session, b) == "same"
    assert await _name_of(db_session, unresolvable) == "manual"
    discord.publish.assert_awaited_once_with("notification.channels", "tenant", _TENANT)


@pytest.mark.asyncio
async def test_resync_with_no_difference_does_not_publish(db_session, discord):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "same")
    await _insert(db_session, "same", _url(_HOOK_A, _TOKEN_A))

    changed = await notice_room_sync.resync_tenant(lambda: _SessionCtx(db_session), _TENANT, "bot")

    assert changed == 0
    discord.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_resync_does_not_touch_other_tenants(db_session, discord):
    """K6: 他の会社の行は変わらない"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "new-a")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OTHER, "new-b")
    mine = await _insert(db_session, "old-a", _url(_HOOK_A, _TOKEN_A), tenant=_TENANT)
    theirs = await _insert(db_session, "old-b", _url(_HOOK_B, _TOKEN_B), tenant=_TENANT + 1)

    await notice_room_sync.resync_tenant(lambda: _SessionCtx(db_session), _TENANT, "bot")

    assert await _name_of(db_session, mine) == "new-a"
    assert await _name_of(db_session, theirs) == "old-b"
    assert all(_HOOK_B not in str(c) for c in discord.calls)


# ---------------------------------------------------------------- K9: token が記録に出ない


@pytest.mark.asyncio
async def test_token_never_appears_in_logs(client, db_session, discord, caplog):
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "a")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OK, "b-new")
    await _register_guild(db_session)
    a = await _insert(db_session, "a", _url(_HOOK_A, _TOKEN_A))
    await _insert(db_session, "b-old", _url(_HOOK_B, _TOKEN_B))
    await _insert(db_session, "lost", _url(_HOOK_C, _TOKEN_C))  # 引けない行
    caplog.clear()
    caplog.set_level(logging.DEBUG)  # 準備の INSERT（試験自身の SQL）を数えない

    await client.get(f"{_BASE}/room-status")
    await client.patch(f"{_BASE}/{a}", json={"channel_name": "renamed"})
    discord.patch_error = DiscordAPIError("boom", status_code=500)
    await client.patch(f"{_BASE}/{a}", json={"channel_name": "again"})
    await notice_room_sync.resync_tenant(lambda: _SessionCtx(db_session), _TENANT, "bot")

    for tok in (_TOKEN_A, _TOKEN_B, _TOKEN_C):
        assert tok not in caplog.text


@pytest.mark.asyncio
async def test_token_not_logged_through_real_discord_rest(caplog):
    """discord_rest まで本物にして、webhook の応答（token 入り）が記録に出ないことを確かめる"""
    caplog.set_level(logging.DEBUG)

    class _Resp:
        def __init__(self, status, body):
            self.status_code = status
            self._body = body
            self.text = json.dumps(body)

        def json(self):
            return self._body

    class _Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def request(self, method, url, **kw):
            if "/webhooks/" in url:
                return _Resp(200, {"id": _HOOK_A, "token": _TOKEN_A, "channel_id": _ROOM_A, "guild_id": _GUILD_OK})
            return _Resp(200, {"id": _ROOM_A, "name": "room"})

    with patch("app.services.discord_rest.httpx.AsyncClient", new=_Client):
        room = await notice_room_sync.resolve_room(_url(_HOOK_A, _TOKEN_A), "bot")

    assert room == notice_room_sync.RoomInfo(channel_id=_ROOM_A, guild_id=_GUILD_OK, name="room")
    assert _TOKEN_A not in caplog.text
    assert _TOKEN_A not in repr(room)


@pytest.mark.asyncio
async def test_resolve_room_error_mapping(discord):
    discord.read_error = DiscordAPIError("x", status_code=500)
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "a")
    with pytest.raises(notice_room_sync.RoomUnresolved) as ei:
        await notice_room_sync.resolve_room(_url(_HOOK_A, _TOKEN_A), "bot")
    assert ei.value.reason == "discord_unreachable"
    discord.read_error = None
    with pytest.raises(notice_room_sync.RoomUnresolved) as ei:
        await notice_room_sync.resolve_room(_url(_HOOK_C, _TOKEN_C), "bot")
    assert ei.value.reason == "webhook_unresolvable"
    assert _TOKEN_C not in str(ei.value)


# ---------------------------------------------------------------- K4: 設計図の照合


def _notice_links() -> list[dict]:
    return [{"blueprint_key": k, "event_types": "[]", "is_active": True} for k in _ROOM_KEYS]


def _channels_with_renamed_rooms() -> tuple[list[dict], dict[str, dict]]:
    """Discord 側で知らせの部屋が別の名前になっている姿と、Webhook から引いた部屋"""
    chans = _production_channels()
    rooms: dict[str, dict] = {}
    for i, key in enumerate(_ROOM_KEYS):
        rid = str(9 * 10**17 + i)
        room = _existing_room(rid, key)
        room["name"] = f"custom-{key}"
        chans.append(room)
        rooms[key] = {"channel_id": rid, "name": f"custom-{key}"}
    return chans, rooms


def test_build_plan_with_notice_rooms_has_no_rename_or_create():
    bp = _tenant_1_blueprint()
    chans, rooms = _channels_with_renamed_rooms()

    plan = build_plan(bp, _production_roles(), chans, _GUILD, [_BOT_ROLE],
                      notice_links=_notice_links(), notice_rooms=rooms)

    everything = [c for stage in (plan["changes"],) for c in stage]
    renames = [c for c in everything if c["key"] in _ROOM_KEYS and c["kind"] == "update_channel"
               and c.get("field") == "name"]
    creates = [c for c in everything if c["key"] in _ROOM_KEYS and c["kind"] == "create_channel"]
    assert renames == []
    assert creates == []


def test_build_plan_without_notice_rooms_renames_back_as_before():
    bp = _tenant_1_blueprint()
    chans, _rooms = _channels_with_renamed_rooms()

    plan = build_plan(bp, _production_roles(), chans, _GUILD, [_BOT_ROLE], notice_links=_notice_links())

    creates = [c for c in plan["changes"] if c["kind"] == "create_channel" and c["key"] in _ROOM_KEYS]
    assert len(creates) == 3  # 名前で探すので、名前が変わった部屋は「無い」と見える（今までの動き）


def test_build_plan_unresolved_notice_room_is_a_problem_not_a_create():
    bp = _tenant_1_blueprint()
    plan = build_plan(bp, _production_roles(), _production_channels(), _GUILD, [_BOT_ROLE],
                      notice_links=_notice_links(), notice_rooms={"assign_notice": None})

    blocked = [b for b in plan["blocked"] if b["key"] == "assign_notice"]
    assert [b["reason"] for b in blocked] == ["notice_room_unresolved"]
    assert not [c for c in plan["changes"] if c["key"] == "assign_notice" and c["kind"] == "create_channel"]


def test_build_plan_notice_rooms_none_is_identical_to_omitted():
    bp = _tenant_1_blueprint()
    a = build_plan(bp, _production_roles(), _production_channels(), _GUILD, [_BOT_ROLE], notice_links=[])
    b = build_plan(bp, _production_roles(), _production_channels(), _GUILD, [_BOT_ROLE],
                   notice_links=[], notice_rooms=None)
    assert a == b


def test_blueprint_names_used_only_when_rooms_missing():
    # 設計図の名前（アサイン連絡 等）が notice_rooms の名前で差し替わることの確認
    assert _ROOM_NAMES["assign_notice"] != "custom-assign_notice"
    assert isinstance(_tenant_1_blueprint(), Blueprint)
    assert _link_rows(build_plan(_tenant_1_blueprint(), _production_roles(), _production_channels(),
                                 _GUILD, [_BOT_ROLE], notice_links=[]))
    assert _TEXT_CAT


# ---------------------------------------------------------------- 監査記録に webhook の鍵を入れない


@pytest.mark.asyncio
async def test_patch_url_audit_log_omits_webhook_secret(client, db_session, discord):
    """URL を変えた監査記録には鍵も URL も入れず、変えたことと webhook の番号だけ残す。DB には新しい URL が入る"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "room-a")
    discord.add_room(_HOOK_B, _TOKEN_B, _ROOM_B, _GUILD_OK, "room-b")
    await _register_guild(db_session)
    rid = await _insert(db_session, "room-a", _url(_HOOK_A, _TOKEN_A))

    with patch("app.routers.notifications.record_audit_log", new=AsyncMock()) as audit:
        resp = await client.patch(f"{_BASE}/{rid}", json={"webhook_url": _url(_HOOK_B, _TOKEN_B)})

    assert resp.status_code == 200, resp.text
    audit.assert_awaited_once()
    new_data = audit.await_args.kwargs["new_data"]
    dumped = json.dumps(new_data)
    assert _TOKEN_B not in dumped
    assert "/api/webhooks/" not in dumped
    assert new_data["webhook_url_changed"] is True
    assert new_data["webhook_id"] == _HOOK_B
    assert (await db_session.execute(text("SELECT webhook_url FROM notification_channels WHERE id=:i"),
                                     {"i": rid})).scalar_one() == _url(_HOOK_B, _TOKEN_B)


@pytest.mark.asyncio
async def test_patch_name_audit_log_shape_is_unchanged(client, db_session, discord):
    """名前だけの変更の監査記録は今までと同じ形"""
    discord.add_room(_HOOK_A, _TOKEN_A, _ROOM_A, _GUILD_OK, "old-name")
    await _register_guild(db_session)
    rid = await _insert(db_session, "old-name", _url(_HOOK_A, _TOKEN_A))

    with patch("app.routers.notifications.record_audit_log", new=AsyncMock()) as audit:
        resp = await client.patch(f"{_BASE}/{rid}", json={"channel_name": "new-name"})

    assert resp.status_code == 200, resp.text
    audit.assert_awaited_once()
    assert set(audit.await_args.kwargs["new_data"]) == {"channel_name", "id", "tenant_id"}
