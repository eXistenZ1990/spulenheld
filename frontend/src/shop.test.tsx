import { expect, it } from "vitest";
import { basket, quote, type Shop, type Offer } from "./shop";

function offer(sku: string, override: Partial<Offer> = {}): Offer {
  return {
    sku,
    name: sku,
    price: 2000,
    series: "PLA",
    activity: "A",
    available: true,
    tiers: { 4: 1400, 6: 1200 },
    url: "",
    history: [],
    checked: 0,
    ...override,
  };
}
function store(...rows: Offer[]): Shop {
  return {
    enabled: true,
    channels: false,
    watches: {},
    checked: null,
    running: false,
    errors: 0,
    rows: Object.fromEntries(rows.map((r) => [r.sku, r])),
    products: Object.fromEntries(
      rows.map((r, i) => [i + 1, { sku: r.sku, manual: null }]),
    ),
  };
}
it("prices eligible mixed rolls and compares the entire next basket", () => {
  const shop = store(
    offer("white"),
    offer("blue", { tiers: { 4: 1500, 6: 1300 } }),
  );
  const { lines, hints } = quote(
    [
      { id: 1, need: 3 },
      { id: 2, need: 1 },
    ],
    shop,
  );
  expect(lines.get(1)?.unit).toBe(1400);
  expect(lines.get(2)?.unit).toBe(1500);
  expect(hints).toEqual([{ name: "white", extra: 2, next: 6, delta: 1600 }]);
});
it("excludes unavailable, stale and unrelated offers from the threshold", () => {
  const shop = store(
    offer("white"),
    offer("red", { available: false }),
    offer("blue", { stale: true }),
    offer("green", { activity: "B" }),
  );
  const { lines, hints } = quote(
    [1, 2, 3, 4].map((id) => ({ id, need: id === 1 ? 3 : 1 })),
    shop,
  );
  expect(lines.get(1)?.unit).toBe(2000);
  expect(lines.has(3)).toBe(false);
  expect(hints[0].delta).toBe(-400);
});
it("writes basket changes to the product that holds the manual quantity", () => {
  const shop = store(offer("white"));
  shop.products = {
    1: { sku: "white", manual: null },
    2: { sku: "white", manual: null },
  };
  const none = basket(shop, [{ id: 1, need: 1 }]).get("white");
  expect(none).toEqual({ need: 1, manual: 0, product: undefined });
  const one = basket(shop, [
    { id: 1, need: 1 },
    { id: 2, need: 3, manual: 2 },
  ]).get("white");
  expect(one).toEqual({ need: 4, manual: 2, product: 2 });
});
it("prefers a variant-only line and keeps single links", () => {
  const shop = store(offer("white"), offer("blue"));
  const entries = basket(shop, [
    { id: 1, need: 2, manual: 1 },
    { id: -5, need: 1, manual: 1, sku: "blue" },
    { id: -6, need: 3, manual: 3, sku: "red" },
  ]);
  expect(entries.get("white")).toEqual({ need: 2, manual: 1, product: 1 });
  expect(entries.get("blue")).toEqual({
    need: 1,
    manual: 1,
    product: undefined,
  });
  expect(entries.get("red")).toEqual({
    need: 3,
    manual: 3,
    product: undefined,
  });
});
