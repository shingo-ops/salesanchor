/**
 * 返品の検品の窓（order-returns 便4a-UI・設計 docs/handoff/order-returns/design.md §3-1）。
 * 割り当てごとに結果と数を決め、試し見で在庫の増え方を確かめてから保存する。
 * 在庫の増え方と単価はサーバーの返事を出し、画面では計算しない。
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AsyncCombobox, type AsyncComboboxOption } from "../../components/AsyncCombobox";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { LoadingBlock } from "../../components/loading";
import { Modal } from "../../components/Modal";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { Textarea } from "../../components/Textarea";
import { TextField } from "../../components/TextField";
import { api } from "../../lib/api";
import { sourceName } from "../quote-create/LineItemSources";
import type { SourceKind } from "./orderSourcing";
import {
  isBundle,
  lineState,
  overLimit,
  type Disposition,
  type PreviewLine,
  type ReturnAllocation,
  type ReturnDraftLine,
  type ReturnRecord,
  type ReturnsView,
} from "./orderReturns";
import { useOrderReturns } from "./useOrderReturns";
import "./OrderReturnsModal.css";

/** 単位の「なし」（送る値は空の文字）を、未選択の欄と区別するための画面だけの値 */
const NO_UNIT = "__none__";
const NOTE_MAX = 1000;

const yen = (value: number | string) => `¥${Number(value).toLocaleString("ja-JP")}`;
const day = (value: string) => new Date(value).toLocaleDateString("ja-JP");

const DISPOSITION_KEYS: Record<Disposition, string> = {
  as_is: "orders.returns.asIs",
  changed_condition: "orders.returns.changedCondition",
  discard: "orders.returns.discard",
};

interface Product {
  id: number;
  name_ja: string;
  name_en: string | null;
  product_code: string | null;
}

interface Props {
  orderId: number;
  orderNumber: string;
  onClose: () => void;
}

export function OrderReturnsModal({ orderId, orderNumber, onClose }: Props) {
  const { t } = useTranslation();
  const returns = useOrderReturns(orderId);
  const { data, busy } = returns;
  /** 取り消しを確かめている記録の番号 */
  const [confirming, setConfirming] = useState<number | null>(null);

  const requestClose = () => {
    // 送っている間は閉じない
    if (busy) return;
    onClose();
  };

  const footer = (
    <>
      <Button type="button" variant="secondary" disabled={busy} onClick={requestClose}>
        {t("common.close")}
      </Button>
      <Button
        type="button"
        variant="primary"
        loading={busy}
        disabled={busy || !returns.canSave}
        onClick={returns.save}
        data-testid="returns-save"
      >
        {t("orders.returns.save")}
      </Button>
    </>
  );

  return (
    <Modal open onClose={requestClose} title={t("orders.returns.title")} size="lg" footer={footer}>
      <Stack gap="4" className="order-returns">
        <dl className="order-returns__facts">
          <Fact label={t("orders.orderNumber")} value={orderNumber} />
          {data?.status && <Fact label={t("common.status")} value={t(`orders.status_${data.status}`)} />}
        </dl>
        {returns.error && <div className="error-message" role="alert">{returns.error}</div>}
        {returns.done && <p role="status">{returns.done}</p>}
        {returns.loading && <LoadingBlock />}
        {returns.loadError && (
          <Stack gap="2">
            <div className="error-message" role="alert">{returns.loadError}</div>
            <div>
              <Button type="button" variant="secondary" size="sm" onClick={returns.reload}>
                {t("orders.returns.reload")}
              </Button>
            </div>
          </Stack>
        )}
        {data && (
          <>
            <section className="order-returns__section">
              <h3 className="order-returns__heading">{t("orders.returns.inspectTitle")}</h3>
              <p className="order-returns__note">{t("orders.returns.inspectNote")}</p>
              {data.allocations.map((allocation) => (
                <AllocationBlock
                  key={allocation.allocation_id}
                  orderId={orderId}
                  view={data}
                  allocation={allocation}
                  lines={returns.linesOf(allocation)}
                  disabled={busy}
                  onPatch={(lineKey, change) => returns.patch(allocation, lineKey, change)}
                  onAdd={() => returns.addLine(allocation)}
                  onRemove={(lineKey) => returns.removeLine(allocation, lineKey)}
                  confirming={confirming}
                  onConfirming={setConfirming}
                  onVoid={(returnId) => {
                    setConfirming(null);
                    returns.voidReturn(returnId);
                  }}
                />
              ))}
            </section>
            <section className="order-returns__section" data-testid="returns-preview">
              <h3 className="order-returns__heading">{t("orders.returns.previewTitle")}</h3>
              {returns.previewError && <div className="error-message" role="alert">{returns.previewError}</div>}
              {returns.preview?.map((line, index) => (
                <PreviewItem
                  key={returns.sent[index]?.key ?? index}
                  view={data}
                  line={line}
                  draft={returns.sent[index]}
                />
              ))}
            </section>
            <p className="order-returns__note">{t("orders.returns.salesNote")}</p>
          </>
        )}
      </Stack>
    </Modal>
  );
}

