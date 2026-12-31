"""
backend/app/tasks/refresh_meta_tokens.py のユニットテスト。

Phase 1-E F1-S2: Page Access Token 60 日リフレッシュ Cron。

テスト戦略:
  - Celery ブローカー / Redis 不要。タスクのロジックを直接呼ぶ。
  - DB は MagicMock（dashboard.py のテストと同じ）。SQL クエリ単位ではなく、
    helper 関数（_select_*, _count_*, _record_audit, _update_token,
    _deactivate_config）をモックして orchestration を検証する。
  - Meta Graph API は `app.services.meta_graph.refresh_page_access_token`
    を `unittest.mock.patch` で差し替え（async 関数 → AsyncMock）。
  - 暗号化は実 Fernet 鍵でラウンドトリップを検証（テスト fixture で鍵を仕込む）。

カバー観点:
  1. SELECT クエリの生成（INTERVAL / page_token_expires_at NULL のケース）
  2. 成功フロー: Meta API 成功 → 暗号化更新 → audit_log 記録
  3. Meta API 失敗（API error）: audit_log 記録、is_active 不変
  4. Meta API 失敗（transport error）: audit_log 記録、is_active 不変
  5. 復号失敗: audit_log 記録、Graph API 呼ばない
  6. 連続 3 日失敗 → is_active=false 切替
  7. テナント分離（複数テナントを処理しても干渉なし）
  8. Celery beat schedule 登録確認

実行:
    pytest backend/tests/test_refresh_meta_tokens.py -v
"""

from __future__ import annotations

import os

# DB は使わないが、import 順で SQLite を保証
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from cryptography.fernet import Fernet


# -------------------------------------------------------------------------
# Fixtures
# -------------------------------------------------------------------------


@pytest.fixture
def fernet_env(monkeypatch):
    """METADATA_FERNET_KEY と META_APP_ID/SECRET を仕込む。"""
    from app.services import encryption

    encryption.reset_cache()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("METADATA_FERNET_KEY", key)
    monkeypatch.setenv("META_APP_ID", "test-app-id")
    monkeypatch.setenv("META_APP_SECRET", "test-secret")
    monkeypatch.delenv("META_GRAPH_API_VERSION", raising=False)
    yield
    encryption.reset_cache()


def _make_row(
    record_id: int = 10,
    tenant_id: int = 999,
    page_id: str = "page-1",
    page_name: str = "Test Page",
    encrypted_token: bytes = b"placeholder",
    page_token_expires_at: datetime | None = None,
    last_token_refreshed_at: datetime | None = None,
    connected_at: datetime | None = None,
) -> dict:
    """tenant_meta_config の SELECT 行を模した dict。"""
    return {
        "id": record_id,
        "tenant_id": tenant_id,
        "page_id": page_id,
        "page_name": page_name,
        "page_access_token_encrypted": encrypted_token,
        "page_token_expires_at": page_token_expires_at,
        "last_token_refreshed_at": last_token_refreshed_at,
        "connected_at": connected_at or datetime.now(timezone.utc),
    }


# -------------------------------------------------------------------------
# 1. Configuration / Beat schedule
# -------------------------------------------------------------------------


class TestConfiguration:
    """設定値・Beat schedule 登録のテスト。"""

    def test_constants_have_expected_values(self):
        from app.tasks import refresh_meta_tokens as m

        assert m.EXPIRES_WITHIN_DAYS == 10
        assert m.LAST_REFRESH_OLDER_THAN_DAYS == 50
        assert m.CONSECUTIVE_FAILURE_THRESHOLD == 3
        assert m.CONSECUTIVE_FAILURE_WINDOW_DAYS == 3
        assert m.ACTION_REFRESHED == "meta_token_refreshed"
        assert m.ACTION_REFRESH_FAILED == "meta_token_refresh_failed"
        assert m.ACTION_DEACTIVATED == "meta_token_auto_deactivated"
        assert m.ACTION_CHECKED == "meta_token_checked"

    def test_beat_schedule_registered_in_celery_app(self):
        """celery_app.beat_schedule に refresh-meta-page-tokens が登録されている。"""
        from app.celery_app import celery_app

        schedule = celery_app.conf.beat_schedule
        assert "refresh-meta-page-tokens" in schedule
        entry = schedule["refresh-meta-page-tokens"]
        assert entry["task"] == "app.tasks.refresh_meta_tokens.refresh_all_meta_page_tokens"
        # crontab の hour は frozenset で持たれる
        cron = entry["schedule"]
        assert 3 in cron.hour
        assert 0 in cron.minute

    def test_task_module_registered_in_include(self):
        from app.celery_app import celery_app

        assert "app.tasks.refresh_meta_tokens" in celery_app.conf.include


