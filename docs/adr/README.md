# ADR インデックス

> このファイルは `scripts/generate-adr-index.js` により自動生成されます。
> **手動編集禁止。** ADR ファイルを追加・変更後に `node scripts/generate-adr-index.js` を実行してください。

最終更新: 2027-01-02 / ADR 総数: 263 件

## 維持ルール（整合性を保つ・必須）

新ADRが過去の決定を変えるときは、**両方向＋索引を必ず更新する**:

1. **新ADR冒頭**に `Amends ADR-Y` / `Supersedes ADR-Y` を明記（後ろ向きリンク）。
2. **旧ADR-Y** の Status を「Amended by ADR-X」/「Superseded by ADR-X」に更新し前向きリンクを追加。
3. **本索引**に新ADR行を追加し、旧ADRの Amends/Superseded 欄を更新する。

> これが無いと旧ADRを読んだ人が修正に気づけず定義割れが再発する（取引額の定義割れが実例）。

## 一覧

| 番号 | タイトル | ステータス | Amends / Superseded | 日付 |
|------|---------|-----------|---------------------|------|
| [ADR-009](./ADR-009-discord-gateway.md) | ADR-009: Discord Gateway Worker | Accepted | — | — |
| [ADR-011](./ADR-011.md) | ADR-011: ADR駆動ワークフロー採用 (3者協調モデル) | Proposed | — | — |
| [ADR-012](./ADR-012-what-how-separation.md) | ADR-012: 開発フロー再設計 — What/How 役割分担モデル採用 | Proposed | Amends ADR-011 | — |
| [ADR-013](./ADR-013.md) | ADR-013: ヘッダーロゴと favicon を Sales Anchor 正式ブランドに統一 | Proposed | — | — |
| [ADR-014](./ADR-014-inventory-management.md) | ADR-014: 在庫管理モジュール — Discord 自動収集 + AI 解析 + 自己改善ループ | Proposed | — | — |
| [ADR-015](./ADR-015.md) | ADR-015: リード管理モジュール設計 | Proposed | — | — |
| [ADR-016](./ADR-016.md) | ADR-016: Facebook ドメイン認証メタタグの追加 | Proposed | — | — |
| [ADR-017](./ADR-017.md) | ADR-017: robots.txt に facebookexternalhit を許可 | Proposed | — | — |
| [ADR-018](./ADR-018_instagram_send_endpoint_fix.md) | ADR-018: Instagram Send API Endpoint 修正 | Accepted | — | — |
| [ADR-018](./ADR-018.md) | ADR-018: salesanchor.jp DNS TXTレコードによるMetaドメイン認証 | Proposed | — | — |
| [ADR-019](./ADR-019-screencast-test-data-creation.md) | ADR-019: Meta App Review 撮影用テストデータの作成方針 | Proposed | — | — |
| [ADR-019](./ADR-019.md) | ADR-019: Meta審査期間中の英語UI一時デプロイ | ## What | — | — |
| [ADR-020](./ADR-020.md) | ADR-020: recording/english-ui 本番デプロイ実行 | Superseded | — | — |
| [ADR-021](./ADR-021-order-management.md) | ADR-021: 受注管理モジュール — フルフィルメント・売上計算・報酬計算の Sales Anchor 統合 | ## コンテキスト | — | — |
| [ADR-022](./ADR-022.md) | ADR-022: UIをMeta Business Suite風に刷新（左サイドメニュー + 配色統一） | Proposed | — | — |
| [ADR-023](./ADR-023_staff_lifecycle_three_layer_sync.md) | ADR-023: スタッフライフサイクル操作における認証3層の同期化 | Proposed | — | — |
| [ADR-024](./ADR-024_meta_integration_structural_fix.md) | ADR-024: Meta 連携の構造的不整合の修正 | Proposed | — | — |
| [ADR-025](./ADR-025_meta_integration_operational_hardening.md) | ADR-025: Meta 連携の運用整備強化 - 環境変数注入の確実性とパートナー実装ガイドラインの強化 | Proposed | — | — |
| [ADR-026](./ADR-026_meta_messages_message_id_text.md) | ADR-026: meta_messages.message_id の TEXT 化（Instagram mid 受信対応） | Proposed | — | — |
| [ADR-027](./ADR-027-ui-internationalization.md) | ADR-027: Sales Anchor UI の i18n 対応（日本語/英語切り替え） | Accepted | — | — |
| [ADR-028](./ADR-028-screencast-tenant-isolation.md) | ADR-028: Meta App Review 撮影用テナント分離 | Superseded | — | — |
| [ADR-029](./ADR-029-self-hosted-runner-fleet.md) | ADR-029: Self-hosted runner fleet — 2 台 Mac 体制と labels 戦略の正式化 | Accepted | — | — |
| [ADR-032](./ADR-032.md) | ADR-032: Firebase Authentication カスタム認証ドメイン | Accepted | — | — |
| [ADR-033](./ADR-033-app-theme-switching.md) | ADR-033: アプリ内テーマ切り替え（ライト / ダーク） | Accepted | — | — |
| [ADR-034](./ADR-034-tenant-migration-automation.md) | ADR-034: 新規テナント migration 自動化 + 既存テナント整合化 | Proposed | — | — |
| [ADR-035](./ADR-035-external-state-verification.md) | ADR-035: External State Verification — 6 system × 5-layer defense | Proposed | — | — |
| [ADR-036](./ADR-036-tenant-schema-integrity.md) | ADR-036: テナントスキーマ整合性保証 | — | — | — |
| [ADR-037](./ADR-037-meta-page-connection-investigation.md) | ADR-037: Meta（Facebook/Instagram）ページ接続経路の現状調査 | Draft - 調査フェーズ | — | — |
| [ADR-038](./ADR-038-qa-smoke-suite.md) | ADR-038: QA Smoke Suite — Cross-feature UI verification against real backend | Accepted | — | — |
| [ADR-039](./ADR-039-generator-codebase-reconnaissance.md) | ADR-039: Generator Codebase Reconnaissance — ADR 概念と frontend/backend 実体の機械的突き合わせ | Proposed | — | — |
| [ADR-040](./ADR-040-claude-code-guardrail-investigation.md) | ADR-040: Claude Code 運用ガードレールの存在性調査 | Draft - 調査フェーズ | — | — |
| [ADR-041](./ADR-041-meta-page-connection-fallback-implementation.md) | ADR-041: Meta（Facebook）ページ接続フォールバック実装 | ## 背景 | — | — |
| [ADR-042](./ADR-042-guardrails-and-release-flow.md) | ADR-042: Claude Code 運用ガードレール強化 + リリース運用統一 | Accepted | — | — |
| [ADR-044](./ADR-044-ci-health-recovery.md) | ADR-044: develop ブランチ CI 健全性の回復 | Accepted | — | — |
| [ADR-045](./ADR-045-migration-055-deploy-automation.md) | ADR-045: ADR-041 migration 055 の本番適用と deploy.yml 自動化 | Accepted | — | — |
| [ADR-046](./ADR-046-lp-redesign.md) | ADR-046: Landing Page Redesign — English-only, Professional SaaS Style | Proposed | — | 2026-05-19 |
| [ADR-047](./ADR-047-lp-copy-refocus.md) | ADR-047: LP Copy Refocus — Customer-First Voice + Visual Polish | Proposed | — | 2026-05-20 |
| [ADR-048](./ADR-048-web-claude-external-planner.md) | ADR-048: Web Claude (claude.ai) as External Auxiliary Planner — Two-Document Reconciliation | Proposed | — | 2026-05-20 |
| [ADR-049](./ADR-049-lp-section-completion.md) | ADR-049: LP Section Completion Hot-fix — S3 Carousel Cards + S4 Ecosystem Diagram + S5 Metrics Band + S6 Why-us 4-column | Proposed | — | 2026-05-20 |
| [ADR-050](./ADR-050-release-pr-workflow-standardization.md) | ADR-050: Release PR Workflow Standardization — Pattern A Codification + Branch Protection | Accepted | — | 2026-05-20 |
| [ADR-051](./ADR-051-claude-pipeline-full-automation.md) | ADR-051: claude-pipeline Full Automation — Reviewer / Evaluator Auto-Trigger | Accepted | — | 2026-05-20 |
| [ADR-053](./ADR-053-claude-pipeline-decision-parsing-fix.md) | ADR-053: claude-pipeline Reviewer Decision Parsing Fix + Self-Approve Workaround | Proposed | — | 2026-05-20 |
| [ADR-054](./ADR-054-lp-hubspot-style-restructure.md) | ADR-054: LP Full Restructure — HubSpot-Style Layout + frontend Brand Color Unification | Proposed | — | 2026-05-20 |
| [ADR-055](./ADR-055-playwright-mcp-setup.md) | ADR-055: Playwright MCP Setup for claude-pipeline Evaluator | Proposed | — | 2026-05-20 |
| [ADR-056](./ADR-056-human-in-the-loop-minimization.md) | ADR-056: Human-in-the-Loop Minimization — Auto-Regenerate + Auto-Merge to develop + Notification Consolidation | Accepted | — | 2026-05-20 |
| [ADR-057](./ADR-057-lp-premium-restyle.md) | ADR-057: LP Premium Restyle — HubSpot Construct + Dark Navy Hero + Hub Card Grid | Proposed | — | 2026-05-20 |
| [ADR-058](./ADR-058-remove-contacts-from-sidebar.md) | ADR-058: サイドバーから「担当者」メニューを削除し会社ページに統合 | Proposed | — | — |
| [ADR-059](./ADR-059-lead-nav-unified-tabs.md) | ADR-059: リードナビゲーションをアコーディオン→クリック＋ページ内タブに統一 | Accepted | — | — |
| [ADR-060](./ADR-060-rename-company-to-client-profile.md) | ADR-060: 「会社」→「顧客情報」/ "Companies" → "Client Profile" リネーム | Proposed | — | — |
| [ADR-061](./ADR-061-inbox-meta-style-layout.md) | ADR-061: Inbox Meta Business Suite スタイル UI 再設計 | Proposed | — | — |
| [ADR-063](./ADR-063-inbox-page-level-tab-header.md) | ADR-063: Inbox ページレベル ヘッダー + 全幅タブバー | Proposed | — | — |
| [ADR-064](./ADR-064-inbox-meta-exact-replica.md) | ADR-064: Inbox Meta Business Suite 完全再現レイアウト | Accepted | — | — |
| [ADR-065](./ADR-065-asyncpg-prepared-statement-cache-disable.md) | ADR-065: asyncpg プリペアドステートメントキャッシュ無効化 | Accepted | — | — |
| [ADR-066](./ADR-066-dark-mode-logo-invert.md) | ADR-066: ダークモード時サイドバーロゴ白反転 | Accepted | — | — |
| [ADR-067](./ADR-067-design-token-enforcement.md) | ADR-067: デザイントークン強制システム（Design Token Enforcement） | Accepted | — | 2026-05-21 |
| [ADR-068](./ADR-068-platform-brand-asset-policy.md) | ADR-068: プラットフォームブランドアセットポリシー | Accepted | — | — |
| [ADR-069](./ADR-069-uptime-kuma-activation.md) | ADR-069: Uptime Kuma 監視ダッシュボードの有効化 | Accepted | — | — |
| [ADR-070](./ADR-070-grafana-monitoring-integration.md) | ADR-070: Grafana ドメイン移行 + Uptime Kuma→Prometheus 統合 | Accepted | — | — |
| [ADR-071](./ADR-071-orders-nav-placement.md) | ADR-071: 受注管理ナビゲーション導線の追加 | Accepted | — | — |
| [ADR-072](./ADR-072-tenant-schema-prefix-enforcement.md) | ADR-072: tenant schema 修飾の戦略統一（schema prefix と reset_tenant_context のハイブリッド） | Proposed | — | — |
| [ADR-073](./ADR-073-design-system-kgi-rubric.md) | ADR-073: デザインシステム KGI 100% ルーブリック | Accepted | — | — |
| [ADR-074](./ADR-074-worktree-agent-enforcement.md) | ADR-074: Worktree強制によるエージェントPR混入防止 | Accepted | — | — |
| [ADR-075](./ADR-075-github-secrets-only-policy.md) | ADR-075: GitHub Secrets 一元管理ポリシー | Accepted | — | — |
| [ADR-076](./ADR-076-claude-md-hierarchy.md) | ADR-076: CLAUDE.md 階層構造標準化 + サイズ上限改定 | Accepted | — | — |
| [ADR-076](./ADR-076-pipeline-efficiency-improvements.md) | ADR-076: パイプライン効率化（Evaluator自動スキップ・Governance自動化・重複検出改善・Researcher自動起動） | Accepted | — | — |
| [ADR-077](./ADR-077-github-actions-metrics.md) | ADR-077: GitHub Actions CI メトリクスの Prometheus/Grafana 可視化 | Accepted | — | — |
| [ADR-078](./ADR-078-vps-runner-registration.md) | ADR-078: VPS runner 登録計画 — さくらVPS への salesanchor-vps ラベル付き self-hosted runner 登録 | Accepted | — | — |
| [ADR-079](./ADR-079-claude-code-monitoring-access.md) | ADR-079: Claude Code 専用 VPS 読み取り専用監視アクセス | Accepted | — | — |
| [ADR-080](./ADR-080-monitoring-vps-separation.md) | ADR-080: 監視スタックの管理室VPS分離 — RAM危機の根本解決とCIランナー統合 | Proposed | — | — |
| [ADR-081](./ADR-081-monitoring-vps-final-operational-design.md) | ADR-081: 監視VPS分離の最終運用設計 — パケットフィルタ、UFW、proxy 経路、backend worker 数の固定 | Accepted | — | — |
| [ADR-081](./ADR-081-remove-design-review-gate.md) | ADR-081: design-review-gate 廃止 — develop までの自動化方針との整合 | Accepted | — | — |
| [ADR-082](./ADR-082-deploy-skip-migrations-on-frontend-only.md) | ADR-082: フロントのみのデプロイで DB マイグレーション実行をスキップする | Accepted | — | — |
| [ADR-082](./ADR-082-generator-executor-codex-fallback.md) | ADR-082: Generator Executor 選択 + Codex→Claude Code 自動フォールバック | Accepted | — | — |
| [ADR-083](./ADR-083-tcg-type-master.md) | ADR-083: TCG シリーズの「種別」をマスタ表 + UI 管理へ移行する | Accepted | — | — |
| [ADR-084](./ADR-084-pokeapi-dex-import.md) | ADR-084: ポケモン図鑑を PokeAPI から取込（差分プレビュー→一括反映） | Accepted | — | — |
| [ADR-085](./ADR-085-supplier-prompts.md) | ADR-085: 仕入先別 Gemini 解析プロンプトの管理 | Accepted | — | — |
| [ADR-086](./ADR-086-parallel-development-standardization.md) | ADR-086: 複数エージェント並行開発の標準化 — worktree / AEON / Evidence Registry / Release Gate | Proposed | — | 2026-05-31 |
| [ADR-087](./ADR-087-hub-shell-layout-standard.md) | ADR-087: hub-shell 共通シェルレイアウト標準 | Accepted | — | 2026-05-31 |
| [ADR-089](./ADR-089-deprecate-customers-unify-to-companies.md) | ADR-089: `customers` テーブル廃止と `companies` への一元化 | Accepted | — | — |
| [ADR-090](./ADR-090-products-central-unification.md) | ADR-090: products アーキテクチャ統一（tenant別 → public 中央）と Discord取込→在庫表反映 | Accepted | — | — |
| [ADR-091](./ADR-091-discord-bot-scope-definition.md) | ADR-091: Discord Bot 担当業務スコープ定義・実装記録 | Accepted | — | — |
| [ADR-092](./ADR-092-deploy-concurrency-control.md) | ADR-092: deploy.yml 多重実行防止（concurrency 制御 + コンテナ pre-cleanup） | Accepted | — | — |
| [ADR-093](./ADR-093-inventory-table-product-master-redesign.md) | ADR-093: 在庫表 / 仕入元オファー / 商品マスタ 再設計 | Accepted | — | — |
| [ADR-093](./ADR-093-sales-management-page.md) | ADR-093: 売上管理ページ（Single Source of Truth） | Proposed | — | — |
| [ADR-094](./ADR-094-crm-definition-and-deals-reorganization.md) | ADR-094: CRM定義の明文化と「案件」→「商談」へのリネーム・CRM移管 | Proposed | — | — |
| [ADR-094](./ADR-094-sales-management-page.md) | ADR-094: 売上管理ページ（Single Source of Truth） | Proposed | — | — |
| [ADR-095](./ADR-095-sa-ssot-two-backbone-architecture.md) | ADR-095: SSOT原則と「2本背骨」アーキテクチャ（ADR-SA-01） | Accepted | — | — |
| [ADR-096](./ADR-096-sa-customer-master-crm-data-model.md) | ADR-096: 顧客マスタ／CRMデータモデル（顧客背骨・商談・会話ログ）（ADR-SA-02） | Accepted | — | — |
| [ADR-097](./ADR-097-sa-customer-registration-form.md) | ADR-097: 顧客登録フォーム（署名トークン・テナント分離・住所帳・自動同期）（ADR-SA-03） | Accepted | — | — |
| [ADR-098](./ADR-098-sa-multi-channel-identity-resolution.md) | ADR-098: 多チャネル名寄せ＋直リンクテンプレSSOT（ADR-SA-04） | Accepted | — | — |
| [ADR-099](./ADR-099-sa-inventory-model.md) | ADR-099: 在庫モデル（商品/在庫マスタ分離・在庫ソースA/B・集計フィルタ・在庫イベント）（ADR-SA-05） | Accepted | — | — |
| [ADR-100](./ADR-100-sa-ingestion-analysis-pipeline.md) | ADR-100: 取り込み・解析パイプライン（提供元メッセージ→生オファー）（ADR-SA-06） | Accepted | — | — |
| [ADR-101](./ADR-101-sa-quotation-invoice-generation.md) | ADR-101: 見積・請求の生成（正規化2テーブル・テンプレSSOT・関税ポリシー・スナップショット・発行モード）（ADR-SA-07） | Accepted | — | — |
| [ADR-102](./ADR-102-sa-order-management.md) | ADR-102: 受注管理（引当・複数提供元分割・発注ステータス・発注最適化Lv2）（ADR-SA-08） | Accepted | — | — |
| [ADR-103](./ADR-103-sa-shipping-dispatch-timing.md) | ADR-103: 発送・出荷タイミング（同梱既定／分割オプトイン・出荷予定計算・発送元マスタ）（ADR-SA-09） | Accepted | — | — |
| [ADR-104](./ADR-104-sa-payment-confirmation-status-pnl.md) | ADR-104: 入金確認・受注ステータスライフサイクル・完了・売上P&L（ADR-SA-10） | Accepted | — | — |
| [ADR-105](./ADR-105-sa-trouble-refund.md) | ADR-105: トラブル／返金（ADR-SA-11） | Accepted | — | — |
| [ADR-106](./ADR-106-sa-multitenant-policy.md) | ADR-106: マルチテナント＆「標準エンジン＋テナント別ポリシー」方針（ADR-SA-12） | Accepted | — | — |
| [ADR-107](./ADR-107-sa-analytics-agent-a-customer-priority.md) | ADR-107 — 分析エージェント (A) 顧客優先度付け | Proposed | — | 2026-06-04 |
| [ADR-108](./ADR-108-inbox-karte-panel-redesign.md) | ADR-108: 受信箱カルテの表示再編（商談／顧客／連絡先の再編・段階出し分け） | Proposed | — | — |
| [ADR-109](./ADR-109-leads-status-ssot-immutable-codes.md) | ADR-109: status の SSOT化（不変コード＋i18nラベル） | Accepted | — | — |
| [ADR-110](./ADR-110-karte-reference-alignment.md) | ADR-110: 受信箱カルテをリファレンスに一致させる是正（ADR-108 実装是正） | Accepted | — | — |
| [ADR-110](./ADR-110-sa-translation-subsystem.md) | ADR-110: 会話ログ翻訳サブシステム | — | — | — |
| [ADR-111](./ADR-111-runner-label-isolation.md) | ADR-111: runner-label-isolation — Shingo-Mac-Temp 専用ラベルによる開発環境分離 | Accepted | — | — |
| [ADR-112](./ADR-112-workflow-redesign-design-origin-flow.md) | ADR-112: ワークフロー再編 — 設計起点フロー v2 | Accepted | — | — |
| [ADR-113](./ADR-113-two-mode-dev-flow.md) | ADR-113: 2モード開発フロー（terminal / handoff） | Accepted | — | — |
| [ADR-114](./ADR-114-worktree-auto-cleanup.md) | ADR-114: worktree ライフサイクルの完全自動化 — 単一真実・イベント駆動・矛盾ゼロ | Proposed | — | — |
| [ADR-115](./ADR-115-deploy-safety.md) | ADR-115: デプロイ安全策（自動ロールバック・環境差バグ対策） | 採用 | — | — |
| [ADR-116](./ADR-116-main-deploy-stamp.md) | ADR-116: main デプロイ成功スタンプ | Accepted | — | — |
| [ADR-119](./ADR-119-lead-channels-and-lead-merge.md) | ADR-119: lead_channels テーブル + リード統合エンドポイント | Accepted | Amended by ADR-1049 | — |
| [ADR-120](./ADR-120-status-presentation-ssot.md) | ADR-120: ステータス → 見た目の SSoT（決定レイヤー① 中央対応表） | Completed | — | — |
| [ADR-121](./ADR-121-sop-process-artifacts-gate.md) | ADR-121: 標準ワークフローの強制（process-artifacts gate ＋ 単一の正SOP） | Accepted | — | — |
| [ADR-122](./ADR-122-realpage-modal-standardization.md) | ADR-122: 実ページ標準部品化（Modal コンポーネントへの移行） | Accepted | — | — |
| [ADR-123](./ADR-123-carrier-integrator-provider.md) | ADR-123: 配送キャリア連携 — 外部販売を見据えた Integrator Provider 対応アーキテクチャ | Proposed | — | — |
| [ADR-124](./ADR-124-sop-health-reporter.md) | ADR-124: SOP ヘルスレポーター（定量監視ダッシュボード） | Accepted | — | — |
| [ADR-125](./ADR-125-fedex-rates-stage1.md) | ADR-125: FedEx Rates連携 第1段 — テナント別ライブ見積もり取得 | Accepted | — | — |
| [ADR-126](./ADR-126-registration-form-input-contract-v2.md) | ADR-126: 顧客登録フォーム 入力契約v2（旧Googleフォーム互換・英語デフォルトi18n・改善5点） | Proposed | — | — |
| [ADR-127](./ADR-127-auth-lockout-bystander-fix.md) | ADR-127: 認証ロック巻き添え遮断の解消（JWT キャッシュ優先実行） | Accepted | — | — |
| [ADR-127](./ADR-127-registration-post-forms.md) | ADR-127: 登録後の変更・追加を専用フォーム化（請求先変更／配送先追加）＋新規登録の二重発行防止 | Proposed | — | — |
| [ADR-128](./ADR-128-audit-log-coverage-high.md) | ADR-128: 監査ログ カバレッジ補完（高重要度2系統） | Accepted | — | — |
| [ADR-129](./ADR-129-audit-log-coverage-medium.md) | ADR-129: 監査ログ カバレッジ補完（中重要度4系統） | Accepted | — | — |
| [ADR-129](./ADR-129-fedex-label-validation-wizard.md) | ADR-129: テナント向け FedEx Label Validation 申請支援ウィザード | 採用 | — | — |
| [ADR-129](./ADR-129-github-actions-node-version-tracking.md) | ADR-129: GitHub Actions ランタイムバージョン追従方針 | Accepted | — | — |
| [ADR-130](./ADR-130-nginx-reload-policy.md) | ADR-130: nginx reload ポリシー（案B）+ migration TOTAL 自動カウント | Accepted | — | — |
| [ADR-131](./ADR-131-tenant-context-auto-reset.md) | ADR-131: テナントコンテキスト 自動クリア（get_db finally ブロック） | Accepted | — | — |
| [ADR-132](./ADR-132-background-tasks-tenant-context.md) | ADR-132: BackgroundTasks テナントコンテキスト保護 | Accepted | — | — |
| [ADR-133](./ADR-133-nginx-resolver-proxy-pass-variable.md) | ADR-133: nginx resolver + proxy_pass 変数化による IP 固着 502 恒久解 | Accepted | — | 2026-06-11 |
| [ADR-134](./ADR-134-design-site-delivery.md) | ADR-134: SA設計図書サイトの配信方式（アプリVPS静的配信＋Basic認証） | Proposed | — | — |
| [ADR-134](./ADR-134-invoice-billing-display-name.md) | ADR-134: 請求書PDFの宛名に billing_display_name を優先使用する | Accepted | — | — |
| [ADR-135](./ADR-135-release-stowaway-prevention.md) | ADR-135: リリース相乗り防止 — develop を常に出荷可能に保つ | Accepted | — | — |
| [ADR-136](./ADR-136-cc-bot-github-identity.md) | ADR-136: CC ボットアカウント GitHub Identity 分離 | Accepted | — | — |
| [ADR-136](./ADR-136-company-stats-ssot.md) | ADR-136: 取引額集計の SSOT — v_company_stats（公式定義: 入金済み・取消なし） | Completed | — | — |
| [ADR-137](./ADR-137-fedex-etd-paperless-trade.md) | ADR-137: FedEx ETD / Paperless Trade 連携 | — | — | — |
| [ADR-137](./ADR-137-nginx-config-deploy-reliability.md) | ADR-137: nginx 反映の確実化（inode ズレ対策 + 502 再発防止） | Completed（PR-A・PR-B 両問題とも解消済み） | — | — |
| [ADR-137](./ADR-137-v-company-stats-ssot-filter.md) | ADR-137: v_company_stats フィルタ定義統一（取引額 SSOT） | Accepted | — | — |
| [ADR-138](./ADR-138-funnel-dashboard-stage1.md) | ADR-138: ファネル型目標対比ダッシュボード 第1弾 | Accepted | — | — |
| [ADR-138](./ADR-138-remove-password-hash.md) | ADR-138: password_hash 列廃止 | Superseded | — | — |
| [ADR-139](./ADR-139-funnel-kgi-dashboard-frontend.md) | ADR-139: ファネル型目標対比ダッシュボード フロントエンド（第1弾） | Accepted | — | — |
| [ADR-140](./ADR-140-mobile-nav-bottom-tabs.md) | ADR-140: モバイルナビ刷新 — 下部タブバー方式への移行 | Accepted | — | — |
| [ADR-141](./ADR-141-inbound-translation-entry.md) | ADR-141: 受信翻訳の標準入口を `enqueue_inbound_translation()` に統一する | Accepted | — | — |
| [ADR-142](./ADR-142-tenant-provisioning-completeness.md) | ADR-142: 新テナント provisioning に必須テナント別テーブルが漏れなく揃うことを保証する | — | — | — |
| [ADR-143](./ADR-143-inventory-public-v2-canonical.md) | ADR-143: public.inventory(B在庫) は v2形を正典とし、repoフル実行も末尾収束で v2 に到達する | — | — | 2026-06-24 |
| [ADR-143](./ADR-143-send-guard.md) | ADR-143: 送信ガード（Send Guard）Phase A | Accepted | — | — |
| [ADR-144](./ADR-144-ui-component-governance.md) | ADR-144: UI共通部品の遵守ガバナンス | Accepted | — | 2026-06-25 |
| [ADR-145](./ADR-145-public-products-force-rls.md) | ADR-145: public.products への FORCE ROW LEVEL SECURITY 付与（共通/テナント固有の2層保護） | Accepted | — | — |
| [ADR-147](./ADR-147-common-6roles-standardization.md) | ADR-147: 共通6ロール標準化（マネージャー・仕入れ・発送追加） | Accepted | — | — |
| [ADR-148](./ADR-148-fx-rate-ssot.md) | ADR-148: 為替レート SSOT（public.app_fx_rates） | — | — | — |
| [ADR-149](./ADR-149-submenu-ssot-link-mode.md) | ADR-149: サイドメニューの共通部品(SubMenu)へのSSOT集約とリンク型対応 | Accepted | — | 2026-06-28 |
| [ADR-150](./ADR-150-agent-domain-windows.md) | ADR-150: エージェント担当領域を「窓」の明示リストで管理する | Accepted | — | — |
| [ADR-151](./ADR-151-jst-date-basis.md) | ADR-151: バックエンド全域で「今日」の基準を JST に統一 | Accepted | — | — |
| [ADR-152](./ADR-152-frontend-api-path-no-prefix.md) | ADR-152: フロントエンド API 呼び出しパスに /api/v1 プレフィックスを含めない | Accepted | — | — |
| [ADR-153](./ADR-153-data-durability.md) | ADR-153: データ保全を独立テーマとして立て、時点復旧10分・復旧半日・3拠点を目標に置く | Accepted | — | — |
| [ADR-154](./ADR-154-tcg-parity02-gas-python-migration.md) | ADR-154: TCG PARITY-02 — GAS Phase 3 解析パイプラインを Python サーバーへ移植する | Accepted | — | — |
| [ADR-155](./ADR-155-product-master-ssot-csv-app.md) | ADR-155: 商品マスタデータの更新手段を CSV 取り込みとアプリ画面に一本化する | Accepted | — | — |
| [ADR-156](./ADR-156-product-classification-tree-and-master-separation.md) | ADR-156: 商品分類ツリーと共用マスタ分離 | Accepted | — | — |
| [ADR-157](./ADR-157-buyback-price-logger.md) | ADR-157: 買取相場ログ（外部買取店の価格定期取得） | Proposed | — | — |
| [ADR-158](./ADR-158-product-level-supersession.md) | ADR-158: 商品単位の差分更新（Product-Level Supersession） | Proposed | — | — |
| [ADR-159](./ADR-159-staff-identity-on-discord.md) | ADR-159: Discord 返信を担当者の名前・アイコンで送る | Accepted | — | — |
| [ADR-999](./ADR-999-pipeline-test.md) | ADR-999: パイプライン動作テスト | テスト用（マージ後に削除予定） | — | — |
| [ADR-1000](./ADR-1000-external-api-smoke-mandatory.md) | ADR-1000: 外部API連携の実Sandboxスモーク必須化と本番デプロイ安全化の区切り | Accepted | — | — |
| [ADR-1001](./ADR-1001-deprecate-tcg-products-unify-to-public.md) | ADR-1001: tenant_004.tcg_products を廃止し public.products に統合する | Proposed | — | — |
| [ADR-1002](./ADR-1002-unify-product-id-and-fix-migration-compat.md) | ADR-1002: 商品IDをINTEGER一本化し、旧テーブル参照migrationを修復する | Accepted | Amended by ADR-1006 | — |
| [ADR-1003](./ADR-1003-go-delegation-to-opus.md) | ADR-1003: GO 発行を Claude Opus 設計担当へ常時委譲する（例外あり） | Accepted | — | — |
| [ADR-1004](./ADR-1004-llm-usage-ledger.md) | ADR-1004: LLM 使用量台帳（llm_usage_events）新設 | Accepted | Amended by ADR-1080 | — |
| [ADR-1005](./ADR-1005-migration-run-once-ledger.md) | ADR-1005: マイグレーションを「実行済み記録＋未実行のみ1回」方式へ段階移行する | Accepted | — | — |
| [ADR-1006](./ADR-1006-product-code-pm5-and-mark-only-matching.md) | ADR-1006: 商品コードを PM-00001 形式の連番にそろえ、品番の照合は型番（mark）だけで行う | Accepted | Amends ADR-1002 | 2026-10-05 |
| [ADR-1007](./ADR-1007-migration-structure-only-run-once.md) | ADR-1007: migration は構造の変更だけ・1回だけ流す。テナントの作成と権限は migration の再実行に頼らない | Superseded | — | 2026-10-05 |
| [ADR-1008](./ADR-1008-person-ssot-users-id.md) | ADR-1008: 「人」の正本は public.users.id 一本にする（名簿 staff は会社内の詳細） | Accepted | — | — |
| [ADR-1009](./ADR-1009-discord-ops-intake.md) | ADR-1009: Discord の監視通知を Claude Code の常駐受付で受け、不具合ごとの担当が承認チャンネルで対応する | Superseded | Superseded by ADR-1039 | — |
| [ADR-1010](./ADR-1010-api-contract-and-wiring-ledger.md) | ADR-1010: API型契約（OpenAPI→TypeScript）と配線台帳の自動生成 | Accepted | — | — |
| [ADR-1011](./ADR-1011-permission-self-maintenance.md) | ADR-1011: AI による許可の自律保守（週1回・SM- の文だけ・台帳必須） | Accepted | — | — |
| [ADR-1012](./ADR-1012-ai-ops-247.md) | ADR-1012: 監視の通知から応急処置と AI（Claude Code routines）を起動し、障害記録で振り返る 24 時間保守運用 | Proposed | — | — |
| [ADR-1013](./ADR-1013-self-hosted-auth-and-passkey.md) | ADR-1013: ログインの判定を Firebase から自社サーバーへ移し、パスキー（顔・指紋）でのログインを足す | Accepted | Supersedes ADR-138 | — |
| [ADR-1014](./ADR-1014-inventory-view-shows-distribution-rows.md) | ADR-1014: 在庫表は LINE 解析の配信行を出す | Accepted | — | — |
| [ADR-1015](./ADR-1015-autonomy-b-class-no-po-approval.md) | ADR-1015: 危険でない変更（B 区分）は KGI・設計の PO 承認なしで PR まで進める | Accepted | — | — |
| [ADR-1016](./ADR-1016-realtime-change-signal-standard.md) | ADR-1016: 書き込みが成功したら「変わった合図」を送り、画面は表を残したまま読み直す（即時反映の標準） | Accepted | — | — |
| [ADR-1017](./ADR-1017-smoke-auth-least-privilege.md) | ADR-1017: smoke 認証経路は最小権限の専用ユーザーだけを許可し、全権ユーザーはコードで拒否する | Proposed | — | — |
| [ADR-1018](./ADR-1018-public-sensitive-tables-rls-staged.md) | ADR-1018: public の機微 11 表への RLS は段階導入し、表ごとに型を決める | Accepted | — | — |
| [ADR-1019](./ADR-1019-inventory-viewer-separate-accounts.md) | ADR-1019: 在庫の閲覧専用ページは、アプリと交わらない閲覧専用アカウントで開く | Accepted | — | — |
| [ADR-1020](./ADR-1020-shared-product-required-fields.md) | ADR-1020: 共用商品の登録では9項目を必須にし、空にするのは「調べたが無い」と記録したときだけにする | Accepted | — | — |
| [ADR-1021](./ADR-1021-bulk-condition-state.md) | ADR-1021: バルク系の商品で状態語が無いときは状態「Bulk」（配信可）にする。価格は1枚単価にそろえ、セット情報は備考に出す（価格は便2） | Accepted | — | — |
| [ADR-1022](./ADR-1022-python-upgrade-deadline.md) | ADR-1022: Python は 3.12 のまま作り続け、2027 年 10 月までに本番ごと 3.14 へ上げる | Proposed | — | — |
| [ADR-1023](./ADR-1023-condition-value-rank.md) | ADR-1023: 状態の価値順 — 複数の状態語が当たったら価値の低い状態を採る（v102） | Accepted | — | — |
| [ADR-1024](./ADR-1024-ai-readonly-db-path.md) | ADR-1024: AI 用「本番 DB を読むだけの道」— 何でもできる鍵を許可で縛るのをやめ、読むことしかできない道を作る | Accepted | — | — |
| [ADR-1025](./ADR-1025-analysis-error-report-autofix.md) | ADR-1025: 解析の誤り報告から自律修正まで — 報告は本番の表 1 か所、起動は agent-console が Discord の 1 チャンネルを読む | Proposed | — | — |
| [ADR-1026](./ADR-1026-drop-products-type-master-id.md) | ADR-1026: 商品の使われていない作品欄 products.type_master_id を取り除く | Proposed | Amended by ADR-1038 | — |
| [ADR-1027](./ADR-1027-bundle-sale-reading.md) | ADR-1027: まとめ売り（N単位セット）は値段を割らずに保存し、商品名の欄に「N＋単位＋セット」を表示の時に付ける（ADR-1021 便2 の置き換え） | Proposed | — | — |
| [ADR-1028](./ADR-1028-product-packaging-table.md) | ADR-1028: 商品の入数・重さを「商品の荷姿」の表 1 つで持つ | Proposed | — | — |
| [ADR-1029](./ADR-1029-review-gate-hook.md) | ADR-1029: AI のマージは、その PR の今の HEAD に Opus 審査役の APPROVE 記録が無ければフックで止める | Proposed | — | — |
| [ADR-1030](./ADR-1030-drop-products-tcg-type.md) | ADR-1030: 商品の作品の写し products.tcg_type をやめ、中分類 products.work_id だけで絞る | Accepted | — | — |
| [ADR-1031](./ADR-1031-single-and-promo-pack-conditions.md) | ADR-1031: シングル系の状態5つ（PSA10／PSA9／PSA8／PSA7以下／Single）と、区分「プロモパック系」（既定は未開封） | Accepted | — | — |
| [ADR-1032](./ADR-1032-current-row-revival-guard.md) | ADR-1032: 再解析で、新しい投稿に隠れていた古い投稿の行を現行に戻さない（復活止め） | Accepted | — | — |
| [ADR-1033](./ADR-1033-conversation-consent-ticket.md) | ADR-1033: 危険な操作を、会話での同意（同意票と「1」）でも通せるようにする | Proposed | — | — |
| [ADR-1034](./ADR-1034-opus-permission-delegation-ledger.md) | ADR-1034: Opus が権限を足し引きし、理由を台帳に残して毎週点検する | Proposed | Amended by ADR-1072 | — |
| [ADR-1035](./ADR-1035-condition-unit-and-booklet-category.md) | ADR-1035: 状態ごとの単位（Case/Box/Pack）と、区分「ブックレット系」（既定は With booklet） | Proposed | — | — |
| [ADR-1036](./ADR-1036-price-decides-unit.md) | ADR-1036: 単位が「個」・無記入の箱系の行は、値段で Box／Case／Pack を決める（v102） | Proposed | — | — |
| [ADR-1037](./ADR-1037-migration-lock-timeout.md) | ADR-1037: 入れ替え時の migration はロック待ちを1秒で諦め、間を空けて流し直す | Accepted | — | — |
| [ADR-1038](./ADR-1038-product-format-child-of-work.md) | ADR-1038: 細分類は中分類（作品）の子。親子は product_format_game_links の 1 か所だけに持ち、DB で守る | Accepted | Amends ADR-1026 | — |
| [ADR-1039](./ADR-1039-discord-pdca-agent-console.md) | ADR-1039: Discord の不具合報告を agent-console で受け、件ごとに Opus が対応と効果測定を回す | Accepted | Supersedes ADR-1009, Amended by ADR-1088 | — |
| [ADR-1040](./ADR-1040-doc-agenda-nav-entry-index.md) | ADR-1040: AI 向け指示文書を「入口→目次→章→末端」に組み替え、本文の正本を AGENTS.md に置く | Accepted | — | — |
| [ADR-1041](./ADR-1041-kubun-allowed-units-and-condition-heading.md) | ADR-1041: 区分ごとに取れる単位の表で単位を直し、状態の見出しを下の品目に使う（v102） | Proposed | — | — |
| [ADR-1042](./ADR-1042-cloud-read-window.md) | ADR-1042: クラウドから本番を読むだけの HTTPS 窓口を、読む人の接続だけを持つ専用コンテナで作る | Accepted | — | — |
| [ADR-1043](./ADR-1043-accuracy-gold-in-db.md) | ADR-1043: 精度測定の正解表を本番 DB の専用表に置き、クラウドは読むだけの窓口から取り出す | Accepted | — | — |
| [ADR-1044](./ADR-1044-lp-meta-application-only.md) | ADR-1044: LP は Meta 申請用：検索に載せない・事業者情報を Meta 登録と一致させる | Accepted | — | — |
| [ADR-1045](./ADR-1045-confidential-quote-guard.md) | ADR-1045: 仕入元の原文の書き写しは、送る前に機械で照らして止める | Proposed | — | — |
| [ADR-1047](./ADR-1047-rule-registry.md) | ADR-1047: 決まりは台帳を正本にし、台帳の検査を1つの関所にまとめる | Proposed | — | — |
| [ADR-1048](./ADR-1048-admin-two-step-login.md) | ADR-1048: 管理者のログインは2段階の確認を必須にし、初めての機器からはいつもの機器で番号を選んで承認する | Proposed | — | — |
| [ADR-1049](./ADR-1049-lead-merge-all-tables-and-fill-blanks.md) | ADR-1049: リードの統合は13表すべてを付け替え、残す方の空欄だけを埋め、受信箱のカルテからも開ける | Accepted | Amends ADR-119 | — |
| [ADR-1050](./ADR-1050-api-error-auto-retry.md) | ADR-1050: 一時的に断られた解析は自動で送り直し、諦めた分は知らせる | Proposed | — | — |
| [ADR-1051](./ADR-1051-prod-ui-black-box-check.md) | ADR-1051: 本番の画面点検は、GitHub 提供の機械から HTTPS で見るだけの利用者がログインして毎日行い、本番 DB には触らない | Accepted | — | — |
| [ADR-1052](./ADR-1052-cloud-case-ai.md) | ADR-1052: Discord の投稿を合図に、クラウドの相談係 AI が個人の値を伏せた本番を読み、中身は申請して Opus が許可したときだけ見る | Accepted | Amended by ADR-1061, Amends ADR-1024, Amends ADR-1042, Amends ADR-1039 | — |
| [ADR-1053](./ADR-1053-prod-page-speed-record.md) | ADR-1053: 本番の画面点検の「開き終わった」の決め方を 1 か所にし、全画面の開く速さを毎日記録する（合格ラインはまだ決めない） | Accepted | — | — |
| [ADR-1054](./ADR-1054-screen-data-cache.md) | ADR-1054: 画面が取ったデータの写しを 1 か所（TanStack Query）に置き、前に見た画面をすぐ出してから裏で取り直す | Accepted | — | — |
| [ADR-1055](./ADR-1055-new-device-login-approval.md) | ADR-1055: 知らない機械からのログインは、いつもの機械で番号を選んで許可するまで入れない（全員） | Accepted | — | — |
| [ADR-1056](./ADR-1056-secretary-chat.md) | ADR-1056: アプリ内のチャット秘書は、AI に会社のデータも道具も渡さず「頼みの文を決まった形に直す」だけをさせ、作成は利用者が「作る」を押したときに今の口で行う | Accepted | Amended by ADR-1078, Amended by ADR-1080 | — |
| [ADR-1057](./ADR-1057-google-calendar-owner-only-sync.md) | ADR-1057: Google カレンダーの接続は会社で1つとし、送るのはつないだ本人の予定だけ・Google の予定を直接扱う口は本人だけ・Google→アプリの取り込みは止める | Accepted | — | — |
| [ADR-1058](./ADR-1058-ai-job-assignments.md) | ADR-1058: アプリの中で働く AI の担当（AI とモデル）は DB の1か所で決め、スーパー管理の画面で見て切り替える・成功も失敗も使用の記録に1行ずつ残す・秘書は ChatGPT（Codex CLI・月額契約）も選べる | Accepted | — | — |
| [ADR-1059](./ADR-1059-google-calendar-import-owner-private.md) | ADR-1059: Google カレンダーの予定をアプリに取り込む。取り込んだ予定は最初「自分だけ」で、アプリで1件ずつ「社員にも見せる」に切り替える | Accepted | — | — |
| [ADR-1060](./ADR-1060-calendar-google-meet.md) | ADR-1060: 予定に Google Meet を付ける。付けられるのは Google をつないだ本人の予定だけで、URL は calendar_events.meet_url の 1 か所に置く | Accepted | — | — |
| [ADR-1061](./ADR-1061-viewer-contract-stage-and-invoicing.md) | ADR-1061: 閲覧者に契約手続き中の状態を足し、商材・プラン・税率・請求書を専用の表に置き、お試しまで進んだ人を3年残す | Accepted | Amends ADR-1052 | — |
| [ADR-1062](./ADR-1062-gemini-auto-route-failover.md) | ADR-1062: Gemini への道は断られたら自動で切り替え、30分成功が無ければ知らせる | Proposed | — | — |
| [ADR-1063](./ADR-1063-tenant-owner-login-approval-and-isolation-guards.md) | ADR-1063: 会社のオーナーが自社の社員の新しい機械のログインを許可する／会社の分け方を機械が毎回・毎日確かめる | Proposed | — | — |
| [ADR-1065](./ADR-1065-calendar-view-component-fullcalendar-v6.md) | ADR-1065: 予定の時間割と月の升目は FullCalendar v6 を包んだ金型 CalendarView で出す | Proposed | — | — |
| [ADR-1066](./ADR-1066-distribution-sheet-15-columns-product-id.md) | ADR-1066: 配信シートは PO が決めた15列の並びにし、最後に商品IDを載せる | Accepted | — | — |
| [ADR-1067](./ADR-1067-public-tenant-config-tables-rls.md) | ADR-1067: 会社の列を持つ public の 8 表に RLS を付ける（段階④） | Proposed | — | — |
| [ADR-1068](./ADR-1068-staff-self-registration.md) | ADR-1068: スタッフの自己登録（招待リンク → 申込 → Discord の番号 → 個室と初回ログイン） | Proposed | — | — |
| [ADR-1070](./ADR-1070-pool-reset-on-return.md) | ADR-1070: 接続を貸し出しに戻すたびに会社の文脈を消す（Bx） | Proposed | — | — |
| [ADR-1071](./ADR-1071-plain-language-error-messages.md) | ADR-1071: 失敗したときの文は「何が起きたか＋次にすること」を誰でも分かる言葉で出す | Accepted | — | — |
| [ADR-1072](./ADR-1072-guard-add-by-ai-record.md) | ADR-1072: AI が足した見張りを、マージ済み PR で記録できるようにする（ADR-1034 決定2の一部を改める） | Proposed | Amends ADR-1034 | — |
| [ADR-1073](./ADR-1073-shime-box-all-states.md) | ADR-1073: 状態を書かない箱の〆は、箱の仲間の状態をまとめて完売にする（v102 規則12h） | Proposed | — | — |
| [ADR-1074](./ADR-1074-editor-page-mold.md) | ADR-1074: 窓いっぱいの編集画面は金型 EditorPage 1 つで描く（Google の予定の編集画面の形・塗りの欄と丸い保存はこの金型の中だけ・予定の画面だけ Google の色） | Accepted | — | — |
| [ADR-1075](./ADR-1075-schedule-recurrence.md) | ADR-1075: 予定の繰り返しは元の予定 1 行に決まり（RRULE）1 つで持ち、表示のときに広げる（回を作り置かない・例外は元を指す行） | Proposed | — | — |
| [ADR-1076](./ADR-1076-customer-status-ssot.md) | ADR-1076: 会社と連絡先の状態は public.customer_statuses を正本にする | Proposed | — | — |
| [ADR-1077](./ADR-1077-secretary-rulebook.md) | ADR-1077: 秘書の「決まり帳」— 直しは人が承認してから秘書に効かせ、決まりと試しの結果は会社ごとの DB の表 2 つだけに置く | Proposed | — | — |
| [ADR-1078](./ADR-1078-secretary-event-karte.md) | ADR-1078: 秘書の「予定のカルテ」— 予定の頼みは予定と決め、空いている必須の欄だけを決まった順で 1 つずつ聞く | Proposed | Amends ADR-1056 | — |
| [ADR-1079](./ADR-1079-payment-method-versions.md) | ADR-1079: 請求書の振込先を「版」で持ち、直しても消しても前の内容を残す | Accepted | Amends ADR-1061 | — |
| [ADR-1080](./ADR-1080-secretary-voice-tts.md) | ADR-1080: 秘書の返事を、一人ずつ選んだ声（Google Chirp 3: HD の 4 声・既定カロン）で読み上げる | Proposed | Amends ADR-1004 | — |
| [ADR-1081](./ADR-1081-event-color-labels.md) | ADR-1081: 予定ごとの色は Google カレンダーの予定のラベル 24 色＋デフォルトにし、色の値で Google と照らす | Proposed | — | — |
| [ADR-1082](./ADR-1082-secretary-voice-input.md) | ADR-1082: 秘書に声で話しかける（ブラウザの聞き取り・本番の画面でマイクを自分にだけ許す） | Proposed | Amends ADR-1080 | — |
| [ADR-1083](./ADR-1083-expired-token-not-counted-as-bruteforce.md) | ADR-1083: 期限が切れただけの札は、接続元の回数止めに数えない | Proposed | — | — |
| [ADR-1084](./ADR-1084-refresh-idle-7-days.md) | ADR-1084: 7 日使わなければログインし直し | Proposed | — | — |
| [ADR-1085](./ADR-1085-browser-operation-delegation.md) | ADR-1085: しんごさんの Chrome の画面操作を区分つきで Opus に任せる | Draft | — | — |
| [ADR-1086](./ADR-1086-inbox-pc-column-width.md) | ADR-1086: PC受信箱の3列の幅は「比率＋最大の幅」で決める | Proposed | — | — |
| [ADR-1087](./ADR-1087-secretary-live-voice.md) | ADR-1087: 秘書チャットに声どうしの会話（LIVE）と聞き続けるマイクを足す（Gemini Live・秘書の仕事は今の道に任せる） | Proposed | Amends ADR-1056 | — |
| [ADR-1088](./ADR-1088-discord-intake-bot-reads-alert-rooms.md) | ADR-1088: 不具合受付の Bot に、知らせの3部屋を読むだけの権限を足し、AI が強い鍵を使わずに知らせを読めるようにする | Accepted | Amends ADR-1039 | — |
| [ADR-1089](./ADR-1089-inbox-karte-stage-layout.md) | ADR-1089: 受信箱のカルテの見せ方を段階（リード・商談中・成約後）で切り替える | Proposed | — | — |
| [ADR-1090](./ADR-1090-line-export-app-power-management-resilience.md) | ADR-1090: 端末の LINE 書き出しアプリは Android の省電力の間引きを受ける前提で作り、除外の外れと空振りを記録して利用者が自分で戻せるようにする | Accepted | — | — |
| [ADR-1091](./ADR-1091-customer-conversion-three-conditions.md) | ADR-1091: 「既存顧客」は 3 つの条件がそろったときだけ、自動で付く | Accepted | — | — |
| [ADR-1092](./ADR-1092-line-export-app-maintenance-channel-selfrecovery.md) | ADR-1092: 端末の保守口は無線デバッグを使い、切れたらアプリ自身が開き直す（固定ポートは常用しない） | Accepted | — | — |
| [ADR-1093](./ADR-1093-ai-dev-tenant001-writer.md) | ADR-1093: AI 用「試験用テナント（tenant_001）だけに書き込める道」— 本物のお客さまの行には DB の権限で届かない書き込み専用の鍵を作る | Proposed | — | — |
| [ADR-1094](./ADR-1094-phone-secretary-vps-reception.md) | ADR-1094: 電話秘書の受付は本番VPSの容器に置いて固定の住所で受け、端末は「取りに行く」向きだけにし、鍵は端末で「許可」を押すまで出さない | Accepted | — | 2026-11-29 |
| [ADR-1095](./ADR-1095-notice-room-name-sync.md) | ADR-1095: 知らせの送り先の名前の正本は DB の1か所にし、部屋は Webhook から毎回引いて Discord と両方向ですぐそろえる | Accepted | — | 2026-12-23 |
| [ADR-1096](./ADR-1096-tenant-ai-accounts.md) | ADR-1096: AI のアカウントは会社ごとに登録でき、登録があればそれだけを使う（API の鍵の正本は DB の1表・月額 ChatGPT のログインは容器の会社ごとの置き場） | Proposed | — | 2026-12-25 |
| [ADR-1097](./ADR-1097-log-retention-90d-encrypted-archive.md) | ADR-1097: 記録（Loki）は 90 日だけ見られる所に置き、鍵は伏せ、古い記録は PO の公開鍵で暗号化して別に保管する | Proposed | — | 2026-12-28 |
| [ADR-1098](./ADR-1098-invoice-order-allocation-link.md) | ADR-1098: 請求書の発行で注文を作り、仕入元の割り当て・取り置き・利益まで1本につなぐ | Proposed | — | 2026-12-28 |
| [ADR-1099](./ADR-1099-tenant-unit-shared-word-block.md) | ADR-1099: 会社独自の単位で、全社共通の単位と同じ語を登録させない | Accepted | — | 2026-12-29 |
| [ADR-1100](./ADR-1100-no-reuse-of-gemini-readings.md) | ADR-1100: 同じ文面の再投稿でも、AI の読み取りを使い回さない | Accepted | — | 2026-12-31 |
| [ADR-1101](./ADR-1101-translation-term-cards-and-message-display.md) | ADR-1101: 翻訳は「認めた用語カード」で育て、メッセージの表示は人ごとに3通りから選ぶ | Proposed | — | 2026-12-31 |
| [ADR-1102](./ADR-1102-compensation-and-gross-profit.md) | ADR-1102: 粗利は全費用を引いた額に1本化し、報酬は発送した月に自動で数える | Proposed | — | 2027-01-01 |
| [ADR-1103](./ADR-1103-retire-supplier-aliases.md) | ADR-1103: 使われていない「仕入元個別ルール」を画面・API・DB から外す | Accepted | — | 2027-01-01 |
| [ADR-1104](./ADR-1104-roles-single-shared-table.md) | ADR-1104: ロールと権限は全社1か所の表に置き、会社の番号で共通と会社独自を分ける | Accepted | — | 2027-01-02 |
| [ADR-1105](./ADR-1105-mobile-history-back-navigation.md) | ADR-1105: スマホの画面遷移を履歴ベースにし、OS の戻るジェスチャーで前の画面に戻せるようにする | Accepted | — | — |
| [ADR-1106](./ADR-1106-mobile-slide-transition.md) | ADR-1106: スマホの受信箱で一覧↔会話を横に滑らせる | Accepted | — | — |

## ステータス凡例

| ステータス | 意味 |
|-----------|------|
| Accepted | 承認済み・有効 |
| Proposed | 提案中 / レビュー待ち |
| Deprecated | 非推奨（後継 ADR 参照） |
| Superseded | 別 ADR により上書き済み |
