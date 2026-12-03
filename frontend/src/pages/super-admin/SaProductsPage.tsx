/**
 * /super-admin/settings/sa-products — 商材とプランの登録画面（ADR-1061 便2b。design.md §3-4d）。
 *
 * - public.sa_products・sa_plans の一覧（Drawer にプラン）と、商材・プランの追加と直し
 * - 直せるのは 商材: 名前・既定の支払日数・使う/使わない、プラン: 名前・金額・含む機能・使う/使わない
 * - 消すボタンは作らない（消さずに「使わない」へ切り替える）
 * - is_super_admin=true のみ（Page 内で 403 ガード。API 側も require_super_admin）
 */
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useSuperAdmin } from "../../hooks/useSuperAdmin";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Drawer } from "../../components/Drawer";
import { EmptyState } from "../../components/EmptyState";
import { Stack } from "../../components/Stack";
import { LoadingBlock } from "../../components/loading";
import { SaPlanModal } from "./SaPlanModal";
import { SaProductModal } from "./SaProductModal";
import { BILLING_LABEL_KEY, choiceFromBilling, errorMessageKey } from "./saProductsForm";
import type { SaPlan, SaProduct, SaProductList } from "./saProductsForm";

type ProductModalState = { product?: SaProduct } | null;
type PlanModalState = { productId: number; plan?: SaPlan } | null;

