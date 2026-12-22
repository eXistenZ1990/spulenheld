import { useQuery } from "@tanstack/react-query";
import { api } from "./data";

export type Offer = {
  sku: string;
  photo?: string;
  swatch?: string;
  name: string;
  series: string;
  price: number;
  available: boolean;
  stale?: boolean;
  activity: string;
  tiers: Record<number, number>;
  url: string;
  history: [number, number][];
  checked: number;
};
export type Shop = {
  enabled: boolean;
  channels: boolean;
  watches: Record<
    string,
    { name: string; target: number | null; restock: boolean }
  >;
  checked: string | null;
  running: boolean;
  errors: number;
  rows: Record<string, Offer>;
  products: Record<
    number,
    {
      sku: string | null;
      manual: string | null;
    }
  >;
};
export function useShop() {
  return useQuery<Shop>({
    queryKey: ["offers"],
    queryFn: () => api("offers"),
    refetchInterval: (q) => (q.state.data?.running ? 10000 : 300000),
  });
}
export const money = (cents: number) =>
  (cents / 100).toLocaleString(localStorage.lang || "de", {
    style: "currency",
    currency: "EUR",
  });
export function unit(r: Offer, quantity: number) {
  return Math.min(
    r.price,
    ...Object.entries(r.tiers)
      .filter(([q]) => +q <= quantity)
      .map(([, v]) => v),
  );
}
export type BasketEntry = { need: number; manual: number; product?: number };
type BasketItem = { id: number; need: number; manual?: number; sku?: string };

/**
 * Sum the shopping list per shop variant and pick where the variant's +/-
 * buttons write: a variant-only line if there is one, else the single linked
 * product, else the one linked product that already holds a manual quantity.
 */
export function basket(shop: Shop, items: BasketItem[]) {
  const linked = new Map<string, number[]>();
  for (const [product, p] of Object.entries(shop.products)) {
    if (p.sku) linked.set(p.sku, [...(linked.get(p.sku) ?? []), +product]);
  }
  const entries = new Map<string, BasketEntry>();
  for (const [sku, products] of linked) {
    const manual = items.filter(
      (i) => !i.sku && products.includes(i.id) && i.manual,
    );
    const product =
      products.length === 1
        ? products[0]
        : manual.length === 1
          ? manual[0].id
          : undefined;
    entries.set(sku, { need: 0, manual: 0, product });
  }
  for (const item of items) {
    const sku = item.sku ?? shop.products[item.id]?.sku;
    if (!sku) continue;
    const entry = entries.get(sku) ?? { need: 0, manual: 0 };
    const own = !item.sku && item.id === entry.product;
    entries.set(sku, {
      ...entry,
      need: entry.need + item.need,
      manual: own ? (item.manual ?? 0) : entry.manual,
    });
  }
  // A variant-only line takes precedence over any linked product.
  for (const item of items) {
    if (!item.sku) continue;
    const entry = entries.get(item.sku);
    if (entry)
      entries.set(item.sku, {
        need: entry.need,
        manual: item.manual ?? 0,
        product: undefined,
      });
  }
  return entries;
}

export function quote(
  items: { id: number; need: number; sku?: string }[],
  shop?: Shop,
) {
  const lines = new Map<number, { row: Offer; unit: number }>();
  const groups = new Map<string, { row: Offer; id: number; need: number }[]>();
  for (const item of items) {
    const row = shop?.rows?.[item.sku ?? shop.products?.[item.id]?.sku ?? ""];
    if (!row || row.stale) continue;
    lines.set(item.id, { row, unit: row.price });
    if (!row.available || !row.activity) continue;
    const group = groups.get(row.activity) ?? [];
    group.push({ ...item, row });
    groups.set(row.activity, group);
  }
  const hints = [];
  for (const group of groups.values()) {
    const count = group.reduce((n, r) => n + r.need, 0);
    const sum = (qty: number) =>
      group.reduce((n, r) => n + unit(r.row, qty) * r.need, 0);
    for (const item of group)
      lines.set(item.id, { row: item.row, unit: unit(item.row, count) });
    const next = Math.min(
      ...group
        .flatMap((r) => Object.keys(r.row.tiers).map(Number))
        .filter((n) => n > count),
    );
    if (Number.isFinite(next)) {
      const extra = next - count;
      const cheapest = group.reduce((a, b) =>
        unit(a.row, next) <= unit(b.row, next) ? a : b,
      ).row;
      hints.push({
        extra,
        next,
        name: cheapest.name,
        delta: sum(next) + unit(cheapest, next) * extra - sum(count),
      });
    }
  }
  return { lines, hints };
}
