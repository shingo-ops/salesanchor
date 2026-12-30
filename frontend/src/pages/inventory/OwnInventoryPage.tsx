/**
 * /management-center/own-inventory — 自社在庫（A在庫）の管理（ADR SA-04/05）。
 *
 * テナント専用の own_inventory の一覧・新規登録・編集・削除・2段階引当（引当/解除/発送確定）・CSV 書き出し。
 * B在庫（public.inventory の仕入元オファー）とは完全分離。
 */
import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { saveBlob } from "../../lib/saveBlob";
import type { components } from "../../api/generated/schema";
import { usePermissions } from "../../hooks/usePermissions";
import { useRecordDrawer } from "../../hooks/useRecordDrawer";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import { HeaderButton } from "../../components/HeaderButton";
import { Modal } from "../../components/Modal";
import { Drawer } from "../../components/Drawer";
import ConfirmModal from "../../components/ConfirmModal";
import { AsyncCombobox, type AsyncComboboxOption } from "../../components/AsyncCombobox";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Button } from "../../components/Button";
import { TextField } from "../../components/TextField";
import { ReadOnlyField } from "../../components/ReadOnlyField";
import { LoadingBlock, Spinner } from "../../components/loading";
import {
  OwnInventoryFormFields,
  type OwnInventoryFormErrors,
  type OwnInventoryFormState,
  type OwnInventoryUnitOption,
} from "./OwnInventoryFormFields";

type OwnInventoryRow = components["schemas"]["OwnInventoryResponse"];
type Product = components["schemas"]["ProductResponse"];

type ActionKind = "reserve" | "release" | "ship";

const ACTIONS: ActionKind[] = ["reserve", "release", "ship"];
const PER_PAGE = 20;
const INT_MAX = 2147483647;
const PRICE_MAX = 9999999999999.99;
/** 書いた後に取り直す写しの頭（ADR-1054） */
const OWN_INVENTORY_HEAD = ["own-inventory"] as const;

const emptyForm: OwnInventoryFormState = {
  physical_qty: "0",
  unit_price: "",
  condition: "",
  unit: "",
  bundle_size: "",
  status: "active",
  note_ja: "",
  note_en: "",
};

/** "1200.00" → "1200"、"12.50" → "12.5" */
const trimPrice = (value: string | null): string =>
  value === null ? "" : value.includes(".") ? value.replace(/\.?0+$/, "") : value;

const toForm = (row: OwnInventoryRow): OwnInventoryFormState => ({
  physical_qty: String(row.physical_qty),
  unit_price: trimPrice(row.unit_price),
  condition: row.condition ?? "",
  unit: row.unit ?? "",
  bundle_size: row.bundle_size == null ? "" : String(row.bundle_size),
  status: row.status,
  note_ja: row.note_ja ?? "",
  note_en: row.note_en ?? "",
});

/** 画面の入力を受け口の型にする */
const toPayload = (form: OwnInventoryFormState) => ({
  physical_qty: Number(form.physical_qty.trim()),
  unit_price: form.unit_price.trim() === "" ? null : form.unit_price.trim(),
  condition: form.condition,
  unit: form.unit === "" ? null : form.unit,
  bundle_size: form.bundle_size.trim() === "" ? null : Number(form.bundle_size.trim()),
  status: form.status,
  note_ja: form.note_ja === "" ? null : form.note_ja,
  note_en: form.note_en === "" ? null : form.note_en,
});

