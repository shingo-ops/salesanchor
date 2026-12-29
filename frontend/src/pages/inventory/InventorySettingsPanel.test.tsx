// invoice-order-link 便1-UI (j): 仕入元名の表示の設定2つ
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { InventorySettingsPanel } from './InventorySettingsPanel';
import en from '../../locales/en.json';
import { queryClient } from '../../lib/query/apiQuery';

const mock = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn() }));
vi.mock('../../lib/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../../lib/api')>()), api: mock }));
let instance = createInstance();
let permissions: string[];
const settings = { invoice_show_supplier_names: true, orders_show_supplier_names: true };

const view = () => render(
  <I18nextProvider i18n={instance}>
    <InventorySettingsPanel columns={[]} hiddenColumns={[]} onToggleColumn={() => {}} conditions={[]} supplierOptions={[]} onCreate={() => {}} onEdit={() => {}} onDelete={() => {}} />
  </I18nextProvider>,
);

beforeEach(async () => {
  vi.resetAllMocks(); instance = createInstance();
  await instance.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  permissions = ['inventory.settings.manage'];
  mock.get.mockImplementation(async (url: string) => {
    if (url === '/me/permissions') return { permissions };
    if (url === '/inventory/item-source-settings') return settings;
    throw new Error(`Unexpected GET ${url}`);
  });
});
afterEach(() => { cleanup(); queryClient.clear(); });

describe('supplier name display settings', () => {
  const labels = en.inventory.itemSourceSettings;

  it('saves each switch with both values', async () => {
    mock.put.mockImplementation(async (_url: string, body: unknown) => body);
    view();
    fireEvent.click(await screen.findByRole('switch', { name: labels.invoice }));
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/inventory/item-source-settings', { ...settings, invoice_show_supplier_names: false }));
    await waitFor(() => expect((screen.getByRole('switch', { name: labels.invoice }) as HTMLInputElement).checked).toBe(false));
    fireEvent.click(screen.getByRole('switch', { name: labels.orders }));
    await waitFor(() => expect(mock.put).toHaveBeenLastCalledWith('/inventory/item-source-settings', { invoice_show_supplier_names: false, orders_show_supplier_names: false }));
    expect(screen.getByText(labels.help)).toBeTruthy();
  });

  // invoice-order-link 便2-UI (k): 取り置きのタイミング
  it('offers four reservation timings and sends only reservation_timing', async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions };
      return { ...settings, reservation_timing: 'on_issue' };
    });
    mock.put.mockImplementation(async (_url: string, body: object) => ({ ...settings, reservation_timing: 'on_issue', ...body }));
    view();
    const select = (await screen.findByTestId('reservation-timing')) as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.value)).toEqual(['on_issue', 'on_payment', 'on_purchase', 'none']);
    fireEvent.change(select, { target: { value: 'on_purchase' } });
    await waitFor(() => expect(mock.put).toHaveBeenCalledExactlyOnceWith('/inventory/item-source-settings', { reservation_timing: 'on_purchase' }));
    await waitFor(() => expect(select.value).toBe('on_purchase'));
  });

  it('is not shown and not read without the management permission', async () => {
    permissions = [];
    view();
    await waitFor(() => expect(mock.get).toHaveBeenCalledWith('/me/permissions'));
    expect(screen.queryByTestId('item-source-settings')).toBeNull();
    expect(mock.get.mock.calls.some(([url]) => url === '/inventory/item-source-settings')).toBe(false);
  });
});
