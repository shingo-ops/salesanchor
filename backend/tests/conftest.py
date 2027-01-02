"""
テスト基盤（conftest.py）

SQLiteインメモリDBを使用してCRM APIをテストする。
PostgreSQL固有のスキーマ分離はモックし、認証もモックする。

前提: Docker/PostgreSQL不要。ローカルで即実行可能。

変更履歴:
  2026-04-16: Phase 1対応（leads/teams/roles テーブル追加、
    customers/deals の拡張カラム、require_permission のバイパス）
"""

import json
import os

# app.database が import される前に DATABASE_URL を SQLite に差し替える
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
# data_deletion / celery_app の import-time guard 用に管理者接続も同じ SQLite を使う。
os.environ.setdefault("ADMIN_DATABASE_URL", os.environ["DATABASE_URL"])
# 試験を台に分けても Celery の送り先を同じにする（docs/handoff/ci-pytest-durations/wait-cause-detail-2027-01-01.md）。
# CI は REDIS_URL があるので今の1台の流し方と同じ値、無い場所では memory を使う。
os.environ.setdefault("CELERY_BROKER_URL", os.environ.get("REDIS_URL") or "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", os.environ.get("REDIS_URL") or "cache+memory://")

# Sprint 2 Reviewer Out-of-scope #1 (PR #510 follow-up) は別 Issue で起票推奨。
# 本 PR では各テスト側 (test_super_admin_*.py / test_tenant_admin_*.py 等) で
#   os.getenv("TEST_PG_URL") or os.getenv("RLS_TEST_DATABASE_URL")
# の alias パターンに統一する方針 (各 test の skipif で対応済)。
# ここで env 補完 (TEST_PG_URL := RLS_TEST_DATABASE_URL) すると、
# 以前 skip されていた inventory 系テストが PG migration / seed 未投入の
# CI 環境で大量に失敗するため、env 補完は CI への migration 適用とセットで
# 別 PR で扱う。本 PR では各 test 側の or 連結のみで前進する。

from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# Python 3.14: mock.patch は target の親 package が submodule を attribute として
# 保持していることを要求する。app.auth.dependencies を先に import しておく。
import app.auth.dependencies  # noqa: F401

# PostgreSQL専用テスト（*_pg.py ファイル）向け DDL 定数
# SQLite用 conftest fixtures の suppliers テーブル（AUTOINCREMENT）とは別物。
# check_test_schema_dup.py の EXCLUDE_FILES 対象のため、ここに集約する。
_PUBLIC_SUPPLIERS_DDL = """
CREATE TABLE IF NOT EXISTS public.suppliers (
    id                       SERIAL PRIMARY KEY,
    supplier_code            VARCHAR(20) UNIQUE,
    name                     VARCHAR(255) NOT NULL,
    line_name                VARCHAR(255),
    supplier_type            VARCHAR(20) NOT NULL DEFAULT 'corporate',
    is_active                BOOLEAN NOT NULL DEFAULT TRUE,
    tenant_id                INTEGER,
    extraction_price_format  TEXT,
    extraction_qty_format    TEXT,
    extraction_order_pattern TEXT,
    extraction_default_unit  TEXT,
    extraction_notes         TEXT,
    extraction_state_format  TEXT,
    extraction_example_text  TEXT,
    extraction_ship_format   TEXT,
    extraction_layout_rules  TEXT,
    extraction_hard_cases    TEXT,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_suppliers_line_name_active_unique
    ON public.suppliers (line_name)
    WHERE line_name IS NOT NULL AND is_active = TRUE AND tenant_id IS NULL;
"""

# backend/tests/test_inbox_new_assignment_badge.py 向け DDL 定数
# 受信箱「新規」バッジ（担当になったが、まだ開いていない）の Acceptance
# Criteria テスト用 SQLite スキーマ。check_test_schema_dup.py の
# EXCLUDE_FILES 対象（=このファイル）に集約することで、テスト側の
# 本番テーブル定義コピーを減らす（docs/specs/process-hardening/design-pillar3.md §4-2）。
INBOX_BADGE_LEADS_DDL = """
    CREATE TABLE leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER NOT NULL DEFAULT 999,
        lead_code VARCHAR(20),
        customer_name VARCHAR(255) NOT NULL,
        company_name VARCHAR(255),
        email VARCHAR(255),
        phone VARCHAR(50),
        channel_type VARCHAR(30),
        initiative VARCHAR(10),
        type VARCHAR(50),
        status VARCHAR(50) DEFAULT 'lead',
        temperature VARCHAR(20),
        estimated_scale VARCHAR(20),
        customer_type VARCHAR(50),
        response_speed VARCHAR(20),
        monthly_forecast NUMERIC(15, 2),
        amount NUMERIC(15, 2),
        currency VARCHAR(10) DEFAULT 'JPY',
        expected_close_date DATE,
        prospect_rank VARCHAR(10),
        assigned_to INTEGER,
        assignment_opened_at TIMESTAMP,
        converted_deal_id INTEGER,
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        next_action VARCHAR(500),
        next_action_date DATE,
        challenge TEXT,
        meeting_memo TEXT,
        meeting_impression VARCHAR(50),
        cs_memo TEXT,
        sales_form VARCHAR(50),
        competitor_check BOOLEAN NOT NULL DEFAULT 0,
        per_order_amount NUMERIC(15, 2),
        monthly_frequency NUMERIC(10, 2),
        nickname VARCHAR(255),
        country VARCHAR(100),
        target_titles VARCHAR(500),
        messenger_link VARCHAR(1000),
        discord_id VARCHAR(255),
        instagram_link VARCHAR(1000),
        whatsapp_link VARCHAR(1000),
        discord_user_id VARCHAR(50),
        discord_dm_channel_id VARCHAR(50),
        discord_role_sync_status VARCHAR(20),
        discord_role_sync_at TIMESTAMP,
        discord_guild_channel_id VARCHAR(50)
    )
"""

# update_lead は（商談カルテ選択肢を一切触らなくても）最後に必ず
# sales_form_selections / sales_form_options を読みに行くため、空でも実体が必要。
INBOX_BADGE_SALES_FORM_OPTIONS_DDL = """
    CREATE TABLE tenant_sales_form_options (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER NOT NULL,
        label VARCHAR(100),
        value VARCHAR(100),
        sort_order INTEGER DEFAULT 0,
        is_active BOOLEAN NOT NULL DEFAULT 1
    )
"""

INBOX_BADGE_SALES_FORM_SELECTIONS_DDL = """
    CREATE TABLE lead_sales_form_selections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL,
        option_id INTEGER NOT NULL,
        other_text VARCHAR(500)
    )
"""

INBOX_BADGE_META_MESSAGES_DDL = """
    CREATE TABLE meta_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER NOT NULL,
        lead_id INTEGER,
        platform VARCHAR(20) NOT NULL DEFAULT 'messenger',
        sender_id VARCHAR(100) NOT NULL,
        sender_name VARCHAR(200),
        message_text TEXT,
        direction VARCHAR(10) NOT NULL DEFAULT 'inbound',
        raw_payload TEXT,
        message_id VARCHAR(100),
        recipient_id VARCHAR(100),
        messaging_type VARCHAR(20),
        message_tag VARCHAR(50),
        sent_by_staff_id INTEGER,
        error_code VARCHAR(50),
        error_message TEXT,
        seen_at TIMESTAMP,
        seen_by_staff_id INTEGER,
        page_id VARCHAR(50),
        attachment_url TEXT,
        attachment_type VARCHAR(20),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        deleted_at TIMESTAMP,
        is_manual BOOLEAN
    )
"""

# update_lead の担当者の会社照合（ensure_user_in_tenant）が読む public.users 相当。
# SQLite ではスキーマ修飾が使えないため、試験側で public.users を users に書き換えて流す。
INBOX_BADGE_USERS_DDL = """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        tenant_id INTEGER NOT NULL
    )
"""

# 会話の一覧が本人の public.users.message_display を読むための最小形。
# 使う側で ATTACH DATABASE ':memory:' AS public をしてから流す。
INBOX_MESSAGE_DISPLAY_USERS_DDL = """
    CREATE TABLE public.users (
        id INTEGER PRIMARY KEY,
        message_display VARCHAR(10)
    )
"""

# update_lead が is_registration_completed で読む companies / company_addresses の最小形
# （ADR-1091・既定の請求先の有無だけを見る）。
INBOX_BADGE_COMPANIES_DDL = """
    CREATE TABLE companies (
        id INTEGER PRIMARY KEY,
        lead_id INTEGER
    )
"""

INBOX_BADGE_COMPANY_ADDRESSES_DDL = """
    CREATE TABLE company_addresses (
        id INTEGER PRIMARY KEY,
        company_id INTEGER,
        address_type VARCHAR(20),
        is_default BOOLEAN
    )
"""

# engine fixture が順に execute する DDL 一式（leads → sales_form_options →
# sales_form_selections → meta_messages の順。外部キー的な参照順ではないが
# 元のテスト内の実行順を保つ）。
INBOX_BADGE_SQLITE_DDL = (
    INBOX_BADGE_LEADS_DDL,
    INBOX_BADGE_SALES_FORM_OPTIONS_DDL,
    INBOX_BADGE_SALES_FORM_SELECTIONS_DDL,
    INBOX_BADGE_META_MESSAGES_DDL,
    INBOX_BADGE_USERS_DDL,
    INBOX_BADGE_COMPANIES_DDL,
    INBOX_BADGE_COMPANY_ADDRESSES_DDL,
)

# test_sqlite_alter_table_does_not_support_add_column_if_not_exists 用:
# 「ALTER TABLE ... ADD COLUMN IF NOT EXISTS は SQLite に無い」という一般的事実を
# 確認するためだけの、本番スキーマとは無関係な最小テーブル。
INBOX_BADGE_GENERIC_SINGLE_COLUMN_DDL = "CREATE TABLE t (id INTEGER PRIMARY KEY)"

# test_a1_a2_column_guard_backfill_is_idempotent_across_redeploys 用:
# マイグレーション本体の「列が無いときだけ ALTER+UPDATE、あれば完全スキップ」
# という分岐ロジックを Python 側で再現するための最小 leads テーブル。
INBOX_BADGE_MINIMAL_LEADS_DDL = (
    "CREATE TABLE leads (id INTEGER PRIMARY KEY, assigned_to INTEGER)"
)

# test_a11_both_migration_and_tenant_service_have_new_column 用:
# backend/app/services/tenant.py 側の leads CREATE TABLE 定義を検索するための
# マーカー文字列。tenant.py 本体の記述と文字列として一致している必要がある
# （ズレると A11 の同期検査が静かに空振りする）。
INBOX_BADGE_TENANT_LEADS_CREATE_TABLE_MARKER = "CREATE TABLE IF NOT EXISTS {schema}.leads"


def _supplier_ssot_premigration(cursor, schema: str):
    """Pre-migration value operations for supplier SSOT.
    Copies tenant_suppliers → public.suppliers and maps supplier_channels UUID → INTEGER.
    Must be called BEFORE running 20260917_020000_supplier_ssot_migration.sql.
    Idempotent: skips if supplier_id is already INTEGER."""
    # Check if supplier_id is already INTEGER (conversion already done)
    cursor.execute("""
        SELECT a.atttypid = 'integer'::regtype::oid
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s
          AND c.relname = 'supplier_channels'
          AND a.attname = 'supplier_id'
          AND a.attnum > 0
    """, (schema,))
    row = cursor.fetchone()
    if row and row[0]:
        return  # Already INTEGER, skip
    # Also skip if supplier_channels table doesn't exist in this schema
    if not row:
        return
    # Step 1: Copy tenant_suppliers → public.suppliers
    cursor.execute(f"""
        INSERT INTO public.suppliers (supplier_code, name, line_name, supplier_type, is_active, created_at, updated_at)
        SELECT
            'SP-' || LPAD(SUBSTRING(ts.code FROM 3), 5, '0'),
            ts.name, ts.name, 'corporate', ts.is_active, ts.created_at, NOW()
        FROM {schema}.tenant_suppliers ts
        ON CONFLICT (supplier_code) DO UPDATE SET
            line_name = EXCLUDED.line_name
        WHERE public.suppliers.line_name IS NULL
    """)
    # Step 2: Add tmp column and map UUID → INTEGER
    cursor.execute(f"ALTER TABLE {schema}.supplier_channels ADD COLUMN IF NOT EXISTS supplier_int_id INTEGER")
    cursor.execute(f"""
        UPDATE {schema}.supplier_channels sc
        SET supplier_int_id = ps.id
        FROM {schema}.tenant_suppliers ts
        JOIN public.suppliers ps
          ON ps.supplier_code = 'SP-' || LPAD(SUBSTRING(ts.code FROM 3), 5, '0')
        WHERE ts.id = sc.supplier_id
    """)


