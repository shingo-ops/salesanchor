/**
 * Chip — デザイントークンカタログ (ADR-067 / ADR-144 §4)
 *
 * 選択切り替えピル型ボタン金型の通常・選択中・並べた状態を確認する。
 */
import type { Meta, StoryObj } from '@storybook/react-vite'
import { Chip } from './Chip'

const meta: Meta<typeof Chip> = {
  title: 'Components/Chip',
  component: Chip,
  parameters: { layout: 'padded' },
  tags: ['autodocs'],
}
export default meta

type Story = StoryObj<typeof Chip>

export const Default: Story = {
  name: '通常',
  args: { children: 'すべて' },
}

export const Active: Story = {
  name: '選択中',
  args: { children: '未読', active: true },
}

export const Group: Story = {
  name: '並べた状態（絞り込みの選択肢）',
  render: () => (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)' }}>
      <Chip active>すべて</Chip>
      <Chip>見込み</Chip>
      <Chip>商談中</Chip>
      <Chip>既存顧客</Chip>
    </div>
  ),
}