function Fact({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function unitName(view: ReturnsView, unit: string | null | undefined, none: string): string {
  if (!unit) return none;
  return view.unit_options.find((o) => o.value === unit)?.label ?? unit;
}

interface AllocationBlockProps {
  orderId: number;
  view: ReturnsView;
  allocation: ReturnAllocation;
  lines: ReturnDraftLine[];
  disabled: boolean;
  onPatch: (lineKey: string, change: Partial<ReturnDraftLine>) => void;
  onAdd: () => void;
  onRemove: (lineKey: string) => void;
  confirming: number | null;
  onConfirming: (returnId: number | null) => void;
  onVoid: (returnId: number) => void;
}

function AllocationBlock({
  orderId, view, allocation, lines, disabled, onPatch, onAdd, onRemove, confirming, onConfirming, onVoid,
}: AllocationBlockProps) {
  const { t } = useTranslation();
  const open = allocation.remaining_pieces > 0;
  const noUnit = t("ownInventory.noUnit");
  // 名前を出さない会社の「仕入元n」は、同じ商品行の自社でない割り当てを並び順に数える
  const sourceNumber = view.allocations
    .filter((a) => a.order_item_id === allocation.order_item_id && a.source_kind !== "A_own")
    .findIndex((a) => a.allocation_id === allocation.allocation_id) + 1;
  const source = sourceName(t, {
    kind: allocation.source_kind as SourceKind,
    name: allocation.supplier_name ?? null,
    supplier_id: allocation.supplier_id ?? null,
  }, sourceNumber);

  return (
    <section
      className="order-returns__allocation"
      data-testid={`returns-allocation-${allocation.allocation_id}`}
      aria-label={allocation.product_name}
    >
      <h4 className="order-returns__heading">
        <span>{allocation.product_name}</span>
        {allocation.condition && <Badge>{allocation.condition}</Badge>}
      </h4>
      <dl className="order-returns__facts">
        <Fact label={t("orders.sourcing.source")} value={source} />
        <Fact
          label={t("orders.returns.shipped")}
          value={[
            allocation.quantity,
            unitName(view, allocation.unit, noUnit),
            isBundle(allocation) ? t("orders.returns.bundleOf", { count: allocation.bundle_size ?? 0 }) : "",
          ].filter((part) => part !== "").join(" ")}
        />
        <Fact label={t("orders.returns.remaining")} value={allocation.remaining_pieces} />
        {allocation.unit_cost != null && <Fact label={t("orders.returns.paid")} value={yen(allocation.unit_cost)} />}
      </dl>

      {open ? (
        <>
          {lines.map((line) => (
            <LineFields
              key={line.key}
              id={`returns-${orderId}-${line.key}`}
              view={view}
              allocation={allocation}
              line={line}
              disabled={disabled}
              over={overLimit(lines, allocation)}
              onPatch={(change) => onPatch(line.key, change)}
              onRemove={lines.length > 1 ? () => onRemove(line.key) : null}
            />
          ))}
          <div>
            <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={onAdd}>
              {t("orders.returns.split")}
            </Button>
          </div>
        </>
      ) : (
        <p>{t("orders.returns.allInspected")}</p>
      )}

      {allocation.returns.length > 0 && (
        <div className="order-returns__history">
          <h5 className="order-returns__subheading">{t("orders.returns.historyTitle")}</h5>
          <ul className="order-returns__records">
            {allocation.returns.map((record) => (
              <RecordItem
                key={record.id}
                record={record}
                bundled={isBundle(allocation)}
                disabled={disabled}
                confirming={confirming === record.id}
                onStart={() => onConfirming(record.id)}
                onCancel={() => onConfirming(null)}
                onVoid={() => onVoid(record.id)}
              />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

interface LineFieldsProps {
  id: string;
  view: ReturnsView;
  allocation: ReturnAllocation;
  line: ReturnDraftLine;
  disabled: boolean;
  over: boolean;
  onPatch: (change: Partial<ReturnDraftLine>) => void;
  onRemove: (() => void) | null;
}

function LineFields({ id, view, allocation, line, disabled, over, onPatch, onRemove }: LineFieldsProps) {
  const { t, i18n } = useTranslation();
  const restocks = line.disposition !== "discard";
  const choosable: Disposition[] =
    allocation.needs_product && line.productId === null ? ["discard"] : ["as_is", "changed_condition", "discard"];
  const state = lineState(line, allocation);
  const placeholder = t("common.pleaseSelect");

  const loadProducts = async (query: string): Promise<AsyncComboboxOption[]> => {
    const rows = await api.get<Product[]>(`/products?search=${encodeURIComponent(query)}&per_page=20`);
    return rows.map((p) => {
      const name = (i18n?.language?.startsWith("en") ? p.name_en : null) || p.name_ja;
      return { value: String(p.id), label: p.product_code ? `${name} (${p.product_code})` : name };
    });
  };

  return (
    <div className="order-returns__line" data-testid={`returns-line-${line.key}`}>
      <div className="order-returns__fields">
        {allocation.needs_product && (
          <div className="order-returns__field">
            <label className="order-returns__label" htmlFor={`${id}-product`}>{t("ownInventory.col.product")}</label>
            <AsyncCombobox
              id={`${id}-product`}
              ariaLabel={t("ownInventory.col.product")}
              value={line.productLabel}
              placeholder={t("ownInventory.productPlaceholder")}
              disabled={disabled}
              loadOptions={loadProducts}
              onSelect={(option) => onPatch({ productId: Number(option.value), productLabel: option.label })}
              onQueryChange={(text) => {
                if (text.trim() !== "") onPatch({ productId: null, productLabel: "" });
              }}
              noResultsText={t("ownInventory.productNoResults")}
              loadingText={t("common.loading")}
              errorText={t("ownInventory.productLoadError")}
            />
          </div>
        )}
        <Select
          id={`${id}-result`}
          label={t("orders.returns.result")}
          placeholder={placeholder}
          options={choosable.map((value) => ({ value, label: t(DISPOSITION_KEYS[value]) }))}
          value={line.disposition ?? ""}
          disabled={disabled}
          onChange={(e) => onPatch({ disposition: (e.target.value || null) as Disposition | null })}
        />
        {isBundle(allocation) && (
          <Select
            id={`${id}-loose`}
            label={t("orders.returns.method")}
            placeholder={placeholder}
            options={[
              { value: "bundle", label: t("orders.returns.bundled") },
              { value: "loose", label: t("orders.returns.loose") },
            ]}
            value={line.isLoose === null ? "" : line.isLoose ? "loose" : "bundle"}
            disabled={disabled}
            onChange={(e) => onPatch({ isLoose: e.target.value === "" ? null : e.target.value === "loose" })}
          />
        )}
        <TextField
          id={`${id}-quantity`}
          label={t("orders.returns.quantity")}
          inputMode="numeric"
          value={line.quantity}
          disabled={disabled}
          onChange={(e) => onPatch({ quantity: e.target.value })}
        />
        {line.disposition === "changed_condition" && (
          <Select
            id={`${id}-condition`}
            label={t("orders.returns.condition")}
            placeholder={placeholder}
            options={view.condition_options.map((value) => ({ value, label: value }))}
            value={line.condition ?? ""}
            disabled={disabled}
            onChange={(e) => onPatch({ condition: e.target.value || null })}
          />
        )}
        {allocation.needs_unit && restocks && (
          <Select
            id={`${id}-unit`}
            label={t("ownInventory.col.unit")}
            placeholder={placeholder}
            options={[
              { value: NO_UNIT, label: t("ownInventory.noUnit") },
              ...view.unit_options.filter((o) => o.value !== "").map((o) => ({ value: o.value, label: o.label })),
            ]}
            value={line.unit === null ? "" : line.unit === "" ? NO_UNIT : line.unit}
            disabled={disabled}
            onChange={(e) => {
              const value = e.target.value;
              onPatch({ unit: value === "" ? null : value === NO_UNIT ? "" : value });
            }}
          />
        )}
      </div>
      {line.disposition !== null && (
        <Textarea
          id={`${id}-note`}
          label={t("orders.returns.note")}
          size="sm"
          fullWidth
          maxLength={NOTE_MAX}
          value={line.note}
          disabled={disabled}
          onChange={(e) => onPatch({ note: e.target.value })}
        />
      )}
      {state === "untouched" && <p className="order-returns__note">{t("orders.returns.untouched")}</p>}
      {state === "incomplete" && <p className="order-returns__warn">{t("orders.returns.incomplete")}</p>}
      {over && line.disposition !== null && <p className="order-returns__warn">{t("orders.returns.over")}</p>}
      {onRemove && (
        <div>
          <Button type="button" variant="ghost" size="sm" disabled={disabled} onClick={onRemove}>
            {t("orders.sourcing.remove")}
          </Button>
        </div>
      )}
    </div>
  );
}

interface RecordItemProps {
  record: ReturnRecord;
  bundled: boolean;
  disabled: boolean;
  confirming: boolean;
  onStart: () => void;
  onCancel: () => void;
  onVoid: () => void;
}

function RecordItem({ record, bundled, disabled, confirming, onStart, onCancel, onVoid }: RecordItemProps) {
  const { t } = useTranslation();
  return (
    <li className="order-returns__record" data-testid={`returns-record-${record.id}`}>
      <dl className="order-returns__facts">
        <Fact label={t("orders.returns.result")} value={t(DISPOSITION_KEYS[record.disposition])} />
        <Fact label={t("orders.returns.quantity")} value={record.quantity} />
        {bundled && (
          <Fact
            label={t("orders.returns.method")}
            value={t(record.is_loose ? "orders.returns.loose" : "orders.returns.bundled")}
          />
        )}
        {record.restock_condition && <Fact label={t("orders.returns.condition")} value={record.restock_condition} />}
        <Fact label={t("orders.returns.inspectedOn")} value={day(record.inspected_at)} />
        {record.note && <Fact label={t("orders.returns.note")} value={record.note} />}
      </dl>
      {record.voided_at ? (
        <Badge>{t("orders.returns.voided")}</Badge>
      ) : confirming ? (
        <Stack gap="2">
          <p className="order-returns__warn">{t("orders.returns.voidMessage")}</p>
          <Stack direction="row" gap="2">
            <Button type="button" variant="danger" size="sm" disabled={disabled} onClick={onVoid}>
              {t("orders.returns.voidConfirm")}
            </Button>
            <Button type="button" variant="secondary" size="sm" disabled={disabled} onClick={onCancel}>
              {t("orders.returns.voidCancel")}
            </Button>
          </Stack>
        </Stack>
      ) : (
        <div>
          <Button type="button" variant="ghost" size="sm" disabled={disabled} onClick={onStart}>
            {t("orders.returns.voidStart")}
          </Button>
        </div>
      )}
    </li>
  );
}

function PreviewItem({ view, line, draft }: { view: ReturnsView; line: PreviewLine; draft?: ReturnDraftLine }) {
  const { t } = useTranslation();
  const allocation = view.allocations.find((a) => a.allocation_id === line.allocation_id);
  const name = allocation?.needs_product ? draft?.productLabel ?? "" : allocation?.product_name ?? "";
  const current = line.current_unit_price;
  const next = line.new_unit_price;
  const priceDiffers = current != null && next != null && Number(current) !== Number(next);

  return (
    <div className="order-returns__preview" data-testid={`returns-preview-${draft?.key}`}>
      {line.target === "none" ? (
        <p>
          <span>{name}</span> <span>{t("orders.returns.noRestock")}</span>
        </p>
      ) : (
        <p>
          <span>{name}</span>{" "}
          {line.condition && <Badge>{line.condition}</Badge>}{" "}
          <span>{unitName(view, line.unit, t("ownInventory.noUnit"))}</span>{" "}
          <strong>{t("orders.returns.previewAdd", { count: line.add_quantity })}</strong>
          {line.target === "new" && <span className="order-returns__note"> {t("orders.returns.newRow")}</span>}
        </p>
      )}
      {line.status === "inactive" && <Callout variant="warning" title={t("orders.returns.inactive")} />}
      {priceDiffers && (
        <Callout variant="info" title={t("orders.returns.priceKeeps")}>
          <div>{t("orders.returns.priceCurrent", { price: yen(current) })}</div>
          <div>{t("orders.returns.priceNew", { price: yen(next) })}</div>
        </Callout>
      )}
    </div>
  );
}