# 国・type_master の seed 供給元は tests/seed_data.py に集約（PG の試験と共用。ADR-1007 段2）
from tests.seed_data import _load_country_seed_rows, _load_tcg_type_seed_rows  # noqa: E402

# pytest-asyncio 0.25+ で event_loop fixture の上書きは deprecated。
# asyncio_default_fixture_loop_scope = "function" の場合、session-scoped fixture は
# loop_scope="session" を明示することで専用のイベントループを確保する。


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def test_engine():
    """SQLiteインメモリエンジン"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    # SQLiteでNOW()を使えるようにし、Decimal型をサポートする + FK制約を有効化
    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_compat(dbapi_conn, connection_record):
        import datetime
        import sqlite3
        from decimal import Decimal
        dbapi_conn.create_function("NOW", 0, lambda: "2026-04-07 00:00:00+00:00")
        # PostgreSQL の LEAST（NULL 以外の最小値）。paid_at の未来日クランプ用
        dbapi_conn.create_function(
            "LEAST", -1,
            lambda *a: min((x for x in a if x is not None), default=None),
        )
        dbapi_conn.create_function("LPAD", 3, lambda s, n, pad: str(s).rjust(int(n), pad))
        sqlite3.register_adapter(Decimal, lambda d: float(d))
        # webauthn_credentials.transports（TEXT[]）に list[str] を渡すための互換
        sqlite3.register_adapter(list, json.dumps)
        # shifts の start_time・end_time（PostgreSQL では TIME）に datetime.time を渡すための互換
        sqlite3.register_adapter(datetime.time, lambda t: t.isoformat())
        # SQLite は FK 制約がデフォルト OFF。ON DELETE CASCADE と 409 テストのために ON にする
        dbapi_conn.execute("PRAGMA foreign_keys = ON")
        # SQLite の LIKE をデフォルトで case-insensitive 化
        # （アプリ側で ILIKE を使うクエリのテスト時互換性のため）
        dbapi_conn.execute("PRAGMA case_sensitive_like = OFF")

    # ILIKE は PostgreSQL 専用。SQLite で実行されるテストのために LIKE に置換する。
    # 識別子・文字列リテラル中の "ILIKE" は出ない前提（SQL DSL 上の比較演算子のみ）。
    # retval=True を付けて (statement, parameters) を返すと SQLAlchemy が rewrite を採用する。
    @event.listens_for(engine.sync_engine, "before_cursor_execute", retval=True)
    def rewrite_ilike_for_sqlite(conn, cursor, statement, parameters, context, executemany):
        if "ILIKE" in statement:
            statement = statement.replace(" ILIKE ", " LIKE ").replace("\nILIKE ", "\nLIKE ")
        # SQLite はスキーマプレフィックスを持たない。スキーマ修飾名をテーブル名に書き換える。
        # settings を先に置き換える（channel_masters の置き換えが途中を壊さないよう順番を守る）
        # ADR-1104: ロールの6表（public.roles は public.role_* より後でも前でも重ならない）
        for role_table in (
            "role_allowed_tenants", "role_permission_customizations", "role_permissions",
            "role_discord_links", "roles", "user_roles",
        ):
            if f"public.{role_table}" in statement:
                statement = statement.replace(f"public.{role_table}", role_table)
        if "public.channel_master_tenant_settings" in statement:
            statement = statement.replace("public.channel_master_tenant_settings", "channel_master_tenant_settings")
        if "public.tenant_settings" in statement:
            statement = statement.replace("public.tenant_settings", "tenant_settings")
        if "public.tax_rates" in statement:
            statement = statement.replace("public.tax_rates", "tax_rates")
        if "public.channel_masters" in statement:
            statement = statement.replace("public.channel_masters", "channel_masters")
        if "public.users" in statement:
            statement = statement.replace("public.users", "users")
        if "public.permissions" in statement:
            statement = statement.replace("public.permissions", "permissions")
        if "public.countries" in statement:
            statement = statement.replace("public.countries", "countries")
        if "public.prefectures" in statement:
            statement = statement.replace("public.prefectures", "prefectures")
        if "public.type_master" in statement:
            statement = statement.replace("public.type_master", "type_master")
        if "public.data_access_events" in statement:
            statement = statement.replace("public.data_access_events", "data_access_events")
        if "public.tenant_discord_config" in statement:
            statement = statement.replace("public.tenant_discord_config", "tenant_discord_config")
        if "public.discord_server_snapshots" in statement:
            statement = statement.replace("public.discord_server_snapshots", "discord_server_snapshots")
        if "public.discord_server_apply_runs" in statement:
            statement = statement.replace("public.discord_server_apply_runs", "discord_server_apply_runs")
        if "public.registration_tokens" in statement:
            statement = statement.replace("public.registration_tokens", "registration_tokens")
        if "public.auth_events" in statement:
            statement = statement.replace("public.auth_events", "auth_events")
        if "public.tenants" in statement:
            statement = statement.replace("public.tenants", "tenants")
        if "public.tenant_deletion_audit" in statement:
            statement = statement.replace("public.tenant_deletion_audit", "tenant_deletion_audit")
        if "public.tenant_features" in statement:
            statement = statement.replace("public.tenant_features", "tenant_features")
        if "public.suppliers" in statement:
            statement = statement.replace("public.suppliers", "suppliers")
        if "public.auth_refresh_tokens" in statement:
            statement = statement.replace("public.auth_refresh_tokens", "auth_refresh_tokens")
        if "public.password_reset_tokens" in statement:
            statement = statement.replace("public.password_reset_tokens", "password_reset_tokens")
        if "public.staff_join_invites" in statement:
            statement = statement.replace("public.staff_join_invites", "staff_join_invites")
        if "public.webauthn_credentials" in statement:
            statement = statement.replace("public.webauthn_credentials", "webauthn_credentials")
        if "public.passkey_enroll_prompt_skips" in statement:
            statement = statement.replace("public.passkey_enroll_prompt_skips", "passkey_enroll_prompt_skips")
        if "public.user_trusted_devices" in statement:
            statement = statement.replace("public.user_trusted_devices", "user_trusted_devices")
        if "public.auth_login_requests" in statement:
            statement = statement.replace("public.auth_login_requests", "auth_login_requests")
        if "public.user_recovery_codes" in statement:
            statement = statement.replace("public.user_recovery_codes", "user_recovery_codes")
        if "public.user_push_subscriptions" in statement:
            statement = statement.replace("public.user_push_subscriptions", "user_push_subscriptions")
        # SQLite は FOR UPDATE をサポートしない（ファイルレベルロックで代替）。
        if " FOR UPDATE" in statement:
            statement = statement.replace(" FOR UPDATE", "")
        return statement, parameters

    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def setup_test_db(test_engine):
    """テスト用テーブルをセットアップする"""
    async with test_engine.begin() as conn:
        # ADR-089 Sprint 6: customers/customer_* テーブル削除済（Sprint 3 でルーター廃止済）
        # Phase 1-B-2: companies + contacts 階層（Step 5b-1 で routers.companies/contacts のテスト用）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                company_code VARCHAR(20) NOT NULL,
                lead_id INTEGER,
                sales_rep_id INTEGER,
                name VARCHAR(255) NOT NULL,
                name_en VARCHAR(255),
                normalized_name VARCHAR(255),
                industry VARCHAR(100),
                website VARCHAR(255),
                trust_level SMALLINT,
                priority_focus VARCHAR(50),
                per_order_amount NUMERIC(15,2),
                monthly_frequency SMALLINT,
                monthly_forecast NUMERIC(15,2),
                monthly_forecast_source VARCHAR(20),
                monthly_forecast_updated_at TIMESTAMP,
                billing_display_name VARCHAR(255),
                payment_recipient_name VARCHAR(255),
                fedex_account VARCHAR(100),
                shipping_note TEXT,
                status VARCHAR(20) NOT NULL DEFAULT 'active',
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, company_code)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                contact_code VARCHAR(20) NOT NULL,
                lead_id INTEGER,
                surname VARCHAR(100),
                given_name VARCHAR(100),
                display_name VARCHAR(255),
                job_title VARCHAR(100),
                department VARCHAR(100),
                is_primary_contact BOOLEAN NOT NULL DEFAULT 0,
                primary_email VARCHAR(255),
                primary_phone VARCHAR(50),
                status VARCHAR(20) NOT NULL DEFAULT 'active',
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, contact_code)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS company_addresses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                address_type VARCHAR(20) NOT NULL,
                branch_name VARCHAR(100),
                name VARCHAR(255),
                email VARCHAR(255),
                telephone VARCHAR(50),
                tax_id VARCHAR(100),
                address_line_1 VARCHAR(255),
                address_line_2 VARCHAR(255),
                address_line_3 VARCHAR(255),
                city VARCHAR(100),
                state VARCHAR(100),
                zip VARCHAR(50),
                country_code CHAR(2),
                is_default BOOLEAN NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS company_sales_channels (
                company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                channel VARCHAR(30) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (company_id, channel)
            )
        """))
        # ADR-089 Sprint 1/Sprint 6: company_discord テーブル（migration 097 と同等）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS company_discord (
                company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
                is_joined BOOLEAN NOT NULL DEFAULT 0,
                channel_id VARCHAR(50),
                user_id VARCHAR(50),
                invoice_webhook TEXT,
                shipment_webhook TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS contact_emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
                email VARCHAR(255) NOT NULL,
                purpose VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (contact_id, email)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS contact_discord (
                contact_id INTEGER PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
                is_joined BOOLEAN NOT NULL DEFAULT 0,
                channel_id VARCHAR(50),
                user_id VARCHAR(50),
                invoice_webhook TEXT,
                shipment_webhook TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS contact_contact_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
                channel VARCHAR(30) NOT NULL,
                purpose VARCHAR(50),
                is_primary BOOLEAN NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # 部分UNIQUE INDEX（migration 028-030 と同じ、二重防御検証用）
        await conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_company_addresses_one_default_test
            ON company_addresses (company_id, address_type) WHERE is_default = 1
        """))
        await conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_contacts_one_primary_per_company_test
            ON contacts (company_id) WHERE is_primary_contact = 1
        """))
        await conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_ccc_new_one_primary_per_contact_test
            ON contact_contact_channels (contact_id) WHERE is_primary = 1
        """))
        # スタッフ関連テーブル（Phase 1 再設計）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS staff (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                user_id INTEGER NOT NULL,
                staff_code VARCHAR(20) NOT NULL,
                surname_jp VARCHAR(50) NOT NULL,
                given_name_jp VARCHAR(50) NOT NULL,
                surname_kana VARCHAR(100),
                given_name_kana VARCHAR(100),
                surname_en VARCHAR(100),
                given_name_en VARCHAR(100),
                primary_email VARCHAR(255),
                discord_user_id VARCHAR(50),
                role_id INTEGER,
                status VARCHAR(20) NOT NULL DEFAULT 'active',
                is_employee BOOLEAN NOT NULL DEFAULT 0,
                phone VARCHAR(20),
                avatar_token TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, staff_code)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS staff_emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
                email VARCHAR(255) NOT NULL,
                purpose VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (staff_id, email)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS staff_ui_preferences (
                staff_id INTEGER PRIMARY KEY REFERENCES staff(id) ON DELETE CASCADE,
                dark_mode BOOLEAN NOT NULL DEFAULT 0,
                show_chat_menu BOOLEAN NOT NULL DEFAULT 1,
                show_sales_menu BOOLEAN NOT NULL DEFAULT 1,
                show_settings_menu BOOLEAN NOT NULL DEFAULT 1,
                show_admin_menu BOOLEAN NOT NULL DEFAULT 0,
                show_sidebar BOOLEAN NOT NULL DEFAULT 1,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS bots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                bot_code VARCHAR(20) NOT NULL,
                display_name VARCHAR(100) NOT NULL,
                purpose VARCHAR(50) NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'active',
                api_key_hash VARCHAR(128) NOT NULL,
                discord_user_id VARCHAR(50),
                sender_email VARCHAR(255),
                owner_staff_id INTEGER NOT NULL REFERENCES users(id),
                last_executed_at TIMESTAMP,
                execution_count INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, bot_code)
            )
        """))
        # リードテーブル
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                lead_code VARCHAR(20),
                customer_name VARCHAR(255) NOT NULL,
                company_name VARCHAR(255),
                email VARCHAR(255),
                phone VARCHAR(50),
                channel_type VARCHAR(30),
                initiative VARCHAR(10),
                type VARCHAR(50),
                status VARCHAR(50) DEFAULT 'lead',
                temperature VARCHAR(20),
                estimated_scale VARCHAR(20),
                customer_type VARCHAR(50),
                response_speed VARCHAR(20),
                monthly_forecast NUMERIC(15, 2),
                amount NUMERIC(15, 2),
                currency VARCHAR(10) DEFAULT 'JPY',
                expected_close_date DATE,
                prospect_rank VARCHAR(10),
                assigned_to INTEGER,
                -- 受信箱「新規」バッジ（migrations/20261015_090000_add_leads_assignment_opened_at.sql・
                -- backend/app/services/tenant.py:377 と同じ列）。これが無いと
                -- app.routers.leads.update_lead の担当変更が「no such column」で 503 になる
                assignment_opened_at TIMESTAMP,
                converted_deal_id INTEGER,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                next_action VARCHAR(500),
                next_action_date DATE,
                challenge TEXT,
                meeting_memo TEXT,
                meeting_impression VARCHAR(50),
                cs_memo TEXT,
                sales_form VARCHAR(50),
                competitor_check BOOLEAN NOT NULL DEFAULT 0,
                per_order_amount NUMERIC(15, 2),
                monthly_frequency NUMERIC(10, 2),
                nickname VARCHAR(255),
                country VARCHAR(100),
                target_titles VARCHAR(500),
                messenger_link VARCHAR(1000),
                discord_id VARCHAR(255),
                instagram_link VARCHAR(1000),
                whatsapp_link VARCHAR(1000),
                discord_user_id VARCHAR(50),
                discord_dm_channel_id VARCHAR(50),
                discord_role_sync_status VARCHAR(20),
                discord_role_sync_at TIMESTAMP,
                discord_guild_channel_id VARCHAR(50),
                acquired_by_user_id INTEGER
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS channel_masters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NULL,
                platform VARCHAR(50) NOT NULL,
                display_name VARCHAR(100) NOT NULL,
                connection_type VARCHAR(10) NOT NULL,
                conversation_store VARCHAR(20) NOT NULL DEFAULT 'meta_messages',
                is_verbatim BOOLEAN NOT NULL DEFAULT TRUE,
                conversion_item VARCHAR(30) NULL,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS channel_master_tenant_settings (
                tenant_id INTEGER NOT NULL,
                channel_master_id INTEGER NOT NULL,
                is_hidden BOOLEAN NOT NULL DEFAULT FALSE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_by_user_id INTEGER NULL,
                PRIMARY KEY (tenant_id, channel_master_id)
            )
        """))
        # 便D-1: deals テーブルDDL 除去済み（2026-07-28）。DROP は便E。
        # 注文テーブル（Step 5d: 旧 customer_id 列削除済）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                company_id INTEGER REFERENCES companies(id),
                contact_id INTEGER REFERENCES contacts(id),
                invoice_id INTEGER,
                order_number VARCHAR(100) NOT NULL,
                total_amount NUMERIC(15, 2),
                currency VARCHAR(10) DEFAULT 'JPY',
                status VARCHAR(50) DEFAULT 'awaiting_payment',
                shipping_carrier VARCHAR(50),
                shipping_fee NUMERIC(15, 2),
                tracking_number VARCHAR(200),
                shipped_at TIMESTAMP,
                delivered_at TIMESTAMP,
                shipping_country VARCHAR(100),
                paid_at TIMESTAMP,
                notes TEXT,
                reservation_timing VARCHAR(20),
                trouble_reason TEXT,
                cancelled_at TIMESTAMP,
                trouble_resolved_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-021 Sprint 2: 売上情報テーブル（migration 047）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_financials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL UNIQUE
                    REFERENCES orders(id) ON DELETE CASCADE,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                revenue_amount NUMERIC(14, 2) DEFAULT 0,
                purchase_cost NUMERIC(14, 2) DEFAULT 0,
                purchase_shipping NUMERIC(14, 2) DEFAULT 0,
                paypal_fee NUMERIC(14, 2) DEFAULT 0,
                wise_fee NUMERIC(14, 2) DEFAULT 0,
                exchange_fee NUMERIC(14, 2) DEFAULT 0,
                outsource_fee NUMERIC(14, 2) DEFAULT 0,
                packing_fee NUMERIC(14, 2) DEFAULT 0,
                ad_cost NUMERIC(14, 2) DEFAULT 0,
                return_fee NUMERIC(14, 2) DEFAULT 0,
                refund_amount NUMERIC(14, 2) DEFAULT 0,
                commission_base_amount NUMERIC(14, 2) DEFAULT 0,
                tax_refund NUMERIC(14, 2) DEFAULT 0,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-021 Sprint 4: 仕入情報テーブル（migration 049）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_purchase_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL UNIQUE
                    REFERENCES orders(id) ON DELETE CASCADE,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                purchase_staff TEXT,
                purchase_date DATE,
                transaction_no TEXT,
                supplier_name TEXT,
                supplier_url TEXT,
                purchase_amount NUMERIC(14, 2) DEFAULT 0,
                purchase_quantity INTEGER DEFAULT 0,
                purchase_total NUMERIC(14, 2) DEFAULT 0,
                purchase_shipping NUMERIC(14, 2) DEFAULT 0,
                carrier_name TEXT,
                waybill_no TEXT,
                purchase_note TEXT,
                purchase_status TEXT NOT NULL DEFAULT ''
                    CHECK (purchase_status IN ('', 'confirmed')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-021 Sprint 3: 発送情報テーブル（migration 048）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_shipping_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL UNIQUE
                    REFERENCES orders(id) ON DELETE CASCADE,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                recipient_name VARCHAR(255),
                phone VARCHAR(50),
                email VARCHAR(255),
                tax_number VARCHAR(100),
                address1 VARCHAR(255),
                address2 VARCHAR(255),
                address3 VARCHAR(255),
                city VARCHAR(100),
                state_code VARCHAR(20),
                zip_code VARCHAR(50),
                country_code VARCHAR(10),
                length_cm NUMERIC(8, 2),
                width_cm NUMERIC(8, 2),
                height_cm NUMERIC(8, 2),
                weight_kg NUMERIC(8, 3),
                volume_g NUMERIC(10, 2),
                box_count INTEGER,
                packing_memo TEXT,
                packing_type VARCHAR(50),
                inspection_status VARCHAR(50),
                item_description VARCHAR(500),
                item_price_usd NUMERIC(12, 2),
                exchange_rate NUMERIC(12, 6),
                hs_code VARCHAR(50),
                tax_id VARCHAR(100),
                fedex_id VARCHAR(100),
                carrier VARCHAR(20)
                    CHECK (carrier IS NULL OR carrier IN ('elogi', 'fedex', 'dhl', 'yamato', 'other')),
                ship_method VARCHAR(50),
                ship_date DATE,
                tracking_number VARCHAR(200),
                est_shipping_fee NUMERIC(12, 2),
                label_issued_at TIMESTAMP,
                pickup_requested_at TIMESTAMP,
                shipped_at TIMESTAMP,
                notified_at TIMESTAMP,
                ship_memo TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-021 Sprint 5: テナント別報酬計算設定（migration 050）
        # SQLite には JSONB が無いので TEXT に JSON 文字列で保存する。
        # 本番 PG では JSONB だがアプリ側のシリアライズ/パースで吸収する。
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_commission_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                commission_rates TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id)
            )
        """))
        # ADR-021 Sprint 5: 受注ごとの報酬（migration 050）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_commissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL
                    REFERENCES orders(id) ON DELETE CASCADE,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                role TEXT NOT NULL
                    CHECK (role IN ('sales','order','ship','purchase','trouble','sales_acquired','sales_current')),
                staff_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                assigned_by INTEGER,
                assigned_at TIMESTAMP,
                calculated_amount NUMERIC(14,2) NOT NULL DEFAULT 0,
                calculated_at TIMESTAMP,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (order_id, role)
            )
        """))
        # 監査ログテーブル
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                user_id INTEGER NOT NULL,
                action VARCHAR(50) NOT NULL,
                table_name VARCHAR(100) NOT NULL,
                record_id INTEGER,
                old_data TEXT,
                new_data TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # データアクセス監査ログ（migrations/071 をSQLite互換で写経。audit.py が書き込む先）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS data_access_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type VARCHAR(50) NOT NULL,
                method VARCHAR(10) NOT NULL,
                path VARCHAR(500) NOT NULL,
                status_code INTEGER NOT NULL,
                user_email VARCHAR(255),
                client_ip VARCHAR(45),
                user_agent VARCHAR(500),
                duration_ms INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # public. 付き参照の互換ビュー
        await conn.execute(text(
            'CREATE VIEW IF NOT EXISTS "public.data_access_events" '
            'AS SELECT * FROM data_access_events'
        ))
        # パーミッションマスタ（通常は public.permissions だがSQLite互換で無スキーマ）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key VARCHAR(100) NOT NULL UNIQUE,
                resource VARCHAR(50) NOT NULL,
                action VARCHAR(50) NOT NULL,
                description VARCHAR(255) NOT NULL,
                category VARCHAR(50) NOT NULL
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS countries (
                code CHAR(2) PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                dial_code VARCHAR(10) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-1061 便2-2c2a: 都道府県の表（値は試験が正本の seed ファイルから入れる）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS prefectures (
                code CHAR(2) PRIMARY KEY,
                name_ja TEXT NOT NULL,
                name_en TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS type_master (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code VARCHAR(50) NOT NULL UNIQUE,
                name_ja VARCHAR(100) NOT NULL,
                name_en VARCHAR(100),
                sort_order INTEGER NOT NULL DEFAULT 100,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # パーミッションマスタを全件シード（admin ユーザーの load_user_permissions フォールバック用）
        for perm_key in sorted(ALL_TEST_PERMISSIONS):
            parts = perm_key.split(".", 1)
            resource = parts[0] if len(parts) == 2 else perm_key
            action = parts[1] if len(parts) == 2 else "manage"
            await conn.execute(text("""
                INSERT OR IGNORE INTO permissions (key, resource, action, description, category)
                VALUES (:key, :resource, :action, :description, :category)
            """), {
                "key": perm_key, "resource": resource, "action": action,
                "description": perm_key, "category": resource,
            })
        for code, name, dial in _load_country_seed_rows():
            await conn.execute(text("""
                INSERT OR IGNORE INTO countries (code, name, dial_code, is_active)
                VALUES (:code, :name, :dial_code, 1)
            """), {"code": code, "name": name, "dial_code": dial})
        # 共用6行（design §3）。試験の準備が自分で入れる（tenant_id NULL = 共用）
        shared_channel_rows = (
            ("messenger", "Messenger", "auto", "meta_messages", 1, "baseline"),
            ("instagram", "Instagram", "auto", "meta_messages", 1, "channel_instagram"),
            ("discord", "Discord", "auto", "meta_messages", 1, None),
            ("phone", "電話", "manual", "meta_messages", 0, None),
            ("in_person", "対面", "manual", "meta_messages", 0, None),
            ("whatsapp", "WhatsApp", "manual", "meta_messages", 1, "channel_whatsapp"),
        )
        for platform, display_name, connection_type, store, verbatim, item in shared_channel_rows:
            exists = await conn.execute(
                text("SELECT 1 FROM channel_masters WHERE tenant_id IS NULL AND platform = :platform"),
                {"platform": platform},
            )
            if exists.first() is not None:
                continue
            await conn.execute(text("""
                INSERT INTO channel_masters
                    (tenant_id, platform, display_name, connection_type, conversation_store,
                     is_verbatim, conversion_item, is_active)
                VALUES (NULL, :platform, :display_name, :connection_type, :store, :verbatim, :item, 1)
            """), {
                "platform": platform,
                "display_name": display_name,
                "connection_type": connection_type,
                "store": store,
                "verbatim": verbatim,
                "item": item,
            })
        for code, name_ja, name_en in _load_tcg_type_seed_rows():
            await conn.execute(text("""
                INSERT OR IGNORE INTO type_master (code, name_ja, name_en, sort_order, is_active)
                VALUES (:code, :name_ja, :name_en, 100, 1)
            """), {"code": code, "name_ja": name_ja, "name_en": name_en})
        # ロール
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER DEFAULT 999,
                code VARCHAR(30),
                name VARCHAR(100) NOT NULL,
                color VARCHAR(7) DEFAULT '#6c757d',
                priority INTEGER NOT NULL DEFAULT 0,
                is_system BOOLEAN DEFAULT FALSE,
                description VARCHAR(500),
                system_key TEXT,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(tenant_id, name)
            )
        """))
        # ADR-1104: 使える会社を限る一覧・自社化の印・会社ごとの Discord のつなぎ
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS role_allowed_tenants (
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                tenant_id INTEGER NOT NULL,
                PRIMARY KEY (role_id, tenant_id)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS role_permission_customizations (
                tenant_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                updated_by INTEGER,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (tenant_id, role_id)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS role_discord_links (
                tenant_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                discord_role_id TEXT NOT NULL,
                PRIMARY KEY (tenant_id, role_id),
                UNIQUE (tenant_id, discord_role_id)
            )
        """))
        # discord-server-management 第2段 2a-1: 消した番号の表
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS discord_retired_roles (
                discord_role_id TEXT PRIMARY KEY,
                retired_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS discord_retired_members (
                discord_user_id TEXT PRIMARY KEY,
                kick BOOLEAN NOT NULL,
                retired_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS role_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                tenant_id INTEGER,
                permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
                UNIQUE(role_id, tenant_id, permission_id)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS user_roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                user_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                assigned_by INTEGER,
                UNIQUE(tenant_id, user_id, role_id)
            )
        """))
        # チーム
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                name VARCHAR(100) NOT NULL,
                leader_id INTEGER,
                description VARCHAR(500),
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(tenant_id, name)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS team_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(team_id, user_id)
            )
        """))
        # === Phase 2 テーブル ===
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                product_code VARCHAR(20),
                category VARCHAR(100),
                mark VARCHAR(100),
                name VARCHAR(255),
                name_en VARCHAR(255),
                name_ja VARCHAR(255) NOT NULL,
                status VARCHAR(20) DEFAULT 'active',
                condition VARCHAR(50),
                unit_price NUMERIC(15, 2),
                quantity INTEGER DEFAULT 0,
                weight NUMERIC(10, 3),
                notes TEXT,
                release_date DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                jan_code VARCHAR(20),
                card_number VARCHAR(50),
                expansion_code VARCHAR(20),
                rarity VARCHAR(20),
                language VARCHAR(10),
                unit_price_usd NUMERIC(15, 2),
                unit_price_eur NUMERIC(15, 2),
                image_url VARCHAR(500),
                is_archived BOOLEAN DEFAULT FALSE,
                archived_at TIMESTAMP,
                supplier_default_id INTEGER,
                product_kind VARCHAR(50) DEFAULT 'TCG',
                set_type VARCHAR(50),
                unit VARCHAR(20),
                boxes_per_case INTEGER,
                packs_per_box INTEGER,
                box_weight_kg NUMERIC(8, 3),
                case_weight_kg NUMERIC(8, 3),
                volume_weight NUMERIC(8, 3),
                moq INTEGER,
                hs_code VARCHAR(20),
                material VARCHAR(50),
                item VARCHAR(255),
                required_output_value VARCHAR(255),
                search_keywords TEXT,
                exclude_keywords TEXT,
                related_series VARCHAR(255),
                display_order INTEGER,
                tcg_uuid UUID,
                division_id UUID,
                product_kind_id INTEGER,
                work_id INTEGER,
                manufacturer_id UUID,
                product_category_id UUID,
                category_class TEXT,
                is_active BOOLEAN DEFAULT true
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS shipping_zones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                country_code VARCHAR(3) NOT NULL,
                country_name VARCHAR(100) NOT NULL,
                carrier VARCHAR(50) NOT NULL,
                zone VARCHAR(20) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(tenant_id, country_code, carrier)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS shipping_rates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                carrier VARCHAR(50) NOT NULL,
                zone VARCHAR(20) NOT NULL,
                weight_min NUMERIC(10, 3) NOT NULL,
                weight_max NUMERIC(10, 3) NOT NULL,
                price NUMERIC(15, 2) NOT NULL,
                currency VARCHAR(10) DEFAULT 'JPY',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                quote_code VARCHAR(20),
                lead_id INTEGER REFERENCES leads(id),
                company_id INTEGER NOT NULL REFERENCES companies(id),
                contact_id INTEGER REFERENCES contacts(id),
                currency VARCHAR(10) DEFAULT 'JPY',
                subtotal NUMERIC(15, 2) DEFAULT 0,
                shipping_fee NUMERIC(15, 2) DEFAULT 0,
                tax_amount NUMERIC(15, 2) DEFAULT 0,
                total_amount NUMERIC(15, 2) DEFAULT 0,
                status VARCHAR(20) DEFAULT 'draft',
                validity_date DATE,
                shipping_country VARCHAR(100),
                shipping_carrier VARCHAR(50),
                delivery_info TEXT,
                pdf_url VARCHAR(500),
                notes TEXT,
                internal_note TEXT,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS quote_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quote_id INTEGER NOT NULL REFERENCES quotes(id) ON DELETE CASCADE,
                product_id INTEGER REFERENCES products(id),
                product_name VARCHAR(255) NOT NULL,
                name_en VARCHAR(255),
                condition VARCHAR(50),
                unit VARCHAR(20),
                quantity INTEGER NOT NULL DEFAULT 1,
                unit_price NUMERIC(15, 2) NOT NULL,
                weight NUMERIC(10, 3),
                subtotal NUMERIC(15, 2) NOT NULL,
                sort_order INTEGER DEFAULT 0,
                hs_code VARCHAR(20),
                bundle_size INTEGER CHECK (bundle_size IS NULL OR bundle_size >= 2)
            )
        """))
        # invoice-order-link 便1: 仕入元の控え（移行 20261229_100000 と同じ定義。btrim は trim、
        # feed_row_id は TEXT。own_inventory はこの試験用 DB に無いので、その外部キーは省く）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS quote_item_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quote_item_id INTEGER NOT NULL REFERENCES quote_items(id) ON DELETE CASCADE,
                source_kind VARCHAR(10) NOT NULL CHECK (source_kind IN ('A_own','B_feed','C_manual')),
                supplier_id INTEGER REFERENCES suppliers(id) ON DELETE RESTRICT,
                own_inventory_id INTEGER,
                source_name VARCHAR(255) NOT NULL CHECK (trim(source_name) <> ''),
                quantity INTEGER NOT NULL CHECK (quantity >= 1),
                unit_cost INTEGER CHECK (unit_cost IS NULL OR unit_cost >= 0),
                feed_row_id TEXT,
                feed_posted_at TIMESTAMP,
                unit VARCHAR(50),
                bundle_size INTEGER CHECK (bundle_size IS NULL OR bundle_size >= 2),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (
                    (source_kind = 'A_own' AND own_inventory_id IS NOT NULL AND supplier_id IS NULL
                       AND feed_row_id IS NULL AND feed_posted_at IS NULL)
                    OR (source_kind = 'B_feed' AND supplier_id IS NOT NULL AND feed_row_id IS NOT NULL
                       AND own_inventory_id IS NULL)
                    OR (source_kind = 'C_manual' AND own_inventory_id IS NULL AND feed_row_id IS NULL
                       AND feed_posted_at IS NULL)
                )
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                product_id INTEGER REFERENCES products(id),
                product_name VARCHAR(255) NOT NULL,
                name_en VARCHAR(255),
                condition VARCHAR(50),
                unit VARCHAR(20),
                sku VARCHAR(100),
                quantity INTEGER NOT NULL DEFAULT 1,
                unit_price NUMERIC(15, 2) NOT NULL,
                subtotal NUMERIC(15, 2) NOT NULL,
                weight NUMERIC(10, 3),
                hs_code VARCHAR(20),
                usd_unit_value NUMERIC(15, 2),
                exchange_rate_usd NUMERIC(12, 4),
                sort_order INTEGER DEFAULT 0,
                bundle_size INTEGER,
                invoice_item_id INTEGER UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # invoice-order-link 便2: 注文の割り当て（own_inventory はこの試験用 DB に無いので、その外部キーは省く）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_item_allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_item_id INTEGER NOT NULL REFERENCES order_items(id) ON DELETE RESTRICT,
                source_kind VARCHAR(10) NOT NULL CHECK (source_kind IN ('A_own','B_feed','C_manual')),
                supplier_id INTEGER REFERENCES suppliers(id) ON DELETE RESTRICT,
                own_inventory_id INTEGER,
                source_name VARCHAR(255) NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 1),
                unit_cost INTEGER,
                feed_row_id TEXT,
                feed_posted_at TIMESTAMP,
                unit VARCHAR(50),
                bundle_size INTEGER,
                sort_order INTEGER NOT NULL DEFAULT 0,
                subtotal INTEGER GENERATED ALWAYS AS (unit_cost * quantity) STORED,
                reserved_qty INTEGER NOT NULL DEFAULT 0,
                shipped_qty INTEGER NOT NULL DEFAULT 0,
                confirmed_at TIMESTAMP,
                confirmed_by INTEGER,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # order-returns 便4a: 返品の検品の記録（own_inventory と users への外部キーは省く）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_item_returns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                allocation_id INTEGER NOT NULL REFERENCES order_item_allocations(id) ON DELETE RESTRICT,
                quantity INTEGER NOT NULL CHECK (quantity >= 1),
                disposition VARCHAR(20) NOT NULL CHECK (disposition IN ('as_is','changed_condition','discard')),
                restock_condition VARCHAR(50),
                restock_own_inventory_id INTEGER,
                inspected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                inspected_by INTEGER,
                note TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                is_loose BOOLEAN NOT NULL DEFAULT 0,
                voided_at TIMESTAMP,
                voided_by INTEGER
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                invoice_number VARCHAR(30),
                quote_id INTEGER REFERENCES quotes(id),
                company_id INTEGER NOT NULL REFERENCES companies(id),
                contact_id INTEGER REFERENCES contacts(id),
                currency VARCHAR(10) DEFAULT 'JPY',
                subtotal NUMERIC(15, 2) DEFAULT 0,
                shipping_fee NUMERIC(15, 2) DEFAULT 0,
                tax_amount NUMERIC(15, 2) DEFAULT 0,
                total_amount NUMERIC(15, 2) DEFAULT 0,
                exchange_rate_jpy NUMERIC(12, 4),
                exchange_rate_usd NUMERIC(12, 4),
                amount_jpy NUMERIC(15, 2),
                amount_usd NUMERIC(15, 2),
                payment_method VARCHAR(50),
                status VARCHAR(20) DEFAULT 'draft',
                branch_number INTEGER DEFAULT 1,
                pdf_url VARCHAR(500),
                erp_key VARCHAR(100),
                issued_at TIMESTAMP,
                due_date DATE,
                paid_at TIMESTAMP,
                voided_at TIMESTAMP,
                void_reason VARCHAR(500),
                notes TEXT,
                internal_note TEXT,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ship_to_snapshot TEXT,
                bill_to_snapshot TEXT,
                duty_amount NUMERIC(15, 2),
                duty_policy_snapshot TEXT,
                fx_rate_snapshot TEXT,
                issue_mode VARCHAR(20),
                paypal_order_id TEXT,
                paypal_approval_url TEXT,
                payment_fee NUMERIC(15, 2),
                paypal_invoicer_view_url TEXT,
                paypal_copy_pdf BLOB,
                paypal_copy_pdf_at TIMESTAMP,
                issuer_region VARCHAR(20),
                payment_method_id INTEGER,
                tax_rate_percent NUMERIC(5, 2),
                shipping_carrier VARCHAR(50),
                shipping_service VARCHAR(100),
                shipping_snapshot TEXT,
                payment_fee_charged NUMERIC(15, 2),
                payment_fee_snapshot TEXT
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS paypal_disputes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dispute_id TEXT NOT NULL UNIQUE,
                invoice_id INTEGER,
                pp_status TEXT,
                reason TEXT,
                amount NUMERIC(15, 2),
                currency TEXT,
                raw TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_paypal_config (
                tenant_id INTEGER PRIMARY KEY,
                client_id_encrypted TEXT NOT NULL DEFAULT '',
                client_secret_encrypted TEXT NOT NULL DEFAULT '',
                environment TEXT NOT NULL DEFAULT 'sandbox',
                webhook_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS invoice_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
                product_id INTEGER REFERENCES products(id),
                product_name VARCHAR(255) NOT NULL,
                name_en VARCHAR(255),
                condition VARCHAR(50),
                unit VARCHAR(20),
                quantity INTEGER NOT NULL DEFAULT 1,
                unit_price NUMERIC(15, 2) NOT NULL,
                weight NUMERIC(10, 3),
                subtotal NUMERIC(15, 2) NOT NULL,
                sort_order INTEGER DEFAULT 0,
                hs_code VARCHAR(20),
                bundle_size INTEGER CHECK (bundle_size IS NULL OR bundle_size >= 2)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS invoice_item_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_item_id INTEGER NOT NULL REFERENCES invoice_items(id) ON DELETE CASCADE,
                source_kind VARCHAR(10) NOT NULL CHECK (source_kind IN ('A_own','B_feed','C_manual')),
                supplier_id INTEGER REFERENCES suppliers(id) ON DELETE RESTRICT,
                own_inventory_id INTEGER,
                source_name VARCHAR(255) NOT NULL CHECK (trim(source_name) <> ''),
                quantity INTEGER NOT NULL CHECK (quantity >= 1),
                unit_cost INTEGER CHECK (unit_cost IS NULL OR unit_cost >= 0),
                feed_row_id TEXT,
                feed_posted_at TIMESTAMP,
                unit VARCHAR(50),
                bundle_size INTEGER CHECK (bundle_size IS NULL OR bundle_size >= 2),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (
                    (source_kind = 'A_own' AND own_inventory_id IS NOT NULL AND supplier_id IS NULL
                       AND feed_row_id IS NULL AND feed_posted_at IS NULL)
                    OR (source_kind = 'B_feed' AND supplier_id IS NOT NULL AND feed_row_id IS NOT NULL
                       AND own_inventory_id IS NULL)
                    OR (source_kind = 'C_manual' AND own_inventory_id IS NULL AND feed_row_id IS NULL
                       AND feed_posted_at IS NULL)
                )
            )
        """))
        # invoice-order-link 便1: 仕入元名の表示の設定（本番は public.tenant_settings。試験が読む列だけ）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_settings (
                tenant_id INTEGER PRIMARY KEY,
                invoice_show_supplier_names BOOLEAN NOT NULL DEFAULT TRUE,
                orders_show_supplier_names BOOLEAN NOT NULL DEFAULT TRUE,
                reservation_timing VARCHAR(20) NOT NULL DEFAULT 'on_issue',
                receives_tax_refund BOOLEAN NOT NULL DEFAULT TRUE
            )
        """))
        # compensation-page: 粗利の集計（order_sales）が読む仕入先の消費税の印・報酬の設定の版・税率
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_supplier_tax_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                supplier_id INTEGER NOT NULL UNIQUE,
                price_excludes_tax BOOLEAN NOT NULL DEFAULT FALSE,
                partial_refund BOOLEAN NOT NULL DEFAULT FALSE
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_commission_setting_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                effective_from TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                rates TEXT NOT NULL,
                include_tax_refund BOOLEAN NOT NULL DEFAULT TRUE,
                created_by INTEGER
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tax_rates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rate_percent NUMERIC(5, 2) NOT NULL,
                effective_from DATE NOT NULL
            )
        """))
        # === Phase 3 テーブル ===
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                supplier_code VARCHAR(20),
                name VARCHAR(255) NOT NULL,
                line_name VARCHAR(255),
                supplier_type VARCHAR(20) DEFAULT 'corporate',
                contact_name VARCHAR(255),
                email VARCHAR(255),
                phone VARCHAR(50),
                address TEXT,
                postal_code VARCHAR(20),
                prefecture VARCHAR(100),
                city VARCHAR(100),
                address1 TEXT,
                address2 TEXT,
                notes TEXT,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                po_number VARCHAR(20),
                supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
                status VARCHAR(20) DEFAULT 'draft',
                total_amount NUMERIC(15, 2) DEFAULT 0,
                ordered_at TIMESTAMP,
                received_at TIMESTAMP,
                paid_at TIMESTAMP,
                shipping_fee NUMERIC(15, 2) DEFAULT 0,
                notes TEXT,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS purchase_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
                product_id INTEGER NOT NULL REFERENCES products(id),
                quantity INTEGER NOT NULL DEFAULT 1,
                unit_cost NUMERIC(15, 2) NOT NULL,
                subtotal NUMERIC(15, 2) NOT NULL,
                order_item_id INTEGER REFERENCES order_items(id),
                sort_order INTEGER DEFAULT 0
            )
        """))
        # Sprint 8 / F8: テナント発行者情報 (PO PDF / メール差出人)
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_discord_config (
                tenant_id INTEGER NOT NULL,
                purpose   VARCHAR(16) NOT NULL DEFAULT 'customer',
                guild_id  VARCHAR(32) NOT NULL,
                connected_by_staff_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (tenant_id, purpose),
                UNIQUE (guild_id)
            )
        """))
        # discord-server-management 便2: 自社用サーバーの今の姿（本番は JSONB。SQLite は文字で持つ）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS discord_server_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                purpose VARCHAR(16) NOT NULL CHECK (purpose = 'own'),
                body TEXT NOT NULL,
                taken_by INTEGER,
                taken_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # discord-server-management 便3b: 反映の記録（本番は JSONB。SQLite は文字で持つ）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS discord_server_apply_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                purpose VARCHAR(16) NOT NULL CHECK (purpose = 'own'),
                plan_digest VARCHAR(64) NOT NULL,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                finished_at TIMESTAMP,
                applied_by INTEGER,
                result TEXT
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_profile (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_name VARCHAR(255),
                company_name_en VARCHAR(255),
                address TEXT,
                phone VARCHAR(50),
                email VARCHAR(255),
                website VARCHAR(255),
                seal_image_url TEXT,
                default_language CHAR(2) NOT NULL DEFAULT 'ja',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-1061 便2-2c2a: 発行元の会社情報（本番は会社ごとのスキーマ。試験では CHECK・外部キーを省く）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_issuer_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                region VARCHAR(20) NOT NULL,
                company_name VARCHAR(255) NOT NULL,
                email VARCHAR(255),
                website VARCHAR(255),
                country_code CHAR(2) NOT NULL,
                postal_code VARCHAR(10),
                prefecture_code CHAR(2),
                state_region VARCHAR(100),
                city VARCHAR(100) NOT NULL,
                address1 VARCHAR(255) NOT NULL,
                address2 TEXT,
                phone VARCHAR(16),
                is_invoice_registered BOOLEAN NOT NULL DEFAULT 0,
                registration_number VARCHAR(14),
                updated_by_user_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, region)
            )
        """))
        # === Phase 4 テーブル ===
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS notification_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                channel_type VARCHAR(20) DEFAULT 'discord',
                channel_name VARCHAR(100) NOT NULL,
                webhook_url VARCHAR(500) NOT NULL,
                event_types TEXT DEFAULT '[]',
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                blueprint_key TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_notification_channels_blueprint_key"
            " ON notification_channels (blueprint_key) WHERE blueprint_key IS NOT NULL"
        ))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS notification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                channel_id INTEGER,
                event_type VARCHAR(50) NOT NULL,
                title VARCHAR(255) NOT NULL,
                message TEXT,
                status VARCHAR(20) DEFAULT 'pending',
                sent_at TIMESTAMP,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS staff_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                report_code VARCHAR(20),
                report_type VARCHAR(20) NOT NULL,
                user_id INTEGER NOT NULL,
                period VARCHAR(20) NOT NULL,
                review TEXT,
                goals TEXT,
                challenges TEXT,
                self_evaluation TEXT,
                ai_feedback TEXT,
                reviewer_id INTEGER,
                reviewer_comment TEXT,
                reviewed_at TIMESTAMP,
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS archives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                source_table VARCHAR(100) NOT NULL,
                source_id INTEGER NOT NULL,
                archived_data TEXT NOT NULL,
                archived_by INTEGER,
                archived_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                restored_at TIMESTAMP,
                restored_by INTEGER
            )
        """))
        # Phase 5: シフト管理
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                user_id INTEGER NOT NULL,
                shift_date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                shift_type TEXT NOT NULL DEFAULT 'normal',
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # public.users 相当（SQLiteにはスキーマがないのでusersテーブルで代用）
        # ADR-027: locale カラム追加 / ADR-033: theme カラム追加
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL DEFAULT 999,
                username VARCHAR(255),
                email VARCHAR(255),
                full_name VARCHAR(255),
                role VARCHAR(50) DEFAULT 'user',
                is_active BOOLEAN DEFAULT TRUE,
                locale VARCHAR(10) NOT NULL DEFAULT 'ja',
                theme VARCHAR(10) NOT NULL DEFAULT 'light',
                message_display VARCHAR(10),
                is_super_admin BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login TIMESTAMP,
                password_argon2_hash TEXT,
                password_changed_at TIMESTAMP,
                password_must_change BOOLEAN NOT NULL DEFAULT FALSE,
                failed_login_count INTEGER NOT NULL DEFAULT 0,
                locked_until TIMESTAMP
            )
        """))
        # ADR-1013 便2: public.auth_refresh_tokens の SQLite 版（BYTEA→BLOB, UUID→TEXT, BIGSERIAL→INTEGER）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash BLOB NOT NULL UNIQUE,
                family_id TEXT NOT NULL,
                family_created_at TIMESTAMP NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                revoked_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL,
                last_used_at TIMESTAMP,
                user_agent_hash BLOB,
                trusted_device_id INTEGER
            )
        """))
        # ADR-1055 段A: 新しい機械の許可の3表の SQLite 版（BYTEA→BLOB, UUID→TEXT, BIGSERIAL→INTEGER, CHAR/VARCHAR→TEXT）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS user_trusted_devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash BLOB NOT NULL,
                label TEXT,
                user_agent TEXT,
                created_via TEXT NOT NULL,
                created_ip TEXT,
                created_location TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_used_at TIMESTAMP,
                last_ip TEXT,
                last_location TEXT,
                revoked_at TIMESTAMP,
                UNIQUE (user_id, token_hash)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS auth_login_requests (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                match_number TEXT NOT NULL,
                candidates TEXT NOT NULL,
                pending_token_hash BLOB NOT NULL UNIQUE,
                device_token_hash BLOB,
                label TEXT,
                user_agent TEXT,
                ip TEXT,
                location TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP NOT NULL,
                decided_at TIMESTAMP,
                decided_via TEXT,
                decided_by_user_id INTEGER,
                decided_device_id INTEGER,
                decided_note TEXT,
                reject_reason TEXT,
                failed_code_attempts INTEGER NOT NULL DEFAULT 0,
                admin_requested_at TIMESTAMP
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS user_recovery_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                code_id TEXT NOT NULL,
                code_hash TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                used_at TIMESTAMP,
                revoked_at TIMESTAMP,
                used_request_id TEXT
            )
        """))
        # ADR-1055 段W: 通知（web push）の購読の SQLite 版（列は migration と同じ10列）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS user_push_subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                trusted_device_id INTEGER NOT NULL,
                endpoint TEXT NOT NULL UNIQUE,
                p256dh TEXT NOT NULL,
                auth TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_success_at TIMESTAMP,
                failed_count INTEGER NOT NULL DEFAULT 0,
                revoked_at TIMESTAMP
            )
        """))
        # ADR-1013 便3: public.password_reset_tokens の SQLite 版（BYTEA→BLOB, BIGSERIAL→INTEGER）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                purpose TEXT NOT NULL CHECK (purpose IN ('reset', 'invite')),
                token_hash BLOB NOT NULL UNIQUE,
                expires_at TIMESTAMP NOT NULL,
                used_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-1068: public.staff_join_invites の SQLite 版（BYTEA→BLOB, BIGSERIAL→INTEGER, TIMESTAMPTZ→TIMESTAMP）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS staff_join_invites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                created_by INTEGER NOT NULL,
                token_hash BLOB NOT NULL UNIQUE,
                expires_at TIMESTAMP NOT NULL,
                status TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'submitted', 'linked', 'revoked')),
                user_id INTEGER,
                staff_id INTEGER,
                reg_code_hash BLOB UNIQUE,
                reg_code_expires_at TIMESTAMP,
                discord_channel_id TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                submitted_at TIMESTAMP,
                linked_at TIMESTAMP,
                revoked_at TIMESTAMP
            )
        """))
        # ADR-1013 便5: public.webauthn_credentials の SQLite 版（BYTEA→BLOB, UUID→TEXT, TEXT[]→TEXT, BIGSERIAL→INTEGER）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS webauthn_credentials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                credential_id BLOB NOT NULL UNIQUE,
                public_key BLOB NOT NULL,
                sign_count INTEGER NOT NULL DEFAULT 0,
                transports TEXT NOT NULL DEFAULT '[]',
                backup_eligible BOOLEAN NOT NULL DEFAULT FALSE,
                backup_state BOOLEAN NOT NULL DEFAULT FALSE,
                aaguid TEXT,
                label TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_used_at TIMESTAMP
            )
        """))
        # ADR-1013 便6: public.passkey_enroll_prompt_skips の SQLite 版（BIGSERIAL→INTEGER, TIMESTAMPTZ→TIMESTAMP）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS passkey_enroll_prompt_skips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                skipped_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # テストユーザー投入
        await conn.execute(text("""
            INSERT OR IGNORE INTO users (id, tenant_id, username, email, role, is_active, locale, theme)
            VALUES (999, 999, 'testuser', 'test@example.com', 'admin', TRUE, 'ja', 'light')
        """))
        # 配送キャリア認証情報テーブル（migration 20260608 + A4 20260614 相当: SQLite 互換版）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_carrier_credentials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                carrier TEXT NOT NULL,
                client_id_encrypted TEXT NOT NULL DEFAULT '',
                client_secret_encrypted TEXT NOT NULL DEFAULT '',
                environment TEXT NOT NULL DEFAULT 'production',
                account_number_encrypted TEXT,
                updated_by_user_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_tested_at TIMESTAMP,
                last_test_ok BOOLEAN,
                last_test_message TEXT,
                UNIQUE (tenant_id, carrier, environment)
            )
        """))
        # 目標テーブル（migration 075 相当: SQLite 互換版）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                team_id INTEGER,
                period_type VARCHAR(10) NOT NULL,
                period_year INTEGER NOT NULL,
                period_num INTEGER NOT NULL,
                kpi_type VARCHAR(30) NOT NULL,
                target_value REAL NOT NULL,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, team_id, period_type, period_year, period_num, kpi_type)
            )
        """))
        # ADR-138 PR1: 成約・失注理由マスタ（close_reasons / deal_close_reasons）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS close_reasons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type VARCHAR(10) NOT NULL,
                label TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (type, label)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS deal_close_reasons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER REFERENCES leads(id),
                reason_id INTEGER NOT NULL REFERENCES close_reasons(id),
                is_primary INTEGER NOT NULL DEFAULT 0,
                UNIQUE (lead_id, reason_id)
            )
        """))
        # Google Drive 連携設定テーブル（中重要度 audit テスト用）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_google_drive_config (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                access_token_encrypted TEXT NOT NULL DEFAULT 'enc_dummy',
                refresh_token_encrypted TEXT NOT NULL DEFAULT 'enc_dummy',
                token_expiry TEXT,
                account_email TEXT,
                folder_id TEXT,
                connected_by_user_id INTEGER,
                connected_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # 顧客優先度スコアテーブル（中重要度 audit テスト用）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS customer_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER NOT NULL UNIQUE,
                score REAL,
                tier TEXT,
                confidence REAL,
                signal_summary TEXT,
                override_score REAL,
                override_note TEXT,
                override_by INTEGER,
                override_at TEXT,
                computed_at TEXT,
                manually_overridden INTEGER DEFAULT 0
            )
        """))
        # 登録トークンテーブル（中重要度 audit テスト用）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS registration_tokens (
                id TEXT PRIMARY KEY,
                tenant_id INTEGER NOT NULL,
                lead_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL,
                type TEXT NOT NULL DEFAULT 'register',
                expires_at TEXT NOT NULL,
                created_by INTEGER,
                used_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-138: デフォルト成約・失注理由を初回投入
        await conn.execute(text("""
            INSERT OR IGNORE INTO close_reasons (id, type, label, sort_order) VALUES
                (1, 'won', '在庫・品揃え', 1),
                (2, 'won', '価格', 2),
                (3, 'won', 'その他', 99),
                (4, 'lost', '価格が合わなかった', 1),
                (5, 'lost', '対応が遅れた', 4),
                (6, 'lost', 'その他', 99)
        """))
        # テナント削除テスト用: tenants テーブル（public. は rewrite で除去済み）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenants (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_code  TEXT NOT NULL UNIQUE,
                tenant_name  TEXT NOT NULL DEFAULT '',
                company_name TEXT NOT NULL DEFAULT '',
                is_active    INTEGER NOT NULL DEFAULT 1,
                meta_review_tenant INTEGER NOT NULL DEFAULT 0,
                meta_review_login_until TIMESTAMP
            )
        """))
        # テナント削除 中央監査ログ（public. は rewrite で除去済み）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_deletion_audit (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id     INTEGER NOT NULL,
                tenant_code   TEXT NOT NULL,
                tenant_name   TEXT NOT NULL,
                mode          TEXT NOT NULL,
                status        TEXT NOT NULL,
                actor_id      INTEGER,
                actor_email   TEXT NOT NULL,
                executed_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at  TIMESTAMP,
                error_message TEXT,
                meta          TEXT
            )
        """))
        # ADR-108 Phase B-1: 販売形態複数選択テーブル（SQLite互換、スキーマなし）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_sales_form_options (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                label VARCHAR(100) NOT NULL,
                value VARCHAR(50) NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, value)
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS lead_sales_form_selections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
                option_id INTEGER NOT NULL REFERENCES tenant_sales_form_options(id) ON DELETE RESTRICT,
                other_text TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (lead_id, option_id)
            )
        """))
        # テスト用デフォルト選択肢を投入（tenant_id=999）
        await conn.execute(text("""
            INSERT OR IGNORE INTO tenant_sales_form_options (id, tenant_id, label, value, sort_order) VALUES
                (1, 999, '実店舗', 'physical_store', 1),
                (2, 999, 'ECサイト', 'ec_site', 2),
                (3, 999, 'ライブ配信', 'live_streaming', 3),
                (4, 999, '卸・代理店', 'wholesale', 4),
                (5, 999, 'その他', 'other', 5)
        """))
        # テナント単位フィーチャーフラグ（SQLite互換、スキーマなし）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tenant_features (
                tenant_id INTEGER NOT NULL,
                feature_key TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (tenant_id, feature_key)
            )
        """))
        # attachment-storage 便4: 添付ファイル保管台帳（SQLite互換、スキーマなし）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS lead_attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                lead_id INTEGER NOT NULL,
                message_id TEXT NOT NULL UNIQUE,
                platform TEXT NOT NULL DEFAULT 'discord',
                file_path TEXT NOT NULL,
                file_size INTEGER NOT NULL DEFAULT 0,
                content_type TEXT,
                original_filename TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # ADR-159 便B: Discord チャンネル別 webhook（token は暗号化済み・SQLite互換、スキーマなし）
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS discord_channel_webhooks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id INTEGER NOT NULL,
                channel_id TEXT NOT NULL UNIQUE,
                webhook_id TEXT NOT NULL,
                webhook_token_encrypted TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
    yield


@pytest_asyncio.fixture
async def db_session(test_engine, setup_test_db):
    """各テスト用のDBセッション。テスト後にデータをクリーンアップ。"""
    async_session = sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
        await session.rollback()

    # テスト後にデータを全削除（FK制約順）
    async with test_engine.begin() as conn:
        await conn.execute(text("DELETE FROM discord_channel_webhooks"))
        await conn.execute(text("DELETE FROM audit_logs"))
        await conn.execute(text("DELETE FROM password_reset_tokens"))
        await conn.execute(text("DELETE FROM staff_join_invites"))
        await conn.execute(text("DELETE FROM goals"))
        await conn.execute(text("DELETE FROM tenant_google_drive_config"))
        await conn.execute(text("DELETE FROM customer_scores"))
        await conn.execute(text("DELETE FROM registration_tokens"))
        await conn.execute(text("DELETE FROM tenant_carrier_credentials"))
        await conn.execute(text("DELETE FROM invoice_item_sources"))
        await conn.execute(text("DELETE FROM invoice_items"))
        await conn.execute(text("DELETE FROM invoices"))
        await conn.execute(text("DELETE FROM quote_item_sources"))
        await conn.execute(text("DELETE FROM tenant_settings"))
        await conn.execute(text("DELETE FROM quote_items"))
        await conn.execute(text("DELETE FROM quotes"))
        await conn.execute(text("DELETE FROM shipping_rates"))
        await conn.execute(text("DELETE FROM shipping_zones"))
        await conn.execute(text("DELETE FROM archives"))
        await conn.execute(text("DELETE FROM staff_reports"))
        await conn.execute(text("DELETE FROM notification_logs"))
        await conn.execute(text("DELETE FROM notification_channels"))
        await conn.execute(text("DELETE FROM purchase_order_items"))
        await conn.execute(text("DELETE FROM purchase_orders"))
        await conn.execute(text("DELETE FROM order_item_returns"))  # 割り当てより先（外部キー）
        await conn.execute(text("DELETE FROM order_item_allocations"))  # order_items より先（外部キー）
        await conn.execute(text("DELETE FROM order_items"))
        await conn.execute(text("DELETE FROM suppliers"))
        # Sprint 8: tenant_profile
        await conn.execute(text("DELETE FROM tenant_profile"))
        # ADR-1061 便2-2c2a: 発行元の会社情報
        await conn.execute(text("DELETE FROM tenant_issuer_profiles"))
        # Sprint D2: tenant_discord_config
        await conn.execute(text("DELETE FROM discord_server_apply_runs"))
        await conn.execute(text("DELETE FROM discord_server_snapshots"))
        await conn.execute(text("DELETE FROM tenant_discord_config"))
        await conn.execute(text("DELETE FROM order_commissions"))
        await conn.execute(text("DELETE FROM tenant_commission_settings"))
        await conn.execute(text("DELETE FROM order_shipping_details"))
        await conn.execute(text("DELETE FROM order_purchase_details"))
        await conn.execute(text("DELETE FROM order_financials"))
        await conn.execute(text("DELETE FROM orders"))
        await conn.execute(text("DELETE FROM products"))
        await conn.execute(text("DELETE FROM deal_close_reasons"))
        # 便D-1: DELETE FROM deals 除去済み（deals テーブルはテスト環境に存在しない）
        await conn.execute(text("DELETE FROM close_reasons"))
        # ADR-138: デフォルト理由を再投入（テスト間の独立性確保）
        await conn.execute(text("""
            INSERT OR IGNORE INTO close_reasons (id, type, label, sort_order) VALUES
                (1, 'won', '在庫・品揃え', 1),
                (2, 'won', '価格', 2),
                (3, 'won', 'その他', 99),
                (4, 'lost', '価格が合わなかった', 1),
                (5, 'lost', '対応が遅れた', 4),
                (6, 'lost', 'その他', 99)
        """))
        # ADR-108 Phase B-1: 選択データのみクリア（マスタは再投入）
        await conn.execute(text("DELETE FROM lead_sales_form_selections"))
        await conn.execute(text("DELETE FROM tenant_features"))
        await conn.execute(text("DELETE FROM leads"))
        # マスタを再投入
        await conn.execute(text("""
            INSERT OR IGNORE INTO tenant_sales_form_options (id, tenant_id, label, value, sort_order) VALUES
                (1, 999, '実店舗', 'physical_store', 1),
                (2, 999, 'ECサイト', 'ec_site', 2),
                (3, 999, 'ライブ配信', 'live_streaming', 3),
                (4, 999, '卸・代理店', 'wholesale', 4),
                (5, 999, 'その他', 'other', 5)
        """))
        # Phase 1-B-2 Step 5b-1: companies/contacts 副テーブル → 本体
        # ADR-089 Sprint 6: customer_contact_channels/customer_discord/customer_sales_channels/customer_addresses は削除済み
        await conn.execute(text("DELETE FROM contact_contact_channels"))
        await conn.execute(text("DELETE FROM contact_discord"))
        await conn.execute(text("DELETE FROM contact_emails"))
        await conn.execute(text("DELETE FROM contacts"))
        await conn.execute(text("DELETE FROM company_discord"))
        await conn.execute(text("DELETE FROM company_sales_channels"))
        await conn.execute(text("DELETE FROM company_addresses"))
        await conn.execute(text("DELETE FROM companies"))
        await conn.execute(text("DELETE FROM bots"))
        await conn.execute(text("DELETE FROM shifts"))
        await conn.execute(text("DELETE FROM staff_ui_preferences"))
        await conn.execute(text("DELETE FROM staff_emails"))
        await conn.execute(text("DELETE FROM staff"))
        await conn.execute(text("DELETE FROM team_members"))
        await conn.execute(text("DELETE FROM teams"))
        await conn.execute(text("DELETE FROM user_roles"))
        await conn.execute(text("DELETE FROM role_permissions"))
        await conn.execute(text("DELETE FROM discord_retired_roles"))
        await conn.execute(text("DELETE FROM discord_retired_members"))
        await conn.execute(text("DELETE FROM role_discord_links"))
        await conn.execute(text("DELETE FROM role_permission_customizations"))
        await conn.execute(text("DELETE FROM role_allowed_tenants"))
        await conn.execute(text("DELETE FROM roles"))
        # テナント削除テスト用クリーンアップ（FK 順: audit → tenants）
        await conn.execute(text("DELETE FROM tenant_deletion_audit"))
        await conn.execute(text("DELETE FROM channel_master_tenant_settings"))
        await conn.execute(text("DELETE FROM channel_masters WHERE tenant_id IS NOT NULL"))
        await conn.execute(text("DELETE FROM tenants WHERE id > 90"))


@pytest_asyncio.fixture
async def sqlite_auth_events(db_session):
    """選んだ試験だけが使う auth_events 表（ほかの試験に残さない）。"""
    await db_session.execute(
        text(
            "CREATE TABLE auth_events (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TIMESTAMP, "
            "user_id INTEGER, path TEXT, status_code INTEGER, reason TEXT, user_agent TEXT)"
        )
    )
    await db_session.commit()
    yield
    await db_session.rollback()
    await db_session.execute(text("DROP TABLE IF EXISTS auth_events"))
    await db_session.commit()


def _mock_user():
    """テスト用のUserオブジェクトを生成"""
    from app.models import User
    user = User()
    user.id = 999
    user.tenant_id = 999
    user.username = "testuser"
    user.email = "test@example.com"
    user.role = "admin"
    user.is_active = True
    return user


def _make_noop_audit_log():
    """
    audit_logのスキーマ指定（tenant_NNN.audit_logs）をSQLiteで動くように差し替える。
    SQLiteにはスキーマの概念がないため、単にaudit_logsテーブルに直接INSERTする。
    """
    async def mock_record_audit_log(db, tenant_id, user_id, action, table_name,
                                     record_id=None, old_data=None, new_data=None):
        import json
        old_json = json.dumps(old_data, ensure_ascii=False, default=str) if old_data else None
        new_json = json.dumps(new_data, ensure_ascii=False, default=str) if new_data else None
        await db.execute(
            text("""
                INSERT INTO audit_logs (tenant_id, user_id, action, table_name, record_id, old_data, new_data)
                VALUES (:tenant_id, :user_id, :action, :table_name, :record_id, :old_data, :new_data)
            """),
            {
                "tenant_id": tenant_id, "user_id": user_id, "action": action,
                "table_name": table_name, "record_id": record_id,
                "old_data": old_json, "new_data": new_json,
            },
        )
    return mock_record_audit_log


ALL_TEST_PERMISSIONS = {
    "system.manage", "system.audit_view",
    "roles.view", "roles.create", "roles.update", "roles.delete", "roles.assign",
    "customers.view", "customers.create", "customers.update", "customers.delete",
    "leads.view", "leads.create", "leads.update", "leads.delete", "leads.convert",
    "leads.discord_invite", "leads.discord_resync", "leads.discord_remove_channel", "leads.discord_kick", "leads.discord_ban",
    "deals.view", "deals.create", "deals.update", "deals.delete",
    "orders.view", "orders.create", "orders.update", "orders.delete",
    "teams.view", "teams.create", "teams.update", "teams.delete", "teams.manage_members",
    "dashboard.view", "reports.view", "reports.export",
    # Phase 2
    "products.view", "products.create", "products.update", "products.delete",
    "quotes.view", "quotes.create", "quotes.update", "quotes.delete", "quotes.approve",
    "invoices.view", "invoices.create", "invoices.update", "invoices.void",
    "shipping.view", "shipping.manage", "shipping.calculate",
    # Phase 3
    "suppliers.view", "suppliers.create", "suppliers.update", "suppliers.delete",
    "purchase_orders.view", "purchase_orders.create", "purchase_orders.update", "purchase_orders.receive",
    # Phase 4
    "notifications.view", "notifications.manage",
    "staff_reports.view_own", "staff_reports.view_team", "staff_reports.create", "staff_reports.review",
    "archive.view", "archive.manage",
    # Phase 5
    "shifts.view", "shifts.manage",
    "erp.view", "erp.sync",
    # Phase 1 再設計: staff / bots
    "staff.view", "staff.create", "staff.update", "staff.delete",
    "bots.view", "bots.create", "bots.update", "bots.delete",
    # Sprint 8 / F8: テナント発行者情報 (PO PDF / メール差出人)
    "tenant.profile.view", "tenant.profile.edit",
    # 目標管理
    "goals.view", "goals.edit",
    # 顧客優先度スコア
    "analytics.customer_priority.view", "analytics.customer_priority.override",
    # 在庫可視性設定
    "tenant.inventory_visibility.edit",
    # メッセージング
    "messaging.view", "messaging.send",
    # ADR-1101: 翻訳の用語カード
    "translation.terms.manage",
}


async def _mock_load_user_permissions(db, tenant_id, user_id):
    """
    テスト中は全権限を持つものとして扱う（権限チェックを全パスさせる）。
    require_permission は内部で load_user_permissions を呼ぶため、
    ここで全キーを返すようにモックすれば全エンドポイントが通る。
    """
    return ALL_TEST_PERMISSIONS


@pytest.fixture(autouse=True)
def bypass_permissions():
    """
    全テストで `load_user_permissions` を自動モック。
    既存のget_db を MagicMock で差し替えているテスト（test_celery等）も
    権限チェックを通過できるようになる。
    """
    with patch("app.auth.dependencies.load_user_permissions", _mock_load_user_permissions):
        yield


@pytest.fixture(autouse=True)
def _no_own_staff_sync_task(monkeypatch):
    """第2段 2b: 書いたあとの 1 回の点検を試験では裏で動かさない（本物の DB・Discord へ行かないように）。"""
    from app.services import discord_own_staff_sync

    monkeypatch.setattr(discord_own_staff_sync, "SCHEDULE_ENABLED", False)


@pytest.fixture(autouse=True)
def _no_customer_reply_notice_task(monkeypatch):
    """第2段 2d: お客さんの返信の知らせを試験では裏で動かさない（本物の DB・Discord へ行かないように）。"""
    from app.services import customer_reply_notifier

    monkeypatch.setattr(customer_reply_notifier, "SCHEDULE_ENABLED", False)


@pytest_asyncio.fixture
async def client(db_session):
    """
    テスト用HTTPクライアント。
    認証・DB・audit_log・権限チェックをモックしてSQLiteで動作させる。
    """
    from app.auth.dependencies import (
        get_current_tenant,
        get_current_user,
        require_tenant_admin,
    )
    from app.database import get_db
    from app.main import app

    mock_user = _mock_user()

    async def override_get_db():
        yield db_session

    async def override_get_current_user():
        return mock_user

    async def override_get_current_tenant():
        return 999

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    # tenant admin 判定は user_roles（SQLite では系統が違う）を引くため、client 経由の試験ではモックユーザーを通す。
    # 判定そのものは test_tenant_admin_ssot.py で検証する
    app.dependency_overrides[require_tenant_admin] = override_get_current_user
    app.dependency_overrides[get_current_tenant] = override_get_current_tenant

    transport = ASGITransport(app=app)
    # audit_log と権限チェックをまとめてモック（ネスト制限回避のため ExitStack 使用）
    from contextlib import ExitStack
    _audit_targets = [
        # ADR-089 Sprint 3: app.routers.customers 廃止済み
        # deal-removal 便C: app.routers.deals 廃止済み
        "app.routers.orders",
        "app.routers.order_financials",
        "app.routers.order_shipping_details",
        "app.routers.order_purchase_details",
        # ADR-021 Sprint 5: 報酬計算 MVP
        "app.routers.tenant_commission_settings",
        "app.routers.order_commissions",
        "app.routers.leads", "app.routers.teams", "app.routers.roles",
        "app.routers.products", "app.routers.shipping", "app.routers.quotes",
        "app.routers.invoices", "app.routers.suppliers", "app.routers.purchase_orders",
        "app.routers.notifications",
        "app.routers.staff_reports", "app.routers.archives",
        "app.routers.shifts",
        "app.routers.erp",
        # Phase 1-B-2 Step 5b-1: 新 routers
        "app.routers.companies", "app.routers.contacts",
        # Phase 1-B-1 wiring (B-1): /staff/me 追加に伴うスタッフ系テスト
        "app.routers.staff",
        "app.services.role_assignment",
        "app.services.staff_create",  # ADR-1068: POST /staff の中身を切り出した先
        # Sprint 8 / F8: テナント発行者情報
        "app.routers.tenant_profile",
        "app.routers.issuer_profiles",
        # Sprint D2: Discord Guild 設定
        "app.routers.discord_guild_config",
        # 監査ログ補完（高重要度2系統）
        "app.routers.goals",
        "app.routers.integrations",
        # 監査ログ補完（中重要度4系統）
        "app.routers.customer_priority",
        "app.routers.registration_tokens",
        "app.routers.tenant_admin_inventory_visibility",
    ]
    with ExitStack() as stack:
        for target in _audit_targets:
            stack.enter_context(patch(f"{target}.record_audit_log", _make_noop_audit_log()))
        stack.enter_context(patch("app.auth.dependencies.load_user_permissions", _mock_load_user_permissions))
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac

    app.dependency_overrides.clear()


# 相談係AIの第2段階の試験（backend/tests/ops/test_ops_case_db.py・backend/tests/test_ops_case_router.py）用:
# 本番の表の写しではなく、主キーの形・秘密の列・拒否表の名前を試すための作り物の表。
# 持ち主を superuser でない役にして使い捨ての DB に作るため、bootstrap_tenant_schema は使わない。
OPS_CASE_PLAIN_DEMO_DDL = "CREATE TABLE public.plain_demo (id integer PRIMARY KEY, memo text, email text)"
OPS_CASE_TEXT_PK_DDL = "CREATE TABLE public.text_pk (code text PRIMARY KEY, memo text)"
OPS_CASE_SMALL_PK_DDL = "CREATE TABLE public.small_pk (id smallint PRIMARY KEY, memo text)"
OPS_CASE_HAS_SECRET_DDL = "CREATE TABLE public.has_secret (id integer PRIMARY KEY, memo text, api_token text)"
OPS_CASE_TWO_PK_DDL = "CREATE TABLE public.two_pk (a integer, b integer, memo text, PRIMARY KEY (a, b))"
OPS_CASE_TENANT_LEADS_DDL = "CREATE TABLE tenant_001.leads (id uuid PRIMARY KEY, customer_name text, email text)"
OPS_CASE_TENANT_LEADS_NO_EMAIL_DDL = "CREATE TABLE tenant_001.leads (id uuid PRIMARY KEY, customer_name text)"
OPS_CASE_TENANT_VIEWER_ACCOUNTS_DDL = "CREATE TABLE tenant_001.viewer_accounts (id integer PRIMARY KEY, note text)"

# リード分析の試験用の表
LEAD_REGRESSION_PG_DDL = """
CREATE SCHEMA tenant_001;
CREATE TABLE tenant_001.leads (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL DEFAULT 1, lead_code VARCHAR(20),
    customer_name VARCHAR(255) NOT NULL, channel_type VARCHAR(30), initiative VARCHAR(10), type VARCHAR(50),
    status VARCHAR(50) DEFAULT 'lead', temperature VARCHAR(20), estimated_scale VARCHAR(20),
    customer_type VARCHAR(50), country VARCHAR(100), competitor_check BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(), updated_at TIMESTAMPTZ DEFAULT NOW());
