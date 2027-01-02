/**
 * 仕入れ中ページ（invoice-order-link 便2-UI・D5・D6・D12・D60）。
 * 商品ごとに仕入元・数量・払いを決めて保存し、見込み利益を見て、仕入れを確定する。
 * 仕入元名と払いは画面に出すだけで、URL・記録・ブラウザーの保存場所には入れない。
 */
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { AsyncCombobox } from "../../components/AsyncCombobox";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { LoadingBlock } from "../../components/loading";
import { Modal } from "../../components/Modal";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextField } from "../../components/TextField";
import { usePermissions } from "../../hooks/usePermissions";
import { candidateNumbers, candidateSummary, sourceName, stockText } from "../quote-create/LineItemSources";
import { isCompatible, MAX_SOURCES } from "../quote-create/lineItems";
import type { LineItem } from "../quote-create/quoteDraft";
import type { ItemCandidate } from "../quote-create/useItemCandidates";
import {
  computeTotals,
  confirmProblem,
  costInvalid,
  costValue,
  newRowQuantity,
  profitSign,
  rowsSavable,
  type AllocationItem,
  type DraftRow,
} from "./orderSourcing";
import { fmtCurrency } from "./useOrdersState";
import { useOrderSourcing, useSourceCandidates, useSupplierCatalog } from "./useOrderSourcing";
import "./OrderSourcingModal.css";

const yen = (value: number) => `¥${value.toLocaleString("ja-JP")}`;

const EDITABLE_STATUSES = ["awaiting_payment", "sourcing"];

interface Props {
  orderId: number;
  orderNumber: string;
  onClose: () => void;
}

export function OrderSourcingModal({ orderId, orderNumber, onClose }: Props) {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const canViewCost = hasPermission("orders.view_cost");
  const canDecide = hasPermission("orders.confirm_purchase");
  const sourcing = useOrderSourcing(orderId, canViewCost);
  const { data, busy } = sourcing;
  const [closing, setClosing] = useState(false);
  // 足す行の目印は、窓の中で一度も重ならない連番にする
  const keySeq = useRef(0);
  const nextKey = () => `new-${++keySeq.current}`;

  const editable = data !== null && canDecide && EDITABLE_STATUSES.includes(data.status);
  const items = data?.items ?? [];
  const problems = new Map(
    items.map((item) => [item.order_item_id, confirmProblem(item, sourcing.rowsOf(item), canViewCost)]),
  );
  const savable = items.every((item) => !sourcing.isDirty(item) || rowsSavable(sourcing.rowsOf(item)));
  const showConfirm = editable && data?.status === "sourcing";
  const confirmable = items.length > 0 && !sourcing.hasDrafts && items.every((item) => problems.get(item.order_item_id) === null);
  // 仕入れ送料（円）。直していなければ今の値。空の間は確定できない
  const [shippingDraft, setShippingDraft] = useState<string | null>(null);
  const current = data?.purchase_shipping ?? null;
  const shipping = shippingDraft ?? (current === null ? "" : String(Math.floor(Number(current))));
  const shippingValue = costValue(shipping);

  const requestClose = () => {
    // 送っている間は閉じない
    if (busy) return;
    if (editable && sourcing.hasDrafts) setClosing(true);
    else onClose();
  };

  const footer = closing ? (
    <>
      <span role="alert">{t("orders.sourcing.unsavedClose")}</span>
      <Button type="button" variant="secondary" onClick={() => setClosing(false)}>{t("orders.sourcing.keepEditing")}</Button>
      <Button type="button" variant="danger" disabled={busy} onClick={onClose} data-testid="sourcing-discard">{t("orders.sourcing.discard")}</Button>
    </>
  ) : (
    <>
      <Button type="button" variant="secondary" disabled={busy} onClick={requestClose}>{t("common.close")}</Button>
      {editable && (
        <Button
          type="button"
          variant={showConfirm ? "secondary" : "primary"}
          loading={busy}
          disabled={busy || !sourcing.hasDrafts || !savable}
          onClick={() => void sourcing.save()}
          data-testid="sourcing-save"
        >
          {t("common.save")}
        </Button>
      )}
      {showConfirm && (
        <TextField
          size="sm"
          type="number"
          min={0}
          step={1}
          inputMode="numeric"
          label={t("financial.costPurchaseShipping")}
          helperText={t("financial.costZeroHint")}
          error={costInvalid(shipping) ? t("orders.sourcing.costInteger") : undefined}
          value={shipping}
          disabled={busy}
          onChange={(e) => setShippingDraft(e.target.value)}
          data-testid="sourcing-purchase-shipping"
        />
      )}
      {showConfirm && (
        <Button
          type="button"
          variant="primary"
          disabled={busy || !confirmable || shippingValue === null}
          onClick={() => {
            if (shippingValue !== null) void sourcing.confirm(shippingValue);
          }}
          data-testid="sourcing-confirm"
        >
          {t("orders.sourcing.confirm")}
        </Button>
      )}
    </>
  );

  return (
    <Modal open onClose={requestClose} title={t("orders.sourcing.title", { number: orderNumber })} size="xl" footer={footer}>
      <Stack gap="4">
        {sourcing.warnings.length > 0 && (
          <Callout variant="warning" title={t("orders.sourcing.warningsTitle")}>
            {sourcing.warnings.map((w) => (
              <div key={w.product_name}>{t("orders.sourcing.warning", { product: w.product_name, count: w.short_qty })}</div>
            ))}
          </Callout>
        )}
        {(sourcing.error || sourcing.loadError) && (
          <div className="error-message" role="alert">{sourcing.error || sourcing.loadError}</div>
        )}
        {showConfirm && sourcing.hasDrafts && <p role="status">{t("orders.sourcing.unsaved")}</p>}
        {sourcing.loading && <LoadingBlock />}
        {items.map((item) => (
          <ItemBlock
            key={item.order_item_id}
            orderId={orderId}
            item={item}
            rows={sourcing.rowsOf(item)}
            dirty={sourcing.isDirty(item)}
            editable={editable}
            canViewCost={canViewCost}
            disabled={busy}
            error={sourcing.itemErrors[item.order_item_id] ?? ""}
            problem={showConfirm ? problems.get(item.order_item_id) ?? null : null}
            onChange={(rows) => sourcing.setRows(item.order_item_id, rows)}
            nextKey={nextKey}
          />
        ))}
        {canViewCost && items.length > 0 && <p className="order-sourcing__note">{t("orders.sourcing.profitNote")}</p>}
      </Stack>
    </Modal>
  );
}

