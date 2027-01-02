// design-pdf K1・K2・K4・K5: 請求書の詳細画面の PDF は札つきで読み、番号の名前で保存する
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import InvoiceDetailPage from './InvoiceDetailPage';
import en from '../../locales/en.json';
import { queryClient } from '../../lib/query/apiQuery';

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn(), getBlob: vi.fn() }));
const saveBlobMock = vi.hoisted(() => vi.fn());
vi.mock('../../lib/saveBlob', () => ({ saveBlob: saveBlobMock }));
vi.mock('../../lib/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../../lib/api')>()), api: mock }));
let instance = createInstance();
const tr = (key: string) => String(instance.t(key));
const PDF = new Blob(['%PDF'], { type: 'application/pdf' });

function invoice(over: Record<string, unknown> = {}) {
  return {
    id: 9, invoice_number: 'IN-0009-01', quote_id: null, company_id: 4, currency: 'USD',
    subtotal: 100, shipping_fee: 0, tax_amount: 0, total_amount: 100,
    exchange_rate_jpy: null, exchange_rate_usd: null, amount_jpy: null, amount_usd: null,
    payment_fee_charged: null, payment_method: null, status: 'issued', branch_number: null, erp_key: null,
    issued_at: null, due_date: null, paid_at: null, voided_at: null, void_reason: null, notes: null,
    created_at: '2026-11-24T00:00:00Z', items: [], ship_to_snapshot: null, bill_to_snapshot: null,
    duty_amount: null, fx_rate_snapshot: null, paypal_order_id: 'ORDER-1', paypal_approval_url: null,
    payment_fee: null, paypal_invoicer_view_url: null, paypal_copy_pdf_at: '2026-11-24T00:00:00Z',
    ...over,
  };
}

function setup(data: Record<string, unknown>, permissions: string[] = ['invoices.view']) {
  mock.get.mockImplementation(async (url: string) => {
    if (url === '/me/permissions') return { permissions };
    // invoice-order-link 便1-UI: 下書きの画面と選び直しが読む道（中身は空）
    if (url === '/inventory/shared-settings') return { custom_conditions: [] };
    if (url === '/products/tcg-types') return [];
    if (url.startsWith('/inventory/item-candidates?')) return { items: [] };
    if (url.startsWith('/invoices/draft-context')) return {};
    if (url === '/invoices/9') return data;
    if (url === '/invoices/9/paypal-disputes') return [];
    throw new Error(`Unexpected GET ${url}`);
  });
  render(
    <I18nextProvider i18n={instance}>
      <MemoryRouter initialEntries={['/invoices/9']}>
        <Routes><Route path="/invoices/:id" element={<InvoiceDetailPage />} /></Routes>
      </MemoryRouter>
    </I18nextProvider>,
  );
}