CREATE TABLE tenant_001.tenant_sales_form_options (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL, label VARCHAR(100) NOT NULL, value VARCHAR(100) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE (tenant_id, value));
CREATE TABLE tenant_001.lead_sales_form_selections (
    id SERIAL PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES tenant_001.leads(id) ON DELETE CASCADE,
    option_id INTEGER NOT NULL REFERENCES tenant_001.tenant_sales_form_options(id) ON DELETE RESTRICT,
    other_text TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE (lead_id, option_id));
CREATE TABLE tenant_001.close_reasons (
    id SERIAL PRIMARY KEY, type VARCHAR(10) NOT NULL, label TEXT NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1, created_at TIMESTAMPTZ DEFAULT NOW(), UNIQUE (type, label));
CREATE TABLE tenant_001.deal_close_reasons (
    id SERIAL PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES tenant_001.leads(id),
    reason_id INTEGER NOT NULL REFERENCES tenant_001.close_reasons(id), is_primary __PRIMARY_TYPE__ NOT NULL DEFAULT __PRIMARY_DEFAULT__,
    UNIQUE (lead_id, reason_id));
CREATE TABLE tenant_001.lead_channels (
    id SERIAL PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES tenant_001.leads(id) ON DELETE CASCADE,
    platform VARCHAR(30) NOT NULL, external_id VARCHAR(255) NOT NULL, display_name VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (platform, external_id));
