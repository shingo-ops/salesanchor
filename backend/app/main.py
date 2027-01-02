import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError

_logger = logging.getLogger(__name__)
from app.log_redaction import install_webhook_log_redaction

install_webhook_log_redaction()

from app.auth import self_tokens
from app.auth.dependencies import get_current_tenant, require_super_admin
from app.cache import close_redis, init_redis
from app.metrics import register_metrics
from app.middleware.audit import AuditMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.realtime import RealtimeSignalMiddleware
from app.middleware.session_guard import SessionGuardMiddleware

# spec.md v1.1 F2 (Sprint 2): マスタ編集 UI（中央 admin + テナント admin の二層）
# spec.md v1.1 F4 (Sprint 4): LLM 予算管理 admin UI
# spec.md v1.1 F5 (Sprint 5): Discord Inbound 受信メッセージ一覧 admin UI
# spec.md v1.1 F6 (Sprint 6): 解析結果レビュー UI + 在庫差分反映
# spec.md v1.1 F7 (Sprint 7): 在庫検索 API (全 7 種横断 + AND/OR + visibility マスク)
# spec.md v1.2 F9 (Sprint 9): スプレッドシート並走 Phase 切替 admin UI
from app.routers import (
    admin,
    ai_accounts,  # ADR-1096 便A: 会社ごとの AI の鍵
    analysis_error_reports,  # ADR-1025 便1: 解析の誤り報告
    analytics,
    archives,
    assistant,  # ADR-1056 段2: チャット秘書の口
    attachments_signed,  # attachment-delivery 便: 受信箱添付の署名付き無認証配信
    auth,
    bots,
    buyback_alerts,  # ADR-157: 買取価格変動アラートルール CRUD
    buyback_prices,  # ADR-157: 買取相場ログ API
    close_reasons,  # ADR-138 PR3: 成約・失注理由マスタ CRUD
    companies,  # Phase 1-B-2 Step 5b-1
    compensation,  # compensation-page: 報酬の自動計算・支払い・設定
    conditions,  # 状態マスタ CRUD（テナント版）
    contact,  # LP問い合わせフォーム受付
    contact_channel_links,  # SA-05: 担当者チャンネルリンク生成 API
    contacts,  # Phase 1-B-2 Step 5b-1
    conv_logs,  # 連絡手段の名簿 API
    countries,  # Foundation F1: 国台帳 (public.countries)
    customer_priority,  # ADR-107 (SA-14): 分析エージェント(A) 顧客優先度付け
    customer_statuses,  # 会社・連絡先の状態の表 API
    dashboard,
    discord_announcement,  # ADR-091 KPI4: アナウンス投稿 API
    discord_auto_setup,  # ADR-091 拡張: Bot招待後サーバー初期構築ウィザード
    discord_channel_invite,  # ADR-091 KPI5: チャンネル招待メッセージ送信 API
    discord_guild_config,  # Sprint D2: Discord Guild 設定 admin API
    discord_oauth,  # ADR-091 拡張: Discord Bot OAuth Invite フロー
    discord_own_server,  # discord-server-management 便2: 自社用サーバーの今の姿の読み取り
    discord_reactions,  # discord-reaction: リアクション送受信 API
    discord_remove,  # ADR-091 KPI6: チャンネル削除・Kick・BAN API
    discord_role_resync,  # ADR-091 KPI7: ロール手動再同期 API
    discord_ticket_config,  # ADR-091 KPI3: チケット機能設定 admin API
    duplicates,
    duty_rules,  # invoice-create-portfolio 便B: 関税の額の決まり
    erp,
    fx_rate_admin,  # 為替レート SSOT API (GET /fx-rates/{currency} / POST /super-admin/fx-rate/refresh)
    goals,  # ダッシュボード強化: 目標管理
    google_calendar,  # Google Calendar OAuth 連携
    health,
    health_line_import,  # LINE取込 端末の合図（heartbeat）の鮮度監視
    integrations,  # API連携 (Googleドライブ 保存テスト 等)
    inventory_aggregated,  # 在庫集計エンドポイント (series x condition ピボット)
    inventory_offers,  # Sprint 11 / F11 AC11.5: 仕入元現在オファー admin CRUD
    inventory_search,
    inventory_settings,
    invoice_payment_methods,  # ADR-1061 便2-2c3: 請求書に載せる振込先
    invoices,
    issuer_profiles,  # ADR-1061 便2-2c2b: 書類に載せる会社情報
    item_corrections,  # PARITY-03 Phase 3 Stage 3: 修正履歴保存
    leads,
    line_import_devices,
    login_approvals,  # ADR-1055: いつもの機械の小窓の一覧
    meta,
    meta_inbox,  # Phase 1-D Sprint 2: OAuth 接続バックエンド
    note_master,  # 備考マスタ テナント用
    notice_fallback_recipients,  # アプリ内の鈴: 担当者がいないときに受け取る人の設定
    notices,  # アプリ内の鈴: 自分宛ての知らせ一覧と既読
    notifications,
    ops,  # ADR-1012 段階2 便B: 保守 API
    ops_case,  # ADR-1052 段2: 相談係の件の口
    ops_error_reports,  # ADR-1025 便2: 自動セッション用の口
    ops_guard,  # ADR-1012 守衛 便G1: 守衛の口
    order_commissions,  # ADR-021 Phase 5 / Sprint 5: 報酬計算 MVP
    order_costs,  # compensation-page: 注文の費用の入力
    order_financials,  # ADR-021 Phase 2 / Sprint 2: 売上計算 MVP
    order_purchase_details,  # ADR-021 Phase 4 / Sprint 4: 仕入情報 MVP
    order_shipping_details,  # ADR-021 Phase 3 / Sprint 3: 発送情報 MVP
    orders,
    own_inventory,  # ADR SA-04/05: A在庫テナント私有化
    payment_fee_settings,  # 決済手数料設定 テナント用
    prefectures,  # ADR-1061 便2-2c2b: 都道府県 (public.prefectures)
    product_categories,  # 商品カテゴリマスタ テナント用
    product_masters,  # 各種マスタ (public.product_attribute_masters) 中央 admin
    products,
    public_staff_avatars,  # ADR-159: 担当者アイコン公開配信（認証不要）
    purchase_orders,
    quotes,
    realtime_events,  # ADR-1016 即時反映の合図 SSE
    registration_tokens,  # ADR-SA-03: 顧客登録トークン基盤
    reports,
    roles,
    rule_test,  # Rule Test System: ルールテスト実行 API
    shifts,
    shipping,
    staff,
    staff_join,  # ADR-1068: スタッフ自己登録の招待
    staff_reports,
    status_master,  # ステータスマスタ テナント用
    super_admin_ai_jobs,  # ADR-1058 段2: AI の担当の画面
    super_admin_condition_defs,  # コンディション定義マスタ中央 admin
    super_admin_conditions,  # 状態マスタ CRUD（中央 admin）
    super_admin_db_schema,  # DB構造ビューア API
    super_admin_dex,
    super_admin_knowledge,
    super_admin_link_templates,  # SA-05: リンクテンプレート SSOT admin CRUD
    super_admin_llm_budget,
    super_admin_login_requests,  # ADR-1055 K7: 管理者の許可
    super_admin_meta_review,  # ADR-1055 What 11: Meta 審査用のスイッチ
    super_admin_note_master,  # 備考マスタ中央 admin
    super_admin_payment_fee_settings,  # 決済手数料設定マスタ中央 admin
    super_admin_phase_switch,
    super_admin_product_categories,  # 商品カテゴリマスタ中央 admin
    super_admin_product_formats,  # フォーマットマスタ中央 admin
    super_admin_product_kinds,  # 大分類マスタ中央 admin
    super_admin_product_lines,  # 小分類マスタ中央 admin
    super_admin_quantity_units,  # 数量単位マスタ中央 admin
    super_admin_role_standards,  # ADR-1104: 全社共通のロールの標準（運営）
    super_admin_sa_products,  # ADR-1061 便2b: 商材とプラン
    super_admin_status_master,  # ステータスマスタ中央 admin
    super_admin_suppliers,
    super_admin_tax_rates,  # ADR-1061 便2-2a: 消費税率
    super_admin_tcg,
    super_admin_tenants,
    super_admin_translation_terms,  # ADR-1101: 翻訳の用語カード（運営）
    super_admin_unit_ignore_phrases,  # 単位にしない言い回し中央 admin
    super_admin_units,  # 単位マスタ中央 admin
    super_admin_viewers,  # ADR-1019 段4a-2: 閲覧者管理
    super_admin_weight_classes,  # 重量クラスマスタ中央 admin
    suppliers,
    tcg_analysis_dashboard,  # ANALYSIS-DASHBOARD: 解析パイプライン サマリー API
    tcg_analysis_review,  # PARITY-03 第1段階: 解析レビュー API
    tcg_diagnostics,  # DB-A2: TCG 診断 API（固定 SQL 方式）
    tcg_distribution,  # DIST-01: TCG 在庫配信
    tcg_line_import,  # MIG-04 Stage 1: LINE エクスポート取り込み
    tcg_parallel_report,  # MIG-04 Phase 4: 並行運用比較レポート
    tcg_product_import,  # IMPORT-01: 商品マスタ CSV 取り込み API
    tcg_product_master,  # PARITY-03 Phase 3: 商品マスタ登録 API
    tcg_review_csv,  # 要確認 CSV で直して戻す API
    tcg_supplier_quality,  # PARITY-03 第2段階: 仕入元品質サマリー API
    tcg_v102_posts,  # 便C1: v102 の書き写しを直す API
    teams,
    tenant_admin_inventory_visibility,
    tenant_commission_settings,  # ADR-021 Phase 5 / Sprint 5: 報酬計算 MVP
    tenant_login_requests,  # ADR-1063: 会社のオーナーが社員のログインを許可する
    tenant_policy,  # ADR-106: テナントポリシー設定
    tenant_profile,  # Sprint 8 / F8: PO PDF / メール差出人情報
    translation,  # ADR-110: 翻訳サブシステム（送信下訳）
    translation_terms,  # ADR-1101: 翻訳の用語カード（会社）
    units,  # 単位マスタ テナント用
    viewer,  # ADR-1019 段2: 閲覧専用ページ API
    webhook,
)
from app.routers import calendar as calendar_router  # アプリ内カレンダー CRUD
from app.services import encryption as _encryption  # Phase 1-D Sprint 2: lifespan fail-fast

