import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import InventoryPage from './InventoryPage';
import en from '../../locales/en.json';

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() }));
vi.mock('../../lib/api', () => ({ api: mock }));

const row = {
  id: 'r1', product_id: 2, product_name: 'Card', name_en: null, category: null, mark: null,
  condition: 'New', unit: 'BOX', offer_type: null, status: 'sold_out', note_ja: 'memo', ship_ja: 'ship',
  merged_count: 3, posted_at: null, ship_timing: null, supplier_id: 3, supplier_name: 'S',
  unit_price: 10, quantity: null, work_code: 'pokemon_booster_box', offered_at: '', release_date: null,
};

let instance = createInstance();
beforeEach(async () => {
  vi.resetAllMocks();
  instance = createInstance();
  await instance.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  mock.get.mockImplementation(async (url: string) => {
    if (url === '/me/permissions') return { permissions: [] };
    if (url === '/products/tcg-types') return [];
    if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [] };
    if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24 };
    throw new Error(`Unexpected GET ${url}`);
  });
  mock.put.mockResolvedValue({ hidden_columns: [], custom_conditions: [] });
});
afterEach(() => cleanup());

const renderPage = () =>
  render(<I18nextProvider i18n={instance}><MemoryRouter><InventoryPage /></MemoryRouter></I18nextProvider>);