CREATE TABLE tenant_001.meta_messages (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL DEFAULT 1,
    lead_id INTEGER REFERENCES tenant_001.leads(id) ON DELETE SET NULL,
    platform VARCHAR(20) NOT NULL DEFAULT 'messenger', sender_id VARCHAR(100) NOT NULL, sender_name VARCHAR(200),
    message_id TEXT, message_text TEXT, direction VARCHAR(10) NOT NULL DEFAULT 'inbound', raw_payload JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(), recipient_id VARCHAR(100), messaging_type VARCHAR(20),
    message_tag VARCHAR(50), page_id VARCHAR(50), original_language VARCHAR(10), occurred_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ DEFAULT NULL, is_manual BOOLEAN);
CREATE UNIQUE INDEX ON tenant_001.meta_messages (message_id) WHERE message_id IS NOT NULL;
CREATE TABLE tenant_001.conversation_logs (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL, lead_id INTEGER REFERENCES tenant_001.leads(id) ON DELETE RESTRICT,
    contact_id INTEGER, company_id INTEGER, deal_id INTEGER, channel_type VARCHAR(30) NOT NULL,
    channel_identity VARCHAR(255), direction VARCHAR(10) NOT NULL CHECK (direction IN ('inbound', 'outbound')),
    sender VARCHAR(100), content_text TEXT, original_language VARCHAR(10), external_message_id VARCHAR(255) UNIQUE,
    raw_payload JSONB, status VARCHAR(20) DEFAULT 'sent', translated_text TEXT, analysis JSONB,
    occurred_at TIMESTAMPTZ NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ DEFAULT NULL, recorded_by_user_id INTEGER);