# 本番環境では Swagger UI を無効化（API仕様の露出を防ぐ）
is_production = os.getenv("ENVIRONMENT", "development") == "production"


# Phase 1-D Sprint 2: METADATA_FERNET_KEY のチェックを startup で必須にするか
# 環境変数で切り替えられるようにする。本番では `ENFORCE_METADATA_FERNET_KEY=1` を
# 推奨。テストや既存環境のローリング更新時に startup を壊さないため、
# 既定では「鍵が無い場合は warning ログのみ」にする。
def _fernet_fail_fast_enforced() -> bool:
    flag = os.getenv("ENFORCE_METADATA_FERNET_KEY", "").strip().lower()
    return flag in ("1", "true", "yes", "on")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Phase 1-D Sprint 2: Fernet 鍵を起動時に検証してキャッシュ。
    # 鍵が壊れていれば lru_cache が呼ばれた瞬間に EncryptionConfigurationError。
    # ENFORCE_METADATA_FERNET_KEY=1 のときは startup を失敗させる。
    try:
        _encryption._get_default_fernet()  # type: ignore[attr-defined]
    except _encryption.EncryptionConfigurationError as e:
        if _fernet_fail_fast_enforced():
            raise
        # 既定挙動: warning だけ出して起動継続（既存環境への破壊的変更を避ける）
        _logger.warning(
            "METADATA_FERNET_KEY の検証に失敗しました（Meta OAuth 系統は無効化されます）: %s", e
        )

    # ADR-1013: 自社ログインの設定検査（本番で秘密が無ければ起動を止める）
    self_tokens.validate_settings()

    # 基盤環境変数チェック（DATABASE_URL, REDIS_URL, CELERY_BROKER_URL）
    for _infra_var in ("DATABASE_URL", "REDIS_URL", "CELERY_BROKER_URL"):
        if not os.getenv(_infra_var):
            _logger.warning("インフラ環境変数 %s が未設定です", _infra_var)

    # Webhook 必須環境変数チェック
    # ENFORCE_WEBHOOK_SECRETS=1 の場合は起動を失敗させる
    _enforce_webhook = os.getenv("ENFORCE_WEBHOOK_SECRETS", "").strip().lower() in ("1", "true", "yes", "on")
    for _var in ("META_APP_SECRET", "META_VERIFY_TOKEN"):
        if not os.getenv(_var):
            if _enforce_webhook:
                raise RuntimeError(f"Required env var {_var} is not set")
            _logger.warning("必須環境変数 %s が未設定です（ENFORCE_WEBHOOK_SECRETS=1 で起動を強制失敗させられます）", _var)

    # Discord 連携の戻り口は code を交換するため秘密の鍵が要る（空でも起動は止めない）
    if not os.getenv("DISCORD_CLIENT_SECRET"):
        _logger.warning("環境変数 DISCORD_CLIENT_SECRET が未設定です（Discord 連携の開始口は 503 を返します）")

    await init_redis()
    yield
    await close_redis()


