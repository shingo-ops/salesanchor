/**
 * /inventory — 在庫表（最終ユーザー向けビュー / ADR-093）。
 *
 * LINE 解析の配信行を表示（ADR-1014）。super admin は行クリックで解析パネル（原文・Gemini 抽出・システム解析）。
 * 列: 型番 / タイトル(日上・英下) / 状態 / 形態 / 在庫・予約 / 数量 / 単価 / 仕入元(掲載時刻)。
 * - 全列で昇順/降順ソート（バックエンド）。左端「リセット」でデフォルト(タイトル昇順)に戻る。
 * - カテゴリー絞り込み（プルダウン）＋検索（Enter で即時）＋提供者（選んだ仕入元だけ・保存しない）＋会社共通の表示列設定。
 * - 編集/削除は持たない（管理者は /super-admin/inventory-offers・商品マスタは /admin/products）。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { PageLayout } from "../../components/PageLayout";
import { HoverCardHost } from "../../components/HoverCard";
import InventoryFilterPanel from "./InventoryFilterPanel";
import InventoryToolbar, { SORT_MENU_VALUES, buildSortOptions, buildTypeOptions, inventoryChoiceRow } from "./InventoryToolbar";
import { Button } from "../../components/Button";
import { Checkbox } from "../../components/Checkbox";
import { TextFieldControl } from "../../components/TextField";
import { ContentToolbarRange } from "../../components/ContentToolbar";
import { MultiSelect } from "../../components/MultiSelect";
import { SelectControl } from "../../components/Select";
import { HeaderButton } from "../../components/HeaderButton";
import { Drawer } from "../../components/Drawer";
import { useIsMobile } from "../../hooks/useIsMobile";
import { PAGE_ICONS } from "../../constants/icons";
import { ICON } from "../../constants/iconSizes";
import { DataTable } from "../../components/DataTable";
import { Tabs } from "../../components/Tabs";
import { buildInventoryColumns, buildInventoryRawTextColumn } from "../../features/inventory/inventoryColumns";
import { fmtOfferedAt } from "../../features/inventory/inventoryFormat";
import type { InventoryRow } from "../../features/inventory/inventoryColumns";
import { InventoryRowDrawer } from "../../features/inventory/InventoryRowDrawer";
import { useSuperAdmin } from "../../hooks/useSuperAdmin";
import { usePermissions } from "../../hooks/usePermissions";
import { useExpiryRefresh } from "../../hooks/useExpiryRefresh";
import { REALTIME_DEBOUNCE_MS, useRealtimeRefresh } from "../../hooks/useRealtimeRefresh";
import { TOPICS } from "../../lib/realtime/topics";

interface SupplierFacet {
  id: number;
  name: string | null;
}

interface InventoryListResponse {
  items: InventoryRow[];
  total: number;
  page: number;
  per_page: number;
  suppliers?: SupplierFacet[];
  categories?: string[];
  conditions?: string[];
  units?: string[];
  window_hours?: number | null;
  fresh_window_hours?: number;
  next_expiry_in_seconds?: number | null;
}

interface InventoryCustomCondition {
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
}

interface InventorySharedSettings {
  hidden_columns: string[];
  custom_conditions: InventoryCustomCondition[];
}

type ConditionDraft = Omit<InventoryCustomCondition, "id">;
const emptyConditionDraft = (): ConditionDraft => ({
  name: "", price_min: null, price_max: null, qty_min: null, qty_max: null,
  sort_field: null, sort_dir: null, conditions: [], supplier_ids: [],
});

const PER_PAGE = 50;

/** タブに常時出す主な3つ（type_master.code）。それ以外は「その他」プルダウンへ。
 *  閲覧ページ viewerFilter.ts の MAIN_SERIES・GAS index.html の MAIN_SERIES と対応（名前を変えたら両方直す） */
const MAIN_TCG_CODES: readonly string[] = ["pokemon_booster_box", "one_piece", "dragon_ball"];

// 種別・並び替えのパネル（design.md 4-3）。絞り込みドロワー（showFilterPanel）とは別物
type InventoryChoicePanel = "none" | "series" | "sort";


// 表示条件「在庫・予約」の選択肢（固定 2 値）。
const OFFER_TYPES = ["in_stock", "pre_order"] as const;

// 数量/単価フィルタ用に、入力文字列を 0 以上の整数へ正規化（小数・不正値は無視）。
// backend は int(ge=0) のため、小数や負値をそのまま送ると 422 になるのを防ぐ。
const toNonNegInt = (s: string): number | null => {
  const n = Number(s);
  return s.trim() !== "" && Number.isFinite(n) && n >= 0 ? Math.floor(n) : null;
};