CREATE TABLE tenant_001.meta_message_reactions (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL DEFAULT 1,
    meta_message_id INTEGER NOT NULL REFERENCES tenant_001.meta_messages(id) ON DELETE CASCADE,
    emoji_name TEXT NOT NULL, reactor_discord_user_id TEXT NOT NULL);
CREATE TABLE tenant_001.message_translations (
    id SERIAL PRIMARY KEY, message_id TEXT NOT NULL, target_language VARCHAR(10) NOT NULL,
    translated_text TEXT NOT NULL, confidence real, flagged_terms jsonb, UNIQUE (message_id, target_language));
CREATE TABLE tenant_001.customer_scores (id SERIAL PRIMARY KEY, lead_id INTEGER NOT NULL);
CREATE TABLE tenant_001.message_labels (id SERIAL PRIMARY KEY, lead_id INTEGER);
CREATE TABLE tenant_001.quotes (id SERIAL PRIMARY KEY, lead_id INTEGER REFERENCES tenant_001.leads(id));
CREATE TABLE tenant_001.companies (id SERIAL PRIMARY KEY, lead_id INTEGER REFERENCES tenant_001.leads(id));
CREATE TABLE tenant_001.contacts (id SERIAL PRIMARY KEY, lead_id INTEGER REFERENCES tenant_001.leads(id));
CREATE TABLE tenant_001.outbound_translation_drafts (id SERIAL PRIMARY KEY, lead_id INTEGER);
CREATE TABLE tenant_001.lead_attachments (id SERIAL PRIMARY KEY, lead_id INTEGER REFERENCES tenant_001.leads(id) ON DELETE CASCADE);
CREATE TABLE tenant_001.audit_logs (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL DEFAULT 1, user_id INTEGER NOT NULL DEFAULT 1,
    action VARCHAR(50) NOT NULL, table_name VARCHAR(100) NOT NULL, record_id INTEGER, old_data JSONB, new_data JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW());
