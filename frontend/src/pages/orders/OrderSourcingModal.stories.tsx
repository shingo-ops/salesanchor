/**
 * 仕入れ中ページ（invoice-order-link 便2-UI）。
 * ※ 開いた時に API で読むため、Storybook では読み込み中の形になる（通信はしない）。
 */
import type { Meta, StoryObj } from "@storybook/react-vite";
import { MemoryRouter } from "react-router-dom";
import { OrderSourcingModal } from "./OrderSourcingModal";

const meta: Meta<typeof OrderSourcingModal> = {
  title: "Pages/OrderSourcingModal",
  component: OrderSourcingModal,
  parameters: { layout: "fullscreen" },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
};
export default meta;

type Story = StoryObj<typeof OrderSourcingModal>;

export const Loading: Story = {
  args: { orderId: 1, orderNumber: "ORD-001", onClose: () => {} },
};
