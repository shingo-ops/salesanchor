/**
 * 在庫表に自社在庫を混ぜる（own-inventory-in-list 便1）の画面の試験 (l)〜(o)。値はすべて架空。
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import InventoryPage from './InventoryPage';
import en from '../../locales/en.json';
import { ApiError } from '../../lib/api';
import { queryClient } from '../../lib/query/apiQuery';
import { RealtimeContext, type RealtimeApi, type RealtimeHandler } from '../../lib/realtime/context';

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() }));
vi.mock('../../lib/api', async () => ({
  ...(await vi.importActual<typeof import('../../lib/api')>('../../lib/api')),
  api: mock,
}));
vi.mock('../../contexts/AuthContext', () => ({
  useAuth: () => ({ user: { uid: 'uid-A' }, loading: false }),
}));

const base = {
  product_id: 2, name_en: null, category: null, mark: null, condition: 'New', unit: null, offer_type: 'in_stock',
  status: 'In Stock', note_ja: null, ship_ja: null, merged_count: 1, ship_timing: null, work_code: 'pokemon_booster_box',
  release_date: null, extraction_item_ids: [] as string[],
};
const ownRow = {
  ...base, id: 'own-5', product_name: 'Own card', source_kind: 'A_own', own_inventory_id: 5, supplier_id: null,
  supplier_name: null, unit_price: null, quantity: 7, offered_at: '2026-10-16T08:30:00', posted_at: '2026-10-16T08:30:00',
};
const feedRow = {
  ...base, id: 'f1', product_name: 'Feed card', source_kind: 'B_feed', own_inventory_id: null, supplier_id: 3,
  supplier_name: 'Shop A', unit_price: 100, quantity: 1, offered_at: '2026-10-17T09:05:00',
  posted_at: '2026-10-17T09:05:00', extraction_item_ids: ['item-1'],
};
const ownDetail = {
  id: 5, product_id: 2, product_name_ja: 'Own item JA', product_name_en: 'Own item', product_code: 'OI-5',
  condition: 'New', physical_qty: 10, reserved_qty: 3, available_qty: 7, unit_price: null, status: 'active',
  note_ja: 'shelf B', note_en: null,
};

let detail: () => Promise<unknown> = async () => ownDetail;
let permissions: string[] = [];
let isSuperAdmin = false;
let instance = createInstance();

const urls = () => mock.get.mock.calls.map(([u]) => String(u));
const listCalls = () => urls().filter((u) => u.startsWith('/inventory?'));

let handler: RealtimeHandler = () => undefined;
const realtime: RealtimeApi = {
  clientId: 'me',
  subscribe: (topics, h) => {
    handler = (ev) => {
      if ('reconnected' in ev || topics.includes(ev.topic)) h(ev);
    };
    return () => undefined;
  },
};

const stubMobile = () => {
  Object.defineProperty(window, 'matchMedia', {
    configurable: true,
    writable: true,
    value: (q: string) => ({
      matches: true, media: q, onchange: null,
      addEventListener: () => undefined, removeEventListener: () => undefined,
      addListener: () => undefined, removeListener: () => undefined, dispatchEvent: () => false,
    }),
  });
};

beforeEach(async () => {
  vi.resetAllMocks();
  queryClient.clear();
  detail = async () => ownDetail;
  permissions = [];
  isSuperAdmin = false;
  instance = createInstance();
  await instance.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  mock.get.mockImplementation(async (url: string) => {
    if (url === '/me/permissions') return { permissions, is_super_admin: isSuperAdmin };
    if (url === '/products/tcg-types') return [];
    if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [] };
    if (url.startsWith('/inventory?')) {
      return { items: [ownRow, feedRow], total: 2, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24,
        suppliers: [{ id: 3, name: 'Shop A' }] };
    }
    if (url === '/own-inventory/5') return detail();
    throw new Error(`Unexpected GET ${url}`);
  });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  delete (window as unknown as { matchMedia?: unknown }).matchMedia;
});

async function renderPage() {
  render(
    <RealtimeContext.Provider value={realtime}>
      <I18nextProvider i18n={instance}><MemoryRouter><InventoryPage /></MemoryRouter></I18nextProvider>
    </RealtimeContext.Provider>,
  );
  await screen.findByTestId('inventory-row-own-5');
  await act(async () => { await new Promise((r) => setTimeout(r, 30)); });
}

const openedDialog = async () => {
  const value = await screen.findByText('shelf B');
  return value.closest('[role="dialog"]') as HTMLElement;
};

describe('InventoryPage own stock', () => {
  it('(l) marks only own rows, shows their update time, and "-" for an unregistered price', async () => {
    await renderPage();
    const own = screen.getByTestId('inventory-row-own-5');
    expect(within(own).getByText('Own stock').closest('.comp-badge')).not.toBeNull();
    expect(own.textContent).toContain('2026-10-16 08:30');
    expect(own.textContent).not.toContain('¥');
    const feed = screen.getByTestId('inventory-row-f1');
    expect(within(feed).queryByText('Own stock')).toBeNull();
    expect(feed.textContent).toContain('Shop A');
    expect(feed.textContent).toContain('2026-10-17 09:05');
    expect(feed.textContent).toContain('¥100');
  });

  it('(m) choosing own stock sends supplier_ids=own (PC)', async () => {
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-supplier-filter-button'));
    fireEvent.click(await screen.findByTestId('inventory-supplier-filter-option-own'));
    await waitFor(() => expect(listCalls().pop()).toContain('supplier_ids=own'));
  });

  it('(m) the mobile filter panel also offers own stock', async () => {
    stubMobile();
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-filter-toggle'));
    fireEvent.click(await screen.findByTestId('inventory-supplier-filter-button'));
    fireEvent.click(await screen.findByTestId('inventory-supplier-filter-option-own'));
    await waitFor(() => expect(listCalls().pop()).toContain('supplier_ids=own'));
  });

  it('(m) the shared condition form offers own stock and suppliers', async () => {
    permissions = ['inventory.settings.manage'];
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    fireEvent.click(screen.getByTestId('inventory-condition-suppliers-open'));
    expect(screen.getByTestId('inventory-condition-suppliers-option-3')).toBeTruthy();
    expect(screen.getByTestId('inventory-condition-suppliers-option-own')).toBeTruthy();
  });

  it('saving a condition with own stock sends supplier_include_own, not an "own" supplier id', async () => {
    permissions = ['inventory.settings.manage'];
    mock.put.mockResolvedValue({ hidden_columns: [], custom_conditions: [] });
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    fireEvent.change(screen.getByTestId('inventory-condition-name'), { target: { value: 'Mine' } });
    fireEvent.click(screen.getByTestId('inventory-condition-suppliers-open'));
    fireEvent.click(screen.getByTestId('inventory-condition-suppliers-option-own'));
    fireEvent.click(screen.getByTestId('inventory-condition-suppliers-option-3'));
    expect(screen.getByTestId('inventory-condition-summary').textContent).toContain('Own stock');
    fireEvent.click(screen.getByTestId('inventory-condition-save'));
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/inventory/shared-settings', expect.objectContaining({
      custom_conditions: [expect.objectContaining({ name: 'Mine', supplier_include_own: true, supplier_ids: [3] })],
    })));
  });

  it.each([false, true])('(n) opening an own row reads /own-inventory only (super admin: %s)', async (admin) => {
    isSuperAdmin = admin;
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-row-own-5'));
    const dialog = await openedDialog();
    expect(within(dialog).getByRole('heading', { name: 'Own stock' })).toBeTruthy();
    expect(within(dialog).getByText('Own item')).toBeTruthy();
    expect(within(dialog).getByText('7')).toBeTruthy();
    expect(within(dialog).getByText('-')).toBeTruthy();
    expect(urls()).toContain('/own-inventory/5');
    expect(urls().some((u) => u.startsWith('/inventory/raw-texts') || u.startsWith('/tcg/analysis-results'))).toBe(false);
  });

  it('(n) on mobile the button of an own row opens the same view', async () => {
    stubMobile();
    await renderPage();
    const button = screen.getByTestId('inventory-raw-text-own-5');
    expect(button.getAttribute('aria-label')).toBe('View own stock details');
    fireEvent.click(button);
    const dialog = await openedDialog();
    expect(within(dialog).getByText('Own item')).toBeTruthy();
    expect(urls()).toContain('/own-inventory/5');
    expect(urls().some((u) => u.startsWith('/inventory/raw-texts'))).toBe(false);
  });

  it('(n) a missing own item and other failures have their own texts', async () => {
    detail = () => Promise.reject(new ApiError('x', 404, null));
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-row-own-5'));
    expect(await screen.findByText(en.inventory.ownRowNotFound)).toBeTruthy();
    cleanup();
    queryClient.clear();
    detail = () => Promise.reject(new Error('boom'));
    await renderPage();
    fireEvent.click(screen.getByTestId('inventory-row-own-5'));
    expect(await screen.findByText(en.inventory.ownRowLoadError)).toBeTruthy();
  });

  it('(o) an own.inventory signal reloads the list', async () => {
    vi.spyOn(Math, 'random').mockReturnValue(0);
    await renderPage();
    vi.useFakeTimers();
    const before = listCalls().length;
    act(() => handler({ topic: 'own.inventory', origin: null }));
    await act(async () => { await vi.advanceTimersByTimeAsync(1_600); });
    expect(listCalls().length).toBe(before + 1);
  });
});