# -------------------------------------------------------------------------
# 2. _refresh_one_row: 成功 / 失敗ロジック
# -------------------------------------------------------------------------


_SECRET_TOKEN = "test-token-current-AAAA"
_NEW_TOKEN = "test-token-new-BBBB"


def _info(*, valid=True, type_="PAGE", expires_at=None, profile_id="page-1") -> dict:
    """inspect_token の返りを模す。expires_at を省くと 5 日後（更新する側）。"""
    if expires_at is None:
        expires_at = int((datetime.now(timezone.utc) + timedelta(days=5)).timestamp())
    return {"is_valid": valid, "type": type_, "expires_at": expires_at, "profile_id": profile_id}


def _api_error(code: int = 190, message: str = "Invalid OAuth access token."):
    from app.services.meta_graph import MetaGraphAPIError

    return MetaGraphAPIError(message, status_code=400, error_type="OAuthException", error_code=code)


class _Run:
    """_refresh_one_row を、Meta と DB を差し替えて 1 回流す。呼ばれた中身を覚える。"""

    def __init__(self, *, inspect, apps=None, refresh=None, failures=0, continuing=False,
                 expires_in_db=None, record_id=10, token=_SECRET_TOKEN):
        from app.services import encryption

        self.inspect = AsyncMock(side_effect=inspect if isinstance(inspect, list) else [inspect])
        self.apps = AsyncMock(side_effect=[apps if apps is not None else []])
        self.refresh = AsyncMock(side_effect=[refresh if refresh is not None else {"access_token": _NEW_TOKEN}])
        self.failures = failures
        self.continuing = continuing
        self.audits: list[dict] = []
        self.row = _make_row(
            record_id=record_id,
            encrypted_token=encryption.encrypt(token).encode("ascii"),
            page_token_expires_at=expires_in_db,
        )

    def go(self) -> dict:
        from app.tasks import refresh_meta_tokens as m

        def _audit(s, schema, *, tenant_id, record_id, action, new_data=None):
            self.audits.append({"action": action, "record_id": record_id, "new_data": new_data})

        with patch.object(m, "_record_audit", _audit), \
             patch.object(m, "_count_recent_failures", return_value=self.failures), \
             patch.object(m, "_previous_outcome_was_failure", return_value=self.continuing), \
             patch.object(m, "_deactivate_config") as deactivate, \
             patch.object(m, "_update_token") as update, \
             patch.object(m, "_update_expiry") as update_expiry, \
             patch("app.services.meta_graph.inspect_token", new=self.inspect), \
             patch("app.services.meta_graph.get_page_subscribed_apps", new=self.apps), \
             patch("app.services.meta_graph.refresh_page_access_token", new=self.refresh):
            self.deactivate, self.update, self.update_expiry = deactivate, update, update_expiry
            self.result = m._refresh_one_row(MagicMock(), "tenant_999", self.row)
        return self.result

    def reasons(self) -> list:
        return [a["new_data"].get("reason") for a in self.audits]


class TestRefreshOneRowSuccess:
    """単一行の成功フローを検証。"""

    def test_happy_path_encrypts_and_updates(self, fernet_env):
        """期限が近い → 新しい札を調べて合格 → 暗号化して保存 → refreshed 記録。"""
        from app.services import encryption
        from app.tasks import refresh_meta_tokens as m

        new_expiry = int((datetime.now(timezone.utc) + timedelta(days=60)).timestamp())
        run = _Run(inspect=[_info(), _info(expires_at=new_expiry)])
        result = run.go()

        assert result["status"] == "refreshed"
        assert result["page_id"] == "page-1"
        run.refresh.assert_called_once_with(_SECRET_TOKEN)
        assert run.inspect.call_args_list[1].args == (_NEW_TOKEN,)
        kwargs = run.update.call_args.kwargs
        assert kwargs["record_id"] == 10
        assert encryption.decrypt(kwargs["encrypted_token_bytes"].decode("ascii")) == _NEW_TOKEN
        assert int(kwargs["new_expires_at"].timestamp()) == new_expiry
        assert [a["action"] for a in run.audits] == [m.ACTION_REFRESHED]

    def test_new_token_without_expiry_is_saved_with_null(self, fernet_env):
        run = _Run(inspect=[_info(), _info(expires_at=0)])
        assert run.go()["status"] == "refreshed"
        assert run.update.call_args.kwargs["new_expires_at"] is None

    def test_handles_memoryview_encrypted_token(self, fernet_env):
        """psycopg2 の bytea が memoryview で来ても正しく復号できる。"""
        run = _Run(inspect=[_info(), _info()])
        run.row["page_access_token_encrypted"] = memoryview(run.row["page_access_token_encrypted"])
        assert run.go()["status"] == "refreshed"
        run.refresh.assert_called_once_with(_SECRET_TOKEN)