export default function OwnInventoryPage() {
  const { t, i18n } = useTranslation();
  const { hasPermission } = usePermissions();
  const navigate = useNavigate();
  const invalidate = useInvalidateApi();

  const canView = hasPermission("products.view");
  const canCreate = hasPermission("products.create");
  const canUpdate = hasPermission("products.update");
  const canDelete = hasPermission("products.delete");

  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const params = new URLSearchParams({ page: String(page), per_page: String(PER_PAGE) });
  if (search) params.set("search", search);
  const itemsQ = useApiQuery<OwnInventoryRow[]>(`/own-inventory?${params.toString()}`, { keepPrevious: true });
  const items = itemsQ.data ?? [];
  const unitsQ = useApiQuery<OwnInventoryUnitOption[]>("/own-inventory/unit-options");
  const unitLabel = (unit: string | null): string =>
    unit ? (unitsQ.data?.find((u) => u.value === unit)?.label ?? unit) : "-";
  const load = () => { void invalidate(OWN_INVENTORY_HEAD); };

  const [error, setError] = useState("");
  const shownError = error || (itemsQ.error
    ? (itemsQ.error instanceof Error ? itemsQ.error.message : t("ownInventory.loadError"))
    : "");

  /* 二重押しで2件送らないための錠と、ボタンの丸 */
  const lock = useRef(false);
  const exportLock = useRef(false);
  const [busy, setBusy] = useState(false);

  async function runLocked(work: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      await work();
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  const messageOf = (e: unknown, fallbackKey: string) => (e instanceof Error ? e.message : t(fallbackKey));

  const productName = (row: OwnInventoryRow): string => {
    const english = i18n?.language?.startsWith("en") ? row.product_name_en : null;
    return english || row.product_name_ja || row.product_code || String(row.product_id);
  };

  const availableQty = (row: OwnInventoryRow): number =>
    row.available_qty ?? row.physical_qty - row.reserved_qty;

  /** 取り置きの内訳（サーバーの値をそのまま出す。画面で引き算しない） */
  const breakdown = (row: OwnInventoryRow): string =>
    t("ownInventory.reservedBreakdownValue", { order: row.order_reserved_qty, manual: row.manual_reserved_qty });

  /** 手での分が無ければ「取り置き解除」は出さない（注文の分は受注管理で動かす） */
  const actionsOf = (row: OwnInventoryRow): ActionKind[] =>
    row.manual_reserved_qty === 0 ? ACTIONS.filter((kind) => kind !== "release") : ACTIONS;

  /** 手で戻せる数・手で出せる数の上限（超える時は理由の文） */
  const overLimit = (kind: ActionKind, row: OwnInventoryRow, qty: number): string => {
    if (kind === "release" && qty > row.manual_reserved_qty) {
      return t("ownInventory.releaseLimit", { count: row.manual_reserved_qty });
    }
    const shippable = row.physical_qty - (row.order_reserved_qty ?? 0);
    return kind === "ship" && qty > shippable ? t("ownInventory.shipLimit", { count: shippable }) : "";
  };

  function validate(form: OwnInventoryFormState, changed?: (field: keyof OwnInventoryFormState) => boolean) {
    const errors: OwnInventoryFormErrors = {};
    const check = changed ?? (() => true);
    const qty = form.physical_qty.trim();
    if (check("physical_qty") && (!/^\d+$/.test(qty) || Number(qty) > INT_MAX)) {
      errors.physical_qty = t("ownInventory.invalidPhysicalQty");
    }
    const price = form.unit_price.trim();
    if (check("unit_price") && price !== "" && (!/^\d+(\.\d{1,2})?$/.test(price) || Number(price) > PRICE_MAX)) {
      errors.unit_price = t("ownInventory.invalidPrice");
    }
    if (check("condition") && !form.condition) errors.condition = t("ownInventory.conditionRequired");
    const bundle = form.bundle_size.trim();
    if (check("bundle_size") && bundle !== "" && (!/^\d+$/.test(bundle) || Number(bundle) < 2 || Number(bundle) > INT_MAX)) {
      errors.bundle_size = t("ownInventory.invalidBundleSize");
    }
    return errors;
  }

  /* ── 新規登録（Modal） ── */
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState<OwnInventoryFormState>(emptyForm);
  const [createErrors, setCreateErrors] = useState<OwnInventoryFormErrors>({});
  const [createError, setCreateError] = useState("");
  const [product, setProduct] = useState<AsyncComboboxOption | null>(null);
  const [productError, setProductError] = useState("");

  const openCreate = () => {
    setCreateForm(emptyForm);
    setCreateErrors({});
    setCreateError("");
    setProduct(null);
    setProductError("");
    setShowCreate(true);
  };

  const loadProducts = async (query: string): Promise<AsyncComboboxOption[]> => {
    const rows = await api.get<Product[]>(`/products?search=${encodeURIComponent(query)}&per_page=20`);
    return rows.map((p) => {
      const name = (i18n?.language?.startsWith("en") ? p.name_en : null) || p.name_ja;
      return { value: String(p.id), label: p.product_code ? `${name} (${p.product_code})` : name };
    });
  };

  const handleCreateSubmit = (e: FormEvent) => {
    e.preventDefault();
    const errors = validate(createForm);
    setCreateErrors(errors);
    setProductError(product ? "" : t("ownInventory.productRequired"));
    if (!product || Object.keys(errors).length > 0) return;
    void runLocked(async () => {
      setCreateError("");
      try {
        await api.post("/own-inventory", { product_id: Number(product.value), ...toPayload(createForm) });
        setShowCreate(false);
        load();
      } catch (err) {
        setCreateError(messageOf(err, "common.saveError"));
      }
    });
  };

  /* ── 編集（Drawer） ── */
  const { drawerOpen, editId, editForm, baseForm, setEditForm, handleRowClick, closeDrawer } =
    useRecordDrawer<OwnInventoryRow, OwnInventoryFormState>({ toForm, emptyForm });
  const [selected, setSelected] = useState<OwnInventoryRow | null>(null);
  const [editErrors, setEditErrors] = useState<OwnInventoryFormErrors>({});
  const [editError, setEditError] = useState("");
  const [pendingAction, setPendingAction] = useState<ActionKind | null>(null);
  const [qtyInput, setQtyInput] = useState("1");
  const [actionError, setActionError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  /* 引当・解除・発送は成功すると引き出しを閉じるので、保存前の編集があるうちは押させない */
  const hasUnsavedEdit = (Object.keys(baseForm) as (keyof OwnInventoryFormState)[]).some(
    (field) => editForm[field] !== baseForm[field],
  );

  const openRow = (row: OwnInventoryRow) => {
    setSelected(row);
    setEditErrors({});
    setEditError("");
    handleRowClick(row);
  };

  const closeEdit = () => {
    setPendingAction(null);
    setDeleting(false);
    setSelected(null);
    closeDrawer();
  };

  const handleEditSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!editId || !canUpdate) return;
    const changed = (field: keyof OwnInventoryFormState) => editForm[field] !== baseForm[field];
    const errors = validate(editForm, changed);
    setEditErrors(errors);
    if (Object.keys(errors).length > 0) return;
    const all = toPayload(editForm);
    const payload = Object.fromEntries(
      (Object.keys(all) as (keyof typeof all)[]).filter(changed).map((key) => [key, all[key]]),
    );
    if (Object.keys(payload).length === 0) return;
    /* 在庫数を直すときは開いた時の数も送る（その間に発送があればサーバーが断る） */
    const body = changed("physical_qty")
      ? { ...payload, expected_physical_qty: Number(baseForm.physical_qty) }
      : payload;
    void runLocked(async () => {
      setEditError("");
      try {
        await api.patch(`/own-inventory/${editId}`, body);
        closeEdit();
        load();
      } catch (err) {
        setEditError(messageOf(err, "common.saveError"));
        load();
      }
    });
  };

  const openAction = (kind: ActionKind) => {
    setQtyInput("1");
    setActionError("");
    setPendingAction(kind);
  };

  const confirmAction = () => {
    if (!editId || !pendingAction) return;
    const qty = Number(qtyInput.trim());
    if (!/^\d+$/.test(qtyInput.trim()) || qty < 1 || qty > INT_MAX) {
      setActionError(t("ownInventory.invalidQty"));
      return;
    }
    const over = selected ? overLimit(pendingAction, selected, qty) : "";
    if (over) {
      setActionError(over);
      return;
    }
    void runLocked(async () => {
      try {
        await api.post(`/own-inventory/${editId}/${pendingAction}`, { qty });
        closeEdit();
        load();
      } catch (err) {
        setActionError(messageOf(err, "ownInventory.actionError"));
      }
    });
  };

  const confirmDelete = () => {
    if (!editId) return;
    void runLocked(async () => {
      setDeleteError("");
      try {
        await api.delete(`/own-inventory/${editId}`);
        closeEdit();
        load();
      } catch (err) {
        setDeleteError(messageOf(err, "common.deleteError"));
      }
    });
  };

  async function handleExport() {
    if (exportLock.current) return;
    exportLock.current = true;
    setError("");
    try {
      const blob = await api.getBlob("/own-inventory/export");
      saveBlob(blob, `own_inventory_${new Date().toISOString().slice(0, 10)}.csv`);
    } catch (e) {
      setError(messageOf(e, "common.fetchError"));
    } finally {
      exportLock.current = false;
    }
  }

  const columns: DataTableColumn<OwnInventoryRow>[] = [
    {
      key: "product",
      header: t("ownInventory.col.product"),
      renderCell: (row) => (
        <>
          <div>{productName(row)}</div>
          {row.product_code && <div className="mono">{row.product_code}</div>}
        </>
      ),
    },
    { key: "condition", header: t("ownInventory.col.condition"), renderCell: (row) => row.condition ?? "-" },
    { key: "unit", header: t("ownInventory.col.unit"), renderCell: (row) => unitLabel(row.unit) },
    {
      key: "bundle_size",
      header: t("ownInventory.col.bundleSize"),
      align: "right",
      renderCell: (row) => row.bundle_size ?? "-",
    },
    { key: "physical_qty", header: t("ownInventory.physicalQty"), align: "right", renderCell: (row) => row.physical_qty },
    {
      key: "reserved_qty",
      header: t("ownInventory.reservedQty"),
      align: "right",
      renderCell: (row) => (
        <>
          <div>{row.reserved_qty}</div>
          {row.reserved_qty > 0 && <div>{breakdown(row)}</div>}
        </>
      ),
    },
    { key: "available_qty", header: t("ownInventory.availableQty"), align: "right", renderCell: (row) => availableQty(row) },
    {
      key: "unit_price",
      header: t("ownInventory.col.unitPriceCost"),
      align: "right",
      renderCell: (row) => (row.unit_price != null ? Number(row.unit_price).toLocaleString() : "-"),
    },
    {
      key: "status",
      header: t("ownInventory.col.status"),
      renderCell: (row) => (
        <span className={`status-badge status-${row.status}`}>
          {t(`ownInventory.status.${row.status}`, { defaultValue: row.status })}
        </span>
      ),
    },
  ];

  return (
    <PageLayout
      navKey="nav.ownInventory"
      subtitleKey="ownInventory.subtitle"
      headerLeft={itemsQ.isFetching && !itemsQ.isPending ? <Spinner size="sm" /> : undefined}
      headerAction={
        <>
          {canView && (
            <HeaderButton variant="secondary" onClick={() => void handleExport()} data-testid="own-inventory-export">
              {t("ownInventoryCsv.exportButton")}
            </HeaderButton>
          )}
          {canCreate && canUpdate && (
            <HeaderButton
              variant="secondary"
              onClick={() => navigate("/management-center/own-inventory/import")}
              data-testid="own-inventory-import"
            >
              {t("ownInventoryCsv.importButton")}
            </HeaderButton>
          )}
          {canCreate && (
            <HeaderButton variant="primary" onClick={openCreate} data-testid="own-inventory-new">
              {t("ownInventory.create")}
            </HeaderButton>
          )}
        </>
      }
    >
      {shownError && <div className="error-message" role="alert">{shownError}</div>}

      <ContentToolbar
        left={
          <form
            className="search-bar"
            onSubmit={(e) => {
              e.preventDefault();
              setPage(1);
              setSearch(searchInput.trim());
            }}
          >
            <TextField
              type="text"
              className="field-w-md"
              maxLength={100}
              placeholder={t("common.search")}
              aria-label={t("common.search")}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
            <Button type="submit" variant="secondary" size="md">{t("common.search")}</Button>
          </form>
        }
      />

      {itemsQ.isPending ? (
        <LoadingBlock />
      ) : (
        <DataTable<OwnInventoryRow>
          columns={columns}
          data={items}
          rowKey={(r) => String(r.id)}
          onRowClick={canUpdate || canDelete ? openRow : undefined}
          emptyState={<span>{t("ownInventory.noResults")}</span>}
          page={page}
          onPageChange={setPage}
          hasNextPage={items.length === PER_PAGE && !itemsQ.isPlaceholderData}
          prevPageLabel={t("common.prevPage")}
          nextPageLabel={t("common.nextPage")}
        />
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title={t("ownInventory.createTitle")} size="md">
        <form onSubmit={handleCreateSubmit} noValidate>
          {createError && <div className="error-message" role="alert">{createError}</div>}
          <div className="form-group">
            <label htmlFor="own-inventory-product">{t("ownInventory.col.product")}</label>
            <AsyncCombobox
              id="own-inventory-product"
              ariaLabel={t("ownInventory.col.product")}
              value={product?.label ?? ""}
              placeholder={t("ownInventory.productPlaceholder")}
              loadOptions={loadProducts}
              onSelect={(option) => { setProduct(option); setProductError(""); }}
              onQueryChange={(text) => { if (text.trim() !== "") setProduct(null); }}
              noResultsText={t("ownInventory.productNoResults")}
              loadingText={t("common.loading")}
              errorText={t("ownInventory.productLoadError")}
            />
            {productError && (
              <p className="comp-field__hint comp-field__hint--error" role="alert">{productError}</p>
            )}
          </div>
          <OwnInventoryFormFields
            idPrefix="own-inventory-create"
            form={createForm}
            errors={createErrors}
            onChange={(field, value) => setCreateForm((prev) => ({ ...prev, [field]: value }))}
          />
          <div className="form-actions">
            <Button variant="secondary" size="md" type="button" onClick={() => setShowCreate(false)}>
              {t("common.cancel")}
            </Button>
            <Button variant="primary" size="md" type="submit" loading={busy}>{t("common.register")}</Button>
          </div>
        </form>
      </Modal>

      <Drawer
        open={drawerOpen}
        onClose={closeEdit}
        /* 確認の窓が開いている間の Escape は、窓だけを閉じる */
        onEscape={() => { if (!pendingAction && !deleting) closeEdit(); }}
        title={t("ownInventory.editTitle")}
      >
        {selected && (
          <form onSubmit={handleEditSubmit} noValidate>
            {editError && <div className="error-message" role="alert">{editError}</div>}
            <ReadOnlyField
              label={t("ownInventory.col.product")}
              value={selected.product_code ? `${productName(selected)} (${selected.product_code})` : productName(selected)}
            />
            <ReadOnlyField label={t("ownInventory.reservedQty")} value={selected.reserved_qty} />
            <ReadOnlyField label={t("ownInventory.reservedBreakdown")} value={breakdown(selected)} />
            <ReadOnlyField label={t("ownInventory.availableQty")} value={availableQty(selected)} />
            <OwnInventoryFormFields
              idPrefix="own-inventory-edit"
              form={editForm}
              errors={editErrors}
              savedCondition={selected.condition ?? undefined}
              savedUnit={selected.unit ?? undefined}
              disabled={!canUpdate}
              onChange={(field, value) => setEditForm((prev) => ({ ...prev, [field]: value }))}
            />
            <div className="form-actions">
              <Button variant="secondary" size="md" type="button" onClick={closeEdit}>{t("common.cancel")}</Button>
              {canUpdate && (
                <Button variant="primary" size="md" type="submit" loading={busy}>{t("common.update")}</Button>
              )}
            </div>
            {canUpdate && selected.manual_reserved_qty === 0 && (
              <p className="comp-field__hint">{t("ownInventory.orderReservedHint")}</p>
            )}
            {canUpdate && hasUnsavedEdit && (
              <p className="comp-field__hint">{t("ownInventory.saveBeforeAction")}</p>
            )}
            <div className="form-actions">
              {canUpdate && actionsOf(selected).map((kind) => (
                <Button
                  key={kind}
                  variant="secondary"
                  size="sm"
                  type="button"
                  disabled={hasUnsavedEdit}
                  onClick={() => openAction(kind)}
                >
                  {t(`ownInventory.${kind}`)}
                </Button>
              ))}
              {canDelete && (
                <Button
                  variant="danger"
                  size="sm"
                  type="button"
                  onClick={() => { setDeleteError(""); setDeleting(true); }}
                >
                  {t("common.delete")}
                </Button>
              )}
            </div>
          </form>
        )}
      </Drawer>

      {pendingAction && selected && (
        <ConfirmModal
          open
          title={t(`ownInventory.${pendingAction}`)}
          message={
            <div>
              <p>
                {t("ownInventory.confirmMessage", {
                  action: t(`ownInventory.${pendingAction}`),
                  product: productName(selected),
                })}
              </p>
              <TextField
                type="number"
                min={1}
                label={t("ownInventory.qty")}
                value={qtyInput}
                error={actionError || undefined}
                onChange={(e) => {
                  setQtyInput(e.target.value);
                  setActionError("");
                }}
              />
            </div>
          }
          confirmLabel={t(`ownInventory.${pendingAction}`)}
          danger={pendingAction === "ship"}
          confirmLoading={busy}
          onConfirm={confirmAction}
          onCancel={() => setPendingAction(null)}
        />
      )}

      {deleting && selected && (
        <ConfirmModal
          open
          danger
          title={t("ownInventory.deleteTitle")}
          message={
            <div>
              <p>{t("ownInventory.deleteMessage", { product: productName(selected) })}</p>
              {deleteError && <p className="modal-error" role="alert">{deleteError}</p>}
            </div>
          }
          confirmLabel={t("common.delete")}
          confirmLoading={busy}
          onConfirm={confirmDelete}
          onCancel={() => setDeleting(false)}
        />
      )}
    </PageLayout>
  );
}