// title(タイトル) は識別子のため常時表示。下記は列トグル対象。
const HIDEABLE_COLUMNS = [
  "mark", "condition", "quantity", "unitPrice", "supplier", "note", "ship",
];

// ADR-1016 改訂 2026-11-02: 在庫が変わった合図で、ほかの画面と同じ 1.5 秒待って読み直す。
// 同じ合図が全員に同時に届くので、ページごとに 0〜1 秒ずらして読み直しが一度に集まらないようにする
const INVENTORY_TOPICS = [TOPICS.tcgInventory] as const;
const INVENTORY_REFRESH_JITTER_MS = 1_000;
// 行が外れる時刻の読み直しのずれは改訂 2026-10-19 のまま 0〜3 秒
const INVENTORY_EXPIRY_JITTER_MS = 3_000;

export default function InventoryPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const [refreshDebounceMs] = useState(
    () => REALTIME_DEBOUNCE_MS + Math.floor(Math.random() * INVENTORY_REFRESH_JITTER_MS),
  );
  const [expiryJitterMs] = useState(() => Math.floor(Math.random() * INVENTORY_EXPIRY_JITTER_MS));
  const [nextExpirySeconds, setNextExpirySeconds] = useState<number | null>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [items, setItems] = useState<InventoryRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [searchQ, setSearchQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [category, setCategory] = useState("");
  const [sortField, setSortField] = useState("release_date");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [activeTab, setActiveTab] = useState<string>("pokemon_booster_box");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // 一時的な表示フィルタ（保存しない）
  const [showFilterPanel, setShowFilterPanel] = useState(false);
  const [filterEnabled, setFilterEnabled] = useState(false);
  // 提供者（選んだ仕入元だけ表示。保存しない＝開くたびに空＝全員）
  const [selectedSupplierIds, setSelectedSupplierIds] = useState<string[]>([]);
  const isMobile = useIsMobile();
  const { isSuperAdmin } = useSuperAdmin();
  const [drawerRow, setDrawerRow] = useState<InventoryRow | null>(null);
  const [hiddenCategories, setHiddenCategories] = useState<Set<string>>(new Set());
  const [supplierFacet, setSupplierFacet] = useState<SupplierFacet[]>([]);
  const [categoryFacet, setCategoryFacet] = useState<string[]>([]);
  // ADR-093 表示条件: 状態/形態/区分の複数選択（選択したもののみ表示。未選択なら全件）+ 数量/単価の範囲。
  const [showConditions, setShowConditions] = useState<Set<string>>(new Set());
  const [showUnits, setShowUnits] = useState<Set<string>>(new Set());
  const [showOfferTypes, setShowOfferTypes] = useState<Set<string>>(new Set());
  const [qtyMin, setQtyMin] = useState("");
  const [qtyMax, setQtyMax] = useState("");
  const [priceMin, setPriceMin] = useState("");
  const [priceMax, setPriceMax] = useState("");
  const [conditionFacet, setConditionFacet] = useState<string[]>([]);
  const [unitFacet, setUnitFacet] = useState<string[]>([]);
  // 「24時間以内」だけ出す（既定 ON）。保存しない（開き直すと ON に戻る。GAS と同じ）。
  const [freshOnly, setFreshOnly] = useState(true);
  const [freshWindowHours, setFreshWindowHours] = useState<number | undefined>(undefined);
  const [showSettings, setShowSettings] = useState(false);
  const [sharedSettings, setSharedSettings] = useState<InventorySharedSettings>({ hidden_columns: [], custom_conditions: [] });
  const [settingsError, setSettingsError] = useState("");
  const [editingConditionId, setEditingConditionId] = useState<string | null>(null);
  const [conditionDraft, setConditionDraft] = useState<ConditionDraft>(emptyConditionDraft);
  const [windowHours, setWindowHours] = useState<number | null | undefined>(undefined);
  // 中分類マスタ（type_master.code → 日本語名）。カテゴリー列を日本語表示するために使う。
  const [tcgTypes, setTcgTypes] = useState<{ code: string; name_ja: string }[]>([]);
  // 種別・並び替えのパネル（design.md 4-3。閲覧ページ InventoryView.tsx の choicePanel と同じ作り）。
  // Drawer は InventoryToolbar.tsx ではなくここ（親のページ）が持つ（表示専用部品の契約を守る）
  const [choicePanel, setChoicePanel] = useState<InventoryChoicePanel>("none");
  const { hasPermission } = usePermissions();
  const canManageSettings = hasPermission("inventory.settings.manage");
  const openChoicePanel = (p: "series" | "sort") => setChoicePanel(p);
  const closeChoicePanel = () => setChoicePanel("none");

  const totalPages = useMemo(() => (total === 0 ? 1 : Math.ceil(total / PER_PAGE)), [total]);
  // カテゴリーは常にコード順（文字コード昇順）で左から並べる（プルダウン・詳細フィルタ共通）。
  const sortedCategories = useMemo(() => [...categoryFacet].sort(), [categoryFacet]);
  const colVisible = useCallback(
    (c: string) => !sharedSettings.hidden_columns.includes(c),
    [sharedSettings.hidden_columns],
  );
  // 種別の選択肢（design.md 4-3・審査 H3）: 「すべて」＋ MAIN_TCG_CODES（定数3件・常に先頭）＋
  // それ以外の tcgTypes。tcgTypes が空（取得失敗）でも主要3件は必ず出る＝今までのタブと同じ保証。
  const typeOptions = useMemo(
    () => buildTypeOptions(MAIN_TCG_CODES, tcgTypes, t("common.all")),
    [tcgTypes, t],
  );
  // 種別ボタンの文字（design.md 4-2）: 「すべて」はそのまま、それ以外は上の一覧から引く
  // （見つからなければ code のまま＝今のタブのラベルと同じ規則）。
  const currentTypeLabel = activeTab === "all"
    ? t("common.all")
    : typeOptions.find((o) => o.code === activeTab)?.name ?? activeTab;
  // 並び替えの3択（PC の sortMenu とパネルの行が同じ一覧を見る。design.md 4-2）。
  const sortOptions = useMemo(() => buildSortOptions(t), [t]);
  const sortMenuValue = `${sortField}:${sortDir}`;
  const isCustomSort = SORT_MENU_VALUES.includes(sortMenuValue);
  // 並び替えボタンの文字（design.md 4-2）: 3択のどれかなら名前、そうでなければ「並び替え」
  // （＝「既定」を選ぶと文字は「並び替え」に戻る。審査 M1）。
  const currentSortLabel = isCustomSort
    ? sortOptions.find((o) => o.value === sortMenuValue)?.label ?? t("inventory.sortMenu.placeholder")
    : t("inventory.sortMenu.placeholder");

  const columns = useMemo(() => {
    const base = buildInventoryColumns({ t, colVisible, fmtOfferedAt });
    // スマホのカードだけに「原文」ボタン列を足す（PC は列数が変わらない）。行クリックは今のまま無効。
    if (!isMobile) return base;
    return [...base, buildInventoryRawTextColumn({ t, onOpen: setDrawerRow })];
  }, [t, colVisible, isMobile]);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQ(searchQ), 250);
    return () => clearTimeout(timer);
  }, [searchQ]);

  // 古い応答で新しい応答を上書きしないための要求番号
  const loadSeqRef = useRef<number>(0);

  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    setError("");
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("per_page", String(PER_PAGE));
      params.set("sort", sortField);
      params.set("order", sortDir);
      params.set("merge_same_post", "false");
      params.set("fresh_only", freshOnly ? "true" : "false");
      if (debouncedQ.trim()) params.set("q", debouncedQ.trim());
      if (category) params.set("category", category);
      if (activeTab !== "all") params.set("work_code", activeTab);
      if (selectedSupplierIds.length > 0) params.set("supplier_ids", selectedSupplierIds.join(","));
      if (filterEnabled && hiddenCategories.size > 0) {
        params.set("hide_categories", Array.from(hiddenCategories).join(","));
      }
      // コンディション・数量・単価はツールバーの入力で、有効化スイッチに関わらず常に適用する。
      if (showConditions.size > 0) params.set("condition_in", Array.from(showConditions).join(","));
      // ADR-093 表示条件（形態・在庫/予約はフィルタ有効時のみ適用）
      if (filterEnabled && showUnits.size > 0) params.set("unit_in", Array.from(showUnits).join(","));
      if (filterEnabled && showOfferTypes.size > 0) params.set("offer_type_in", Array.from(showOfferTypes).join(","));
      const qmin = toNonNegInt(qtyMin);
      const qmax = toNonNegInt(qtyMax);
      const pmin = toNonNegInt(priceMin);
      const pmax = toNonNegInt(priceMax);
      if (qmin !== null) params.set("qty_min", String(qmin));
      if (qmax !== null) params.set("qty_max", String(qmax));
      if (pmin !== null) params.set("price_min", String(pmin));
      if (pmax !== null) params.set("price_max", String(pmax));
      const d = await api.get<InventoryListResponse>(`/inventory?${params.toString()}`);
      if (seq !== loadSeqRef.current) return;
      setItems(d.items);
      setTotal(d.total);
      setWindowHours(d.window_hours);
      setFreshWindowHours(d.fresh_window_hours);
      setNextExpirySeconds(d.next_expiry_in_seconds ?? null);
      if (d.suppliers) setSupplierFacet(d.suppliers);
      if (d.categories) setCategoryFacet(d.categories);
      if (d.conditions) setConditionFacet(d.conditions);
      if (d.units) setUnitFacet(d.units);
    } catch (e) {
      if (seq !== loadSeqRef.current) return;
      setError(e instanceof Error ? e.message : t("common.fetchError"));
    } finally {
      if (seq === loadSeqRef.current) {
        setLoading(false);
        setLoadCount((c) => c + 1);
      }
    }
  }, [page, sortField, sortDir, activeTab, debouncedQ, category, filterEnabled, freshOnly, selectedSupplierIds, hiddenCategories, showConditions, showUnits, showOfferTypes, qtyMin, qtyMax, priceMin, priceMax, t]);

  useEffect(() => {
    void load();
  }, [load]);

  useRealtimeRefresh(INVENTORY_TOPICS, () => {
    void load();
  }, { debounceMs: refreshDebounceMs });

  useExpiryRefresh(nextExpirySeconds, () => {
    void load();
  }, expiryJitterMs, loadCount);

  // 種別マスタを取得（カテゴリー列の日本語表示用）。
  useEffect(() => {
    let cancelled = false;
    api
      .get<{ code: string; name_ja: string }[]>("/products/tcg-types")
      .then((d) => { if (!cancelled) setTcgTypes(d); })
      .catch(() => { /* 取得失敗時は生の category 表示にフォールバック */ });
    return () => { cancelled = true; };
  }, []);

  // 会社共通の設定だけを初回ロードする。個人設定は読まない。
  useEffect(() => {
    let cancelled = false;
    api
      .get<InventorySharedSettings>("/inventory/shared-settings")
      .then((settings) => { if (!cancelled) setSharedSettings(settings); })
      .catch(() => { /* 取得失敗時は全列表示・条件なし */ });
    return () => {
      cancelled = true;
    };
  }, []);


  // リセット: 検索語・カテゴリー絞り込み・ソートを既定（発売日の早い順）に戻す。
  const resetAll = () => {
    setSearchQ("");
    setDebouncedQ("");
    setCategory("");
    setSortField("release_date");
    setSortDir("desc");
    setPage(1);
  };
  // Enter は 250ms の待ちを飛ばしてすぐ検索する（検索ボタンは無い）
  const runSearch = () => {
    setDebouncedQ(searchQ);
    setPage(1);
  };
  // 並び替えの変更（PC の select とスマホのパネルの3択が両方呼ぶ。design.md 4-3）。
  // value が空（＝「既定」）なら release_date:desc に戻す。
  const onSortMenuChange = (value: string) => {
    const [field, dir] = value.split(":");
    if (!field) {
      setSortField("release_date");
      setSortDir("desc");
    } else {
      setSortField(field);
      setSortDir(dir === "asc" ? "asc" : "desc");
    }
    setPage(1);
  };
  // 期間の注記に出す時間: 24時間以内が ON なら、その窓と掲載期間の小さい方（掲載期間が 0 なら 24時間側）。
  const noticeHours =
    freshOnly && freshWindowHours !== undefined
      ? windowHours && windowHours > 0 ? Math.min(freshWindowHours, windowHours) : freshWindowHours
      : windowHours;
  // 注記の文言の組み立て（windowHours による3通りの出し分け。design.md 4-5・1文字も変えない）。
  // PC は Tabs の end、スマホは詳細フィルタの中、どちらも同じ文言を使う（同時には出ない）。
  const noticeContent =
    windowHours === undefined
      ? null
      : windowHours === null
        ? t("inventory.distributionOff")
        : noticeHours === 0
          ? t("inventory.windowUnlimited")
          : t("inventory.expiryWarning", { hours: noticeHours });
  // スマホだけ: 詳細フィルタの中に移した注記（design.md 4-5）。white-space: nowrap を外し、
  // .inventory-notice を当てて折り返す（PC 側の Tabs end は別に組み立てる＝ nowrap のまま）。
  const mobileNotice = (
    <p data-testid="inventory-expiry-warning" className="inventory-notice">
      {"※"}
      {noticeContent}
    </p>
  );
  // 種別のパネルの行（design.md 4-3）: typeOptions（「すべて」＋主要3件＋その他）をそのまま並べる。
  const seriesChoiceRows = typeOptions.map((o) =>
    inventoryChoiceRow({
      name: "inventory-type-choice",
      value: o.code,
      checked: activeTab === o.code,
      testId: `inventory-type-option-${o.code}`,
      label: o.name,
      pick: () => {
        setActiveTab(o.code);
        setPage(1);
        closeChoicePanel();
      },
    }),
  );
  // 並び替えのパネルの行（design.md 4-3）: 先頭「既定」＋3択。既定の値は release_date:desc。
  const sortChoiceRows = [
    inventoryChoiceRow({
      name: "inventory-sort-choice",
      value: "release_date:desc",
      checked: !isCustomSort,
      testId: "inventory-sort-option-release_date:desc",
      label: t("inventory.sortMenu.default"),
      pick: () => {
        onSortMenuChange("");
        closeChoicePanel();
      },
    }),
    ...sortOptions.map((o) =>
      inventoryChoiceRow({
        name: "inventory-sort-choice",
        value: o.value,
        checked: sortMenuValue === o.value,
        testId: `inventory-sort-option-${o.value}`,
        label: o.label,
        pick: () => {
          onSortMenuChange(o.value);
          closeChoicePanel();
        },
      }),
    ),
  ];

  const onSupplierChange = (next: string[]) => {
    setSelectedSupplierIds(next);
    setPage(1);
  };
  const onConditionChange = (next: string[]) => {
    setShowConditions(new Set(next));
    setPage(1);
  };
  const onFreshToggle = () => { setFreshOnly((v) => !v); setPage(1); };
  // 「詳細フィルタ」の文字に出す、効いている絞り込みの数（design.md 4-5。閲覧ページ
  // InventoryView.tsx の filterActiveCount と同じ数え方をそのまま写す）。
  const filterActiveCount =
    (freshOnly ? 1 : 0) +
    (selectedSupplierIds.length > 0 ? 1 : 0) +
    (showConditions.size > 0 ? 1 : 0) +
    (priceMin || priceMax ? 1 : 0) +
    (qtyMin || qtyMax ? 1 : 0);
  const supplierOptions = supplierFacet.map((s) => ({ value: String(s.id), label: s.name ?? `#${s.id}` }));
  const toggleHiddenCategory = (c: string) => {
    setHiddenCategories((prev) => {
      const next = new Set(prev);
      if (next.has(c)) next.delete(c);
      else next.add(c);
      return next;
    });
    setPage(1);
  };
  const saveSharedSettings = async (next: InventorySharedSettings): Promise<boolean> => {
    setSettingsError("");
    try {
      const saved = await api.put<InventorySharedSettings>("/inventory/shared-settings", next);
      setSharedSettings(saved);
      return true;
    } catch {
      setSettingsError(t("common.saveError"));
      return false;
    }
  };
  const toggleSharedColumn = (column: string) => {
    const hidden = sharedSettings.hidden_columns.includes(column)
      ? sharedSettings.hidden_columns.filter((value) => value !== column)
      : [...sharedSettings.hidden_columns, column];
    void saveSharedSettings({ ...sharedSettings, hidden_columns: hidden });
  };
  const saveCondition = async () => {
    const name = conditionDraft.name.trim();
    if (!name) return;
    const condition: InventoryCustomCondition = {
      id: crypto.randomUUID(),
      ...conditionDraft,
      name,
    };
    const customConditions = editingConditionId
      ? sharedSettings.custom_conditions.map((value) => value.id === editingConditionId ? { ...condition, id: value.id } : value)
      : [...sharedSettings.custom_conditions, condition];
    const ok = await saveSharedSettings({ ...sharedSettings, custom_conditions: customConditions });
    if (!ok) return;
    setEditingConditionId(null);
    setConditionDraft(emptyConditionDraft());
  };
  const applyCustomCondition = (id: string) => {
    const condition = sharedSettings.custom_conditions.find((value) => value.id === id);
    if (!condition) return;
    if (condition.supplier_ids.length) setSelectedSupplierIds(condition.supplier_ids.map(String));
    if (condition.conditions.length) setShowConditions(new Set(condition.conditions));
    if (condition.price_min !== null) setPriceMin(String(condition.price_min));
    if (condition.price_max !== null) setPriceMax(String(condition.price_max));
    if (condition.qty_min !== null) setQtyMin(String(condition.qty_min));
    if (condition.qty_max !== null) setQtyMax(String(condition.qty_max));
    if (condition.sort_field && condition.sort_dir) {
      setSortField(condition.sort_field);
      setSortDir(condition.sort_dir);
    }
    setPage(1);
  };
  const draftHasFilter = conditionDraft.price_min !== null || conditionDraft.price_max !== null
    || conditionDraft.qty_min !== null || conditionDraft.qty_max !== null
    || conditionDraft.sort_field !== null || conditionDraft.conditions.length > 0 || conditionDraft.supplier_ids.length > 0;

  return (
    <PageLayout
      navKey="nav.inventory"
      subtitleKey="inventory.view.subtitle"
      headerAction={
        <HeaderButton
          variant="icon"
          aria-label={t("inventory.settings.open")}
          data-testid="inventory-settings-open"
          onClick={() => setShowSettings(true)}
        >
          <PAGE_ICONS.settingsSolid size={ICON.md} aria-hidden="true" />
        </HeaderButton>
      }
    >
      <Drawer open={showSettings} onClose={() => setShowSettings(false)} title={t("inventory.settings.title")}>
        <div data-testid="inventory-settings-panel">
          <p>{t("inventory.settings.sharedDescription")}</p>
          {canManageSettings && <>
            <div>{t("inventory.settings.columns")}</div>
            {HIDEABLE_COLUMNS.map((column) => (
              <Checkbox key={column} label={t(`inventory.col.${column}`)} checked={!sharedSettings.hidden_columns.includes(column)} onChange={() => toggleSharedColumn(column)} />
            ))}
            <div>{t("inventory.customConditions.manage")}</div>
            <TextFieldControl value={conditionDraft.name} onChange={(event) => setConditionDraft((draft) => ({ ...draft, name: event.target.value }))} placeholder={t("inventory.customConditions.name")} />
            <ContentToolbarRange minValue={conditionDraft.price_min == null ? "" : String(conditionDraft.price_min)} maxValue={conditionDraft.price_max == null ? "" : String(conditionDraft.price_max)} onMinChange={(value) => setConditionDraft((draft) => ({ ...draft, price_min: toNonNegInt(value) }))} onMaxChange={(value) => setConditionDraft((draft) => ({ ...draft, price_max: toNonNegInt(value) }))} minPlaceholder={t("inventory.range.priceMin")} maxPlaceholder={t("inventory.range.priceMax")} minAriaLabel={t("inventory.range.priceMin")} maxAriaLabel={t("inventory.range.priceMax")} testIdPrefix="inventory-condition-price" />
            <ContentToolbarRange minValue={conditionDraft.qty_min == null ? "" : String(conditionDraft.qty_min)} maxValue={conditionDraft.qty_max == null ? "" : String(conditionDraft.qty_max)} onMinChange={(value) => setConditionDraft((draft) => ({ ...draft, qty_min: toNonNegInt(value) }))} onMaxChange={(value) => setConditionDraft((draft) => ({ ...draft, qty_max: toNonNegInt(value) }))} minPlaceholder={t("inventory.range.qtyMin")} maxPlaceholder={t("inventory.range.qtyMax")} minAriaLabel={t("inventory.range.qtyMin")} maxAriaLabel={t("inventory.range.qtyMax")} testIdPrefix="inventory-condition-qty" />
            <MultiSelect testId="inventory-condition-conditions" label={t("inventory.conditionFilter.label")} options={conditionFacet.map((value) => ({ value, label: value }))} selected={conditionDraft.conditions} onChange={(conditions) => setConditionDraft((draft) => ({ ...draft, conditions }))} clearLabel={t("inventory.conditionFilter.clear")} allLabel={t("inventory.conditionFilter.all")} countLabel={(count) => t("inventory.conditionFilter.count", { count })} />
            <MultiSelect testId="inventory-condition-suppliers" label={t("inventory.supplierFilter.label")} options={supplierOptions} selected={conditionDraft.supplier_ids.map(String)} onChange={(supplierIds) => setConditionDraft((draft) => ({ ...draft, supplier_ids: supplierIds.map(Number) }))} clearLabel={t("inventory.supplierFilter.clear")} allLabel={t("inventory.supplierFilter.all")} countLabel={(count) => t("inventory.supplierFilter.count", { count })} />
            <SelectControl size="sm" value={conditionDraft.sort_field && conditionDraft.sort_dir ? `${conditionDraft.sort_field}:${conditionDraft.sort_dir}` : ""} onChange={(event) => { const [sort_field, sort_dir] = event.target.value.split(":"); setConditionDraft((draft) => ({ ...draft, sort_field: sort_field || null, sort_dir: sort_field ? (sort_dir === "asc" ? "asc" : "desc") : null })); }} options={buildSortOptions(t)} placeholder={t("inventory.sortMenu.placeholder")} />
            <Button type="button" variant="secondary" size="sm" disabled={!conditionDraft.name.trim() || !draftHasFilter || (!editingConditionId && sharedSettings.custom_conditions.length >= 6)} onClick={() => void saveCondition()}>{editingConditionId ? t("common.save") : t("inventory.customConditions.add")}</Button>
            {sharedSettings.custom_conditions.map((condition) => (
              <div key={condition.id}>
                <span>{condition.name}</span>
                <Button type="button" variant="secondary" size="sm" onClick={() => { const { id: _id, ...draft } = condition; setEditingConditionId(condition.id); setConditionDraft(draft); }}>{t("common.edit")}</Button>
                <Button type="button" variant="secondary" size="sm" onClick={() => void saveSharedSettings({ ...sharedSettings, custom_conditions: sharedSettings.custom_conditions.filter((value) => value.id !== condition.id) })}>{t("common.delete")}</Button>
              </div>
            ))}
          </>}
          {settingsError && <div role="alert">{settingsError}</div>}
        </div>
      </Drawer>
      {error && (
        <div className="error-message" role="alert" data-testid="inventory-error">
          {error}
        </div>
      )}

      {/* ツールバー（PC は2段・スマホは1段。InventoryToolbar） */}
      <InventoryToolbar
        isMobile={isMobile}
        searchQ={searchQ}
        onSearchChange={(v) => { setSearchQ(v); setPage(1); }}
        onSearchEnter={runSearch}
        onReset={resetAll}
        freshOnly={freshOnly}
        freshWindowHours={freshWindowHours}
        onFreshToggle={onFreshToggle}
        sortField={sortField}
        sortDir={sortDir}
        onSortMenuChange={onSortMenuChange}
        currentTypeLabel={currentTypeLabel}
        currentSortLabel={currentSortLabel}
        onOpenChoice={openChoicePanel}
        supplierOptions={supplierOptions}
        selectedSupplierIds={selectedSupplierIds}
        onSupplierChange={onSupplierChange}
        customConditions={sharedSettings.custom_conditions}
        onCustomConditionChange={applyCustomCondition}
        conditionFacet={conditionFacet}
        showConditions={showConditions}
        onConditionChange={onConditionChange}
        qtyMin={qtyMin}
        setQtyMin={(v) => { setQtyMin(v); setPage(1); }}
        qtyMax={qtyMax}
        setQtyMax={(v) => { setQtyMax(v); setPage(1); }}
        priceMin={priceMin}
        setPriceMin={(v) => { setPriceMin(v); setPage(1); }}
        priceMax={priceMax}
        setPriceMax={(v) => { setPriceMax(v); setPage(1); }}
        filterEnabled={filterEnabled}
        showFilterPanel={showFilterPanel}
        onFilterPanelToggle={() => setShowFilterPanel((v) => !v)}
        filterActiveCount={filterActiveCount}
      />

      {/* フィルタ ポップアップ（モバイルの一時的な絞り込み） */}
      {showFilterPanel && (
        <InventoryFilterPanel
          filterEnabled={filterEnabled}
          setFilterEnabled={setFilterEnabled}
          setPage={setPage}
          sortedCategories={sortedCategories}
          hiddenCategories={hiddenCategories}
          toggleHiddenCategory={toggleHiddenCategory}
          showSupplierSelect={isMobile}
          supplierOptions={supplierOptions}
          selectedSupplierIds={selectedSupplierIds}
          onSupplierChange={onSupplierChange}
          conditionFacet={conditionFacet}
          showConditions={showConditions}
          unitFacet={unitFacet}
          showUnits={showUnits}
          setShowUnits={setShowUnits}
          offerTypes={OFFER_TYPES}
          showOfferTypes={showOfferTypes}
          setShowOfferTypes={setShowOfferTypes}
          onConditionChange={onConditionChange}
          qtyMin={qtyMin}
          setQtyMin={setQtyMin}
          qtyMax={qtyMax}
          setQtyMax={setQtyMax}
          priceMin={priceMin}
          setPriceMin={setPriceMin}
          priceMax={priceMax}
          setPriceMax={setPriceMax}
          freshOnly={freshOnly}
          onFreshToggle={onFreshToggle}
          freshWindowHours={freshWindowHours}
          onReset={resetAll}
          onClose={() => setShowFilterPanel(false)}
          notice={mobileNotice}
        />
      )}

      <div
        className="loading-indicator"
        data-testid="inventory-loading"
        aria-live="polite"
        aria-hidden={!loading}
        style={{ minHeight: "1.5rem", visibility: loading ? "visible" : "hidden" }}
      >
        {t("common.loading")}
      </div>

      {/* TCG種別タブ: すべて/ポケモン/ワンピース/ドラゴンボール＋その他プルダウン＋注記（右端）。表にくっつける。
          スマホでは描かない（design.md 4-1。種別は inventory-tab-select のパネルへ、注記は詳細フィルタの中へ） */}
      {!isMobile && (
        <Tabs
          variant="underline"
          size="md"
          items={[
            { key: "all", label: t("common.all") },
            ...MAIN_TCG_CODES.map((code) => ({ key: code, label: tcgTypes.find((tt) => tt.code === code)?.name_ja ?? code })),
          ]}
          activeKey={activeTab === "all" || MAIN_TCG_CODES.includes(activeTab) ? activeTab : ""}
          onChange={(key) => { setActiveTab(key); setPage(1); }}
          extra={
            tcgTypes.filter((tt) => !MAIN_TCG_CODES.includes(tt.code)).length > 0 ? (
              <SelectControl
                variant="tab"
                value={activeTab === "all" || MAIN_TCG_CODES.includes(activeTab) ? "" : activeTab}
                onChange={(e) => { if (e.target.value) { setActiveTab(e.target.value); setPage(1); } }}
                aria-label={t("inventory.filter.otherTypes")}
              >
                <option value="">{t("inventory.filter.otherTypes")}</option>
                {tcgTypes
                  .filter((tt) => !MAIN_TCG_CODES.includes(tt.code))
                  .map((tt) => (
                    <option key={tt.code} value={tt.code}>{tt.name_ja}</option>
                  ))}
              </SelectControl>
            ) : undefined
          }
          end={
            <p
              data-testid="inventory-expiry-warning"
              style={{ margin: 0, fontSize: "var(--font-xs)", color: "var(--text-secondary)", whiteSpace: "nowrap" }}
            >
              {"※"}
              {noticeContent}
            </p>
          }
        />
      )}

      {/* 種別・並び替えのパネル（design.md 4-3）。スマホだけにマウントする（PC に増やすと
          supplier-drawer / drawer-close が PC にも1枚増える＝審査 M4） */}
      {isMobile && (
        <Drawer
          open={choicePanel !== "none"}
          onClose={closeChoicePanel}
          title={choicePanel === "sort" ? t("inventory.sortMenu.placeholder") : t("inventory.typeSelect")}
        >
          <div className="inventory-choice-list">
            {choicePanel === "sort" ? sortChoiceRows : seriesChoiceRows}
          </div>
        </Drawer>
      )}

      <DataTable
        columns={columns}
        data={items}
        rowKey={(it) => it.id}
        rowTestId={(it) => `inventory-row-${it.id}`}
        onRowClick={!isMobile ? (row) => setDrawerRow(row) : undefined}
        sortKey={sortField}
        sortDir={sortDir}
        onSort={(key, dir) => { setSortField(key); setSortDir(dir); setPage(1); }}
        page={page}
        hasNextPage={page < totalPages}
        onPageChange={setPage}
        prevPageLabel={t("common.previous")}
        nextPageLabel={t("common.next")}
        pageInfo={t("inventory.pageOf", { page, total: totalPages, count: total })}
        paginationTestIds={{ prev: "inventory-prev", next: "inventory-next", label: "inventory-pagination-label" }}
        paginationDisabled={loading}
        stickyHeader
        fitToWidth
        mobileCards
        attachedTop={!isMobile}
        emptyState={t("inventory.noResults")}
      />
      {drawerRow && <InventoryRowDrawer row={drawerRow} isSuperAdmin={isSuperAdmin} onClose={() => setDrawerRow(null)} onChanged={() => { void load(); }} />}
      <HoverCardHost />
    </PageLayout>
  );
}
