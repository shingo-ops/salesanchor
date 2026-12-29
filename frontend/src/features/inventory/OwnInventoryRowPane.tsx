/**
 * 在庫表の自社在庫の行を開いたときの中身（読むだけ。own-inventory-in-list）。
 * 値は自社在庫の受け口（GET /own-inventory/{id}）から読む。原文・解析は読まない。
 */
import { useTranslation } from "react-i18next";
import { Callout } from "../../components/Callout";
import { Drawer } from "../../components/Drawer";
import { ReadOnlyField } from "../../components/ReadOnlyField";
import { Stack } from "../../components/Stack";
import { LoadingBlock } from "../../components/loading";
import { ApiError } from "../../lib/api";
import { useApiQuery } from "../../lib/query/apiQuery";
import type { components } from "../../api/generated/schema";
import type { InventoryRow } from "./inventoryColumns";

type OwnInventoryRow = components["schemas"]["OwnInventoryResponse"];

interface Props {
  row: InventoryRow;
  onClose: () => void;
}

export function OwnInventoryRowPane({ row, onClose }: Props) {
  const { t, i18n } = useTranslation();
  const { data, error } = useApiQuery<OwnInventoryRow>(`/own-inventory/${row.own_inventory_id}`);
  const english = data && i18n?.language?.startsWith("en") ? data.product_name_en : null;
  const notFound = error instanceof ApiError && error.status === 404;

  return (
    <Drawer open title={t("inventory.ownInventory")} onClose={onClose}>
      <Stack gap="4">
        {!data && !error && <LoadingBlock />}
        {notFound && <Callout variant="info" title={t("inventory.ownRowNotFound")} />}
        {error && !notFound && <Callout variant="warning" title={t("inventory.ownRowLoadError")} />}
        {data && !error && (
          <>
            <ReadOnlyField
              label={t("ownInventory.col.product")}
              value={english || data.product_name_ja || data.product_code || String(data.product_id)}
            />
            <ReadOnlyField label={t("ownInventory.col.condition")} value={data.condition} />
            <ReadOnlyField label={t("ownInventory.physicalQty")} value={data.physical_qty} />
            <ReadOnlyField label={t("ownInventory.reservedQty")} value={data.reserved_qty} />
            <ReadOnlyField
              label={t("ownInventory.reservedBreakdown")}
              value={t("ownInventory.reservedBreakdownValue", { order: data.order_reserved_qty, manual: data.manual_reserved_qty })}
            />
            <ReadOnlyField
              label={t("ownInventory.availableQty")}
              value={data.available_qty ?? data.physical_qty - data.reserved_qty}
            />
            <ReadOnlyField
              label={t("ownInventory.col.unitPrice")}
              value={data.unit_price != null ? Number(data.unit_price).toLocaleString() : "-"}
            />
            <ReadOnlyField label={t("ownInventory.noteJa")} value={data.note_ja} />
          </>
        )}
      </Stack>
    </Drawer>
  );
}