app = FastAPI(
    title="Multi-tenant CRM API",
    description="B2B SaaS CRM バックエンドAPI",
    version="1.0.0",
    docs_url=None if is_production else "/docs",
    redoc_url=None if is_production else "/redoc",
    lifespan=lifespan,
)

# CORS設定（本番では特定のオリジンのみ許可）
allowed_origins = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "https://jarvis-claude.uk,https://app.salesanchor.jp,https://salesanchor.jp",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Client-Id"],
)

# 認証イベント・データアクセス自動記録ミドルウェア
app.add_middleware(AuditMiddleware)
# APIレート制限（認証済み100回/分、未認証60回/分）
app.add_middleware(RateLimitMiddleware)
# セッションハイジャック検知（物理的に不可能な移動のみ強制再認証）
app.add_middleware(SessionGuardMiddleware)
# ADR-1016: 書き込み成功を即時反映の合図として配る（応答は遅らせない）
app.add_middleware(RealtimeSignalMiddleware)

# Prometheus メトリクス（/metrics エンドポイント）
# rate_limit / audit ミドルウェアの _SKIP_PATHS に "/metrics" が含まれるため除外済み
register_metrics(app)

# --- 認証不要なルーター（明示的に除外） ---
# /api/health はバージョンなし（監視ツールが固定URLを使うため）
app.include_router(health.router, prefix="/api", tags=["health"])
# /api/health/line-import は端末の合図の鮮度。監視ツールが固定URLを使うためバージョンなし。
app.include_router(health_line_import.router, prefix="/api", tags=["health"])
# /api/v1/auth にバージョン管理を適用
app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])

