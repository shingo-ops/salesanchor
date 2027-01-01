/**
 * 請求書・見積の商品行の表（invoice-create-portfolio design-v2 §3-3・§3-8）。
 *
 * 列: #・カテゴリ・商品・状態・仕入元・数量・重さ・単価・小計・×。初期 12 行・最大 20 行。
 * 表は DataTable（ADR-144 の金型）。欄は Select・AsyncCombobox・TextField の金型だけを使う（生の select・input は使わない）。
 * 値段・在庫数・重さは候補（useItemCandidates）の値だけ。行の計算は lineItems.ts の純粋な関数。
 * 状態は文字だけで、候補を選ぶと入る（invoice-order-link 便1-UI）。
 */
import { useRef, type Dispatch, type SetStateAction } from "react";
import { useTranslation } from "react-i18next";
import { AsyncCombobox } from "../../components/AsyncCombobox";
import type { AsyncComboboxOption } from "../../components/AsyncCombobox";
import { Button } from "../../components/Button";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextField } from "../../components/TextField";
import { formatMoney } from "../../lib/invoiceDraftContext";
import { CandidateControls, LineItemSources, candidateNumbers, candidateSummary } from "./LineItemSources";
import {
  MAX_ROWS,
  applyCandidate,
  applyDefaultPrice,
  applyQuantity,
  applyUnitPrice,
  applyWeight,
  changeCategory,
  emptyRow,
  pricePending,
  rowStatus,
  rowSubtotal,
  weightForState,
} from "./lineItems";
import type { LineItem } from "./quoteDraft";
import type { ItemCandidate, ItemCandidatesState } from "./useItemCandidates";

/** 単価の初めの値の依頼の番号（行の位置がずれても、頼んだ行に入れるため） */
let priceTicket = 0;

export interface LineItemsTableProps {
  rows: LineItem[];
  onChange: Dispatch<SetStateAction<LineItem[]>>;
  candidates: ItemCandidatesState;
  /** 単価の通貨（空なら小計を出さない） */
  currency: string;
  /** 円 → 通貨の為替（1 通貨あたりの円）。無ければ null */
  rate: number | null;
  /** 発行を押したあと、止めた行の欄に印を付ける */
  showErrors: boolean;
  disabled?: boolean;
}

interface RowView {
  index: number;
  row: LineItem;
}

