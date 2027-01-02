"""ADR-1101: 用語カードの受け口と権限の試験（card-4b §3-7 の 9〜13、design.md §4 の G12・G19）。

SQLite。用語の読み書き（app/services/translation_term_cards.py）は AsyncMock に差し替える。
本物の PostgreSQL での試験は tests/test_translation_term_cards_pg.py。テストデータはすべて架空。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.auth.dependencies import require_super_admin
from app.routers import super_admin_translation_terms as operator_router
from app.routers import translation_terms as company_router
from app.services import translation_term_cards as tc

URL = "/api/v1/translation/terms"
OPERATOR_URL = "/api/v1/super-admin/translation-terms"
APP_DIR = Path(__file__).resolve().parents[1] / "app"
_T = datetime(2027, 1, 1, tzinfo=timezone.utc)
CARD = {"kind": "name", "words": [{"lang": "both", "role": "official", "word": "架空の語"}]}
EXPECTED = {"expected_updated_at": "2027-01-01T00:00:00Z"}
WRITERS = (
    "create_card", "add_word", "delete_word", "approve_card", "reject_card", "remove_card", "replace_card",
    "propose_card", "withdraw_card", "approve_proposal", "reject_proposal",
)  # fmt: skip

SEND_ENDPOINTS = [
    ("post", URL, CARD),
    ("post", f"{URL}/5/words", CARD["words"][0]),
    ("delete", f"{URL}/5/words/6", None),
]
MANAGE_ENDPOINTS = [
    ("post", f"{URL}/5/approve", EXPECTED),
    ("post", f"{URL}/5/reject", None),
    ("post", f"{URL}/5/remove", None),
    ("post", f"{URL}/5/replace", CARD),
    ("post", f"{URL}/5/propose", None),
    ("post", f"{URL}/5/withdraw", None),
]
OPERATOR_ENDPOINTS = [
    ("get", OPERATOR_URL, None),
    ("post", OPERATOR_URL, CARD),
    ("post", f"{OPERATOR_URL}/5/words", CARD["words"][0]),
    ("delete", f"{OPERATOR_URL}/5/words/6", None),
    ("post", f"{OPERATOR_URL}/5/approve", EXPECTED),
    ("post", f"{OPERATOR_URL}/5/reject", None),
    ("post", f"{OPERATOR_URL}/5/remove", None),
    ("post", f"{OPERATOR_URL}/5/replace", CARD),
    ("get", f"{OPERATOR_URL}/proposals", None),
    ("post", f"{OPERATOR_URL}/proposals/5/approve", EXPECTED),
    ("post", f"{OPERATOR_URL}/proposals/5/reject", None),
]


def _view(**over) -> dict:
    base = {
        "id": 5, "scope": "company", "kind": "name", "status": "candidate", "share_status": "none", "note": None,
        "condition_definition_id": None, "product_id": None, "master_ja": None, "master_en": None,
        "master_inactive": False, "words": [], "created_at": _T, "decided_at": None, "updated_at": _T,
    }  # fmt: skip
    base.update(over)
    return base


@pytest.fixture
def services(monkeypatch) -> dict:
    change = tc.Change(5, "candidate", "none", "approved", "none")
    mocks = {name: AsyncMock(return_value=change) for name in WRITERS}
    mocks["replace_card"].return_value = (change, change)
    mocks["approve_proposal"].return_value = 7
    mocks["get_card"] = AsyncMock(return_value=_view())
    mocks["list_cards"] = AsyncMock(return_value=([_view()], 1))
    mocks["list_proposals"] = AsyncMock(return_value=([], 0))
    for name, mock in mocks.items():
        monkeypatch.setattr(tc, name, mock)
    mocks["audit"] = AsyncMock()
    monkeypatch.setattr(company_router, "record_audit_log", mocks["audit"])
    monkeypatch.setattr(operator_router, "record_audit_log", mocks["audit"])
    return mocks


def _only(monkeypatch, *keys):
    async def _perms(db, tenant_id, user_id):
        return set(keys)

    monkeypatch.setattr("app.auth.dependencies.load_user_permissions", _perms)


async def _call(client, method: str, url: str, body):
    if body is None:
        return await client.request(method.upper(), url)
    return await client.request(method.upper(), url, json=body)


def _writes(services) -> int:
    return sum(services[name].await_count for name in WRITERS)


@pytest.mark.asyncio
async def test_sender_can_propose_but_not_decide(client, services, monkeypatch):
    _only(monkeypatch, "messaging.send")
    for method, url, body in SEND_ENDPOINTS:
        resp = await _call(client, method, url, body)
        assert resp.status_code in (200, 201), (url, resp.text)
    done = _writes(services)
    assert done == len(SEND_ENDPOINTS)
    for method, url, body in MANAGE_ENDPOINTS:
        resp = await _call(client, method, url, body)
        assert resp.status_code == 403, url
    assert _writes(services) == done


@pytest.mark.asyncio
async def test_viewer_can_only_list(client, services, monkeypatch):
    _only(monkeypatch, "messaging.view")
    resp = await client.get(URL)
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
    for method, url, body in SEND_ENDPOINTS + MANAGE_ENDPOINTS:
        resp = await _call(client, method, url, body)
        assert resp.status_code == 403, url
    assert _writes(services) == 0


@pytest.mark.asyncio
async def test_master_options_need_send_permission(client, services, monkeypatch):
    options = AsyncMock(return_value=[{"id": 1, "name_ja": "架空の状態", "name_en": None}])
    monkeypatch.setattr(tc, "list_master_options", options)
    url = f"{URL}/master-options?type=condition"
    _only(monkeypatch, "messaging.view")
    assert (await client.get(url)).status_code == 403
    assert options.await_count == 0
    _only(monkeypatch, "messaging.send")
    resp = await client.get(url)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"items": [{"id": 1, "name_ja": "架空の状態", "name_en": None}]}
    assert (await client.get(f"{URL}/master-options?type=series")).status_code == 422
    assert (await client.get(f"{URL}/master-options?type=product&q={'a' * 101}")).status_code == 422


@pytest.mark.asyncio
async def test_manager_can_decide_and_audit_has_no_words(client, services, monkeypatch):
    _only(monkeypatch, "translation.terms.manage")
    for method, url, body in MANAGE_ENDPOINTS:
        resp = await _call(client, method, url, body)
        assert resp.status_code == 200, (url, resp.text)
    assert services["audit"].await_count == len(MANAGE_ENDPOINTS) + 1  # 直すは古い方と新しい方の 2 件
    for call in services["audit"].await_args_list:
        assert call.kwargs["tenant_id"] == 999 and call.kwargs["record_id"] == 5
        assert set(call.kwargs["new_data"]) <= {"move", "status", "share_status", "new_card_id", "old_card_id"}
        assert set(call.kwargs["old_data"]) == {"status", "share_status"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc, status_code, code",
    [
        (tc.TermNotFound(), 404, "term_not_found"),
        (tc.TermWrongStatus(), 409, "term_wrong_status"),
        (tc.TermChanged(), 409, "term_changed"),
        (tc.TermWordDuplicate(), 409, "term_word_duplicate"),
        (tc.TermWordsIncomplete(), 409, "term_words_incomplete"),
        (tc.TermMasterNotFound(), 409, "term_master_not_found"),
        (tc.TermProductNotShared(), 409, "term_product_not_shared"),
    ],
)
async def test_reason_codes(client, services, exc, status_code, code):
    services["approve_card"].side_effect = exc
    resp = await client.post(f"{URL}/5/approve", json=EXPECTED)
    assert resp.status_code == status_code
    assert resp.json()["detail"] == code


@pytest.mark.asyncio
async def test_g12_company_user_cannot_use_operator_endpoints(client, services, monkeypatch):
    # require_super_admin は上書きしない: モックユーザーは is_super_admin が偽
    options = AsyncMock(return_value=[])
    monkeypatch.setattr(tc, "list_master_options", options)
    master_options = ("get", f"{OPERATOR_URL}/master-options?type=condition", None)
    for method, url, body in OPERATOR_ENDPOINTS + [master_options]:
        resp = await _call(client, method, url, body)
        assert resp.status_code == 403, url
    assert options.await_count == 0
    assert _writes(services) == 0
    assert services["list_cards"].await_count == 0 and services["list_proposals"].await_count == 0


@pytest.mark.parametrize(
    "path",
    [
        "routers/translation_terms.py",
        "routers/translation.py",
        "services/translation_terms.py",
        "services/translation_term_cards.py",
        "services/message_translator.py",
    ],
)
def test_g12_company_paths_never_set_operator_context(path):
    assert "set_operator_context" not in (APP_DIR / path).read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_proposal_fields_are_exactly_the_decided_ones(client, services):
    from app.main import app
    from tests.conftest import _mock_user

    app.dependency_overrides[require_super_admin] = _mock_user
    item = {
        "card_id": 5, "kind": "name", "condition_definition_id": None, "product_id": None, "master_ja": None,
        "master_en": None, "words": [{"lang": "both", "role": "official", "word": "架空の語"}], "updated_at": _T,
    }  # fmt: skip
    leaked = {**item, "tenant_id": 999, "note": "架空のメモ", "created_by": 999, "company_name": "架空の会社"}
    services["list_proposals"].return_value = ([leaked], 1)
    resp = await client.get(f"{OPERATOR_URL}/proposals")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"items", "total"}
    assert set(body["items"][0]) == set(item)
    assert set(body["items"][0]["words"][0]) == {"lang", "role", "word"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "words",
    [
        [{"lang": "ja", "role": "alias", "word": "\u00a0\u00a0\u3000"}],
        [{"lang": "ja", "role": "alias", "word": "あ"}],
        [{"lang": "ja", "role": "alias", "word": "12-34!"}],
        [{"lang": "ja", "role": "alias", "word": "あ" * 101}],
        [{"lang": "ja", "role": "alias", "word": "架空\x07の語"}],
        [{"lang": "ja", "role": "alias", "word": f"架空の語{n}"} for n in range(21)],
        [],
    ],
)
async def test_unusable_words_are_422(client, services, words):
    resp = await client.post(URL, json={"kind": "name", "words": words})
    assert resp.status_code == 422, resp.text
    assert services["create_card"].await_count == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("note", ["あ" * 201, "架空\nのメモ"])
async def test_bad_note_is_422(client, services, note):
    resp = await client.post(URL, json={**CARD, "note": note})
    assert resp.status_code == 422, resp.text
    assert services["create_card"].await_count == 0


def test_old_glossary_endpoints_are_gone():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert not [p for p in paths if p.startswith("/api/v1/translation/glossary")]
    assert "/api/v1/translation/outbound-preview" in paths
    assert "/api/v1/translation/outbound-confirm/{draft_id}" in paths
