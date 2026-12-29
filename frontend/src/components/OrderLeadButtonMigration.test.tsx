import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import OrdersPage from '../pages/orders/OrdersPage';
import LeadsPage from '../pages/leads/LeadsPage';
import en from '../locales/en.json';
import { queryClient } from '../lib/query/apiQuery';

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }));
vi.mock('../lib/api', () => ({ api: mock, ApiError: class extends Error { constructor(message: string, public status: number) { super(message); } } }));
let instance = createInstance();
const tr = (key: string) => String(instance.t(key));
const order = { id: 9, company_id: 4, contact_id: 5, invoice_id: null, order_number: 'ORD-9', total_amount: 100, currency: 'JPY', status: 'awaiting_payment', paid_at: null, notes: 'old', created_at: '', updated_at: '', company_name: 'Company', contact_display_name: 'Contact', shipping_city: null, shipping_country_code: null, shipping_carrier: null, tracking_number: null, shipping_country: null, invoice_number: null, reservation_timing: null, shipped_at: null, trouble_reason: null };
const lead = { id: 7, lead_code: 'L7', customer_name: 'Fixture Lead', email: null, phone: null, status: 'lead', type: null, notes: null, country: null, company_name: null, channel_type: null, initiative: null, temperature: null, estimated_scale: null, customer_type: null, response_speed: null, monthly_forecast: null, created_at: '', updated_at: '', close_reason_memo: null, close_reasons: [] };
let orderRows: typeof order[] = [];
let leadRows = [lead];
let permissions: string[] = [];
function wrap(node: React.ReactNode) { return <I18nextProvider i18n={instance}><MemoryRouter>{node}</MemoryRouter></I18nextProvider>; }
function deferred() { let resolve!: (v: unknown) => void; let reject!: (e: Error) => void; const promise = new Promise((res, rej) => { resolve = res; reject = rej; }); return { promise, resolve, reject }; }