export default function SaProductsPage() {
  const { t } = useTranslation();
  const { isSuperAdmin, loading: authLoading } = useSuperAdmin();
  const [data, setData] = useState<SaProductList | null>(null);
  const [fetching, setFetching] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [drawerProductId, setDrawerProductId] = useState<number | null>(null);
  const [productModal, setProductModal] = useState<ProductModalState>(null);
  const [planModal, setPlanModal] = useState<PlanModalState>(null);

  const load = useCallback(async () => {
    setFetching(true);
    try {
      setData(await api.get<SaProductList>("/super-admin/sa-products"));
    } catch (err) {
      setError(t(errorMessageKey(err instanceof ApiError ? err.status : undefined, undefined)));
    } finally {
      setFetching(false);
    }
  }, [t]);

  useEffect(() => {
    if (!authLoading && isSuperAdmin) {
      void load();
    }
  }, [authLoading, isSuperAdmin, load]);

  /** 保存のあと: 成功の文を出して一覧を読み直す（開いている Drawer の商材は読み直した一覧から引き直す） */
  const handleSaved = async (messageKey: string) => {
    setProductModal(null);
    setPlanModal(null);
    setError("");
    setSuccess(t(messageKey));
    await load();
  };

  if (authLoading) {
    return <LoadingBlock />;
  }

  if (!isSuperAdmin) {
    return (
      <PageLayout navKey="nav.superAdminSaProducts">
        <div className="error-message" role="alert">
          {t("superAdmin.accessDenied")}
        </div>
      </PageLayout>
    );
  }

  const products = data?.products ?? [];
  const drawerProduct = products.find((p) => p.id === drawerProductId) ?? null;

  const statusBadge = (active: boolean) => (
    <Badge variant={active ? "success" : "neutral"}>
      {t(active ? "superAdmin.saProducts.statusActive" : "superAdmin.saProducts.statusInactive")}
    </Badge>
  );

  const productColumns: DataTableColumn<SaProduct>[] = [
    { key: "name", header: t("superAdmin.saProducts.colName") },
    { key: "code", header: t("superAdmin.saProducts.colCode") },
    { key: "seller_tenant_name", header: t("superAdmin.saProducts.colSeller") },
    {
      key: "default_payment_days",
      header: t("superAdmin.saProducts.colPaymentDays"),
      align: "right",
      renderCell: (row) => t("superAdmin.saProducts.paymentDaysValue", { days: row.default_payment_days }),
    },
    { key: "is_active", header: t("superAdmin.saProducts.colStatus"), renderCell: (row) => statusBadge(row.is_active) },
    {
      key: "plan_count",
      header: t("superAdmin.saProducts.colPlanCount"),
      align: "right",
      renderCell: (row) => String(row.plans.length),
    },
  ];

  const featureNames = (plan: SaPlan): string =>
    plan.feature_keys.length === 0
      ? t("superAdmin.saProducts.noFeatures")
      : plan.feature_keys
          .map((key) => t(`superAdmin.saProducts.features.${key}`))
          .join(t("superAdmin.saProducts.featureSeparator"));

  const planColumns = (productId: number): DataTableColumn<SaPlan>[] => [
    { key: "name", header: t("superAdmin.saProducts.colName") },
    { key: "code", header: t("superAdmin.saProducts.colCode") },
    {
      key: "billing_type",
      header: t("superAdmin.saProducts.colBillingType"),
      renderCell: (row) => t(BILLING_LABEL_KEY[choiceFromBilling(row)]),
    },
    {
      key: "unit_price_jpy",
      header: t("superAdmin.saProducts.colPrice"),
      align: "right",
      renderCell: (row) =>
        t("superAdmin.saProducts.priceValue", { price: Number(row.unit_price_jpy).toLocaleString("ja-JP") }),
    },
    { key: "feature_keys", header: t("superAdmin.saProducts.colFeatures"), renderCell: (row) => featureNames(row) },
    { key: "is_active", header: t("superAdmin.saProducts.colStatus"), renderCell: (row) => statusBadge(row.is_active) },
    {
      key: "actions",
      header: t("superAdmin.saProducts.colActions"),
      renderCell: (row) => (
        <Button
          variant="secondary"
          size="sm"
          type="button"
          onClick={() => setPlanModal({ productId, plan: row })}
          data-testid={`sa-plan-edit-${row.id}`}
        >
          {t("superAdmin.saProducts.editPlanBtn")}
        </Button>
      ),
    },
  ];

  return (
    <PageLayout navKey="nav.superAdminSaProducts" subtitleKey="superAdmin.saProducts.subtitle">
      <ContentToolbar
        right={
          <Button
            variant="primary"
            size="sm"
            type="button"
            onClick={() => setProductModal({})}
            data-testid="sa-product-add-btn"
          >
            {t("superAdmin.saProducts.addProductBtn")}
          </Button>
        }
      />
      {error && (
        <div className="error-message" role="alert" data-testid="sa-products-error">
          {error}
        </div>
      )}
      {success && (
        <div className="success-message" role="status" data-testid="success-message">
          {success}
        </div>
      )}
      {fetching && data === null ? (
        <LoadingBlock />
      ) : (
        <DataTable<SaProduct>
          columns={productColumns}
          data={products}
          rowKey={(row) => String(row.id)}
          rowTestId={(row) => `sa-product-row-${row.id}`}
          onRowClick={(row) => setDrawerProductId(row.id)}
          emptyState={<EmptyState title={t("superAdmin.saProducts.noData")} size="compact" />}
        />
      )}
      <Drawer
        open={drawerProduct !== null}
        onClose={() => setDrawerProductId(null)}
        title={drawerProduct?.name ?? ""}
      >
        {drawerProduct && (
          <Stack gap="4">
            <dl data-testid="sa-product-detail">
              <dt>{t("superAdmin.saProducts.colCode")}</dt>
              <dd>{drawerProduct.code}</dd>
              <dt>{t("superAdmin.saProducts.colSeller")}</dt>
              <dd>{drawerProduct.seller_tenant_name}</dd>
              <dt>{t("superAdmin.saProducts.colPaymentDays")}</dt>
              <dd>{t("superAdmin.saProducts.paymentDaysValue", { days: drawerProduct.default_payment_days })}</dd>
              <dt>{t("superAdmin.saProducts.colStatus")}</dt>
              <dd>{statusBadge(drawerProduct.is_active)}</dd>
            </dl>
            <Stack direction="row" gap="2">
              <Button
                variant="secondary"
                size="sm"
                type="button"
                onClick={() => setProductModal({ product: drawerProduct })}
                data-testid="sa-product-edit-btn"
              >
                {t("superAdmin.saProducts.editProductBtn")}
              </Button>
              <Button
                variant="primary"
                size="sm"
                type="button"
                onClick={() => setPlanModal({ productId: drawerProduct.id })}
                data-testid="sa-plan-add-btn"
              >
                {t("superAdmin.saProducts.addPlanBtn")}
              </Button>
            </Stack>
            <DataTable<SaPlan>
              columns={planColumns(drawerProduct.id)}
              data={drawerProduct.plans}
              rowKey={(row) => String(row.id)}
              rowTestId={(row) => `sa-plan-row-${row.id}`}
              emptyState={<EmptyState title={t("superAdmin.saProducts.noPlans")} size="compact" />}
            />
          </Stack>
        )}
      </Drawer>
      {productModal && (
        <SaProductModal
          product={productModal.product}
          sellers={data?.sellers ?? []}
          onClose={() => setProductModal(null)}
          onSaved={handleSaved}
        />
      )}
      {planModal && (
        <SaPlanModal
          productId={planModal.productId}
          plan={planModal.plan}
          onClose={() => setPlanModal(null)}
          onSaved={handleSaved}
        />
      )}
    </PageLayout>
  );
}
