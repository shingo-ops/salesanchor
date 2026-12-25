/**
 * SingleSelectMenu — ストーリーカタログ
 */
import type { Meta, StoryObj } from "@storybook/react-vite";
import { SingleSelectMenu } from "./SingleSelectMenu";

const OPTIONS = [
  { value: "a", label: "条件A" },
  { value: "b", label: "条件B" },
  { value: "c", label: "条件C" },
];

const meta: Meta<typeof SingleSelectMenu> = {
  title: "Components/SingleSelectMenu",
  component: SingleSelectMenu,
  parameters: { layout: "centered" },
  tags: ["autodocs"],
};
export default meta;

type Story = StoryObj<typeof SingleSelectMenu>;

export const WithOptions: Story = {
  render: () => (
    <SingleSelectMenu
      label="カスタム条件"
      options={OPTIONS}
      onSelect={() => {}}
      emptyLabel="保存した条件はありません"
      testId="story-singleselect"
    />
  ),
};

export const Empty: Story = {
  render: () => (
    <SingleSelectMenu
      label="カスタム条件"
      options={[]}
      onSelect={() => {}}
      emptyLabel="保存した条件はありません"
      testId="story-singleselect-empty"
    />
  ),
};
