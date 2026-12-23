import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import InventoryPage from '../pages/inventory/InventoryPage';
import ProductsPage from '../pages/products/ProductsPage';
import QuotesPage from '../pages/quotes/QuotesPage';
import en from '../locales/en.json';
import { queryClient } from '../lib/query/apiQuery';

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }));
vi.mock('../lib/api', () => ({ api }));
let instance = createInstance();
const permissions = ['products.update', 'products.create'];
function wrap(node: React.ReactNode) { return <I18nextProvider i18n={instance}><MemoryRouter>{node}</MemoryRouter></I18nextProvider>; }
function expectVariant(node: HTMLElement, variant: 'primary' | 'secondary') { expect(node.classList.contains(`comp-btn--${variant}`)).toBe(true); expect(node.classList.contains('comp-btn--tab')).toBe(false); }

beforeEach(async () => {
  vi.resetAllMocks(); instance = createInstance();
  await instance.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  vi.stubGlobal('fetch', vi.fn(() => { throw new Error('Unexpected network'); }));
});
afterEach(() => { cleanup(); queryClient.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('five real-page dynamic Button migrations', () => {
  it('Inventory mobile filter button starts off and only changes its expanded state', async () => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: true, media: query, onchange: null,
      addEventListener: vi.fn(), removeEventListener: vi.fn(), addListener: vi.fn(), removeListener: vi.fn(), dispatchEvent: vi.fn(),
    }));
    api.get.mockImplementation(async (url: string) => {
      if (url === '/me/permissions') return { permissions };
      if (url === '/products/tcg-types') return [];
      if (url === '/inventory/shared-settings') return { hidden_columns: [], custom_conditions: [] };
      if (url.startsWith('/inventory?')) return { items: [], total: 0, page: 1, per_page: 50 };
      throw new Error(`Unexpected GET ${url}`);
    });
    render(wrap(<InventoryPage />)); const toggle = await screen.findByTestId('inventory-filter-toggle');
    expect(toggle.classList.contains('comp-btn--ghost')).toBe(true); expect(toggle.getAttribute('aria-pressed')).toBe('false'); expect(toggle.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(toggle); expect(toggle.getAttribute('aria-expanded')).toBe('true'); expect(toggle.getAttribute('aria-pressed')).toBe('false');
  });

  it('Products reorder condition changes real-page state and variant', async () => {
    api.get.mockImplementation(async (url: string) => { if (url === '/me/permissions') return { permissions }; if (url === '/products/tcg-types') return []; if (url === '/products/attribute-options') return {}; if (url.startsWith('/products?')) return []; throw new Error(`Unexpected GET ${url}`); });
    render(wrap(<ProductsPage />)); const toggle = await screen.findByTestId('products-reorder-toggle'); expectVariant(toggle, 'secondary'); expect(toggle.getAttribute('aria-pressed')).toBe('false'); fireEvent.click(toggle); expectVariant(toggle, 'primary'); expect(toggle.getAttribute('aria-pressed')).toBe('true'); expect(screen.getByTestId('products-reorder-hint')).toBeTruthy();
  });

  it('Quotes all-status condition changes on the real filter', async () => {
    api.get.mockImplementation(async (url: string) => { if (url === '/quotes') return []; throw new Error(`Unexpected GET ${url}`); });
    render(wrap(<QuotesPage />)); const all = await screen.findByTestId('quotes-filter-all'); expectVariant(all, 'primary'); fireEvent.click(screen.getByTestId('quotes-filter-draft')); expectVariant(all, 'secondary'); expect(screen.getByTestId('quotes-filter-draft').getAttribute('aria-pressed')).toBe('true');
  });
});
