/**
 * 在庫表の設定「カスタム条件を作る・直す」画面（settings-ui-redesign design §3-3・§4）。
 * 状態と保存は InventoryPage が持ち、ここは引数を受けて描くだけ。
 */
import type { Dispatch, SetStateAction } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { Card } from "../../components/Card";
import { Checkbox } from "../../components/Checkbox";
import { ChoiceCardGroup } from "../../components/ChoiceCardGroup";
import { ContentToolbarRange } from "../../components/ContentToolbar";
import { MultiSelect, type MultiSelectOption } from "../../components/MultiSelect";
import { TextFieldControl } from "../../components/TextField";
import { buildSortOptions } from "./InventoryToolbar";
import "./InventorySettingsPanel.css";

export interface InventoryCustomCondition {
  id: string;
  name: string;
  price_min: number | null;
  price_max: number | null;
  qty_min: number | null;
  qty_max: number | null;
  sort_field: string | null;
  sort_dir: "asc" | "desc" | null;
  conditions: string[];
  supplier_ids: number[];
  /** 提供者に自社在庫を含める。前に保存した条件には無いので、読むときは === true で読む */
  supplier_include_own?: boolean;
  /** 同じ物をまとめる4項目。前に保存した条件には無いので、無いときは none・0・0・true で読む */
  collapse_method?: CollapseMethod;
  collapse_price_diff?: number;
  collapse_qty_diff?: number;
  collapse_show_own?: boolean;
}

export type CollapseMethod = "none" | "cheapest" | "balanced";
const COLLAPSE_METHODS: CollapseMethod[] = ["none", "cheapest", "balanced"];
const COLLAPSE_PRICE_DIFF_MAX = 10_000_000;
const COLLAPSE_QTY_DIFF_MAX = 1_000_000;

export type ConditionDraft = Omit<InventoryCustomCondition, "id">;

export const emptyConditionDraft = (): ConditionDraft => ({
  name: "", price_min: null, price_max: null, qty_min: null, qty_max: null,
  sort_field: null, sort_dir: null, conditions: [], supplier_ids: [], supplier_include_own: false,
  collapse_method: "none", collapse_price_diff: 0, collapse_qty_diff: 0, collapse_show_own: true,
});

/** 会社で保存できる条件の上限（サーバーの custom_conditions max_length と同じ） */
export const MAX_CUSTOM_CONDITIONS = 6;
const SUMMARY_LIST_MAX = 3;

// 数量/単価の入力文字列を 0 以上の整数へ正規化（小数は切り捨て・不正値は無視）
export const toNonNegInt = (s: string): number | null => {
  const n = Number(s);
  return s.trim() !== "" && Number.isFinite(n) && n >= 0 ? Math.floor(n) : null;
};

const sortValueOf = (c: ConditionDraft): string => (c.sort_field && c.sort_dir ? `${c.sort_field}:${c.sort_dir}` : "");