beforeEach(async () => {
  vi.resetAllMocks(); instance = createInstance();
  await instance.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  vi.stubGlobal('fetch', vi.fn(() => { throw new Error('Unexpected network'); }));
  vi.stubGlobal('open', vi.fn(() => { throw new Error('Unexpected window.open'); }));
  mock.post.mockImplementation(() => { throw new Error('Unexpected post'); });
});
afterEach(() => { cleanup(); queryClient.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('InvoiceDetailPage PDF (design-pdf)', () => {
  it('K1: saves the invoice PDF read with the token under the invoice number', async () => {
    mock.getBlob.mockResolvedValue(PDF);
    setup(invoice());
    fireEvent.click(await screen.findByTestId('invoice-detail-download-pdf'));
    await waitFor(() => expect(saveBlobMock).toHaveBeenCalledTimes(1));
    expect(mock.getBlob).toHaveBeenCalledTimes(1);
    expect(mock.getBlob).toHaveBeenCalledWith('/invoices/9/pdf');
    expect(saveBlobMock).toHaveBeenCalledWith(PDF, 'IN-0009-01.pdf');
  });

  it('K2: saves the PayPal copy PDF under the number with the copy suffix', async () => {
    mock.getBlob.mockResolvedValue(PDF);
    setup(invoice());
    fireEvent.click(await screen.findByTestId('invoice-detail-download-copy-pdf'));
    await waitFor(() => expect(saveBlobMock).toHaveBeenCalledTimes(1));
    expect(mock.getBlob).toHaveBeenCalledWith('/invoices/9/paypal-copy-pdf');
    expect(saveBlobMock).toHaveBeenCalledWith(PDF, 'IN-0009-01-paypal-copy.pdf');
  });

  it('K4: shows the download failure message when the PDF cannot be read', async () => {
    mock.getBlob.mockRejectedValue(new Error('HTTP 404'));
    setup(invoice());
    fireEvent.click(await screen.findByTestId('invoice-detail-download-pdf'));
    expect(await screen.findByText(tr('common.downloadFailed'))).toBeTruthy();
    expect(saveBlobMock).not.toHaveBeenCalled();
  });

  it('K5: hides both PDF buttons when the invoice has no number', async () => {
    setup(invoice({ invoice_number: null }));
    expect(await screen.findByText(tr('invoices.paypal.recordTitle'))).toBeTruthy();
    expect(screen.queryByTestId('invoice-detail-download-pdf')).toBeNull();
    expect(screen.queryByTestId('invoice-detail-download-copy-pdf')).toBeNull();
  });
});

// compensation-page: 決済手数料が空の間は入金を登録できない
describe('InvoiceDetailPage payment fee', () => {
  it('needs the fee and sends 0 as entered', async () => {
    mock.post.mockResolvedValue({});
    setup(invoice({ paypal_order_id: null }), ['invoices.view', 'invoices.update']);
    const button = await screen.findByTestId('invoice-detail-pay') as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    const fee = screen.getByLabelText(String(instance.t('invoices.paymentFeeInput', { currency: 'USD' })));
    expect(screen.getByText(tr('financial.costZeroHint'))).toBeTruthy();
    fireEvent.change(fee, { target: { value: '0' } });
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    await waitFor(() => expect(mock.post).toHaveBeenCalledWith('/invoices/9/pay', { payment_fee: '0' }));
  });
});

// invoice-order-link 便1-UI (i): 詳細の仕入元・知らせ・選び直し
describe('InvoiceDetailPage supplier sources (invoice-order-link)', () => {
  const source = (over: Record<string, unknown>) => ({
    id: 1, source_kind: 'B_feed', supplier_id: 3, own_inventory_id: null, source_name: 'Supplier A', quantity: 2, unit_cost: 15000,
    unit: 'box', bundle_size: null, feed_posted_at: null, changes: [], ...over,
  });
  const item = (sources: unknown[]) => ({
    id: 70, product_id: 7, product_name: 'Box A', name_en: null, condition: 'Sealed box', unit: 'box', bundle_size: null,
    quantity: 3, unit_price: 100, weight: 1, subtotal: 300, sources,
  });
  const changes = [
    { code: 'price', value: 17000 }, { code: 'quantity', value: 1 }, { code: 'unit', value: 'pack' },
    { code: 'bundle_size', value: 40 }, { code: 'condition', value: 'Case' }, { code: 'product', value: null },
  ];
  const draft = () => invoice({ status: 'draft', paypal_order_id: null, internal_note: 'staff memo', items: [item([
    source({ changes }),
    source({ id: 2, source_name: 'Supplier B', quantity: 1, changes: [{ code: 'gone', value: null }] }),
    source({ id: 3, source_kind: 'A_own', supplier_id: null, own_inventory_id: 9, source_name: null, quantity: 1, changes: [{ code: 'gone', value: null }] }),
  ])] });

  it('shows every source with its change notices', async () => {
    setup(draft(), ['invoices.view']);
    const row = await screen.findByTestId('invoice-item-sources-70');
    expect(row.textContent).toContain('Supplier A · 2box · ¥15,000');
    const t = (key: string, opts?: Record<string, unknown>) => String(instance.t(`itemSources.change.${key}`, opts));
    expect(row.textContent).toContain(t('price', { before: '¥15,000', after: '¥17,000' }));
    expect(row.textContent).toContain(t('quantity', { before: '2', after: '1' }));
    expect(row.textContent).toContain(t('unit', { before: 'box', after: 'pack' }));
    expect(row.textContent).toContain(t('bundle_size', { before: tr('itemSources.none'), after: '40' }));
    expect(row.textContent).toContain(t('condition', { before: 'Sealed box', after: 'Case' }));
    expect(row.textContent).toContain(t('product'));
    expect(row.textContent).toContain(t('gone'));
    expect(row.textContent).toContain(t('goneOwn'));
  });

  it('reselecting saves kept rows by source_id and says the price does not change', async () => {
    mock.put.mockResolvedValue({});
    setup(draft(), ['invoices.view', 'invoices.create']);
    fireEvent.click(await screen.findByTestId('invoice-item-reselect-70'));
    expect(screen.getByText(tr('itemSources.priceUnchanged'))).toBeTruthy();
    fireEvent.click(screen.getByTestId('invoice-item-source-remove-0-2'));
    fireEvent.change(screen.getByTestId('invoice-item-source-qty-0-0'), { target: { value: '1' } });
    fireEvent.click(screen.getByTestId('item-sources-save'));
    await waitFor(() => expect(mock.put).toHaveBeenCalledWith('/invoices/9/items/70/sources', { sources: [{ source_id: 1, quantity: 1 }, { source_id: 2, quantity: 1 }] }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('a draft can edit the internal note with invoices.update', async () => {
    mock.patch.mockResolvedValue({});
    setup(draft(), ['invoices.view', 'invoices.update']);
    const note = await screen.findByTestId('invoice-detail-internal-note') as HTMLTextAreaElement;
    expect(note.value).toBe('staff memo');
    fireEvent.change(note, { target: { value: 'new memo' } });
    fireEvent.click(screen.getByTestId('invoice-detail-internal-note-save'));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledWith('/invoices/9', { internal_note: 'new memo' }));
  });

  it('after issue everything is read only and an unselected item says so', async () => {
    setup(invoice({ status: 'issued', internal_note: 'staff memo', items: [item([])] }), ['invoices.view', 'invoices.create', 'invoices.update']);
    const row = await screen.findByTestId('invoice-item-sources-70');
    expect(row.textContent).toContain(tr('itemSources.unselected'));
    expect(screen.queryByTestId('invoice-item-reselect-70')).toBeNull();
    expect(screen.queryByTestId('invoice-detail-internal-note')).toBeNull();
    expect(screen.getByText('staff memo', { exact: false })).toBeTruthy();
  });
});