class TestNoReplaceWhenNotNeeded:
    """K5: 期限なし・まだ先の札は替えない。"""

    def test_k5_no_expiry_is_not_refreshed_and_db_expiry_is_cleared(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        run = _Run(inspect=_info(expires_at=0),
                   expires_in_db=datetime.now(timezone.utc) + timedelta(days=3))
        assert run.go()["status"] == "checked"
        assert run.refresh.call_count == 0
        run.update.assert_not_called()
        assert run.update_expiry.call_args.kwargs["new_expires_at"] is None
        assert [a["action"] for a in run.audits] == [m.ACTION_CHECKED]
        assert run.audits[0]["new_data"]["type"] == "PAGE"

    def test_k5_no_expiry_with_empty_db_expiry_writes_nothing_else(self, fernet_env):
        run = _Run(inspect=_info(expires_at=0))
        assert run.go()["status"] == "checked"
        assert run.refresh.call_count == 0
        run.update_expiry.assert_not_called()

    def test_far_expiry_syncs_db_when_off_by_a_day_or_more(self, fernet_env):
        expiry = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=40)
        run = _Run(inspect=_info(expires_at=int(expiry.timestamp())),
                   expires_in_db=expiry - timedelta(days=2))
        assert run.go()["status"] == "checked"
        assert run.refresh.call_count == 0
        assert run.update_expiry.call_args.kwargs["new_expires_at"] == expiry

        same = _Run(inspect=_info(expires_at=int(expiry.timestamp())),
                    expires_in_db=expiry - timedelta(hours=1))
        same.go()
        same.update_expiry.assert_not_called()

    @pytest.mark.parametrize("value", ["soon", True, [1]])
    def test_non_numeric_expiry_changes_nothing(self, fernet_env, value):
        run = _Run(inspect={**_info(), "expires_at": value},
                   expires_in_db=datetime.now(timezone.utc) + timedelta(days=3))
        assert run.go()["status"] == "checked"
        assert run.refresh.call_count == 0
        run.update_expiry.assert_not_called()


class TestNeverDeactivateWithoutInvalidToken:
    """K2: 設定漏れ・通信の失敗・混雑・190 以外のエラーは、何回続いても切らない。"""

    @staticmethod
    def _cases():
        from app.services import meta_graph as g

        return {
            "config_missing": (g.MetaGraphConfigError("missing"), "app_config_missing"),
            "api_error": (_api_error(100), "meta_api_error"),
            "rate_limit": (g.MetaGraphRateLimitError("slow", status_code=429, error_code=4), "meta_api_error"),
            "timeout": (g.MetaGraphTimeoutError("timeout"), "meta_transport_error"),
            "transport": (g.MetaGraphTransportError("down"), "meta_transport_error"),
            "base_error": (g.MetaGraphError("other"), "meta_transport_error"),
        }

    @pytest.mark.parametrize(
        "case", ["config_missing", "api_error", "rate_limit", "timeout", "transport", "base_error"]
    )
    @pytest.mark.parametrize("stage", ["inspect", "refresh", "inspect_new"])
    def test_k2_errors_do_not_deactivate(self, fernet_env, case, stage):
        error, reason = self._cases()[case]
        kwargs = {
            "inspect": {"inspect": error},
            "refresh": {"inspect": _info(), "refresh": error},
            "inspect_new": {"inspect": [_info(), error]},
        }[stage]
        run = _Run(failures=10, **kwargs)
        result = run.go()
        assert result["status"] == "failed"
        assert result["reason"] == reason
        assert run.reasons() == [reason]
        run.deactivate.assert_not_called()
        run.update.assert_not_called()

    def test_k2_missing_app_secret_is_config_missing(self, fernet_env, monkeypatch):
        """差し替えずに流す: 秘密の鍵が無ければ Meta を呼ぶ前に app_config_missing。"""
        from app.services import encryption
        from app.tasks import refresh_meta_tokens as m

        monkeypatch.delenv("META_APP_SECRET")
        row = _make_row(encrypted_token=encryption.encrypt(_SECRET_TOKEN).encode("ascii"))
        with patch.object(m, "_record_audit") as audit, \
             patch.object(m, "_previous_outcome_was_failure", return_value=False), \
             patch.object(m, "_deactivate_config") as deactivate:
            result = m._refresh_one_row(MagicMock(), "tenant_999", row)
        assert result["reason"] == "app_config_missing"
        assert audit.call_args.kwargs["new_data"]["reason"] == "app_config_missing"
        deactivate.assert_not_called()

    @pytest.mark.parametrize("second", ["success", "other_error", "transport"])
    def test_invalid_but_second_check_not_190_is_inconsistent(self, fernet_env, second):
        from app.services.meta_graph import MetaGraphTransportError

        apps = {"success": [], "other_error": _api_error(100),
                "transport": MetaGraphTransportError("down")}[second]
        run = _Run(inspect=_info(valid=False), apps=apps, failures=10)
        result = run.go()
        assert result["reason"] == "token_check_inconsistent"
        assert run.reasons() == ["token_check_inconsistent"]
        run.deactivate.assert_not_called()