# ADR-1055: 知らない機械からのログインの許可。一覧は /api/v1/auth/ の外（login の回数の枠を使わない）
app.include_router(login_approvals.router, prefix="/api/v1", tags=["auth"])
app.include_router(super_admin_login_requests.router, prefix="/api/v1", tags=["super-admin"])
app.include_router(super_admin_meta_review.router, prefix="/api/v1", tags=["super-admin"])
app.include_router(tenant_login_requests.router, prefix="/api/v1", tags=["tenant"], dependencies=[Depends(get_current_tenant)])
# ADR-1019 段2: 閲覧専用ページの API（login・logout・inventory。閲覧者のトークンだけを見る）
app.include_router(viewer.router, prefix="/api/v1/viewer", tags=["viewer"])
# Meta Webhook（認証不要 - Metaのサーバーからアクセスされる）
app.include_router(webhook.router, prefix="/api/v1", tags=["webhook"])
# Meta Data Deletion Callback + Status API（認証不要 - 公開エンドポイント）
app.include_router(meta.router, prefix="/api/v1", tags=["meta"])
# LP問い合わせフォーム受付（認証不要 - salesanchor.jp からのフォーム送信）
app.include_router(contact.router, prefix="/api/v1", tags=["contact"])
# ADR-SA-03: 顧客登録トークン公開エンドポイント（認証不要 - トークン署名で検証）
app.include_router(
    registration_tokens.public_router, prefix="/api/v1", tags=["registration"],
)
# ADR-159: 担当者アイコン画像の公開配信（認証不要 - Discord が avatar_url として取得。推測不能 token）
app.include_router(public_staff_avatars.public_router, prefix="/api", tags=["public"])
# ADR-1068: スタッフ自己登録の申込（認証不要 - 鍵で引く。無効は全部 404）
app.include_router(staff_join.public_router, prefix="/api/v1", tags=["staff-join"])
# attachment-delivery 便: 受信箱添付の署名付き配信（認証不要 - HMAC-SHA256 署名＋期限で検証。
# leads.router の dependencies=[Depends(get_current_tenant)] を外すため、別 router に切り出した
# （design.md §8 判断1。独立審査 B1 の指摘）
app.include_router(attachments_signed.public_router, prefix="/api/v1", tags=["attachments"])

