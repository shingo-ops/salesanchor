/**
 * 返品の検品の窓（order-returns 便4a-UI）。
 * ※ 開いた時に API で読むため、Storybook では読み込み中の形になる（通信はしない）。
 */
import type { Meta, StoryObj } from "@storybook/react-vite";
import { MemoryRouter } from "react-router-dom";
import { OrderReturnsModal } from "./OrderReturnsModal";

const meta: Meta<typeof OrderReturnsModal> = {
  title: "Pages/OrderReturnsModal",
  component: OrderReturnsModal,
  parameters: { layout: "fullscreen" },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
};
export default meta;

type Story = StoryObj<typeof OrderReturnsModal>;

export const Loading: Story = {
  args: { orderId: 1, orderNumber: "ORD-001", onClose: () => {} },
};