class TestRefreshOneRowFailure:
    """失敗フローのロジック検証。"""

    def test_invalid_token_below_threshold_is_recorded_only(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        run = _Run(inspect=_info(valid=False), apps=_api_error(190), failures=2)
        result = run.go()
        assert result["status"] == "failed"
        assert result["reason"] == "token_invalid"
        run.apps.assert_called_once_with("page-1", _SECRET_TOKEN)
        run.deactivate.assert_not_called()
        run.update.assert_not_called()
        assert [a["action"] for a in run.audits] == [m.ACTION_REFRESH_FAILED]
        assert run.audits[0]["new_data"]["meta_error"]["error_code"] == 190

    def test_three_consecutive_failures_deactivates(self, fernet_env):
        """token_invalid が 3 回 → is_active=false に倒し、deactivated audit を記録。"""
        from app.tasks import refresh_meta_tokens as m

        run = _Run(record_id=42, inspect=_info(valid=False), apps=_api_error(190),
                   failures=m.CONSECUTIVE_FAILURE_THRESHOLD)
        result = run.go()
        assert result["status"] == "deactivated"
        assert result["consecutive_failure_count"] == m.CONSECUTIVE_FAILURE_THRESHOLD
        assert run.deactivate.call_args.args[1:] == ("tenant_999", 42)
        assert any(a["action"] == m.ACTION_DEACTIVATED for a in run.audits)

    def test_decrypt_failure_audits_without_calling_meta(self, fernet_env):
        """暗号化トークンが現在の鍵で復号できない場合、Meta API は呼ばない。"""
        other_enc = Fernet(Fernet.generate_key()).encrypt(b"test-token-plain")
        run = _Run(inspect=_info())
        run.row["page_access_token_encrypted"] = other_enc
        result = run.go()
        assert result["status"] == "failed"
        assert result["reason"] == "decrypt_failed"
        run.inspect.assert_not_called()
        run.update.assert_not_called()
        run.deactivate.assert_not_called()
        assert run.reasons() == ["decrypt_failed"]

    def test_unexpected_token_type_audits_failed(self, fernet_env):
        """encrypted カラムが想定外型（int 等）なら復号せず failed audit。"""
        run = _Run(inspect=_info())
        run.row["page_access_token_encrypted"] = 12345
        result = run.go()
        assert result["status"] == "failed"
        assert result["reason"] == "encrypted_token_unexpected_type"
        run.inspect.assert_not_called()


class TestUnusableNewToken:
    """K6: 違うページ・違う種類・無効の札が返ったら、今の札を変えない。"""

    @pytest.mark.parametrize(
        "bad",
        [{"profile_id": "page-other"}, {"type_": "USER"}, {"valid": False}],
        ids=["other_page", "other_type", "invalid"],
    )
    def test_k6_current_token_is_untouched(self, fernet_env, bad):
        run = _Run(inspect=[_info(), _info(**bad)], failures=10)
        before = bytes(run.row["page_access_token_encrypted"])
        result = run.go()
        assert result["reason"] == "new_token_unusable"
        assert run.reasons() == ["new_token_unusable"]
        run.update.assert_not_called()
        run.update_expiry.assert_not_called()
        run.deactivate.assert_not_called()
        assert run.row["page_access_token_encrypted"] == before


class TestNotification:
    """K7: 知らせは 1 回の実行で 1 通まで。続いている失敗では送らない。文に札と鍵が無い。"""

    @staticmethod
    def _run_all(rows, *, inspect, continuing=False, failures=1, send=None):
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value.__iter__.side_effect = lambda: iter([(999,)])
        session.execute.return_value.scalar.return_value = "テスト商事"
        cm = MagicMock()
        cm.__enter__.return_value = session
        cm.__exit__.return_value = None
        send = send or MagicMock(return_value=True)
        with patch.object(m, "_get_sync_engine", return_value=MagicMock()), \
             patch("app.tasks.refresh_meta_tokens.sessionmaker", return_value=lambda: cm), \
             patch.object(m, "_select_refresh_targets", return_value=rows), \
             patch.object(m, "_record_audit"), \
             patch.object(m, "_count_recent_failures", return_value=failures), \
             patch.object(m, "_previous_outcome_was_failure", return_value=continuing), \
             patch.object(m, "_deactivate_config"), \
             patch("app.services.meta_graph.inspect_token", new=AsyncMock(side_effect=inspect)), \
             patch("app.services.meta_graph.get_page_subscribed_apps",
                   new=AsyncMock(side_effect=_api_error(190))), \
             patch("app.services.discord_notifier.notify_meta_token_events", new=send):
            result = m.refresh_all_meta_page_tokens()
        return result, send

    @staticmethod
    def _rows(n=2):
        from app.services import encryption

        return [
            _make_row(record_id=i, page_id=f"page-{i}", page_name=f"ページ{i}",
                      encrypted_token=encryption.encrypt(_SECRET_TOKEN).encode("ascii"))
            for i in range(1, n + 1)
        ]

    def test_k7_one_message_for_many_rows_without_secrets(self, fernet_env):
        from app.services.meta_graph import MetaGraphTransportError

        leak = MetaGraphTransportError(f"url?access_token={_SECRET_TOKEN}&client_secret=test-secret")
        result, send = self._run_all(self._rows(), inspect=[leak, leak])
        assert result["failed"] == 2
        assert send.call_count == 1
        text_ = "\n".join(send.call_args.args[0])
        assert "テスト商事" in text_ and "ページ1" in text_ and "ページ2" in text_
        assert _SECRET_TOKEN not in text_ and "test-secret" not in text_
        assert _SECRET_TOKEN not in str(result) and "test-secret" not in str(result)

    def test_k7_continuing_failure_is_not_sent(self, fernet_env):
        from app.services.meta_graph import MetaGraphTransportError

        down = MetaGraphTransportError("down")
        _, send = self._run_all(self._rows(), inspect=[down, down], continuing=True)
        send.assert_not_called()

    def test_k7_token_invalid_is_sent_every_night(self, fernet_env):
        _, send = self._run_all(self._rows(1), inspect=[_info(valid=False)], continuing=True)
        text_ = "\n".join(send.call_args.args[0])
        assert "あと2晩" in text_
        assert "チャンネル (Meta連携)" in text_

    def test_deactivation_is_sent(self, fernet_env):
        _, send = self._run_all(self._rows(1), inspect=[_info(valid=False)], continuing=True, failures=3)
        assert "切りました" in "\n".join(send.call_args.args[0])

    def test_unexpected_exception_is_sent_without_detail(self, fernet_env):
        _, send = self._run_all(self._rows(1), inspect=[RuntimeError(_SECRET_TOKEN)])
        text_ = "\n".join(send.call_args.args[0])
        assert "RuntimeError" in text_ and _SECRET_TOKEN not in text_

    def test_nothing_to_tell_sends_nothing(self, fernet_env):
        _, send = self._run_all(self._rows(1), inspect=[_info(expires_at=0)])
        send.assert_not_called()

    def test_send_failure_does_not_fail_the_task(self, fernet_env):
        send = MagicMock(side_effect=RuntimeError("discord down"))
        result, _ = self._run_all(self._rows(1), inspect=[_info(valid=False)], send=send)
        assert result["failed"] == 1

    def test_notifier_posts_once_and_skips_without_url(self, monkeypatch):
        from app.services import discord_notifier as d

        monkeypatch.delenv("ADMIN_NOTIFICATION_DISCORD_WEBHOOK", raising=False)
        with patch.object(d.httpx, "Client") as client:
            assert d.notify_meta_token_events(["a"]) is False
            client.assert_not_called()

        monkeypatch.setenv("ADMIN_NOTIFICATION_DISCORD_WEBHOOK", "https://example.invalid/hook")
        with patch.object(d.httpx, "Client") as client:
            post = client.return_value.__enter__.return_value.post
            post.return_value.status_code = 204
            assert d.notify_meta_token_events(["x" * 500 for _ in range(10)]) is True
        assert post.call_count == 1
        content = post.call_args.kwargs["json"]["content"]
        assert len(content) <= d._MAX_MESSAGE_CHARS and "ほか" in content


class TestInspectToken:
    """meta_graph.inspect_token の返り。"""

    @staticmethod
    async def _call(payload):
        import httpx
        from app.services import meta_graph

        captured: dict = {}

        def handler(req):
            captured["path"] = req.url.path
            captured["params"] = dict(req.url.params)
            return httpx.Response(200, json=payload)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await meta_graph.inspect_token("test-token-x", client=client), captured

    @pytest.mark.asyncio
    async def test_returns_only_four_keys(self, fernet_env):
        result, captured = await self._call({"data": {
            "is_valid": True, "type": "PAGE", "expires_at": 0, "profile_id": "p1", "scopes": ["a"],
        }})
        assert result == {"is_valid": True, "type": "PAGE", "expires_at": 0, "profile_id": "p1"}
        assert captured["path"].endswith("/debug_token")
        assert captured["params"] == {"input_token": "test-token-x",
                                      "access_token": "test-app-id|test-secret"}

    @pytest.mark.asyncio
    @pytest.mark.parametrize("payload", [{}, {"data": {}}, {"data": {"is_valid": "true"}}, {"data": []}])
    async def test_non_boolean_is_valid_raises_transport_error(self, fernet_env, payload):
        from app.services.meta_graph import MetaGraphTransportError

        with pytest.raises(MetaGraphTransportError):
            await self._call(payload)


# -------------------------------------------------------------------------
# 3. _process_tenant: テナント分離
# -------------------------------------------------------------------------


class TestProcessTenantIsolation:
    """テナント別 schema search_path の設定 / テナント間の独立性検証。"""

    def test_sets_search_path_and_tenant_id(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value.mappings.return_value.all.return_value = []

        with patch.object(m, "_select_refresh_targets", return_value=[]):
            summary = m._process_tenant(session, tenant_id=4)

        # 最初の 2 回の execute() は SET search_path と SET app.tenant_id
        first_call = session.execute.call_args_list[0].args[0].text
        assert "SET search_path = tenant_004" in first_call
        second_call = session.execute.call_args_list[1].args[0].text
        assert "SET app.tenant_id = '4'" in second_call

        assert summary["tenant_id"] == 4
        assert summary["scanned"] == 0

    def test_aggregates_results_per_tenant(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        rows = [
            _make_row(record_id=1, page_id="p1"),
            _make_row(record_id=2, page_id="p2"),
            _make_row(record_id=3, page_id="p3"),
        ]
        # 1 件成功、1 件失敗、1 件 deactivated
        side_effects = [
            {"status": "refreshed", "page_id": "p1"},
            {"status": "failed", "page_id": "p2", "reason": "x"},
            {"status": "deactivated", "page_id": "p3", "consecutive_failure_count": 3},
        ]

        with patch.object(m, "_select_refresh_targets", return_value=rows), \
             patch.object(m, "_refresh_one_row", side_effect=side_effects):
            summary = m._process_tenant(MagicMock(), tenant_id=999)

        assert summary["scanned"] == 3
        assert summary["refreshed"] == 1
        assert summary["failed"] == 1
        assert summary["deactivated"] == 1

    def test_unexpected_exception_in_one_row_does_not_stop_batch(self, fernet_env):
        """1 行で想定外 Exception が出ても残り行を処理する。"""
        from app.tasks import refresh_meta_tokens as m

        rows = [_make_row(record_id=1), _make_row(record_id=2)]

        # 最初は throw、次は成功
        results = [{"status": "refreshed", "page_id": "p2"}]

        def _refresh_side(session, schema, row):
            if row["id"] == 1:
                raise RuntimeError("boom")
            return results.pop(0)

        with patch.object(m, "_select_refresh_targets", return_value=rows), \
             patch.object(m, "_refresh_one_row", side_effect=_refresh_side):
            summary = m._process_tenant(MagicMock(), tenant_id=999)

        assert summary["scanned"] == 2
        # 1 件失敗（unexpected）+ 1 件成功
        assert summary["refreshed"] == 1
        assert summary["failed"] == 1


# -------------------------------------------------------------------------
# 4. refresh_all_meta_page_tokens: 全体オーケストレーション
# -------------------------------------------------------------------------


class TestRefreshAllOrchestration:
    """全テナントを順に処理するエントリポイントのテスト。"""

    def test_iterates_active_tenants_only(self, fernet_env):
        """tenants.is_active=true のみを対象に列挙する SQL を発行する。"""
        from app.tasks import refresh_meta_tokens as m

        mock_engine = MagicMock()
        mock_session_cm = MagicMock()
        mock_session = MagicMock()
        mock_session_cm.__enter__.return_value = mock_session
        mock_session_cm.__exit__.return_value = None

        # tenants 一覧
        mock_session.execute.return_value = iter([(1,), (2,)])

        with patch.object(m, "_get_sync_engine", return_value=mock_engine), \
             patch("app.tasks.refresh_meta_tokens.sessionmaker",
                   return_value=lambda: mock_session_cm), \
             patch.object(m, "_process_tenant",
                          side_effect=[
                              {"tenant_id": 1, "scanned": 2, "refreshed": 2,
                               "failed": 0, "deactivated": 0, "rows": []},
                              {"tenant_id": 2, "scanned": 1, "refreshed": 0,
                               "failed": 1, "deactivated": 0, "rows": []},
                          ]):
            result = m.refresh_all_meta_page_tokens()

        assert result["tenants_processed"] == 2
        assert result["rows_scanned"] == 3
        assert result["refreshed"] == 2
        assert result["failed"] == 1
        assert result["deactivated"] == 0
        # tenants の SELECT クエリが 1 回発行されている
        select_sql = mock_session.execute.call_args_list[0].args[0].text
        assert "FROM tenants" in select_sql
        assert "is_active = true" in select_sql

    def test_continues_when_one_tenant_fails(self, fernet_env):
        """1 テナントの処理が例外でも他テナントを止めない。"""
        from app.tasks import refresh_meta_tokens as m

        mock_session = MagicMock()
        mock_session_cm = MagicMock()
        mock_session_cm.__enter__.return_value = mock_session
        mock_session_cm.__exit__.return_value = None
        mock_session.execute.return_value = iter([(1,), (2,), (3,)])

        with patch.object(m, "_get_sync_engine", return_value=MagicMock()), \
             patch("app.tasks.refresh_meta_tokens.sessionmaker",
                   return_value=lambda: mock_session_cm), \
             patch.object(m, "_process_tenant",
                          side_effect=[
                              {"tenant_id": 1, "scanned": 1, "refreshed": 1,
                               "failed": 0, "deactivated": 0, "rows": []},
                              RuntimeError("tenant 2 broken"),
                              {"tenant_id": 3, "scanned": 1, "refreshed": 1,
                               "failed": 0, "deactivated": 0, "rows": []},
                          ]):
            result = m.refresh_all_meta_page_tokens()

        # 3 テナント全てが処理（失敗した tenant 2 も集計に含まれる - #29 修正）
        assert result["tenants_processed"] == 3
        assert result["refreshed"] == 2
        # 失敗したテナントも failed カウントに反映される
        assert result["failed"] == 1
        # by_tenant に全 3 テナントのサマリが入る
        assert len(result["by_tenant"]) == 3


# -------------------------------------------------------------------------
# 5. SQL 文字列の構造検証（INTERVAL / NULL 条件）
# -------------------------------------------------------------------------


class TestSelectRefreshTargetsSQL:
    """_select_refresh_targets が発行する SQL の構造を検証。"""

    def test_sql_includes_expected_conditions(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        captured_sql: list = []

        def _execute(stmt, *args, **kwargs):
            # text() オブジェクトから .text 属性で文字列取得
            captured_sql.append(getattr(stmt, "text", str(stmt)))
            ret = MagicMock()
            ret.mappings.return_value.all.return_value = []
            return ret

        session = MagicMock()
        session.execute.side_effect = _execute

        m._select_refresh_targets(session, "tenant_999")

        assert len(captured_sql) == 1
        sql = captured_sql[0]
        # is_active=TRUE 条件
        assert "is_active = TRUE" in sql
        # 期限切れ間近 (10 日)
        assert "INTERVAL '10 days'" in sql
        # 最終リフレッシュから 50 日経過
        assert "INTERVAL '50 days'" in sql
        # NULL 安全
        assert "page_token_expires_at IS NULL" in sql
        assert "COALESCE(last_token_refreshed_at, connected_at)" in sql
        # スキーマ修飾
        assert "tenant_999.tenant_meta_config" in sql


# -------------------------------------------------------------------------
# 6. _count_recent_failures: 連続失敗カウントの仕様
# -------------------------------------------------------------------------


class TestCountRecentFailures:
    """audit_logs を遡る連続失敗カウントの SQL / ロジック検証。"""

    def test_sql_filters_by_record_and_actions(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value = iter([])

        m._count_recent_failures(session, "tenant_999", record_id=42)

        call = session.execute.call_args
        sql = call.args[0].text
        params = call.args[1]
        assert "tenant_999.audit_logs" in sql
        assert "table_name = 'tenant_meta_config'" in sql
        assert "INTERVAL '3 days'" in sql
        assert params["record_id"] == 42
        assert params["failed_action"] == m.ACTION_REFRESH_FAILED
        assert params["success_action"] == m.ACTION_REFRESHED
        assert params["checked_action"] == m.ACTION_CHECKED

    def test_counts_consecutive_until_success(self, fernet_env):
        """直近順に走査し、success が出たらそれ以降はカウントしない。"""
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value = iter([
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
            (m.ACTION_REFRESHED, None),
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
        ])
        assert m._count_recent_failures(session, "tenant_999", record_id=1) == 2

    def test_checked_record_also_stops_the_count(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value = iter([
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
            (m.ACTION_CHECKED, None),
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
        ])
        assert m._count_recent_failures(session, "tenant_999", record_id=1) == 1

    def test_counts_only_token_invalid(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value = iter([
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
            (m.ACTION_REFRESH_FAILED, "meta_transport_error"),
            (m.ACTION_REFRESH_FAILED, "meta_api_error"),
            (m.ACTION_REFRESH_FAILED, None),
            (m.ACTION_REFRESH_FAILED, "token_invalid"),
        ])
        assert m._count_recent_failures(session, "tenant_999", 1) == 2

    def test_zero_when_no_records(self, fernet_env):
        from app.tasks import refresh_meta_tokens as m

        session = MagicMock()
        session.execute.return_value = iter([])
        assert m._count_recent_failures(session, "tenant_999", 1) == 0


# -------------------------------------------------------------------------
# 7. meta_graph.refresh_page_access_token のヘルパ単体テスト
# -------------------------------------------------------------------------


class TestRefreshPageAccessTokenHelper:
    """app/services/meta_graph.refresh_page_access_token の動作。"""

    @pytest.mark.asyncio
    async def test_calls_oauth_endpoint_with_fb_exchange_token(self, fernet_env):
        import httpx
        from app.services import meta_graph

        captured: dict = {}

        def handler(req: httpx.Request) -> httpx.Response:
            captured["path"] = req.url.path
            captured["params"] = dict(req.url.params)
            return httpx.Response(
                200,
                json={"access_token": "refreshed-long-token", "expires_in": 5183944,
                      "token_type": "bearer"},
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            result = await meta_graph.refresh_page_access_token(
                "current-token-xyz", client=client
            )

        assert result["access_token"] == "refreshed-long-token"
        assert result["expires_in"] == 5183944
        assert result["token_type"] == "bearer"
        assert "/oauth/access_token" in captured["path"]
        assert captured["params"]["grant_type"] == "fb_exchange_token"
        assert captured["params"]["fb_exchange_token"] == "current-token-xyz"
        assert captured["params"]["client_id"] == "test-app-id"

    @pytest.mark.asyncio
    async def test_raises_on_empty_token(self, fernet_env):
        from app.services import meta_graph

        with pytest.raises(ValueError):
            await meta_graph.refresh_page_access_token("")

    @pytest.mark.asyncio
    async def test_raises_when_no_access_token_in_response(self, fernet_env):
        import httpx
        from app.services import meta_graph
        from app.services.meta_graph import MetaGraphTransportError

        def handler(req):
            return httpx.Response(200, json={"foo": "bar"})

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(MetaGraphTransportError):
                await meta_graph.refresh_page_access_token("t", client=client)

    @pytest.mark.asyncio
    async def test_meta_api_error_propagates(self, fernet_env):
        import httpx
        from app.services import meta_graph
        from app.services.meta_graph import MetaGraphAPIError

        def handler(req):
            return httpx.Response(
                400, json={"error": {"type": "OAuthException", "code": 190,
                                       "message": "Invalid OAuth access token."}}
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(MetaGraphAPIError) as exc_info:
                await meta_graph.refresh_page_access_token("t", client=client)
        assert exc_info.value.error_code == 190