export function LineItemsTable({ rows, onChange, candidates, currency, rate, showErrors, disabled = false }: LineItemsTableProps) {
  const { t } = useTranslation();
  // 単価の答えが届く時の通貨と為替で換算する
  const money = useRef({ currency, rate });
  money.current = { currency, rate };
  // 商品の欄に出した候補（選んだ時に中身を引く）
  const offered = useRef(new Map<string, ItemCandidate>());

  const setRow = (index: number, next: LineItem) => onChange((prev) => prev.map((r, i) => (i === index ? next : r)));
  const removeRow = (index: number) => onChange((prev) => prev.filter((_, i) => i !== index));
  const addRow = () => {
    if (rows.length < MAX_ROWS) onChange((prev) => [...prev, emptyRow()]);
  };

  /** 1つ目の仕入元を選ぶ。単価の初めの値はこの時だけ頼む（D35） */
  const chooseFirst = (index: number, candidate: ItemCandidate) => {
    const ticket = ++priceTicket;
    onChange((prev) => prev.map((r, i) => (i === index ? applyCandidate(r, candidate, ticket) : r)));
    const put = (yen: number | null) =>
      onChange((prev) => applyDefaultPrice(prev, ticket, yen, money.current.currency, money.current.rate));
    // 読めなかった時は空のまま（0円を入れない）
    candidates.defaultPrice(candidate.row_id, candidate.product_id).then(put, () => put(null));
  };

  const categoryOptions = candidates.categories.map((c) => ({ value: c.code, label: c.name_ja ?? c.code }));

  const productOptions = async (row: LineItem, query: string): Promise<AsyncComboboxOption[]> => {
    // 商品だけが決まっている行は、その商品の行を出す
    const productId = query === "" && row.product_id !== null && !row.condition ? row.product_id : undefined;
    const found = await candidates.search({ q: query, workCode: row.category_code ?? "", productId });
    const numbers = candidateNumbers(found);
    return found.map((c) => {
      offered.current.set(c.row_id, c);
      const name = c.product_name ?? c.name_en ?? `#${c.product_id}`;
      return {
        value: c.row_id,
        label: t("itemSources.option", {
          product: c.mark ? `${name} (${c.mark})` : name,
          state: c.condition,
          summary: candidateSummary(t, c, numbers.get(c.row_id) ?? 1),
        }),
      };
    });
  };

  const columns: DataTableColumn<RowView>[] = [
    { key: "no", header: t("lineItems.colNo"), width: "40px", align: "right", renderCell: (v) => v.index + 1 },
    {
      key: "category",
      header: t("lineItems.colCategory"),
      renderCell: (v) => (
        <Select
          size="sm"
          options={categoryOptions}
          placeholder={t("lineItems.categoryPlaceholder")}
          value={v.row.category_code ?? ""}
          disabled={disabled}
          aria-label={t("lineItems.categoryAria", { n: v.index + 1 })}
          data-testid={`invoice-item-category-${v.index}`}
          onChange={(e) => setRow(v.index, changeCategory(v.row, e.target.value))}
        />
      ),
    },
    {
      key: "product",
      header: t("lineItems.colProduct"),
      renderCell: (v) => (
        <div data-testid={`invoice-item-product-${v.index}`}>
          <AsyncCombobox
            id={`invoice-item-product-input-${v.index}`}
            ariaLabel={t("lineItems.productAria", { n: v.index + 1 })}
            value={v.row.product_name}
            placeholder={t("lineItems.productPlaceholder")}
            disabled={disabled}
            minChars={0}
            loadOptions={(q) => productOptions(v.row, q)}
            onSelect={(opt) => {
              const candidate = offered.current.get(opt.value);
              if (candidate) chooseFirst(v.index, candidate);
            }}
            noResultsText={t("lineItems.productNoResults")}
            loadingText={t("lineItems.productLoading")}
            errorText={t("lineItems.inventoryError")}
          />
        </div>
      ),
    },
    {
      key: "state",
      header: t("lineItems.colState"),
      renderCell: (v) => (
        <Stack direction="column" gap="1">
          <span data-testid={`invoice-item-state-${v.index}`}>{v.row.condition ?? ""}</span>
          {showErrors && rowStatus(v.row) === "needsState" && <span role="alert">{t("lineItems.stateMissing")}</span>}
        </Stack>
      ),
    },
    {
      key: "sources",
      header: t("itemSources.column"),
      width: "280px",
      renderCell: (v) => (
        <LineItemSources
          row={v.row}
          index={v.index}
          candidates={candidates}
          disabled={disabled}
          onChange={(next) => setRow(v.index, next)}
          onChooseFirst={(candidate) => chooseFirst(v.index, candidate)}
        />
      ),
    },
    {
      key: "quantity",
      header: t("lineItems.colQuantity"),
      width: "96px",
      renderCell: (v) => (
        <TextField
          size="sm"
          type="number"
          min={0}
          step={1}
          value={rowStatus(v.row) === "empty" && v.row.quantity === 0 ? "" : v.row.quantity}
          disabled={disabled || v.row.product_id === null}
          aria-label={t("lineItems.quantityAria", { n: v.index + 1 })}
          data-testid={`invoice-item-quantity-${v.index}`}
          onChange={(e) => setRow(v.index, applyQuantity(v.row, e.target.value))}
        />
      ),
    },
    {
      key: "weight",
      header: t("lineItems.colWeight"),
      width: "112px",
      align: "right",
      renderCell: (v) => {
        // 「未登録」は、選んだ商品に登録の重さが無い時だけ（打った値を消しただけの時は出さない）
        const unregistered =
          !!v.row.condition &&
          weightForState(
            { box_weight_kg: v.row.box_weight_kg ?? null, case_weight_kg: v.row.case_weight_kg ?? null },
            v.row.condition,
          ) === null;
        return (
          <TextField
            size="sm"
            type="number"
            min={0}
            step={0.001}
            value={v.row.weight ?? ""}
            disabled={disabled || !v.row.condition}
            error={showErrors && rowStatus(v.row) === "weightMissing" ? t("lineItems.weightMissing") : undefined}
            helperText={unregistered ? t("common.unregistered") : undefined}
            aria-label={t("lineItems.weightAria", { n: v.index + 1 })}
            data-testid={`invoice-item-weight-${v.index}`}
            onChange={(e) => setRow(v.index, applyWeight(v.row, e.target.value))}
          />
        );
      },
    },
    {
      key: "unitPrice",
      header: t("lineItems.colUnitPrice"),
      width: "128px",
      renderCell: (v) => {
        const status = rowStatus(v.row);
        return (
          <TextField
            size="sm"
            type="number"
            min={0}
            step={0.01}
            // 初めの値が無い時は空のまま出す（0 を打った扱いにしない）
            value={status === "empty" || (v.row.unit_price === 0 && !v.row.price_edited) ? "" : v.row.unit_price}
            disabled={disabled || v.row.product_id === null}
            error={
              (showErrors && status === "invalid" && !(v.row.unit_price > 0)) || // 通貨が決まる前は、届いた値段を換算できないだけなので出さない
              (pricePending(v.row) && !v.row.price_loading && (v.row.price_yen === null || currency !== ""))
                ? t("lineItems.priceMissing")
                : undefined
            }
            aria-label={t("lineItems.priceAria", { n: v.index + 1 })}
            data-testid={`invoice-item-price-${v.index}`}
            onChange={(e) => setRow(v.index, applyUnitPrice(v.row, e.target.value))}
          />
        );
      },
    },
    {
      key: "subtotal",
      header: t("lineItems.colSubtotal"),
      width: "120px",
      align: "right",
      renderCell: (v) => (
        <span data-testid={`invoice-item-subtotal-${v.index}`}>
          {rowStatus(v.row) === "empty" || currency === "" ? "" : formatMoney(rowSubtotal(v.row), currency) ?? ""}
        </span>
      ),
    },
    {
      key: "remove",
      header: t("lineItems.colRemove"),
      width: "48px",
      align: "center",
      renderCell: (v) => (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label={t("lineItems.removeRow", { n: v.index + 1 })}
          data-testid={`invoice-item-remove-${v.index}`}
          disabled={disabled || rows.length <= 1}
          onClick={() => removeRow(v.index)}
        >
          {t("lineItems.removeRowMark")}
        </Button>
      ),
    },
  ];

  return (
    <Stack direction="column" gap="3">
      <CandidateControls candidates={candidates} disabled={disabled} />
      <DataTable<RowView>
        columns={columns}
        data={rows.map((row, index) => ({ index, row }))}
        rowKey={(v) => String(v.index)}
        rowTestId={(v) => `invoice-item-row-${v.index}`}
        density="compact"
      />
      <Stack direction="row" gap="3">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          data-testid="invoice-add-row"
          disabled={disabled || rows.length >= MAX_ROWS}
          onClick={addRow}
        >
          {t("lineItems.addRow")}
        </Button>
        {rows.length >= MAX_ROWS && (
          <span role="status" data-testid="invoice-max-rows">
            {t("lineItems.maxRows", { count: MAX_ROWS })}
          </span>
        )}
      </Stack>
    </Stack>
  );
}
