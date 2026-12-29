import { describe, expect, it } from 'vitest';
import type { InventoryCustomCondition } from './InventoryConditionForm';
import { buildEffectiveFilters, type IndividualFilters } from './inventoryEffectiveFilters';

const own = (over: Partial<IndividualFilters> = {}): IndividualFilters => ({
  supplierIds: [], conditions: [], priceMin: null, priceMax: null, qtyMin: null, qtyMax: null, ...over,
});
const saved = (over: Partial<InventoryCustomCondition> = {}): InventoryCustomCondition => ({
  id: 'a', name: 'A', price_min: null, price_max: null, qty_min: null, qty_max: null,
  sort_field: null, sort_dir: null, conditions: [], supplier_ids: [], ...over,
});

describe('buildEffectiveFilters', () => {
  it('keeps own values when no custom condition is selected', () => {
    const mine = own({ supplierIds: ['1'], conditions: ['New'], priceMin: 10, qtyMax: 5 });
    expect(buildEffectiveFilters(mine, null)).toEqual({ ...mine, noMatch: false });
  });

  it('uses the saved suppliers as strings when own is empty', () => {
    const eff = buildEffectiveFilters(own(), saved({ supplier_ids: [2, 3] }));
    expect(eff.supplierIds).toEqual(['2', '3']);
    expect(eff.noMatch).toBe(false);
  });

  it('takes the intersection when both sides are set', () => {
    const eff = buildEffectiveFilters(own({ supplierIds: ['1', '2'] }), saved({ supplier_ids: [2, 3] }));
    expect(eff.supplierIds).toEqual(['2']);
    expect(eff.noMatch).toBe(false);
  });

  it('puts own stock first only when the saved condition includes it', () => {
    const included = buildEffectiveFilters(own(), saved({ supplier_include_own: true, supplier_ids: [2] }));
    expect(included.supplierIds).toEqual(['own', '2']);
    expect(buildEffectiveFilters(own(), saved({ supplier_ids: [2] })).supplierIds).toEqual(['2']);
    const onlyOwn = buildEffectiveFilters(own({ supplierIds: ['own', '2'] }), saved({ supplier_include_own: true }));
    expect([onlyOwn.supplierIds, onlyOwn.noMatch]).toEqual([['own'], false]);
  });

  it('reports noMatch when the suppliers do not overlap', () => {
    expect(buildEffectiveFilters(own({ supplierIds: ['1'] }), saved({ supplier_ids: [2] })).noMatch).toBe(true);
  });

  it('reports noMatch when the conditions do not overlap', () => {
    expect(buildEffectiveFilters(own({ conditions: ['Used'] }), saved({ conditions: ['New'] })).noMatch).toBe(true);
  });

  it('takes the larger price minimum and the smaller price maximum', () => {
    const condition = saved({ price_min: 300, price_max: 500 });
    const eff = buildEffectiveFilters(own({ priceMin: 100, priceMax: 900 }), condition);
    expect([eff.priceMin, eff.priceMax]).toEqual([300, 500]);
    const fallback = buildEffectiveFilters(own(), condition);
    expect([fallback.priceMin, fallback.priceMax]).toEqual([300, 500]);
  });

  it('takes the larger quantity minimum and the smaller quantity maximum', () => {
    const condition = saved({ qty_min: 3, qty_max: 5 });
    const eff = buildEffectiveFilters(own({ qtyMin: 1, qtyMax: 9 }), condition);
    expect([eff.qtyMin, eff.qtyMax]).toEqual([3, 5]);
    const fallback = buildEffectiveFilters(own(), condition);
    expect([fallback.qtyMin, fallback.qtyMax]).toEqual([3, 5]);
  });
});
