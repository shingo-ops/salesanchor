/**
 * RemovableChips — ストーリーカタログ
 */
import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { RemovableChips } from "./RemovableChips";

const meta: Meta<typeof RemovableChips> = {
  title: "Components/RemovableChips",
  component: RemovableChips,
  parameters: { layout: "centered" },
  tags: ["autodocs"],
};
export default meta;

type Story = StoryObj<typeof RemovableChips>;

function Demo({ count }: { count: number }) {
  const [items, setItems] = useState(
    Array.from({ length: count }, (_, i) => ({ value: String(i), label: `仕入元${i + 1}` })),
  );
  return (
    <RemovableChips
      items={items}
      onRemove={(value) => setItems((prev) => prev.filter((item) => item.value !== value))}
      removeLabel={(label) => `${label}を外す`}
      moreLabel={(n) => `ほか${n}件`}
      testId="story-removable-chips"
    />
  );
}

export const Two: Story = { render: () => <Demo count={2} /> };
export const Many: Story = { render: () => <Demo count={5} /> };
