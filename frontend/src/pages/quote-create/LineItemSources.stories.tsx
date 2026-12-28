/**
 * 仕入元の選択と分割の部品（invoice-order-link 便1-UI）。候補は作り物で、通信はしない。
 */
import type { Meta, StoryObj } from "@storybook/react-vite";
import { CandidateControls, LineItemSources, StoredSourceList } from "./LineItemSources";
import { emptyRow } from "./lineItems";
import type { ItemCandidatesState } from "./useItemCandidates";

const candidates: ItemCandidatesState = {
  conditions: [],
  conditionId: "",
  setConditionId: () => {},
  freshOnly: true,
  setFreshOnly: () => {},
  categories: [],
  path: () => null,
  search: async () => [],
  defaultPrice: async () => null,
};

const source = {
  row_id: "r1", source_id: null, quantity: 2, kind: "B_feed" as const, name: "Supplier A",
  supplier_id: 1, own_inventory_id: null, unit_cost: 15000, stock: 3,
};

const meta: Meta = {
  title: "Pages/LineItemSources",
  parameters: { layout: "padded" },
};
export default meta;

type Story = StoryObj;

export const Split: Story = {
  render: () => (
    <LineItemSources
      row={{ ...emptyRow(), product_id: 1, product_name: "Box", condition: "Sealed box", unit: "box", quantity: 5, sources: [source, { ...source, row_id: "r2", name: "Supplier B", quantity: 1 }] }}
      index={0}
      candidates={candidates}
      onChange={() => {}}
    />
  ),
};

export const Controls: Story = {
  render: () => <CandidateControls candidates={candidates} />,
};

export const Stored: Story = {
  render: () => (
    <StoredSourceList
      condition="Sealed box"
      unit="box"
      sources={[{ id: 1, source_kind: "B_feed", supplier_id: 1, own_inventory_id: null, source_name: "Supplier A", quantity: 2, unit_cost: 15000, unit: "box", bundle_size: null, changes: [{ code: "price", value: 16000 }] }]}
    />
  ),
};
