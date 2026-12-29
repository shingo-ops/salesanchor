/**
 * 仕入元の選択と分割（invoice-order-link 便1-UI）。
 *
 * - LineItemSources: 商品1行の仕入元（選択・数・外す・追加・知らせ）。作成の画面と下書きの選び直しで使う。
 * - CandidateControls: 候補の条件と「新しい投稿だけ」。
 * - StoredSourceList: 詳細の画面の、控えてある仕入元（読むだけ）。
 * 仕入元名と払いは画面に出すだけで、URL・記録・ブラウザーの保存場所には入れない。
 */
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextField } from "../../components/TextField";
import { Toggle } from "../../components/Toggle";
import { useApiQuery } from "../../lib/query/apiQuery";
import {
  MAX_SOURCES,
  isCompatible,
  newSourceQuantity,
  sourceFromCandidate,
  sourceNotice,
  type LineSource,
} from "./lineItems";
import type { LineItem } from "./quoteDraft";
import {
  FRESH_WINDOW_HOURS,
  ITEM_CANDIDATES_PATH,
  candidateItems,
  type ItemCandidate,
  type ItemCandidatesState,
} from "./useItemCandidates";

type SourceName = Pick<LineSource, "kind" | "name" | "supplier_id">;

/** 仕入元の名前。自社は在庫表と同じ文字。名前を出さない会社では出ている順の「仕入元n」（D39） */
export function sourceName(t: TFunction, source: SourceName, number: number): string {
  if (source.kind === "A_own") return t("inventory.ownInventory");
  if (source.name !== null) return source.name;
  return source.supplier_id !== null ? `#${source.supplier_id}` : t("itemSources.numbered", { n: number });
}

/** 並びの中で、自社でない行に 1 から番号を付ける */
function numbersOf<T>(rows: T[], keyOf: (row: T) => string, isOwn: (row: T) => boolean): Map<string, number> {
  const numbers = new Map<string, number>();
  let n = 0;
  for (const row of rows) if (!isOwn(row)) numbers.set(keyOf(row), ++n);
  return numbers;
}

export function candidateNumbers(candidates: ItemCandidate[]): Map<string, number> {
  return numbersOf(candidates, (c) => c.row_id, (c) => c.source_kind === "A_own");
}

const yen = (value: number | null) => (value === null ? "-" : `¥${value.toLocaleString()}`);

export function stockText(t: TFunction, c: ItemCandidate): string {
  if (c.quantity === null) return t("itemSources.noStockNumber");
  const amount = `${c.quantity}${c.unit ?? ""}`;
  return c.bundle_size === null ? amount : t("itemSources.bundle", { amount, size: c.bundle_size });
}

/** 候補の1行の文字: 仕入元名 ・ 在庫の数と単位 ・ 払いの値段 */
export function candidateSummary(t: TFunction, c: ItemCandidate, number: number): string {
  const name = sourceName(t, { kind: c.source_kind, name: c.source_name, supplier_id: c.supplier_id }, number);
  return t("itemSources.candidate", { name, stock: stockText(t, c), cost: yen(c.unit_price) });
}

export function CandidateControls({ candidates, disabled = false }: { candidates: ItemCandidatesState; disabled?: boolean }) {
  const { t } = useTranslation();
  const freshLabel = t("inventory.view.freshOnly", { hours: FRESH_WINDOW_HOURS });
  return (
    <Stack direction="row" gap="3">
      <Select
        size="sm"
        aria-label={t("itemSources.conditionAria")}
        data-testid="item-candidate-condition"
        options={[
          { value: "", label: t("itemSources.allStock") },
          ...candidates.conditions.map((c) => ({ value: c.id, label: c.name })),
        ]}
        value={candidates.conditionId}
        disabled={disabled}
        onChange={(e) => candidates.setConditionId(e.target.value)}
      />
      <Stack direction="row" gap="2">
        <Toggle
          checked={candidates.freshOnly}
          onCheckedChange={candidates.setFreshOnly}
          disabled={disabled}
          aria-label={freshLabel}
        />
        <span>{freshLabel}</span>
      </Stack>
    </Stack>
  );
}

const sourceKey = (s: LineSource) => s.row_id ?? `source-${s.source_id}`;

