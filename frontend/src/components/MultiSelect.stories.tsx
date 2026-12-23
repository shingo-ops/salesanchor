/**
 * MultiSelect — ストーリーカタログ
 */
import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { MultiSelect } from "./MultiSelect";

const OPTIONS = [
  { value: "a", label: "仕入元A" },
  { value: "b", label: "仕入元B" },
  { value: "c", label: "仕入元C" },
];

const meta: Meta<typeof MultiSelect> = {
  title: "Components/MultiSelect",
  component: MultiSelect,
  parameters: { layout: "centered" },
  tags: ["autodocs"],
};
export default meta;

type Story = StoryObj<typeof MultiSelect>;

function Demo({ initial }: { initial: string[] }) {
  const [selected, setSelected] = useState<string[]>(initial);
  return (
    <MultiSelect
      label="仕入元"
      options={OPTIONS}
      selected={selected}
      onChange={setSelected}
      clearLabel="選択をクリア"
      allLabel="すべて"
      countLabel={(n) => `${n}件選択中`}
      testId="story-multiselect"
    />
  );
}

export const Empty: Story = { render: () => <Demo initial={[]} /> };
export const One: Story = { render: () => <Demo initial={["b"]} /> };
export const Many: Story = { render: () => <Demo initial={["a", "c"]} /> };

function RowDemo({ initial }: { initial: string[] }) {
  const [selected, setSelected] = useState<string[]>(initial);
  const [open, setOpen] = useState(false);
  return (
    <div style={{ width: "320px" }}>
      <MultiSelect
        layout="row"
        label="仕入元"
        options={OPTIONS}
        selected={selected}
        onChange={setSelected}
        clearLabel="選択をクリア"
        allLabel="すべて"
        countLabel={(n) => `${n}件選択中`}
        testId="story-multiselect-row"
        onOpen={() => setOpen((v) => !v)}
      />
      {open && (
        <MultiSelect
          layout="inline"
          label="仕入元"
          options={OPTIONS}
          selected={selected}
          onChange={setSelected}
          clearLabel="選択をクリア"
          allLabel="すべて"
          countLabel={(n) => `${n}件選択中`}
          emptyLabel="見つかりません"
          testId="story-multiselect-row-options"
        />
      )}
    </div>
  );
}

const PICKER_OPTIONS = Array.from({ length: 12 }, (_, i) => ({ value: String(i), label: `仕入元${i + 1}` }));

function PickerDemo({ initial }: { initial: string[] }) {
  const [selected, setSelected] = useState<string[]>(initial);
  return (
    <div style={{ width: "var(--drawer-panel-w-default)" }}>
      <MultiSelect
        layout="picker"
        label="仕入元"
        options={PICKER_OPTIONS}
        selected={selected}
        onChange={setSelected}
        clearLabel="選択をクリア"
        allLabel="すべて"
        countLabel={(n) => `${n}件選択中`}
        searchPlaceholder="名前で探す"
        openLabel="選択"
        doneLabel="決定"
        selectedLabel={(n) => `${n}件えらび中`}
        noteLabel={(total, shown) => `全${total}件中 ${shown}件 ・ えらんだ物が上に来ます`}
        noMatchLabel="見つかりません"
        chipRemoveLabel={(name) => `${name}を外す`}
        moreLabel={(n) => `ほか${n}件`}
        testId="story-multiselect-picker"
      />
    </div>
  );
}

export const Picker: Story = { render: () => <PickerDemo initial={[]} /> };
export const PickerWithSelection: Story = { render: () => <PickerDemo initial={["1", "3", "5", "7", "9"]} /> };

export const Row: Story = { render: () => <RowDemo initial={[]} /> };
export const RowWithSelection: Story = { render: () => <RowDemo initial={["a", "c"]} /> };