interface ItemBlockProps {
  orderId: number;
  item: AllocationItem;
  rows: DraftRow[];
  dirty: boolean;
  editable: boolean;
  canViewCost: boolean;
  disabled: boolean;
  error: string;
  problem: ReturnType<typeof confirmProblem>;
  onChange: (rows: DraftRow[]) => void;
  nextKey: () => string;
}

type Picker = { mode: "add" } | { mode: "replace"; key: string } | { mode: "manual" } | null;

function ItemBlock({ orderId, item, rows, dirty, editable, canViewCost, disabled, error, problem, onChange, nextKey }: ItemBlockProps) {
  const { t } = useTranslation();
  const [picker, setPicker] = useState<Picker>(null);
  const totals = computeTotals(item.billed_jpy, rows);
  // 直していない商品は、サーバーの小計・見込み利益をそのまま出す
  const profit = dirty ? totals.profit : item.profit_jpy;

  const numbers = new Map<string, number>();
  for (const row of rows) if (row.kind !== "A_own") numbers.set(row.key, numbers.size + 1);
  const nameOf = (row: DraftRow) =>
    sourceName(t, { kind: row.kind, name: row.name, supplier_id: row.supplierId }, numbers.get(row.key) ?? 1);

  const update = (key: string, patch: Partial<DraftRow>) =>
    onChange(rows.map((row) => (row.key === key ? { ...row, ...patch } : row)));

  const choose = (candidate: ItemCandidate) => {
    const replaced = picker?.mode === "replace" ? rows.find((row) => row.key === picker.key) : undefined;
    const next: DraftRow = {
      key: replaced?.key ?? nextKey(),
      ref: { row_id: candidate.row_id },
      kind: candidate.source_kind,
      name: candidate.source_name,
      supplierId: candidate.supplier_id,
      ownInventoryId: candidate.own_inventory_id,
      feedRowId: candidate.source_kind === "B_feed" ? candidate.row_id : null,
      quantity: replaced?.quantity ?? newRowQuantity(item.quantity, rows, candidate.quantity),
      cost: candidate.unit_price === null ? "" : String(Math.round(Number(candidate.unit_price))),
      costTouched: false,
      subtotal: null,
      reservedQty: 0,
      shortQty: 0,
    };
    onChange(replaced ? rows.map((row) => (row.key === replaced.key ? next : row)) : [...rows, next]);
    setPicker(null);
  };

  const columns: DataTableColumn<DraftRow>[] = [
    {
      key: "source",
      header: t("orders.sourcing.source"),
      renderCell: (row) => (
        <Stack direction="row" gap="2" className="order-sourcing__source">
          <span data-testid={`sourcing-source-${row.key}`}>{nameOf(row)}</span>
          {editable && (
            <>
              <Button type="button" variant="ghost" size="sm" disabled={disabled} onClick={() => setPicker({ mode: "replace", key: row.key })}>
                {t("orders.sourcing.reselect")}
              </Button>
              <Button type="button" variant="ghost" size="sm" disabled={disabled} onClick={() => onChange(rows.filter((r) => r.key !== row.key))}>
                {t("orders.sourcing.remove")}
              </Button>
            </>
          )}
        </Stack>
      ),
    },
    ...(canViewCost
      ? [{
          key: "cost",
          header: t("orders.sourcing.unitCost"),
          renderCell: (row: DraftRow) =>
            editable ? (
              <TextField
                size="sm"
                type="number"
                min={0}
                step={1}
                inputMode="numeric"
                aria-label={t("orders.sourcing.unitCostOf", { name: nameOf(row) })}
                data-testid={`sourcing-cost-${row.key}`}
                value={row.cost}
                error={costInvalid(row.cost) ? t("orders.sourcing.costInteger") : undefined}
                disabled={disabled}
                onChange={(e) => update(row.key, { cost: e.target.value, costTouched: true })}
              />
            ) : (
              <span>{row.cost === "" ? "-" : yen(Number(row.cost))}</span>
            ),
        }]
      : []),
    {
      key: "quantity",
      header: t("orders.sourcing.quantity"),
      renderCell: (row) =>
        editable ? (
          <TextField
            size="sm"
            type="number"
            min={1}
            step={1}
            inputMode="numeric"
            aria-label={t("orders.sourcing.quantityOf", { name: nameOf(row) })}
            data-testid={`sourcing-qty-${row.key}`}
            value={row.quantity === 0 ? "" : row.quantity}
            disabled={disabled}
            onChange={(e) => {
              const value = Math.floor(Number(e.target.value));
              update(row.key, { quantity: value > 0 ? value : 0 });
            }}
          />
        ) : (
          <span>{row.quantity}</span>
        ),
    },
    ...(canViewCost
      ? [{
          key: "subtotal",
          header: t("orders.sourcing.subtotal"),
          renderCell: (row: DraftRow) => {
            const value = dirty ? totals.subtotals[rows.findIndex((r) => r.key === row.key)] ?? null : row.subtotal;
            return <span data-testid={`sourcing-subtotal-${row.key}`}>{value === null ? "-" : yen(value)}</span>;
          },
        }]
      : []),
    {
      key: "reserved",
      header: t("orders.sourcing.reserved"),
      renderCell: (row) =>
        row.kind !== "A_own" ? null : (
          <Stack direction="row" gap="2">
            <span>{row.reservedQty}</span>
            {row.shortQty >= 1 && <Badge variant="danger">{t("orders.sourcing.short", { count: row.shortQty })}</Badge>}
          </Stack>
        ),
    },
  ];

  return (
    <section className="order-sourcing__item" data-testid={`sourcing-item-${item.order_item_id}`} aria-label={item.product_name}>
      <h3 className="order-sourcing__heading">
        <span>{item.product_name}</span>
        {item.condition && <Badge>{item.condition}</Badge>}
        {item.unit && <span className="order-sourcing__unit">{item.unit}</span>}
      </h3>
      <dl className="order-sourcing__billing">
        <div>
          <dt>{t("orders.sourcing.unitPrice")}</dt>
          <dd>
            {fmtCurrency(Number(item.unit_price), item.currency)}
            {item.currency !== "JPY" && item.exchange_rate !== null && (
              <span className="order-sourcing__note">
                {" "}{t("orders.sourcing.rate", { currency: item.currency, rate: Number(item.exchange_rate) })}
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt>{t("orders.sourcing.billedQuantity")}</dt>
          <dd>{item.quantity}</dd>
        </div>
        <div>
          <dt>{t("orders.sourcing.billedJpy")}</dt>
          <dd data-testid="sourcing-billed">{item.billed_jpy === null ? t("orders.sourcing.cannotCalculate") : yen(item.billed_jpy)}</dd>
        </div>
        {canViewCost && (
          <div>
            <dt>{t("orders.sourcing.profit")}</dt>
            <dd data-testid="sourcing-profit">
              <Profit billed={item.billed_jpy} profit={profit} rows={rows} />
            </dd>
          </div>
        )}
      </dl>

      <DataTable<DraftRow>
        columns={columns}
        data={rows}
        rowKey={(row) => row.key}
        mobileCards
        emptyState={<span>{t("orders.sourcing.noSources")}</span>}
      />

      {editable && (
        <Stack direction="row" gap="2" className="order-sourcing__actions">
          <Button type="button" variant="outline" size="sm" disabled={disabled || rows.length >= MAX_SOURCES} onClick={() => setPicker({ mode: "add" })}>
            {t("orders.sourcing.add")}
          </Button>
          <Button type="button" variant="ghost" size="sm" disabled={disabled || rows.length >= MAX_SOURCES} onClick={() => setPicker({ mode: "manual" })}>
            {t("orders.sourcing.addManual")}
          </Button>
        </Stack>
      )}
      {editable && picker !== null && picker.mode !== "manual" && (
        <CandidatePicker
          orderId={orderId}
          item={item}
          rows={rows}
          canViewCost={canViewCost}
          onChoose={choose}
          onCancel={() => setPicker(null)}
        />
      )}
      {editable && picker?.mode === "manual" && (
        <ManualSource
          itemId={item.order_item_id}
          canViewCost={canViewCost}
          onCancel={() => setPicker(null)}
          onAdd={(manual, cost) => {
            onChange([
              ...rows,
              {
                key: nextKey(),
                ref: { manual: manual.supplierId === null ? { source_name: manual.name } : { supplier_id: manual.supplierId } },
                kind: "C_manual",
                name: manual.name,
                supplierId: manual.supplierId,
                ownInventoryId: null,
                feedRowId: null,
                quantity: newRowQuantity(item.quantity, rows, null),
                cost,
                costTouched: cost !== "",
                subtotal: null,
                reservedQty: 0,
                shortQty: 0,
              },
            ]);
            setPicker(null);
          }}
        />
      )}

      {problem && (
        <ul className="order-sourcing__problems" data-testid="sourcing-problems">
          {problem.shortage > 0 && <li>{t("orders.sourcing.problemShort", { product: item.product_name, count: problem.shortage })}</li>}
          {problem.shortage < 0 && <li>{t("orders.sourcing.problemOver", { product: item.product_name, count: -problem.shortage })}</li>}
          {problem.costMissing && <li>{t("orders.sourcing.problemCost", { product: item.product_name })}</li>}
        </ul>
      )}
      {error && <div className="error-message" role="alert">{error}</div>}
    </section>
  );
}

function Profit({ billed, profit, rows }: { billed: number | null; profit: number | null; rows: DraftRow[] }) {
  const { t } = useTranslation();
  if (billed === null) return <span>{t("orders.sourcing.cannotCalculate")}</span>;
  if (profit === null) return <span>{rows.length === 0 ? "-" : t("orders.sourcing.enterCost")}</span>;
  const sign = profitSign(profit);
  return (
    <span className={`order-sourcing__profit order-sourcing__profit--${sign}`}>
      {t(`orders.sourcing.profit_${sign}`, { amount: yen(Math.abs(profit)) })}
    </span>
  );
}

interface CandidatePickerProps {
  orderId: number;
  item: AllocationItem;
  rows: DraftRow[];
  canViewCost: boolean;
  onChoose: (candidate: ItemCandidate) => void;
  onCancel: () => void;
}

function CandidatePicker({ orderId, item, rows, canViewCost, onChoose, onCancel }: CandidatePickerProps) {
  const { t } = useTranslation();
  const candidates = useSourceCandidates(orderId, item.order_item_id);
  const numbers = candidateNumbers(candidates.items);
  const target = {
    product_id: item.product_id,
    condition: item.condition,
    bundle_size: item.bundle_size,
    unit: item.unit,
  } as LineItem;

  const isUsed = (c: ItemCandidate) =>
    rows.some((row) =>
      ("row_id" in row.ref && row.ref.row_id === c.row_id) ||
      row.feedRowId === c.row_id ||
      (c.own_inventory_id !== null && row.ownInventoryId === c.own_inventory_id),
    );
  const reason = (c: ItemCandidate): string => {
    if (isUsed(c)) return t("orders.sourcing.used");
    if (isCompatible(target, c)) return "";
    if (c.condition !== item.condition) return t("orders.sourcing.otherCondition");
    if ((c.bundle_size ?? null) !== (item.bundle_size ?? null)) return t("orders.sourcing.otherBundle");
    return t("orders.sourcing.otherUnit");
  };
  const label = (c: ItemCandidate) => {
    const number = numbers.get(c.row_id) ?? 1;
    const summary = canViewCost
      ? candidateSummary(t, c, number)
      : t("orders.sourcing.candidateNoCost", {
          name: sourceName(t, { kind: c.source_kind, name: c.source_name, supplier_id: c.supplier_id }, number),
          stock: stockText(t, c),
        });
    const why = reason(c);
    return why === "" ? summary : t("orders.sourcing.blocked", { summary, reason: why });
  };

  return (
    <Stack direction="row" gap="2" className="order-sourcing__picker">
      {candidates.error && <div className="error-message" role="alert">{candidates.error}</div>}
      <Select
        size="sm"
        aria-label={t("orders.sourcing.candidates")}
        data-testid="sourcing-candidates"
        placeholder={
          candidates.loading
            ? t("common.loading")
            : candidates.items.length === 0
              ? t("orders.sourcing.noCandidates")
              : t("orders.sourcing.choose")
        }
        options={candidates.items.map((c) => ({ value: c.row_id, label: label(c), disabled: reason(c) !== "" }))}
        value=""
        onChange={(e) => {
          const chosen = candidates.items.find((c) => c.row_id === e.target.value);
          if (chosen && reason(chosen) === "") onChoose(chosen);
        }}
      />
      <Button type="button" variant="ghost" size="sm" onClick={onCancel}>{t("common.cancel")}</Button>
    </Stack>
  );
}

interface ManualSourceProps {
  itemId: number;
  canViewCost: boolean;
  onAdd: (source: { supplierId: number | null; name: string }, cost: string) => void;
  onCancel: () => void;
}

function ManualSource({ itemId, canViewCost, onAdd, onCancel }: ManualSourceProps) {
  const { t } = useTranslation();
  const loadOptions = useSupplierCatalog();
  const [source, setSource] = useState<{ supplierId: number | null; name: string }>({ supplierId: null, name: "" });
  const [cost, setCost] = useState("");

  return (
    <Stack direction="row" gap="2" className="order-sourcing__picker">
      <AsyncCombobox
        id={`sourcing-manual-${itemId}`}
        ariaLabel={t("orders.sourcing.manualName")}
        placeholder={t("orders.sourcing.manualName")}
        value={source.name}
        loadOptions={loadOptions}
        onSelect={(option) => setSource({ supplierId: Number(option.value), name: option.label })}
        onQueryChange={(text) => setSource({ supplierId: null, name: text })}
        noResultsText={t("orders.sourcing.manualNoResults")}
        loadingText={t("common.loading")}
        errorText={t("orders.sourcing.manualLoadError")}
      />
      {canViewCost && (
        <TextField
          size="sm"
          type="number"
          min={0}
          step={1}
          inputMode="numeric"
          aria-label={t("orders.sourcing.unitCost")}
          placeholder={t("orders.sourcing.unitCost")}
          data-testid="sourcing-manual-cost"
          value={cost}
          error={costInvalid(cost) ? t("orders.sourcing.costInteger") : undefined}
          onChange={(e) => setCost(e.target.value)}
        />
      )}
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={source.name.trim() === "" || costInvalid(cost)}
        onClick={() => onAdd({ supplierId: source.supplierId, name: source.name.trim() }, cost)}
        data-testid="sourcing-manual-add"
      >
        {t("common.add")}
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={onCancel}>{t("common.cancel")}</Button>
    </Stack>
  );
}