export interface LineItemSourcesProps {
  row: LineItem;
  index: number;
  candidates: ItemCandidatesState;
  onChange: (next: LineItem) => void;
  /** 仕入元がまだ無い行（状態も未定）で1つ目を選ぶ。無ければ選ぶ欄を出さない */
  onChooseFirst?: (candidate: ItemCandidate) => void;
  disabled?: boolean;
}

export function LineItemSources({ row, index, candidates, onChange, onChooseFirst, disabled = false }: LineItemSourcesProps) {
  const { t } = useTranslation();
  const productPath = row.product_id === null ? null : candidates.path({ productId: row.product_id });
  const query = useApiQuery<unknown>(productPath ?? ITEM_CANDIDATES_PATH, { enabled: productPath !== null });
  if (row.product_id === null) return null;

  const all = productPath === null ? [] : candidateItems(query.data);
  const numbers = candidateNumbers(all);
  const label = (c: ItemCandidate) => candidateSummary(t, c, numbers.get(c.row_id) ?? 1);
  const sources = row.sources ?? [];
  const n = index + 1;

  // 状態も仕入元も未定の行（商品のページから渡された行）: 選ぶと状態などが入る
  if (!row.condition) {
    if (!onChooseFirst) return null;
    return (
      <Select
        size="sm"
        aria-label={t("itemSources.firstAria", { n })}
        data-testid={`invoice-item-source-first-${index}`}
        placeholder={t("itemSources.choose")}
        options={all.map((c) => ({ value: c.row_id, label: t("itemSources.withState", { state: c.condition, summary: label(c) }) }))}
        value=""
        disabled={disabled}
        onChange={(e) => {
          const chosen = all.find((c) => c.row_id === e.target.value);
          if (chosen) onChooseFirst(chosen);
        }}
      />
    );
  }

  const compatible = all.filter((c) => isCompatible(row, c));
  const used = new Set(
    sources.flatMap((s) => [s.row_id, s.own_inventory_id === null ? null : `own-${s.own_inventory_id}`]),
  );
  const remaining = compatible.filter((c) => !used.has(c.row_id));
  const storedNumbers = numbersOf(sources, sourceKey, (s) => s.kind === "A_own");
  const setSources = (next: LineSource[]) => onChange({ ...row, sources: next });
  const notice = sourceNotice(row);
  const amount = (value: number) => `${value}${row.unit ?? ""}`;
  const noticeText =
    notice === null
      ? ""
      : notice.kind === "quantityMissing"
        ? t("itemSources.quantityMissing")
        : notice.kind === "overStock"
          ? t("itemSources.overStock", { n: notice.n, stock: amount(notice.stock) })
          : t(`itemSources.${notice.kind}`, { amount: amount(notice.amount) });

  return (
    <Stack direction="column" gap="2">
      {sources.map((source, i) => {
        const current = source.row_id === null ? undefined : compatible.find((c) => c.row_id === source.row_id);
        // 選んである行が候補に無い時は、控えの名前と値段でそのまま出す（D49）
        const currentOption = {
          value: sourceKey(source),
          label: current
            ? label(current)
            : t("itemSources.stored", {
                name: sourceName(t, source, storedNumbers.get(sourceKey(source)) ?? i + 1),
                cost: yen(source.unit_cost),
              }),
        };
        return (
          <Stack key={sourceKey(source)} direction="row" gap="2">
            <Select
              size="sm"
              aria-label={t("itemSources.sourceAria", { n, m: i + 1 })}
              data-testid={`invoice-item-source-${index}-${i}`}
              options={[currentOption, ...remaining.map((c) => ({ value: c.row_id, label: label(c) }))]}
              value={currentOption.value}
              disabled={disabled}
              onChange={(e) => {
                const chosen = remaining.find((c) => c.row_id === e.target.value);
                if (chosen) setSources(sources.map((s, j) => (j === i ? sourceFromCandidate(chosen, s.quantity) : s)));
              }}
            />
            <TextField
              size="sm"
              type="number"
              min={1}
              step={1}
              aria-label={t("itemSources.quantityAria", { n, m: i + 1 })}
              data-testid={`invoice-item-source-qty-${index}-${i}`}
              value={source.quantity === 0 ? "" : source.quantity}
              disabled={disabled}
              onChange={(e) => {
                const value = Math.floor(Number(e.target.value));
                setSources(sources.map((s, j) => (j === i ? { ...s, quantity: value > 0 ? value : 0 } : s)));
              }}
            />
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label={t("itemSources.remove", { n, m: i + 1 })}
              data-testid={`invoice-item-source-remove-${index}-${i}`}
              disabled={disabled || sources.length <= 1}
              onClick={() => setSources(sources.filter((_, j) => j !== i))}
            >
              {t("lineItems.removeRowMark")}
            </Button>
          </Stack>
        );
      })}
      <Button
        type="button"
        variant="ghost"
        size="sm"
        data-testid={`invoice-item-source-add-${index}`}
        disabled={disabled || remaining.length === 0 || sources.length >= MAX_SOURCES}
        onClick={() => setSources([...sources, sourceFromCandidate(remaining[0], newSourceQuantity(row))])}
      >
        {t("itemSources.add")}
      </Button>
      {notice !== null && (
        <span role="status" data-testid={`invoice-item-source-notice-${index}`}>
          {noticeText}
        </span>
      )}
    </Stack>
  );
}