beforeEach(async () => {
  vi.resetAllMocks(); orderRows = []; leadRows = [lead]; permissions = ['orders.create', 'orders.update', 'orders.delete', 'customers.view', 'leads.convert']; instance = createInstance();
  await instance.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url === '/api/v1/leads/stream') return { ok: true, body: new ReadableStream({ start() {} }) };
    throw new Error('Unexpected network');
  }));
  mock.get.mockImplementation(async (url: string) => {
    if (url === '/me/permissions') return { permissions };
    if (url.startsWith('/orders/group-counts')) return { counts: {}, total: orderRows.length };
    if (url.startsWith('/orders?')) return orderRows;
    if (url === '/companies?per_page=100') return [{ id: 4, company_code: 'C4', name: 'Company' }];
    if (url === '/contacts?company_id=4&per_page=100') return [{ id: 5, contact_code: 'P5', display_name: 'Contact', surname: null, given_name: null, primary_email: null, is_primary_contact: true }];
    if (url === '/leads') return leadRows;
    if (url === '/countries' || url.startsWith('/channel-masters') || url === '/close-reasons?type=lost') return [];
    throw new Error('Unexpected GET ' + url);
  });
  mock.post.mockImplementation(() => { throw new Error('Unexpected POST'); });
  mock.patch.mockImplementation(() => { throw new Error('Unexpected PATCH'); });
  mock.delete.mockImplementation(() => { throw new Error('Unexpected DELETE'); });
});
afterEach(() => { cleanup(); queryClient.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const openEdit = async () => { fireEvent.click(await screen.findByRole('button', { name: tr('common.edit') })); return screen.getByRole('dialog', { name: tr('orders.editOrder') }); };
const notesOf = (dialog: HTMLElement) => within(dialog).getByTestId('order-edit-notes') as HTMLTextAreaElement;
const updateOf = (dialog: HTMLElement) => within(dialog).getByRole('button', { name: tr('common.update') }) as HTMLButtonElement;
const editClosed = () => expect(screen.queryByRole('dialog', { name: tr('orders.editOrder') })).toBeNull();

describe('order and lead action Button migration', () => {
  it('(j) has no new, delete, paid or purchased button even with every permission', async () => {
    orderRows = [order]; render(wrap(<OrdersPage />)); await screen.findByRole('button', { name: tr('common.edit') });
    expect(screen.queryByRole('button', { name: /new order|delete|paid|sourced/i })).toBeNull();
    expect(document.querySelector('[data-testid^="mark-"]')).toBeNull();
    expect(mock.get.mock.calls.some(c => /\/orders\/9\/(shipping|purchase)$/.test(String(c[0])))).toBe(false);
  });

  it('shows the empty message when there are no orders', async () => {
    render(wrap(<OrdersPage />)); expect(await screen.findByText(tr('orders.noOrders'))).toBeTruthy();
  });

  it('edits only the four fields and PATCHes only what changed, then reloads', async () => {
    orderRows = [order]; mock.patch.mockResolvedValue({}); render(wrap(<OrdersPage />));
    const dialog = await openEdit(); expect(dialog.querySelectorAll('input')).toHaveLength(3); expect(dialog.querySelectorAll('textarea')).toHaveLength(1); expect(dialog.querySelector('select')).toBeNull();
    const before = mock.get.mock.calls.filter(c => String(c[0]).startsWith('/orders?')).length;
    fireEvent.change(within(dialog).getByTestId('order-edit-tracking_number'), { target: { value: 'TRK-1' } }); fireEvent.click(updateOf(dialog));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledExactlyOnceWith('/orders/9', { tracking_number: 'TRK-1' }));
    await waitFor(editClosed);
    await waitFor(() => expect(mock.get.mock.calls.filter(c => String(c[0]).startsWith('/orders?'))).toHaveLength(before + 1));
  });

  it('sends nothing when nothing changed, and sends an emptied field as null', async () => {
    orderRows = [order]; mock.patch.mockResolvedValue({}); render(wrap(<OrdersPage />));
    fireEvent.click(updateOf(await openEdit())); editClosed(); expect(mock.patch).not.toHaveBeenCalled();
    const dialog = await openEdit(); fireEvent.change(notesOf(dialog), { target: { value: '' } }); fireEvent.click(updateOf(dialog));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledExactlyOnceWith('/orders/9', { notes: null }));
  });

  it('order edit retains values on failure and retries', async () => {
    orderRows = [order]; mock.patch.mockRejectedValueOnce(new Error('Edit failure')).mockResolvedValueOnce({}); render(wrap(<OrdersPage />));
    const dialog = await openEdit(); fireEvent.change(notesOf(dialog), { target: { value: 'Retry edit' } }); fireEvent.click(updateOf(dialog));
    expect(await screen.findByText('Edit failure')).toBeTruthy(); expect(notesOf(dialog).value).toBe('Retry edit'); fireEvent.click(updateOf(dialog));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledTimes(2)); await waitFor(editClosed);
  });

  it('order edit cancel, close and Escape restore focus with zero writes', async () => {
    orderRows = [order]; render(wrap(<OrdersPage />)); const trigger = await screen.findByRole('button', { name: tr('common.edit') });
    for (const close of [
      (dialog: HTMLElement) => fireEvent.click(within(dialog).getByRole('button', { name: tr('common.cancel') })),
      (dialog: HTMLElement) => fireEvent.click(within(dialog).getByRole('button', { name: tr('common.close') })),
      () => fireEvent.keyDown(document, { key: 'Escape' }),
    ]) {
      trigger.focus(); fireEvent.click(trigger); close(screen.getByRole('dialog', { name: tr('orders.editOrder') })); editClosed(); expect(document.activeElement).toBe(trigger);
    }
    expect(mock.patch).not.toHaveBeenCalled();
  });

  it.each([false, true])('order edit pending cancel followed by reject=%s preserves async contract', async (reject) => {
    orderRows = [order]; const pending = deferred(); mock.patch.mockReturnValue(pending.promise); render(wrap(<OrdersPage />));
    const dialog = await openEdit(); fireEvent.change(notesOf(dialog), { target: { value: 'Pending retained' } }); fireEvent.click(updateOf(dialog)); fireEvent.click(within(dialog).getByRole('button', { name: tr('common.cancel') })); editClosed();
    if (reject) { pending.reject(new Error('Late failure')); await screen.findByText('Late failure'); }
    else { pending.resolve({}); await waitFor(() => expect(mock.patch).toHaveBeenCalledTimes(1)); }
    expect(notesOf(await openEdit()).value).toBe(order.notes);
  });

  it('converts a lead with exact payload, permission, reset and contact guard', async () => {
    mock.post.mockResolvedValue({}); render(wrap(<LeadsPage />)); await screen.findByText('Fixture Lead'); const before = mock.get.mock.calls.filter(c => c[0] === '/leads').length;
    fireEvent.click(screen.getByRole('button', { name: tr('leads.convert') })); let dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') });
    fireEvent.change(dialog.querySelector('input[required]')!, { target: { value: ' Deal title ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: tr('leads.convert') })); expect(mock.post).not.toHaveBeenCalled();
    await within(dialog).findByRole('option', { name: /Company/ });
    const selects = dialog.querySelectorAll<HTMLSelectElement>('select'); fireEvent.change(selects[0], { target: { value: '4' } });
    await waitFor(() => expect(mock.get).toHaveBeenCalledWith('/contacts?company_id=4&per_page=100')); fireEvent.change(selects[1], { target: { value: '5' } });
    const number = dialog.querySelector<HTMLInputElement>('input[type="number"]')!; fireEvent.change(number, { target: { value: '500' } });
    fireEvent.click(within(dialog).getByRole('button', { name: tr('leads.convert') }));
    await waitFor(() => expect(mock.post).toHaveBeenCalledExactlyOnceWith('/leads/7/convert', { company_id: 4, contact_id: 5, title: ' Deal title ', amount: 500 }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: tr('leads.convertLead') })).toBeNull());
    await waitFor(() => expect(mock.get.mock.calls.filter(c => c[0] === '/leads')).toHaveLength(before + 1));
    fireEvent.click(screen.getByRole('button', { name: tr('leads.convert') })); const reset = screen.getByRole('dialog', { name: tr('leads.convertLead') }); expect((reset.querySelector('input[required]') as HTMLInputElement).value).toBe('');
  });

  it('lead conversion preserves cancel/Escape focus, failure retry and unlocked pending', async () => {
    render(wrap(<LeadsPage />)); await screen.findByText('Fixture Lead'); const trigger = screen.getByRole('button', { name: tr('leads.convert') }); trigger.focus(); fireEvent.click(trigger);
    let dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') }); expect(document.activeElement).toBe(dialog.querySelector('button')); fireEvent.click(within(dialog).getByRole('button', { name: tr('common.close') })); expect(document.activeElement).toBe(trigger);
    fireEvent.click(trigger); dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') }); fireEvent.keyDown(document, { key: 'Escape' }); expect(document.activeElement).toBe(trigger);
    mock.post.mockRejectedValueOnce(new Error('Convert failure')).mockResolvedValueOnce({}); fireEvent.click(trigger); dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') }); await within(dialog).findByRole('option', { name: /Company/ });
    const selects = dialog.querySelectorAll<HTMLSelectElement>('select'); fireEvent.change(selects[0], { target: { value: '4' } }); await waitFor(() => expect(mock.get).toHaveBeenCalledWith('/contacts?company_id=4&per_page=100')); fireEvent.change(selects[1], { target: { value: '5' } }); fireEvent.change(dialog.querySelector('input[required]')!, { target: { value: 'Retry deal' } });
    let save = within(dialog).getByRole('button', { name: tr('leads.convert') }) as HTMLButtonElement; fireEvent.click(save); expect(await screen.findByText('Convert failure')).toBeTruthy(); expect((dialog.querySelector('input[required]') as HTMLInputElement).value).toBe('Retry deal'); fireEvent.click(save); await waitFor(() => expect(mock.post).toHaveBeenCalledTimes(2));
  });

  it('lead conversion title required guard and cancel preserve zero writes', async () => {
    render(wrap(<LeadsPage />)); await screen.findByText('Fixture Lead'); const trigger = screen.getByRole('button', { name: tr('leads.convert') }); fireEvent.click(trigger); const dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') }); await within(dialog).findByRole('option', { name: /Company/ }); const selects = dialog.querySelectorAll<HTMLSelectElement>('select'); fireEvent.change(selects[0], { target: { value: '4' } }); await waitFor(() => expect(mock.get).toHaveBeenCalledWith('/contacts?company_id=4&per_page=100')); fireEvent.change(selects[1], { target: { value: '5' } });
    fireEvent.click(within(dialog).getByRole('button', { name: tr('leads.convert') })); expect(mock.post).not.toHaveBeenCalled(); fireEvent.change(dialog.querySelector('input[required]')!, { target: { value: 'Keep on cancel' } }); fireEvent.click(within(dialog).getByRole('button', { name: tr('common.cancel') })); expect(mock.post).not.toHaveBeenCalled();
  });

  it('lead conversion keeps duplicate pending submissions and cancel controls unlocked', async () => {
    const pending = deferred(); mock.post.mockReturnValue(pending.promise); render(wrap(<LeadsPage />)); await screen.findByText('Fixture Lead'); fireEvent.click(screen.getByRole('button', { name: tr('leads.convert') })); const dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') }); await within(dialog).findByRole('option', { name: /Company/ }); const selects = dialog.querySelectorAll<HTMLSelectElement>('select'); fireEvent.change(selects[0], { target: { value: '4' } }); await waitFor(() => expect(mock.get).toHaveBeenCalledWith('/contacts?company_id=4&per_page=100')); fireEvent.change(selects[1], { target: { value: '5' } }); fireEvent.change(dialog.querySelector('input[required]')!, { target: { value: 'Pending deal' } }); const save = within(dialog).getByRole('button', { name: tr('leads.convert') }) as HTMLButtonElement; const cancel = within(dialog).getByRole('button', { name: tr('common.cancel') }) as HTMLButtonElement; fireEvent.click(save); fireEvent.click(save); expect(mock.post).toHaveBeenCalledTimes(2); expect(save.disabled).toBe(false); expect(cancel.disabled).toBe(false); expect(save.getAttribute('aria-busy')).toBeNull(); pending.resolve({}); await waitFor(() => expect(screen.queryByRole('dialog', { name: tr('leads.convertLead') })).toBeNull());
  });

  it.each([false, true])('lead pending cancel followed by reject=%s resets on success and reports rejection', async (reject) => {
    const pending = deferred(); mock.post.mockReturnValue(pending.promise); render(wrap(<LeadsPage />)); await screen.findByText('Fixture Lead'); const before = mock.get.mock.calls.filter(c => c[0] === '/leads').length; fireEvent.click(screen.getByRole('button', { name: tr('leads.convert') })); const dialog = screen.getByRole('dialog', { name: tr('leads.convertLead') }); await within(dialog).findByRole('option', { name: /Company/ }); const selects = dialog.querySelectorAll<HTMLSelectElement>('select'); fireEvent.change(selects[0], { target: { value: '4' } }); await waitFor(() => expect(mock.get).toHaveBeenCalledWith('/contacts?company_id=4&per_page=100')); fireEvent.change(selects[1], { target: { value: '5' } }); fireEvent.change(dialog.querySelector('input[required]')!, { target: { value: 'Pending deal' } }); fireEvent.click(within(dialog).getByRole('button', { name: tr('leads.convert') })); fireEvent.click(within(dialog).getByRole('button', { name: tr('common.cancel') })); expect(screen.queryByRole('dialog', { name: tr('leads.convertLead') })).toBeNull();
    if (reject) { pending.reject(new Error('Late convert failure')); await screen.findByText('Late convert failure'); }
    else { pending.resolve({}); await waitFor(() => expect(mock.get.mock.calls.filter(c => c[0] === '/leads')).toHaveLength(before + 1)); fireEvent.click(screen.getByRole('button', { name: tr('leads.convert') })); expect((screen.getByRole('dialog', { name: tr('leads.convertLead') }).querySelector('input[required]') as HTMLInputElement).value).toBe(''); }
  });

  it.each(['order', 'lead'] as const)('%s action waits for permission denial before hiding its opener', async kind => {
    permissions = []; orderRows = [order]; const before = mock.get.mock.calls.filter(c => c[0] === '/me/permissions').length; render(wrap(kind === 'order' ? <OrdersPage /> : <LeadsPage />));
    await waitFor(() => expect(mock.get.mock.calls.filter(c => c[0] === '/me/permissions')).toHaveLength(before + 1));
    if (kind === 'order') { await screen.findByText('ORD-9'); expect(screen.queryByRole('button', { name: tr('common.edit') })).toBeNull(); }
    else { await screen.findByText('Fixture Lead'); expect(screen.queryByRole('button', { name: tr('leads.convert') })).toBeNull(); }
  });
});
