# ADR-147: 共通6ロール標準化（マネージャー・仕入れ・発送追加）

**ステータス**: Accepted  
**日付**: 2026-06-26  
**起案者**: Hikky-dev  
**承認者**: Shingo（shingo-ops）

---

## 背景

既存の5ロール体制（オーナー・システム管理者・リーダー・営業・CS）では、仕入れ・発送業務担当者に適切な権限セットを付与できない。また「リーダー」は職能を表さない汎用名称であり、マネジメント職能を表す「マネージャー」に統一することで UI の可読性を向上させる。

---

## 決定

全テナント共通の `DEFAULT_ROLES` を以下6ロール体制に更新する。

| ロール | priority | 変更種別 | 主な権限 |
|--------|----------|----------|---------|
| オーナー | 1000 | 変更なし | 全権限 |
| システム管理者 | 900 | 変更なし | system.manage 以外の全権限 |
| マネージャー | 500 | リーダーから改名 | leads/deals/teams/reports 等 |
| 仕入れ | 450 | **新規追加** | suppliers/purchase_orders/products |
| 発送 | 350 | **新規追加** | orders/shipping/products |
| 営業 | 300 | 変更なし | customers/leads/deals/orders |
| CS | 300 | 変更なし | customers/orders フォローアップ |

### 既存テナントへの適用方式

スクリプト `scripts/migrate_6roles_stage_a.py` により手動・冪等に適用する。

- `リーダー` が存在し `マネージャー` が存在しない → `UPDATE name` のみ（権限据え置き）
- `マネージャー` が既に存在する → スキップ
- `仕入れ担当` / `発送担当` → 同様に改名またはスキップ
- どちらも存在しない → `seed_system_roles` で新規 INSERT

スクリプトは `--tenant-id` 必須・本番（tenant_id=4）は `--yes-production` フラグ必須。CI 自動実行対象外（段階的手動適用）。

---

## 根拠

- `user_roles` は `role_id`（FK）参照のため、改名後もユーザー紐付けは自動維持される。
- `UNIQUE(tenant_id, name)` 制約により重複作成なし。
- `seed_system_roles` の `ON CONFLICT (tenant_id, name) DO UPDATE` により冪等性保証。

---

## 影響範囲

- `backend/app/services/tenant.py`: `DEFAULT_ROLES` 更新・docstring 更新
- `scripts/migrate_6roles_stage_a.py`: 新規作成
- `migrations/`: 変更なし（スクリプト方式）
- `deploy.yml`: 変更なし

## 追補（2026-10-10）

システム管理者ロールは運営者用。super admin（public.users.is_super_admin）以外には一覧に見せず、付けさせない。見分けは roles.system_key='admin'（backend/app/auth/system_roles.py の TENANT_HIDDEN_SYSTEM_KEYS）。ロール自体は削除しない。PO 決定 2026-10-10。

## Amendment（2026-11-09）

ロール画面を開いて直せるのはオーナー・システム管理者・マネージャー（system_key=manager）。画面に出さないのは owner/admin/inspector/smoke。見分けは roles.system_key で行い（名前・priority では見分けない）、ロール画面の鍵（roles.*）は保存行ではなく役割から計算で決める（backend/app/auth/system_roles.py の ROLE_PAGE_HIDDEN_KEYS・ROLE_EDITOR_KEYS・compute_permission_keys）。それ以外のロールの人は roles.* を持たず、メニューにも出ない。マネージャーはロールの作成・削除・人への割当もできるが、system_key を持つロールの削除と、owner/admin/manager/inspector/smoke の割当はできない。設計: docs/handoff/role-edit-hierarchy/design.md。PO 決定 2026-11-09。

## 追補（2027-01-02）: オーナーとシステム管理者を付けられるのは super admin だけ

- 決めたこと: オーナー（system_key=owner）とシステム管理者（admin）を人に付けられるのは、super admin（public.users.is_super_admin）だけにする。スタッフの登録・編集・招待・`PUT /users/{user_id}/roles` の全部で同じ。super admin は順位の比べを飛ばす。ただし自分自身の役割は変えられない。
- 見え方: super admin 以外のスタッフのロール選択に、2つとも出さない。スタッフ一覧の役割名の「オーナー」は今までどおり出す。
- なぜ: 2つとも会社の全部の機能を使える役割で、作れるのはアプリの管理者だけと PO が決めた（2027-01-02）。それまでオーナーを付けられなかったのは、順位が一番高いという偶然によるもので、決まりとして書かれていなかった。
- マネージャー・点検用・スモーク専用を付けられるのはオーナーとシステム管理者、という今の決まりは変えない。
- 設計: `docs/handoff/staff-privileged-roles/design.md`