/** 条件の中身の要約。指定が無ければ空文字 */
function summarize(condition: ConditionDraft, supplierOptions: MultiSelectOption[], t: TFunction): string {
  const k = "inventory.customConditions.";
  const amount = (value: number, unit: string) => t(`${k}amount`, { value: value.toLocaleString(), unit });
  const list = (values: string[]) => {
    const head = values.slice(0, SUMMARY_LIST_MAX).join(t(`${k}listJoin`));
    const rest = values.length - SUMMARY_LIST_MAX;
    return rest > 0 ? `${head} ${t(`${k}more`, { count: rest })}` : head;
  };
  const parts: string[] = [];
  const { price_min, price_max, qty_min, qty_max } = condition;
  if (price_min !== null || price_max !== null) {
    const unit = t(`${k}priceUnit`);
    const range = t(`${k}range`, {
      min: price_min === null ? "" : amount(price_min, unit),
      max: price_max === null ? "" : amount(price_max, unit),
    });
    parts.push(t(`${k}summaryPrice`, { range }));
  }
  if (qty_min !== null || qty_max !== null) {
    // 単位は範囲の後ろに1つだけ付ける（上限が無いときは下限の後ろ）
    const unit = t(`${k}qtyUnit`);
    const range = t(`${k}range`, {
      min: qty_min === null ? "" : qty_max === null ? amount(qty_min, unit) : qty_min.toLocaleString(),
      max: qty_max === null ? "" : amount(qty_max, unit),
    });
    parts.push(t(`${k}summaryQty`, { range }));
  }
  if (condition.conditions.length > 0) {
    parts.push(t(`${k}summaryConditions`, { list: list(condition.conditions) }));
  }
  const includeOwn = condition.supplier_include_own === true;
  if (includeOwn || condition.supplier_ids.length > 0) {
    const names = [
      ...(includeOwn ? [t("inventory.ownInventory")] : []),
      ...condition.supplier_ids.map((id) => supplierOptions.find((o) => o.value === String(id))?.label ?? String(id)),
    ];
    parts.push(t(`${k}summarySuppliers`, { list: list(names) }));
  }
  const method = condition.collapse_method ?? "none";
  if (method !== "none") {
    const qtyDiff = condition.collapse_qty_diff ?? 0;
    let text = method === "cheapest"
      ? t(`${k}summaryCollapseCheapest`)
      : t(`${k}summaryCollapseBalanced`, { price: amount(condition.collapse_price_diff ?? 0, t(`${k}priceUnit`)) });
    if (method === "balanced" && qtyDiff >= 1) {
      text += t(`${k}summaryCollapseQty`, { qty: amount(qtyDiff, t(`${k}qtyUnit`)) });
    }
    if (condition.collapse_show_own === false) text += t(`${k}summaryCollapseNoOwn`);
    parts.push(text);
  }
  const sortValue = sortValueOf(condition);
  if (sortValue) {
    const name = buildSortOptions(t).find((o) => o.value === sortValue)?.label ?? sortValue;
    parts.push(t(`${k}summarySort`, { name }));
  }
  return parts.join(t(`${k}summaryJoin`));
}

export function InventoryConditionSummary({ condition, supplierOptions, emptyText }: {
  condition: ConditionDraft;
  supplierOptions: MultiSelectOption[];
  emptyText: string;
}) {
  const { t } = useTranslation();
  return <>{summarize(condition, supplierOptions, t) || emptyText}</>;
}

interface InventoryConditionFormProps {
  draft: ConditionDraft;
  setDraft: Dispatch<SetStateAction<ConditionDraft>>;
  conditionFacet: string[];
  supplierOptions: MultiSelectOption[];
}

