/**
 * 在庫表の設定の一覧（列の表示・カスタム条件）。settings-ui-redesign design §3-3・§4。
 * 状態と保存は InventoryPage が持ち、ここは引数を受けて描くだけ。
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import type { MultiSelectOption } from "../../components/MultiSelect";
import { Select } from "../../components/Select";
import { Toggle } from "../../components/Toggle";
import { ACCOUNT_ICONS, INBOX_ACTION_ICONS, NAV_ICONS } from "../../constants/icons";
import { ICON } from "../../constants/iconSizes";
import { usePermissions } from "../../hooks/usePermissions";
import { api } from "../../lib/api";
import { useApiQuery } from "../../lib/query/apiQuery";
import { InventoryConditionSummary, MAX_CUSTOM_CONDITIONS, type InventoryCustomCondition } from "./InventoryConditionForm";
import "./InventorySettingsPanel.css";

const ITEM_SOURCE_SETTINGS_PATH = "/inventory/item-source-settings";

const RESERVATION_TIMINGS = ["on_issue", "on_payment", "on_purchase", "none"] as const;

interface ItemSourceSettings {
  invoice_show_supplier_names: boolean;
  orders_show_supplier_names: boolean;
  reservation_timing?: (typeof RESERVATION_TIMINGS)[number];
}

/** 仕入元名の表示の設定2つ（invoice-order-link D8。在庫表の表示には効かない）と取り置きのタイミング（D2） */
function ItemSourceSettingsSection() {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const canManage = hasPermission("inventory.settings.manage");
  const query = useApiQuery<ItemSourceSettings>(ITEM_SOURCE_SETTINGS_PATH, { enabled: canManage });
  const [saved, setSaved] = useState<ItemSourceSettings | null>(null);
  const [failed, setFailed] = useState(false);
  const current = saved ?? query.data;
  // 権限が無い・読めない時は出さない
  if (!canManage || typeof current?.invoice_show_supplier_names !== "boolean") return null;

  // 送った項目だけが変わる
  const save = async (next: Partial<ItemSourceSettings>) => {
    setFailed(false);
    try {
      setSaved(await api.put<ItemSourceSettings>(ITEM_SOURCE_SETTINGS_PATH, next));
      void query.refetch();
    } catch {
      setFailed(true);
    }
  };
  const rows = [
    ["invoice_show_supplier_names", "inventory.itemSourceSettings.invoice"],
    ["orders_show_supplier_names", "inventory.itemSourceSettings.orders"],
  ] as const;

  return (
    <section className="inventory-settings__section" data-testid="item-source-settings">
      <div className="inventory-settings__heading">
        <span>{t("inventory.itemSourceSettings.title")}</span>
      </div>
      <div className="inventory-settings__help">{t("inventory.itemSourceSettings.help")}</div>
      {rows.map(([key, labelKey]) => (
        <div key={key} className="inventory-settings__row">
          <span className="inventory-settings__row-name">{t(labelKey)}</span>
          <Toggle
            checked={current[key]}
            onCheckedChange={(next) =>
              void save({
                invoice_show_supplier_names: current.invoice_show_supplier_names,
                orders_show_supplier_names: current.orders_show_supplier_names,
                [key]: next,
              })
            }
            aria-label={t(labelKey)}
          />
        </div>
      ))}
      {current.reservation_timing && (
        <Select
          size="sm"
          label={t("inventory.itemSourceSettings.reservationTiming")}
          helperText={t("inventory.itemSourceSettings.reservationTimingHelp")}
          data-testid="reservation-timing"
          options={RESERVATION_TIMINGS.map((value) => ({ value, label: t(`inventory.itemSourceSettings.timing_${value}`) }))}
          value={current.reservation_timing}
          onChange={(e) => void save({ reservation_timing: e.target.value as ItemSourceSettings["reservation_timing"] })}
        />
      )}
      {failed && <div role="alert" className="inventory-settings__error">{t("common.saveError")}</div>}
    </section>
  );
}