CREATE TABLE IF NOT EXISTS public.registration_tokens (
    id SERIAL PRIMARY KEY, tenant_id INTEGER NOT NULL, lead_id INTEGER NOT NULL);
-- 名簿（新しい形）。この DDL に public.tenants は無いため外部キーは付けない。試験は共用行（tenant_id IS NULL）だけ読む
CREATE TABLE IF NOT EXISTS public.channel_masters (
    id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    tenant_id INTEGER NULL,
    platform VARCHAR(50) NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    connection_type VARCHAR(10) NOT NULL,
    conversation_store VARCHAR(20) NOT NULL,
    is_verbatim BOOLEAN NOT NULL DEFAULT TRUE,
    conversion_item VARCHAR(30) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
INSERT INTO public.channel_masters (tenant_id, platform, display_name, connection_type, conversation_store, is_verbatim, conversion_item) VALUES
  (NULL, 'messenger', 'Messenger', 'auto', 'meta_messages', TRUE, 'baseline'),
  (NULL, 'instagram', 'Instagram', 'auto', 'meta_messages', TRUE, 'channel_instagram'),
  (NULL, 'whatsapp', 'WhatsApp', 'manual', 'meta_messages', TRUE, 'channel_whatsapp');
INSERT INTO tenant_001.close_reasons (type, label, sort_order) VALUES
  ('lost', 'r1', 1), ('lost', 'r2', 2), ('lost', 'r3', 3), ('lost', 'r4', 4), ('lost', 'r5', 5),
  ('lost', 'r6', 6), ('lost', 'r7', 7), ('lost', 'r8', 99),
  ('won', 'w1', 1), ('won', 'w2', 2), ('won', 'w3', 3), ('won', 'w4', 4), ('won', 'w5', 5), ('won', 'w6', 6), ('won', 'w7', 7);
-- 元の行（本番の leads の id 4・6 と、その元のメッセージ）
INSERT INTO tenant_001.leads (id, lead_code, customer_name, status) VALUES (4, 'LD-4', 'orig4', 'lead'), (6, 'LD-6', 'orig6', 'lead');
INSERT INTO tenant_001.meta_messages (lead_id, platform, sender_id, message_id, direction, message_text)
  VALUES (4, 'discord', 'd1', 'orig-m1', 'inbound', 'a'), (4, 'discord', 'd1', 'orig-m2', 'outbound', 'b');
SELECT setval('tenant_001.leads_id_seq', 100);
"""

# リード分析の試験用の表
LEAD_FACTORS_MSG_DDL = {
    "meta_messages": """
        CREATE TABLE IF NOT EXISTS meta_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL DEFAULT 999,
            lead_id INTEGER, platform VARCHAR(20) NOT NULL DEFAULT 'messenger',
            sender_id VARCHAR(100) NOT NULL DEFAULT 'x', message_text TEXT,
            direction VARCHAR(10) NOT NULL DEFAULT 'inbound',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, deleted_at TIMESTAMP,
            is_manual BOOLEAN)
    """,
    "conversation_logs": """
        CREATE TABLE IF NOT EXISTS conversation_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL DEFAULT 999,
            lead_id INTEGER, channel_type VARCHAR(30) NOT NULL DEFAULT 'whatsapp',
            direction VARCHAR(10) NOT NULL, content_text TEXT,
            occurred_at TIMESTAMP NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMP)
    """,
}

# 会話の一本化の試験用の表（SQLite 用の最小定義）
CONV_UNIFY_MESSAGE_TRANSLATIONS_DDL = """
    CREATE TABLE IF NOT EXISTS message_translations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER,
        message_id TEXT NOT NULL,
        target_language VARCHAR(10),
        translated_text TEXT,
        confidence REAL,
        flagged_terms TEXT
    )