export function InventoryConditionForm({ draft, setDraft, conditionFacet, supplierOptions }: InventoryConditionFormProps) {
  const { t } = useTranslation();
  const k = "inventory.customConditions.";
  const toText = (value: number | null) => (value === null ? "" : String(value));
  const collapseMethod = draft.collapse_method ?? "none";
  const toDiff = (value: string, max: number) => Math.min(toNonNegInt(value) ?? 0, max);
  const pickerLabels = {
    clearLabel: t("inventory.conditionFilter.clear"),
    allLabel: t("inventory.conditionFilter.all"),
    countLabel: (count: number) => t("inventory.conditionFilter.count", { count }),
    searchPlaceholder: t("inventory.picker.searchPlaceholder"),
    openLabel: t("inventory.picker.open"),
    doneLabel: t("inventory.picker.done"),
    selectedLabel: (count: number) => t("inventory.picker.selected", { count }),
    noteLabel: (total: number, shown: number) => t("inventory.picker.note", { total, shown }),
    noMatchLabel: t("inventory.picker.noMatch"),
    chipRemoveLabel: (name: string) => t("inventory.picker.removeChip", { name }),
    moreLabel: (count: number) => t(`${k}more`, { count }),
  };

  return (
    <div className="inventory-settings">
      <section className="inventory-settings__section">
        <div className="inventory-settings__heading">
          <span>{t(`${k}stepName`)}</span>
          <span className="inventory-settings__required">{t(`${k}required`)}</span>
        </div>
        <div className="inventory-settings__help">{t(`${k}nameHelp`)}</div>
        <TextFieldControl
          value={draft.name}
          onChange={(event) => setDraft((d) => ({ ...d, name: event.target.value }))}
          placeholder={t(`${k}namePlaceholder`)}
          aria-label={t(`${k}name`)}
          data-testid="inventory-condition-name"
        />
      </section>

      <section className="inventory-settings__section">
        <div className="inventory-settings__heading">{t(`${k}stepFilter`)}</div>
        <div className="inventory-settings__help">{t(`${k}stepFilterHint`)}</div>
        <Card variant="container" density="compact">
          <div className="inventory-settings__field">
            <span className="inventory-settings__label">{t("inventory.col.unitPrice")}</span>
            <ContentToolbarRange
              minValue={toText(draft.price_min)}
              maxValue={toText(draft.price_max)}
              onMinChange={(value) => setDraft((d) => ({ ...d, price_min: toNonNegInt(value) }))}
              onMaxChange={(value) => setDraft((d) => ({ ...d, price_max: toNonNegInt(value) }))}
              minPlaceholder=""
              maxPlaceholder=""
              minAriaLabel={t("inventory.range.priceMin")}
              maxAriaLabel={t("inventory.range.priceMax")}
              testIdPrefix="inventory-condition-price"
            />
            <span className="inventory-settings__unit">{t(`${k}priceUnit`)}</span>
          </div>
        </Card>
        <Card variant="container" density="compact">
          <div className="inventory-settings__field">
            <span className="inventory-settings__label">{t("inventory.col.quantity")}</span>
            <ContentToolbarRange
              minValue={toText(draft.qty_min)}
              maxValue={toText(draft.qty_max)}
              onMinChange={(value) => setDraft((d) => ({ ...d, qty_min: toNonNegInt(value) }))}
              onMaxChange={(value) => setDraft((d) => ({ ...d, qty_max: toNonNegInt(value) }))}
              minPlaceholder=""
              maxPlaceholder=""
              minAriaLabel={t("inventory.range.qtyMin")}
              maxAriaLabel={t("inventory.range.qtyMax")}
              testIdPrefix="inventory-condition-qty"
            />
            <span className="inventory-settings__unit">{t(`${k}qtyUnit`)}</span>
          </div>
        </Card>
        <Card variant="container" density="compact">
          <MultiSelect
            {...pickerLabels}
            layout="picker"
            testId="inventory-condition-conditions"
            label={`${t("inventory.col.condition")}${t(`${k}multiHint`)}`}
            options={conditionFacet.map((value) => ({ value, label: value }))}
            selected={draft.conditions}
            onChange={(conditions) => setDraft((d) => ({ ...d, conditions }))}
          />
        </Card>
        <Card variant="container" density="compact">
          <MultiSelect
            {...pickerLabels}
            layout="picker"
            testId="inventory-condition-suppliers"
            label={`${t("inventory.col.supplier")}${t(`${k}multiHint`)}`}
            options={[{ value: "own", label: t("inventory.ownInventory") }, ...supplierOptions]}
            selected={[...(draft.supplier_include_own === true ? ["own"] : []), ...draft.supplier_ids.map(String)]}
            onChange={(ids) => setDraft((d) => ({
              ...d,
              supplier_include_own: ids.includes("own"),
              supplier_ids: ids.filter((id) => id !== "own").map(Number),
            }))}
          />
        </Card>
      </section>

      <section className="inventory-settings__section">
        <div className="inventory-settings__help">{t(`${k}collapseHint`)}</div>
        <Card variant="container" density="compact">
          <ChoiceCardGroup
            appearance="pill"
            legend={t(`${k}collapseTitle`)}
            name="inventory-condition-collapse"
            options={COLLAPSE_METHODS.map((value) => ({ value, label: t(`${k}collapseMethod.${value}`) }))}
            value={collapseMethod}
            onChange={(value) => setDraft((d) => ({ ...d, collapse_method: value as CollapseMethod }))}
          />
          {collapseMethod === "balanced" && (
            <>
              <div className="inventory-settings__field">
                <span className="inventory-settings__label">{t(`${k}collapsePriceDiff`)}</span>
                <TextFieldControl
                  value={String(draft.collapse_price_diff ?? 0)}
                  onChange={(event) => setDraft((d) => ({ ...d, collapse_price_diff: toDiff(event.target.value, COLLAPSE_PRICE_DIFF_MAX) }))}
                  inputMode="numeric"
                  aria-label={t(`${k}collapsePriceDiff`)}
                  data-testid="inventory-condition-collapse-price"
                />
                <span className="inventory-settings__unit">{t(`${k}priceUnit`)}</span>
              </div>
              <div className="inventory-settings__field">
                <span className="inventory-settings__label">{t(`${k}collapseQtyDiff`)}</span>
                <TextFieldControl
                  value={String(draft.collapse_qty_diff ?? 0)}
                  onChange={(event) => setDraft((d) => ({ ...d, collapse_qty_diff: toDiff(event.target.value, COLLAPSE_QTY_DIFF_MAX) }))}
                  inputMode="numeric"
                  aria-label={t(`${k}collapseQtyDiff`)}
                  data-testid="inventory-condition-collapse-qty"
                />
                <span className="inventory-settings__unit">{t(`${k}qtyUnit`)}</span>
              </div>
            </>
          )}
          {collapseMethod !== "none" && (
            <Checkbox
              checked={draft.collapse_show_own !== false}
              onChange={(event) => setDraft((d) => ({ ...d, collapse_show_own: event.target.checked }))}
              data-testid="inventory-condition-collapse-own"
              label={t(`${k}collapseShowOwn`)}
            />
          )}
        </Card>
      </section>

      <section className="inventory-settings__section">
        <ChoiceCardGroup
          appearance="pill"
          legend={t(`${k}stepSort`)}
          name="inventory-condition-sort"
          options={[{ value: "", label: t(`${k}sortNone`) }, ...buildSortOptions(t)]}
          value={sortValueOf(draft)}
          onChange={(value) => {
            const [field, dir] = value.split(":");
            setDraft((d) => ({ ...d, sort_field: field || null, sort_dir: field ? (dir === "asc" ? "asc" : "desc") : null }));
          }}
        />
        <div className="inventory-settings__help">{t(`${k}stepSortHint`)}</div>
      </section>

      <Callout variant="info" title={t(`${k}summaryTitle`)}>
        <span data-testid="inventory-condition-summary">
          <InventoryConditionSummary condition={draft} supplierOptions={supplierOptions} emptyText={t(`${k}summaryEmpty`)} />
        </span>
      </Callout>
    </div>
  );
}