describe('InventoryPage shared settings', () => {
  it('does not read personal settings and always requests unmerged rows', async () => {
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    expect(mock.get.mock.calls.some(([u]) => String(u).startsWith('/inventory?') && String(u).includes('merge_same_post=false'))).toBe(true);
    expect(mock.get.mock.calls.some(([u]) => u === '/me/inventory-filters')).toBe(false);
    expect(screen.getByTestId('inventory-row-r1-merged').textContent).toBe('3 rows');
    expect(screen.getByText('sold_out')).toBeTruthy();
    expect(screen.getByText('memo')).toBeTruthy();
    expect(screen.getByTestId('inventory-expiry-warning').textContent).toContain('18 hours');
  });

  it('gear opens a read-only shared settings drawer without the management permission', async () => {
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
    expect(await screen.findByTestId('inventory-settings-panel')).toBeTruthy();
    expect(screen.queryByPlaceholderText(en.inventory.customConditions.namePlaceholder)).toBeNull();
    expect(screen.queryByTestId('inventory-condition-create')).toBeNull();
    expect(screen.queryByRole('switch')).toBeNull();
    expect(mock.put).not.toHaveBeenCalled();
  });

  it('manager can save a custom condition from the drawer', async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: ['inventory.settings.manage'] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [] };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24 };
      throw new Error(`Unexpected GET ${url}`);
    });
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    fireEvent.change(screen.getByTestId('inventory-condition-name'), { target: { value: 'Low price' } });
    fireEvent.change(screen.getByTestId('inventory-condition-price-min'), { target: { value: '10' } });
    fireEvent.click(screen.getByTestId('inventory-condition-save'));
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/inventory/shared-settings', expect.objectContaining({ custom_conditions: [expect.objectContaining({ name: 'Low price', price_min: 10 })] })));
  });

  it('grouping identical items: the difference fields appear only for balanced and all four values are saved', async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: ['inventory.settings.manage'] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [] };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24 };
      throw new Error(`Unexpected GET ${url}`);
    });
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    fireEvent.change(screen.getByTestId('inventory-condition-name'), { target: { value: 'Grouped' } });
    const save = () => screen.getByTestId('inventory-condition-save') as HTMLButtonElement;
    expect(save().disabled).toBe(true);
    expect(screen.queryByTestId('inventory-condition-collapse-price')).toBeNull();
    fireEvent.click(screen.getByRole('radio', { name: en.inventory.customConditions.collapseMethod.balanced }));
    expect(save().disabled).toBe(false);
    fireEvent.change(screen.getByTestId('inventory-condition-collapse-price'), { target: { value: '500' } });
    fireEvent.change(screen.getByTestId('inventory-condition-collapse-qty'), { target: { value: '3' } });
    fireEvent.click(screen.getByTestId('inventory-condition-collapse-own'));
    fireEvent.click(save());
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/inventory/shared-settings', expect.objectContaining({
      custom_conditions: [expect.objectContaining({ collapse_method: 'balanced', collapse_price_diff: 500, collapse_qty_diff: 3, collapse_show_own: false })],
    })));
  });

  it('deleting a condition saves the remaining conditions', async () => {
    const mk = (id: string, name: string) => ({ id, name, price_min: 10, price_max: null, qty_min: null, qty_max: null, sort_field: null, sort_dir: null, conditions: [], supplier_ids: [] });
    const [a, b] = [mk('a', 'Alpha'), mk('b', 'Beta')];
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: ['inventory.settings.manage'] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [a, b] };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24 };
      throw new Error(`Unexpected GET ${url}`);
    });
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
    const alphaRow = await screen.findByTestId('inventory-condition-row-a');
    fireEvent.click(within(alphaRow).getByRole('button', { name: 'Delete condition "Alpha"' }));
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/inventory/shared-settings', { hidden_columns: [], custom_conditions: [b] }));
  });

  const asManager = (conditions: unknown[] = [], extra: Record<string, unknown> = {}) => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: ['inventory.settings.manage'] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: conditions };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24, ...extra };
      throw new Error(`Unexpected GET ${url}`);
    });
  };
  const openSettings = async () => {
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    fireEvent.click(screen.getByTestId('inventory-settings-open'));
  };
  const cc = en.inventory.customConditions;
  const existing = { id: 'a', name: 'Alpha', price_min: 10, price_max: null, qty_min: null, qty_max: null, sort_field: null, sort_dir: null, conditions: [], supplier_ids: [] };

  it('a column switch saves the hidden column and shows the saved notice', async () => {
    asManager();
    await openSettings();
    fireEvent.click(await screen.findByRole('switch', { name: en.inventory.col.ship }));
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/inventory/shared-settings', { hidden_columns: ['ship'], custom_conditions: [] }));
    expect(await screen.findByText(en.inventory.settings.autoSaved)).toBeTruthy();
  });

  it('the create button switches to the form and back returns to the list', async () => {
    asManager();
    await openSettings();
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    expect(screen.getByTestId('inventory-condition-name')).toBeTruthy();
    fireEvent.click(screen.getByTestId('drawer-back'));
    expect(screen.queryByTestId('inventory-condition-name')).toBeNull();
    expect(screen.getByTestId('inventory-condition-create')).toBeTruthy();
  });

  it('pressing a row opens the edit form with the saved values', async () => {
    asManager([existing]);
    await openSettings();
    fireEvent.click(await screen.findByTestId('inventory-condition-edit-a'));
    expect((screen.getByTestId('inventory-condition-name') as HTMLInputElement).value).toBe('Alpha');
    expect(screen.getByText(cc.editTitle)).toBeTruthy();
    expect((screen.getByTestId('inventory-condition-save') as HTMLButtonElement).disabled).toBe(false);
  });

  it.each([
    ['empty name', '', '10', '', cc.hintName],
    ['no filter', 'New one', '', '', cc.hintNeedOne],
    ['reversed range', 'New one', '20', '10', cc.hintRange],
    ['duplicate name', ' Alpha ', '10', '', cc.hintDuplicate],
  ])('cannot save with %s and shows the reason', async (_case, name, min, max, hint) => {
    asManager([existing]);
    await openSettings();
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    fireEvent.change(screen.getByTestId('inventory-condition-name'), { target: { value: name } });
    fireEvent.change(screen.getByTestId('inventory-condition-price-min'), { target: { value: min } });
    fireEvent.change(screen.getByTestId('inventory-condition-price-max'), { target: { value: max } });
    expect(screen.getByTestId('inventory-condition-hint').textContent).toBe(hint);
    expect((screen.getByTestId('inventory-condition-save') as HTMLButtonElement).disabled).toBe(true);
  });

  it('five selected suppliers show three chips and "+2 more", and x removes one', async () => {
    asManager([], { suppliers: [1, 2, 3, 4, 5].map((id) => ({ id, name: `Sup${id}` })) });
    await openSettings();
    fireEvent.click(await screen.findByTestId('inventory-condition-create'));
    fireEvent.click(screen.getByTestId('inventory-condition-suppliers-open'));
    for (const id of [1, 2, 3, 4, 5]) fireEvent.click(screen.getByTestId(`inventory-condition-suppliers-option-${id}`));
    fireEvent.click(screen.getByTestId('inventory-condition-suppliers-done'));
    expect(screen.getAllByTestId('inventory-condition-suppliers-chips-chip')).toHaveLength(3);
    expect(screen.getByTestId('inventory-condition-suppliers-chips-more').textContent).toBe('+2 more');
    expect(screen.getByTestId('inventory-condition-summary').textContent).toBe('Supplier: Sup1, Sup2, Sup3 +2 more');
    fireEvent.click(screen.getByRole('button', { name: 'Remove Sup1' }));
    expect(screen.getByTestId('inventory-condition-suppliers-chips-more').textContent).toBe('+1 more');
  });

  it('hides the Model column header when hidden_columns contains mark', async () => {
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    expect(screen.queryAllByText('Model').length).toBeGreaterThan(0);
    cleanup();
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: [] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: ['mark'], custom_conditions: [] };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24 };
      throw new Error(`Unexpected GET ${url}`);
    });
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    expect(screen.queryAllByText('Model')).toHaveLength(0);
  });

  const inventoryUrls = () => mock.get.mock.calls.map(([u]) => String(u)).filter((u) => u.startsWith('/inventory?'));
  const lastInventoryUrl = () => inventoryUrls()[inventoryUrls().length - 1] ?? '';
  const setupNewOnly = async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: [] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [{ id: 'new-only', name: 'New only', price_min: null, price_max: null, qty_min: null, qty_max: null, sort_field: null, sort_dir: null, conditions: ['New'], supplier_ids: [] }] };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 18, fresh_window_hours: 24, conditions: ['New'] };
      throw new Error(`Unexpected GET ${url}`);
    });
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    await screen.findByRole('option', { name: 'New only' });
  };
  const chooseCondition = (value: string) =>
    fireEvent.change(screen.getByTestId('inventory-custom-condition'), { target: { value } });
  const conditionValue = () => (screen.getByTestId('inventory-custom-condition') as HTMLSelectElement).value;

  it('selecting a custom condition clears the other fields and queries by the condition', async () => {
    await setupNewOnly();
    fireEvent.change(screen.getByTestId('inventory-price-min'), { target: { value: '99' } });
    await waitFor(() => expect(lastInventoryUrl()).toContain('price_min=99'));
    chooseCondition('new-only');
    await waitFor(() => expect(lastInventoryUrl()).toContain('condition_in=New'));
    expect((screen.getByTestId('inventory-price-min') as HTMLInputElement).value).toBe('');
    expect(lastInventoryUrl()).not.toContain('price_min');
  });

  it('fields set after selecting a custom condition combine with it', async () => {
    await setupNewOnly();
    chooseCondition('new-only');
    fireEvent.change(screen.getByTestId('inventory-price-min'), { target: { value: '99' } });
    await waitFor(() => expect(inventoryUrls().some((u) => u.includes('condition_in=New') && u.includes('price_min=99'))).toBe(true));
    expect(conditionValue()).toBe('new-only');
  });

  it('choosing the placeholder removes the custom condition', async () => {
    await setupNewOnly();
    chooseCondition('new-only');
    await waitFor(() => expect(lastInventoryUrl()).toContain('condition_in=New'));
    chooseCondition('');
    await waitFor(() => expect(lastInventoryUrl()).not.toContain('condition_in'));
  });

  it('reset removes the custom condition', async () => {
    await setupNewOnly();
    chooseCondition('new-only');
    await waitFor(() => expect(lastInventoryUrl()).toContain('condition_in=New'));
    fireEvent.click(screen.getByTestId('inventory-reset-sort'));
    await waitFor(() => expect(lastInventoryUrl()).not.toContain('condition_in'));
    expect(conditionValue()).toBe('');
  });

  it('requests fresh_only=true and merge_same_post=false by default (nothing saved)', async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions: [] };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [] };
      if (url.startsWith('/inventory?')) return { items: [row], total: 1, page: 1, per_page: 50, window_hours: 48, fresh_window_hours: 24 };
      throw new Error(`Unexpected GET ${url}`);
    });
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    const urls = mock.get.mock.calls.map(([u]) => String(u)).filter((u) => u.startsWith('/inventory?'));
    expect(urls[0]).toContain('merge_same_post=false');
    expect(urls[0]).toContain('fresh_only=true');
    // 24時間以内が ON のときの注記は、24 と 48 の小さい方
    expect(screen.getByTestId('inventory-expiry-warning').textContent).toContain('24 hours');
  });

  it('fresh toggle: pressed by default, click refetches with fresh_only=false on page 1 and does not PATCH', async () => {
    renderPage();
    await screen.findByTestId('inventory-row-r1');
    const toggle = await screen.findByTestId('inventory-fresh-toggle');
    await waitFor(() => expect((toggle as HTMLButtonElement).disabled).toBe(false));
    expect(toggle.getAttribute('aria-pressed')).toBe('true');
    expect(toggle.textContent).toBe('Last 24 h');
    fireEvent.click(toggle);
    await waitFor(() => expect(toggle.getAttribute('aria-pressed')).toBe('false'));
    await waitFor(() =>
      expect(mock.get.mock.calls.some(([u]) => String(u).startsWith('/inventory?page=1&') && String(u).includes('fresh_only=false'))).toBe(true),
    );
    expect(screen.getByTestId('inventory-expiry-warning').textContent).toContain('18 hours');
    expect(mock.patch.mock.calls.some(([, b]) => 'fresh_only' in (b as object))).toBe(false);
  });
});
