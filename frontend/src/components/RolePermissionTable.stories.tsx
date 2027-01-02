/**
 * RolePermissionTable — ロールの権限の表（ADR-144 金型）
 */
import type { Meta, StoryObj } from "@storybook/react-vite";
import { RolePermissionTable, type RolePermission } from "./RolePermissionTable";

const permissions: RolePermission[] = [
  { id: 1, key: "dashboard.view", resource: "dashboard", action: "view", description: "dashboard.view", category: "report" },
  { id: 2, key: "leads.view", resource: "leads", action: "view", description: "leads.view", category: "lead" },
  { id: 3, key: "leads.update", resource: "leads", action: "update", description: "leads.update", category: "lead" },
];

const meta: Meta<typeof RolePermissionTable> = {
  title: "Components/RolePermissionTable",
  component: RolePermissionTable,
  parameters: { layout: "padded" },
  tags: ["autodocs"],
};
export default meta;

type Story = StoryObj<typeof RolePermissionTable>;

export const Editable: Story = {
  args: { permissions, selectedIds: new Set([1, 2]), editable: true, onChange: () => {} },
};

export const ReadOnly: Story = {
  args: { permissions, selectedIds: new Set([1, 2]), editable: false, onChange: () => {} },
};