/** 保存できないときは理由のキー、保存できるときは null */
function blockedReason(draft: ConditionDraft, others: InventoryCustomCondition[]): "hintName" | "hintNeedOne" | "hintRange" | "hintDuplicate" | null {
  const name = draft.name.trim();
  if (!name) return "hintName";
  const hasFilter = draft.price_min !== null || draft.price_max !== null
    || draft.qty_min !== null || draft.qty_max !== null
    || draft.sort_field !== null || draft.conditions.length > 0 || draft.supplier_ids.length > 0
    || draft.supplier_include_own === true
    || (draft.collapse_method ?? "none") !== "none";
  if (!hasFilter) return "hintNeedOne";
  const reversed = (min: number | null, max: number | null) => min !== null && max !== null && min > max;
  if (reversed(draft.price_min, draft.price_max) || reversed(draft.qty_min, draft.qty_max)) return "hintRange";
  if (others.some((c) => c.name.trim() === name)) return "hintDuplicate";
  return null;
}

export function InventoryConditionFooter({ draft, conditions, editingId, error, onCancel, onSave }: {
  draft: ConditionDraft;
  conditions: InventoryCustomCondition[];
  editingId: string | null;
  error: string;
  onCancel: () => void;
  onSave: () => void;
}) {
  const { t } = useTranslation();
  const k = "inventory.customConditions.";
  const reason = blockedReason(draft, conditions.filter((c) => c.id !== editingId));
  const full = !editingId && conditions.length >= MAX_CUSTOM_CONDITIONS;
  return (
    <div className="inventory-settings__footer">
      {error && <div role="alert" className="inventory-settings__error">{error}</div>}
      <div className="inventory-settings__help" data-testid="inventory-condition-hint">
        {t(`${k}${reason ?? "hintReady"}`)}
      </div>
      <div className="inventory-settings__actions">
        <Button type="button" variant="secondary" size="sm" onClick={onCancel} data-testid="inventory-condition-cancel">
          {t(`${k}cancel`)}
        </Button>
        <Button type="button" variant="primary" size="sm" disabled={reason !== null || full} onClick={onSave} data-testid="inventory-condition-save">
          {t(`${k}saveButton`)}
        </Button>
      </div>
    </div>
  );
}
