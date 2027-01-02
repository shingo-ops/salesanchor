/**
 * 受注管理ページ（ADR-021）。
 *
 * このファイルはオーケストレーターのみ。ロジックは useOrdersState、
 * UI は OrdersFilterBar / OrdersFormModal / OrdersTable に分割済み。
 * 注文は請求書の発行で自動で並ぶ（手での新規登録と削除は無い）。
 */

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import ShippingDetailPanel from "../../components/ShippingDetailPanel";
import PurchaseDetailPanel from "../../components/PurchaseDetailPanel";
import { useOrdersState } from "./useOrdersState";
import { OrdersFilterBar } from "./OrdersFilterBar";
import { OrdersFormModal } from "./OrdersFormModal";
import { OrdersTable } from "./OrdersTable";
import { OrderActionModal, type OrderAction } from "./OrderActionModals";
import { OrderSourcingModal } from "./OrderSourcingModal";
import { OrderReturnsModal } from "./OrderReturnsModal";
import { STATUSES, type OrderListItem } from "./orders.types";
import { LoadingBlock, Spinner } from "../../components/loading";

export default function OrdersPage() {
  const { t } = useTranslation();
  const state = useOrdersState();
  const {
    orders, groupCounts,
    statusFilter, setStatusFilter,
    searchInput, setSearchInput,
    sortBy, setSortBy,
    sortOrder, toggleSortOrder,
    editTarget, closeEdit,
    form, setForm,
    error, loading, refetching,
    shippingTarget, setShippingTarget,
    purchaseTarget, setPurchaseTarget,
    STATUS_LABELS, SORT_OPTIONS,
    loadOrders,
    handleSubmit, handleEdit,
  } = state;
  const [sourcingTarget, setSourcingTarget] = useState<OrderListItem | null>(null);
  const [returnsTarget, setReturnsTarget] = useState<OrderListItem | null>(null);
  const [action, setAction] = useState<OrderAction | null>(null);

  return (
    <PageLayout navKey="nav.orders" subtitleKey="orders.subtitle" headerLeft={refetching ? <Spinner size="sm" /> : undefined} noScroll>
      <div className="hub-shell">
        {/* 左サブナビ: ステータスフィルタ */}
        <nav className="hub-subnav" aria-label={t("orders.title")}>
          <button
            type="button"
            className={`hub-subnav-item${statusFilter === "" ? " active" : ""}`}
            onClick={() => setStatusFilter("")}
            aria-pressed={statusFilter === ""}
            data-testid="subnav-all"
          >
            {t("common.all")} ({groupCounts?.total ?? 0})
          </button>
          {STATUSES.map((s) => (
            <button
              type="button"
              key={s}
              className={`hub-subnav-item${statusFilter === s ? " active" : ""}`}
              onClick={() => setStatusFilter(statusFilter === s ? "" : s)}
              aria-pressed={statusFilter === s}
              data-testid={`subnav-${s}`}
            >
              {STATUS_LABELS[s]} ({groupCounts?.counts[s] ?? 0})
            </button>
          ))}
        </nav>

        {/* 右コンテンツエリア */}
        <div className="hub-content" style={{ overflowY: "auto", padding: "var(--space-4)" }}>
          <ContentToolbar
            left={
              <OrdersFilterBar
                searchInput={searchInput}
                setSearchInput={setSearchInput}
                sortBy={sortBy}
                setSortBy={setSortBy}
                sortOrder={sortOrder}
                toggleSortOrder={toggleSortOrder}
                STATUS_LABELS={STATUS_LABELS}
                SORT_OPTIONS={SORT_OPTIONS}
              />
            }
          />

          {error && <div className="error-message">{error}</div>}

          {loading ? (
            <LoadingBlock />
          ) : (
            <OrdersTable
              orders={orders}
              actions={{
                openShipping: setShippingTarget,
                openPurchase: setPurchaseTarget,
                openSourcing: setSourcingTarget,
                openReturns: setReturnsTarget,
                openAction: (kind, o) =>
                  setAction({
                    kind,
                    orderId: o.id,
                    orderNumber: o.order_number,
                    status: o.status,
                  }),
              }}
              STATUS_LABELS={STATUS_LABELS}
              handleEdit={handleEdit}
            />
          )}
        </div>
      </div>

      <OrdersFormModal
        open={editTarget !== null}
        orderNumber={editTarget?.order_number ?? ""}
        form={form}
        setForm={setForm}
        onClose={closeEdit}
        handleSubmit={handleSubmit}
      />

      {sourcingTarget && (
        <OrderSourcingModal
          orderId={sourcingTarget.id}
          orderNumber={sourcingTarget.order_number}
          onClose={() => setSourcingTarget(null)}
        />
      )}

      {returnsTarget && (
        <OrderReturnsModal
          orderId={returnsTarget.id}
          orderNumber={returnsTarget.order_number}
          onClose={() => setReturnsTarget(null)}
        />
      )}

      {action && <OrderActionModal action={action} onClose={() => setAction(null)} />}

      {shippingTarget && (
        <ShippingDetailPanel
          orderId={shippingTarget.id}
          orderNumber={shippingTarget.order_number}
          onClose={() => setShippingTarget(null)}
          onSaved={loadOrders}
        />
      )}

      {purchaseTarget && (
        <PurchaseDetailPanel
          orderId={purchaseTarget.id}
          orderNumber={purchaseTarget.order_number}
          fromInvoice={Boolean(purchaseTarget.reservation_timing)}
          onClose={() => setPurchaseTarget(null)}
          onSaved={loadOrders}
        />
      )}
    </PageLayout>
  );
}