/** backend/app/services/item_sources.py の ItemSourceResponse */
export interface StoredSource {
  id: number;
  source_kind: "A_own" | "B_feed" | "C_manual";
  supplier_id: number | null;
  own_inventory_id: number | null;
  source_name: string | null;
  quantity: number;
  unit_cost: number | null;
  unit: string | null;
  bundle_size: number | null;
  changes?: { code: string; value: number | string | null }[];
}

/** 控えの行を、選び直しの画面の仕入元にする。在庫の上限はサーバーが確かめる */
export function lineSourceFromStored(s: StoredSource): LineSource {
  return {
    row_id: null,
    source_id: s.id,
    quantity: s.quantity,
    kind: s.source_kind,
    name: s.source_name,
    supplier_id: s.supplier_id,
    own_inventory_id: s.own_inventory_id,
    unit_cost: s.unit_cost,
    stock: null,
  };
}

function changeText(t: TFunction, source: StoredSource, itemCondition: string | null, change: { code: string; value: number | string | null }): string {
  const shown = (v: number | string | null) => (v === null || v === "" ? t("itemSources.none") : String(v));
  const pair = (before: string, after: string) => t(`itemSources.change.${change.code}`, { before, after });
  switch (change.code) {
    case "gone":
      return t(source.source_kind === "A_own" ? "itemSources.change.goneOwn" : "itemSources.change.gone");
    case "product":
      return t("itemSources.change.product");
    case "price":
      return pair(yen(source.unit_cost), change.value === null ? t("itemSources.none") : yen(Number(change.value)));
    case "quantity":
      return pair(String(source.quantity), shown(change.value));
    case "unit":
      return pair(shown(source.unit), shown(change.value));
    case "bundle_size":
      return pair(shown(source.bundle_size), shown(change.value));
    case "condition":
      return pair(shown(itemCondition), shown(change.value));
    default:
      return change.code;
  }
}

/** 詳細の画面の仕入元の一覧。知らせは下書きの請求書だけ（サーバーが changes を返す） */
export function StoredSourceList({ sources, condition, unit }: { sources: StoredSource[]; condition: string | null; unit: string | null }) {
  const { t } = useTranslation();
  if (sources.length === 0) return <span>{t("itemSources.unselected")}</span>;
  const numbers = numbersOf(sources, (s) => String(s.id), (s) => s.source_kind === "A_own");
  return (
    <Stack direction="column" gap="1">
      {sources.map((source) => (
        <Stack key={source.id} direction="column" gap="1">
          <span data-testid={`item-source-${source.id}`}>
            {t("itemSources.line", {
              name: sourceName(t, { kind: source.source_kind, name: source.source_name, supplier_id: source.supplier_id }, numbers.get(String(source.id)) ?? 1),
              quantity: `${source.quantity}${unit ?? ""}`,
              cost: yen(source.unit_cost),
            })}
          </span>
          {(source.changes ?? []).length > 0 && (
            <Callout variant="warning" title={t("itemSources.changedTitle")}>
              {(source.changes ?? []).map((change) => (
                <div key={change.code}>{changeText(t, source, condition, change)}</div>
              ))}
            </Callout>
          )}
        </Stack>
      ))}
    </Stack>
  );
}