"""

CONV_UNIFY_MESSAGE_LABELS_DDL = """
    CREATE TABLE IF NOT EXISTS message_labels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER,
        message_id INTEGER,
        lead_id INTEGER,
        label TEXT,
        confidence REAL,
        direction TEXT,
        source TEXT
    )
"""

CONV_UNIFY_CONVERSATION_LOGS_DDL = """
    CREATE TABLE IF NOT EXISTS conversation_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER NOT NULL DEFAULT 999,
        lead_id INTEGER,
        channel_type TEXT,
        direction TEXT,
        content_text TEXT,
        external_message_id TEXT,
        occurred_at TIMESTAMP,
        deleted_at TIMESTAMP
    )
"""


# アプリ内の鈴（user_notices）の試験用の表（SQLite 用の最小定義）
USER_NOTICE_DDL = [
    "CREATE TABLE users (id INTEGER PRIMARY KEY, tenant_id INTEGER, is_active BOOLEAN, is_super_admin BOOLEAN,"
    " full_name TEXT, username TEXT, email TEXT)",
    "CREATE TABLE notice_fallback_recipients (user_id INTEGER PRIMARY KEY, updated_by INTEGER, updated_at TIMESTAMP)",
    "CREATE TABLE leads (id INTEGER PRIMARY KEY, tenant_id INTEGER, discord_user_id TEXT, assigned_to INTEGER, discord_guild_channel_id TEXT)",
    "CREATE TABLE lead_channels (id INTEGER PRIMARY KEY, lead_id INTEGER, platform TEXT, external_id TEXT)",
    # ADR-1104: ロールの表は public の下に作る（create_user_notice_tables が public を ATTACH する）
    "CREATE TABLE public.roles (id INTEGER PRIMARY KEY, tenant_id INTEGER, system_key TEXT)",
    "CREATE TABLE public.user_roles (tenant_id INTEGER NOT NULL, user_id INTEGER, role_id INTEGER)",
    "CREATE TABLE staff (id INTEGER PRIMARY KEY, tenant_id INTEGER, user_id INTEGER, discord_user_id TEXT)",
    "CREATE TABLE user_notices (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, kind TEXT NOT NULL,"
    " actor_name TEXT, channel_name TEXT, link_url TEXT, created_at TIMESTAMP NOT NULL, read_at TIMESTAMP)",
]


async def create_user_notice_tables(conn):
    """user_notices と、宛先の解決に使う表を作る（conn は engine.begin() の接続）。"""
    await conn.execute(text("ATTACH DATABASE ':memory:' AS public"))
    for ddl in USER_NOTICE_DDL:
        await conn.execute(text(ddl))


# ADR-1063 便5: RLS の点検（scripts/check_public_tenant_rls.py）の試験で、使い捨ての DB に作る見本の表。
# 本番の表の写しではない。backend/tests/test_check_public_tenant_rls.py が使う。
RLS_PROBE_TABLE_DDL = "CREATE TABLE public.ci_rls_probe (id int PRIMARY KEY, tenant_id int NOT NULL)"
RLS_PROBE_NO_TENANT_DDL = "CREATE TABLE public.ci_no_tenant (id int PRIMARY KEY)"
RLS_PROBE_OTHER_SCHEMA_DDL = "CREATE TABLE ci_other.ci_rls_probe (id int PRIMARY KEY, tenant_id int NOT NULL)"


@pytest.fixture
def stub_invoice_totals(monkeypatch):
    """SQLite の試験用: invoice_totals.load_totals_inputs を差し替える（public の表を読まない）。

    既定は DAP・税率 10%（2019-10-01）・為替 USD=150。試験は返り値の .set(...) で中身を変えられる。
    """
    from datetime import date, datetime, timezone
    from decimal import Decimal

    from app.services import invoice_totals as it

    state = {
        "incoterms": "DAP",
        "tax": it.TaxRow(rate_percent=Decimal("10.00"), effective_from=date(2019, 10, 1)),
        "duty_rules": (),
        "fx": {"USD": it.FxRow(currency="USD", rate_jpy=Decimal("150.0000"), fetched_at=datetime(2026, 11, 15, 1, 0, tzinfo=timezone.utc))},
        "payment_fee_rows": None,
        "calls": [],
    }

    async def _fake(db, tenant_id, *, destination, base_date, **kw):
        state["calls"].append({"destination": destination, "base_date": base_date, **kw})
        return it.TotalsInputs(
            base_date=base_date, incoterms=state["incoterms"], tax=state["tax"],
            duty_rules=state["duty_rules"], fx=state["fx"],
            payment_fee_rows=state["payment_fee_rows"] if kw.get("payment_method_type") == "paypal" else None,
        )

    class _Handle:
        def set(self, **kw):
            state.update(kw)
            return self

        @property
        def calls(self):
            return state["calls"]

    monkeypatch.setattr(it, "load_totals_inputs", _fake)
    return _Handle()


@pytest.fixture
def fake_payment_ref(monkeypatch):
    """SQLite の試験用: 振込先の表を読まずに支払方法の確かめを通す（design-e §3-5）。"""
    from app.services import invoice_payment_methods as ipm

    async def _fake(db, tenant_id, *, method_type, method_id, region, currency):
        return method_type, method_id

    async def _current(db, tenant_id, *, payment_method_id, region, currency):
        return True

    monkeypatch.setattr(ipm, "resolve_payment_ref", _fake)
    # 発行の前の確かめも振込先の表を読むので、銀行の id つきの請求書を発行する試験のために通す
    monkeypatch.setattr(ipm, "is_current_choice", _current)


def paypal_fee_rows(*, international: bool = True, with_fx: bool = False):
    from decimal import Decimal

    from app.services import invoice_totals as it

    receiving = it.PaymentFeeRow(
        id=2 if international else 1,
        fee_type="receiving_international" if international else "receiving_domestic",
        rate_pct=Decimal("4.1000") if international else Decimal("3.6000"),
        fixed_amount=Decimal("40.00"), threshold=None,
    )
    fx = it.PaymentFeeRow(id=3, fee_type="fx_receiving", rate_pct=Decimal("4.0000"), fixed_amount=Decimal("0"), threshold=None) if with_fx else None
    return it.PaymentFeeRows(receiving=receiving, fx=fx, required_fx=with_fx)