# --- 認証必須なルーター（デフォルトで認証が強制される） ---
# dependencies=[Depends(get_current_tenant)] により、
# JWTトークンの検証 + tenant_idの取得 + search_pathの切り替えが自動で行われる。
app.include_router(
    admin.router,
    prefix="/api/v1/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_tenant), Depends(require_super_admin)],
)
# アプリ内の鈴: 自分宛ての知らせの一覧・既読（本人の行だけ）
app.include_router(
    notices.router, prefix="/api/v1", tags=["notices"],
    dependencies=[Depends(get_current_tenant)],
)
# アプリ内の鈴: 担当者がいないときに受け取る人の設定（notifications.manage）
app.include_router(
    notice_fallback_recipients.router, prefix="/api/v1", tags=["notices"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-091 KPI4: Discord アナウンス投稿 API
app.include_router(
    discord_announcement.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# discord-reaction: リアクション送受信 API
app.include_router(
    discord_reactions.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-091 KPI5: Discord チャンネル招待メッセージ送信 API
app.include_router(
    discord_channel_invite.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-091 KPI6: Discord 顧客削除操作 API (チャンネル削除・Kick・BAN)
app.include_router(
    discord_remove.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-091 KPI7: Discord ロール手動再同期 API
app.include_router(
    discord_role_resync.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# Sprint D2: Discord Guild 設定 API (tenant admin)
app.include_router(
    discord_guild_config.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-091 拡張: Discord Bot OAuth Invite フロー
# /start は get_current_tenant 必須、/callback は Discord からのリダイレクトのため不要
app.include_router(
    discord_oauth.router, prefix="/api/v1", tags=["discord"],
)
# ADR-091 拡張: Bot招待後サーバー初期構築ウィザード
app.include_router(
    discord_auto_setup.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# discord-server-management 便2: 自社用サーバーの今の姿の読み取り
app.include_router(
    discord_own_server.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-091 KPI3: チケット機能設定 API (tenant admin)
app.include_router(
    discord_ticket_config.router, prefix="/api/v1", tags=["discord"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 1-B-2 Step 5b-1: companies/contacts API（ADR-089 Sprint 3: customers 廃止済み）
app.include_router(
    companies.router, prefix="/api/v1", tags=["companies"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-SA-03: 顧客登録トークン発行（認証必須）
app.include_router(
    registration_tokens.router, prefix="/api/v1", tags=["registration"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    contacts.router, prefix="/api/v1", tags=["contacts"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    countries.router, prefix="/api/v1", tags=["countries"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    prefectures.router, prefix="/api/v1", tags=["prefectures"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(customer_statuses.router, prefix="/api/v1", tags=["customer-statuses"])
# SA-05: 担当者チャンネルリンク生成 API（link_templates SSOT 経由）
app.include_router(
    contact_channel_links.router, prefix="/api/v1", tags=["contacts"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-138 PR3: 成約・失注理由マスタ CRUD
app.include_router(
    close_reasons.router, prefix="/api/v1", tags=["close-reasons"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    orders.router, prefix="/api/v1", tags=["orders"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR SA-04/05: A在庫テナント私有化 + 2段階引当
app.include_router(
    own_inventory.router, prefix="/api/v1", tags=["own-inventory"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-021 Phase 2 / Sprint 2: 受注売上情報 + 月次集計
app.include_router(
    order_financials.router, prefix="/api/v1", tags=["order_financials"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    order_costs.router, prefix="/api/v1", tags=["order_costs"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    compensation.router, prefix="/api/v1", tags=["compensation"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-021 Phase 3 / Sprint 3: 発送情報 + eLogi CSV エクスポート
app.include_router(
    order_shipping_details.router, prefix="/api/v1", tags=["order_shipping_details"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-021 Phase 4 / Sprint 4: 仕入情報 + 仕入元別履歴
app.include_router(
    order_purchase_details.router, prefix="/api/v1", tags=["order_purchase_details"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-021 Phase 5 / Sprint 5: 担当者報酬計算 MVP
app.include_router(
    tenant_commission_settings.router, prefix="/api/v1", tags=["tenant_commission_settings"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    order_commissions.router, prefix="/api/v1", tags=["order_commissions"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    dashboard.router, prefix="/api/v1", tags=["dashboard"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    reports.router, prefix="/api/v1", tags=["reports"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 1追加ルーター: リード / チーム / ロール・権限
app.include_router(
    leads.router, prefix="/api/v1", tags=["leads"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    teams.router, prefix="/api/v1", tags=["teams"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    roles.router, prefix="/api/v1", tags=["roles"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 2: 販売・財務プロセス
app.include_router(
    products.router, prefix="/api/v1", tags=["products"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    shipping.router, prefix="/api/v1", tags=["shipping"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    quotes.router, prefix="/api/v1", tags=["quotes"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    invoices.router, prefix="/api/v1", tags=["invoices"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 3: 仕入れ・調達 + 重複検知
app.include_router(
    suppliers.router, prefix="/api/v1", tags=["suppliers"],
    dependencies=[Depends(get_current_tenant)],
)
# 単位マスタ テナント用
app.include_router(
    units.router, prefix="/api/v1", tags=["units"],
    dependencies=[Depends(get_current_tenant)],
)
# 決済手数料設定 テナント用
app.include_router(
    payment_fee_settings.router, prefix="/api/v1", tags=["payment-fee-settings"],
    dependencies=[Depends(get_current_tenant)],
)
# ステータスマスタ テナント用
app.include_router(
    status_master.router, prefix="/api/v1", tags=["status-master"],
    dependencies=[Depends(get_current_tenant)],
)
# 備考マスタ テナント用
app.include_router(
    note_master.router, prefix="/api/v1", tags=["note-master"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    conditions.router, prefix="/api/v1", tags=["conditions"],
    dependencies=[Depends(get_current_tenant)],
)
# 商品カテゴリマスタ テナント用
app.include_router(
    product_categories.router, prefix="/api/v1", tags=["product-categories"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    purchase_orders.router, prefix="/api/v1", tags=["purchase_orders"],
    dependencies=[Depends(get_current_tenant)],
)
# Sprint 8 / F8: テナント発行者情報 (PO PDF / メール差出人) admin CRUD
app.include_router(
    tenant_profile.router, prefix="/api/v1", tags=["tenant_profile"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-1061 便2-2c2b: 書類に載せる会社情報（国内用・海外用）
app.include_router(
    issuer_profiles.router, prefix="/api/v1", tags=["issuer_profiles"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-1061 便2-2c3: 請求書に載せる振込先（銀行・Wise）
app.include_router(
    invoice_payment_methods.router, prefix="/api/v1", tags=["invoice_payment_methods"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-106: テナントポリシー設定 (在庫集計フィルタ・見積有効期限・通貨・発行モード等)
app.include_router(
    tenant_policy.router, prefix="/api/v1", tags=["tenant_policy"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    duplicates.router, prefix="/api/v1", tags=["duplicates"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    duty_rules.router, prefix="/api/v1", tags=["duty-rules"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    analytics.router, prefix="/api/v1", tags=["analytics"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-107 (SA-14): 分析エージェント(A) 顧客優先度付け（社内ロール限定）
app.include_router(
    customer_priority.router, prefix="/api/v1", tags=["analytics"],
    dependencies=[Depends(get_current_tenant)],
)
# ダッシュボード強化: 目標管理 (migration 075)
app.include_router(
    goals.router, prefix="/api/v1", tags=["goals"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 4: コミュニケーション・運用
app.include_router(
    notifications.router, prefix="/api/v1", tags=["notifications"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    staff_reports.router, prefix="/api/v1", tags=["staff_reports"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    archives.router, prefix="/api/v1", tags=["archives"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 5: 拡張機能
app.include_router(
    shifts.router, prefix="/api/v1", tags=["shifts"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    erp.router, prefix="/api/v1", tags=["erp"],
    dependencies=[Depends(get_current_tenant)],
)
# API連携: Googleドライブ OAuth。public_router=callback（Bearerなし）、router=認証必須
app.include_router(integrations.public_router, prefix="/api/v1", tags=["integrations"])
app.include_router(
    integrations.router, prefix="/api/v1", tags=["integrations"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-1096 便A: 会社ごとの AI の鍵（連携の画面「AI アカウント」）
app.include_router(
    ai_accounts.router, prefix="/api/v1", tags=["integrations"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-1068: スタッフ招待の管理。/staff/{staff_id} より前に登録する（/staff/join-invites を取り違えないため）
app.include_router(
    staff_join.router, prefix="/api/v1", tags=["staff-join"],
    dependencies=[Depends(get_current_tenant)],
)
# Phase 1 再設計: staff / bots
app.include_router(
    staff.router, prefix="/api/v1", tags=["staff"],
    dependencies=[Depends(get_current_tenant)],
)
app.include_router(
    bots.router, prefix="/api/v1", tags=["bots"],
    dependencies=[Depends(get_current_tenant)],
)
# 受信箱の流れ（SSE）。認証は経路の中の短いセッションで行うので、登録時の依存を付けない（ADR-1016 追記）
app.include_router(meta_inbox.stream_router, prefix="/api/v1", tags=["meta-inbox"])
# Phase 1-D Sprint 2: Meta Inbox OAuth 接続バックエンド
app.include_router(
    meta_inbox.router, prefix="/api/v1", tags=["meta-inbox"],
    dependencies=[Depends(get_current_tenant)],
)

# spec.md v1.1 F2 (Sprint 2): マスタ編集 UI（中央 admin）
#
# super-admin/* は public schema のマスタを操作するため、get_current_tenant
# ではなく require_super_admin を各ルーターレベルで適用。
# get_current_tenant を付けない理由: search_path を tenant に固定すると
# public schema 直書きの SQL が tenant schema を先に見てしまう可能性がある。
# テストでは get_current_tenant は不要 (DB は SQLite で search_path 非対応)。
app.include_router(
    super_admin_knowledge.router, prefix="/api/v1", tags=["super-admin"],
)
# 状態マスタ SSOT admin CRUD
app.include_router(
    super_admin_conditions.router, prefix="/api/v1", tags=["super-admin"],
)
app.include_router(
    super_admin_tcg.router, prefix="/api/v1", tags=["super-admin"],
)
# ADR-1061 便2-2a: 消費税率（public.tax_rates）
app.include_router(
    super_admin_tax_rates.router, prefix="/api/v1", tags=["super-admin"],
)
# ADR-1104: 全社共通のロールの標準（public.roles・role_permissions）
app.include_router(
    super_admin_role_standards.router, prefix="/api/v1", tags=["super-admin"],
)
# ADR-1061 便2b: 商材とプラン（public.sa_products・sa_plans・sa_plan_features）
app.include_router(
    super_admin_sa_products.router, prefix="/api/v1", tags=["super-admin"],
)
# 各種マスタ (public.product_attribute_masters) 中央 admin
app.include_router(
    product_masters.router, prefix="/api/v1", tags=["super-admin"],
)
app.include_router(
    super_admin_dex.router, prefix="/api/v1", tags=["super-admin"],
)
app.include_router(
    super_admin_suppliers.router, prefix="/api/v1", tags=["super-admin"],
)
app.include_router(
    super_admin_units.router, prefix="/api/v1", tags=["super-admin-units"],
)
app.include_router(
    super_admin_unit_ignore_phrases.router, prefix="/api/v1", tags=["super-admin-units"],
)
# ステータスマスタ中央 admin
app.include_router(
    super_admin_status_master.router, prefix="/api/v1", tags=["super-admin-status-master"],
)
# Rule Test System: ルールテスト実行 API
app.include_router(
    rule_test.router, prefix="/api/v1", tags=["rule-test"],
)
# 備考マスタ中央 admin
app.include_router(
    super_admin_note_master.router, prefix="/api/v1", tags=["super-admin"],
)
# 決済手数料設定マスタ中央 admin
app.include_router(
    super_admin_payment_fee_settings.router, prefix="/api/v1", tags=["super-admin"],
)
# 商品カテゴリマスタ中央 admin
app.include_router(
    super_admin_product_categories.router, prefix="/api/v1", tags=["super-admin"],
)
# 大分類マスタ中央 admin
app.include_router(
    super_admin_product_kinds.router, prefix="/api/v1", tags=["super-admin"],
)
# 小分類マスタ中央 admin
app.include_router(
    super_admin_product_lines.router, prefix="/api/v1", tags=["super-admin"],
)
# フォーマットマスタ中央 admin
app.include_router(
    super_admin_product_formats.router, prefix="/api/v1", tags=["super-admin"],
)
# 数量単位マスタ中央 admin
app.include_router(
    super_admin_quantity_units.router, prefix="/api/v1", tags=["super-admin"],
)
# コンディション定義マスタ中央 admin
app.include_router(
    super_admin_condition_defs.router, prefix="/api/v1", tags=["super-admin"],
)
# ADR-1101: 翻訳の用語カード（運営。会社の文脈は張らない）
app.include_router(
    super_admin_translation_terms.router, prefix="/api/v1", tags=["super-admin"],
)
# 重量クラスマスタ中央 admin
app.include_router(
    super_admin_weight_classes.router, prefix="/api/v1", tags=["super-admin"],
)
# SA-05: リンクテンプレート SSOT admin CRUD
app.include_router(
    super_admin_link_templates.router, prefix="/api/v1", tags=["super-admin"],
)
# Sprint 4 (F4): LLM 予算管理 (public.tenant_llm_budgets) 中央 admin
app.include_router(
    super_admin_llm_budget.router, prefix="/api/v1", tags=["super-admin"],
)
# ADR-1058 段2: AI の担当（public.ai_job_assignments）の画面の API
app.include_router(
    super_admin_ai_jobs.router, prefix="/api/v1", tags=["super-admin"],
)
# テナント admin 用 inventory visibility は get_current_tenant 必須
app.include_router(
    tenant_admin_inventory_visibility.router, prefix="/api/v1",
    tags=["tenant-admin-inventory-visibility"],
    dependencies=[Depends(get_current_tenant)],
)

# spec.md v1.1 F7 (Sprint 7): 在庫検索 API (営業向け、QuoteCreatePage 等から呼び出し)
# tenant search_path 設定 + token 認証必須 (load_user_permissions で権限判定)
app.include_router(
    inventory_search.router, prefix="/api/v1",
    tags=["inventory-search"],
    dependencies=[Depends(get_current_tenant)],
)

# 在庫集計 (series x condition ピボット、テナント向け読み取り専用)
app.include_router(
    inventory_aggregated.router, prefix="/api/v1",
    tags=["inventory-aggregated"],
    dependencies=[Depends(get_current_tenant)],
)

# spec.md v1.3 F11 AC11.5 (Sprint 11): 仕入元現在オファー admin CRUD
# require_super_admin で保護 (router 内の各エンドポイントで明示)
app.include_router(
    inventory_offers.router, prefix="/api/v1",
    tags=["super-admin"],
)
app.include_router(
    inventory_settings.router, prefix="/api/v1", tags=["inventory"],
)

# spec.md v1.2 F9 (Sprint 9): スプレッドシート並走 Phase 切替 admin API
# require_super_admin で保護 (router レベル + 各エンドポイントで重ねガード)
app.include_router(
    super_admin_phase_switch.router, prefix="/api/v1", tags=["super-admin"],
)

# ADR-1019 段4a-2: 閲覧者管理 (require_super_admin)
app.include_router(super_admin_viewers.router, prefix="/api/v1", tags=["super-admin"])

# テナント論理削除 / 物理削除
app.include_router(
    super_admin_tenants.router, prefix="/api/v1", tags=["super-admin"],
)

# 為替レート SSOT: GET /api/v1/fx-rates/{currency} + POST /api/v1/super-admin/fx-rate/refresh
app.include_router(
    fx_rate_admin.router, prefix="/api/v1", tags=["fx-rate"],
)

# Google Calendar 連携
# public_router: callback + webhook は Bearer トークンなし（認証不要）
app.include_router(google_calendar.public_router, prefix="/api/v1", tags=["google-calendar"])
# router: それ以外は通常の tenant 認証必須
app.include_router(
    google_calendar.router, prefix="/api/v1", tags=["google-calendar"],
    dependencies=[Depends(get_current_tenant)],
)

# アプリ内カレンダー CRUD（DB 経由・Google Calendar 双方向同期対応）
app.include_router(
    calendar_router.router, prefix="/api/v1", tags=["calendar"],
    dependencies=[Depends(get_current_tenant)],
)

# ADR-110: 翻訳サブシステム（送信下訳生成・確認）
app.include_router(
    translation.router, prefix="/api/v1", tags=["translation"],
    dependencies=[Depends(get_current_tenant)],
)
# ADR-1101: 翻訳の用語カード（会社）
app.include_router(
    translation_terms.router, prefix="/api/v1", tags=["translation-terms"],
    dependencies=[Depends(get_current_tenant)],
)

# SA-02 Stage 3: 手動会話ログ CRUD
app.include_router(
    conv_logs.router, prefix="/api/v1", tags=["conv-logs"],
    dependencies=[Depends(get_current_tenant)],
)

# ADR-1016: 即時反映の合図 SSE（認証・テナントは router 内の Depends）
app.include_router(realtime_events.router, prefix="/api/v1", tags=["realtime"])

# PARITY-03 Phase 3 Stage 3: 修正履歴保存（require_super_admin 限定）
app.include_router(
    item_corrections.router, prefix="/api/v1", tags=["super-admin"],
)

# ADR-1025 便1: 解析の誤り報告 API（require_super_admin 限定）
app.include_router(
    analysis_error_reports.router, prefix="/api/v1", tags=["super-admin"],
)

# 便C1: v102 の書き写しを直す API（require_super_admin 限定）
app.include_router(
    tcg_v102_posts.router, prefix="/api/v1", tags=["super-admin"],
)

# PARITY-03 第1段階: 解析レビュー API（require_super_admin 限定）
app.include_router(
    tcg_analysis_review.router, prefix="/api/v1", tags=["super-admin"],
)

# PARITY-03 Phase 3: 商品マスタ登録 API（require_super_admin 限定）
app.include_router(
    tcg_product_master.router, prefix="/api/v1", tags=["super-admin"],
)

# IMPORT-01: 商品マスタ CSV 取り込み API（require_super_admin 限定）
app.include_router(
    tcg_product_import.router, prefix="/api/v1", tags=["super-admin"],
)

# 要確認を CSV で直してアプリに戻す API（require_super_admin 限定）
app.include_router(
    tcg_review_csv.router, prefix="/api/v1", tags=["super-admin"],
)

# PARITY-03 第2段階: 仕入元品質サマリー API（require_super_admin 限定）
app.include_router(
    tcg_supplier_quality.router, prefix="/api/v1", tags=["super-admin"],
)

# ANALYSIS-DASHBOARD: 解析パイプライン サマリー API（require_super_admin 限定）
app.include_router(
    tcg_analysis_dashboard.router, prefix="/api/v1", tags=["super-admin"],
)

# DB-A2: TCG 診断 API（固定 SQL 方式・require_super_admin 限定）
app.include_router(
    tcg_diagnostics.router, prefix="/api/v1", tags=["super-admin"],
)

# MIG-04 Phase 4: 並行運用比較レポート（is_super_admin 限定）
app.include_router(
    tcg_parallel_report.router, prefix="/api/v1", tags=["super-admin"],
)

# DIST-01: TCG 在庫配信
app.include_router(
    tcg_distribution.router, prefix="/api/v1", tags=["super-admin"],
)

# MIG-04 Stage 1: LINE エクスポート取り込み（is_super_admin 限定）
app.include_router(
    tcg_line_import.router, prefix="/api/v1", tags=["super-admin"],
)


app.include_router(line_import_devices.router, prefix="/api/v1")

# ADR-157: 買取相場ログ API（認証必須・テナント横断の public スキーマ参照）
app.include_router(
    buyback_prices.router, prefix="/api/v1", tags=["buyback-prices"],
    dependencies=[Depends(get_current_tenant)],
)

# ADR-157: 買取価格変動アラートルール CRUD（super_admin 専用）
app.include_router(
    buyback_alerts.router, prefix="/api/v1", tags=["buyback-alerts"],
)

# DB構造ビューア API（require_super_admin 限定）
app.include_router(
    super_admin_db_schema.router, prefix="/api/v1", tags=["super-admin"],
)

# ADR-1012 段階2 便B: 保守 API（鍵か super admin のログイン。テナント文脈なし）
app.include_router(ops.router, prefix="/api/v1")

# ADR-1012 守衛 便G1: 守衛の口 5 つ（専用の鍵 OPS_GUARD_TOKEN のみ。空なら全部 401）
app.include_router(ops_guard.router, prefix="/api/v1")

# ADR-1025 便2: 自動セッション用の口 3 つ（専用の鍵 ERROR_REPORT_AGENT_TOKEN のみ）
app.include_router(ops_error_reports.router, prefix="/api/v1")

# ADR-1052 段2: 相談係の件の口 8 つ（専用の鍵 CASE_AGENT_TOKEN・CASE_ADMIN_TOKEN のみ。相談係の口は件の札も要る）
app.include_router(ops_case.router, prefix="/api/v1")

# ADR-1056 段2: チャット秘書の口（会社の入口 secretary_chat・super admin・権限 2 つ）
app.include_router(assistant.router, prefix="/api/v1", tags=["assistant"])

@app.exception_handler(OperationalError)
async def db_operational_error_handler(request: Request, exc: OperationalError) -> JSONResponse:
    """DB接続エラー（OperationalError）を503に変換する。

    コネクションプール枯渇・DB再起動中・タイムアウトなどのインフラ障害を
    502ではなく503（Service Unavailable）で返す。
    """
    _logger.error("Database operational error: %s %s - %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "データベースに接続できません。しばらく待ってから再試行してください。"},
    )


@app.exception_handler(SQLAlchemyError)
async def db_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """その他のSQLAlchemyエラーを500に変換する。"""
    _logger.error("Database error: %s %s - %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "データベースエラーが発生しました。"},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """未捕捉例外をすべて 500 に変換してクライアントに返す。

    FastAPI が HTTPException / SQLAlchemyError を先処理するため、
    それらはここに届かない。予期しない例外の最終防波堤。
    """
    _logger.exception("Unhandled exception: %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "内部サーバーエラーが発生しました"},
    )


@app.get("/")
async def root():
    return {
        "message": "Multi-tenant CRM API",
        "version": "1.0.0",
    }