interface InventorySettingsPanelProps {
  columns: string[];
  hiddenColumns: string[];
  onToggleColumn: (column: string) => void;
  conditions: InventoryCustomCondition[];
  supplierOptions: MultiSelectOption[];
  onCreate: () => void;
  onEdit: (condition: InventoryCustomCondition) => void;
  onDelete: (condition: InventoryCustomCondition) => void;
}

export function InventorySettingsPanel({
  columns, hiddenColumns, onToggleColumn, conditions, supplierOptions, onCreate, onEdit, onDelete,
}: InventorySettingsPanelProps) {
  const { t } = useTranslation();
  const k = "inventory.customConditions.";
  const LockIcon = ACCOUNT_ICONS.security;
  const TrashIcon = INBOX_ACTION_ICONS.delete;
  const PlusIcon = NAV_ICONS.add;
  // タイトル列は常に出るので、数には必ず含める
  const total = columns.length + 1;
  const shownCount = 1 + columns.filter((column) => !hiddenColumns.includes(column)).length;
  const left = Math.max(0, MAX_CUSTOM_CONDITIONS - conditions.length);

  return (
    <div className="inventory-settings">
      <section className="inventory-settings__section">
        <div className="inventory-settings__heading">
          <span>{t("inventory.settings.columns")}</span>
          <span className="inventory-settings__help">{t("inventory.settings.columnsShown", { count: shownCount, total })}</span>
        </div>
        <div className="inventory-settings__row">
          <span className="inventory-settings__row-name">
            <LockIcon size={ICON.sm} aria-hidden="true" />
            {t("inventory.col.title")}
          </span>
          <span className="inventory-settings__help">{t("inventory.settings.alwaysShown")}</span>
        </div>
        {columns.map((column) => {
          const visible = !hiddenColumns.includes(column);
          return (
            <div key={column} className="inventory-settings__row">
              <span className="inventory-settings__row-name">{t(`inventory.col.${column}`)}</span>
              <span className="inventory-settings__help">
                {t(visible ? "inventory.settings.columnOn" : "inventory.settings.columnOff")}
              </span>
              <Toggle checked={visible} onCheckedChange={() => onToggleColumn(column)} aria-label={t(`inventory.col.${column}`)} />
            </div>
          );
        })}
      </section>

      <section className="inventory-settings__section">
        <div className="inventory-settings__heading">
          <span>{t(`${k}sectionTitle`)}</span>
          <span className="inventory-settings__help">{t(`${k}remaining`, { max: MAX_CUSTOM_CONDITIONS, left })}</span>
        </div>
        <div className="inventory-settings__help">{t(`${k}sectionHelp`)}</div>
        {conditions.map((condition) => (
          <Card key={condition.id} variant="container" density="compact">
            <div className="inventory-settings__condition" data-testid={`inventory-condition-row-${condition.id}`}>
              <Button type="button" variant="ghost" fullWidth onClick={() => onEdit(condition)} data-testid={`inventory-condition-edit-${condition.id}`}>
                <span className="inventory-settings__condition-text">
                  <span>{condition.name}</span>
                  <span className="inventory-settings__help">
                    <InventoryConditionSummary condition={condition} supplierOptions={supplierOptions} emptyText={t(`${k}summaryNone`)} />
                  </span>
                </span>
              </Button>
              <Button type="button" variant="ghost" iconOnly aria-label={t(`${k}deleteAria`, { name: condition.name })} onClick={() => onDelete(condition)}>
                <TrashIcon size={ICON.sm} aria-hidden="true" />
              </Button>
            </div>
          </Card>
        ))}
        <Button type="button" variant="outline" size="sm" disabled={left === 0} onClick={onCreate} data-testid="inventory-condition-create">
          <PlusIcon size={ICON.sm} aria-hidden="true" />
          {t(`${k}create`)}
        </Button>
      </section>

      <ItemSourceSettingsSection />
    </div>
  );
}

/** 一覧の下の欄: 保存の結果（失敗したときは理由） */
export function InventorySettingsFooter({ notice, error }: { notice: string; error: string }) {
  return (
    <div className="inventory-settings__footer">
      {error
        ? <div role="alert" className="inventory-settings__error">{error}</div>
        : <div role="status" className="inventory-settings__help">{notice}</div>}
    </div>
  );
}
