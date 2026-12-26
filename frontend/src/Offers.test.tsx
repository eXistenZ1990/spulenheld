import { afterEach, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import type { Inventory } from "./data";
import { Offers } from "./Offers";
import type { Deficit } from "./ShoppingList";
import type { Offer, Shop } from "./shop";

function offer(sku: string, name: string, change: Partial<Offer> = {}): Offer {
  return {
    sku,
    name: `PLA Basic - ${name} (${sku}) / Nachfüllung / 1 kg`,
    series: "PLA Basic",
    price: 2000,
    available: true,
    activity: "",
    tiers: {},
    url: "https://eu.store.bambulab.com/de/products/pla?id=" + sku,
    history: [[1000, 2000]],
    checked: 2000,
    ...change,
  };
}
const white = offer("10100", "Weiß", { photo: "https://cdn/white.png" });
const black = offer("10101", "Schwarz", { available: false });
const data: Inventory = {
  empties: [],
  brands: [],
  locations: [],
  spools: [],
  products: [{ id: 1, name: "Basic", price: 20 }],
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

function show({
  shop = {},
  shopping = [],
  write = true,
  refuse = false,
}: {
  shop?: Partial<Shop>;
  shopping?: Deficit[];
  write?: boolean;
  refuse?: boolean;
} = {}) {
  const puts: { url: string; body: unknown }[] = [];
  const answer: Shop = {
    enabled: true,
    channels: true,
    watches: {},
    checked: "2026-12-21T10:00:00",
    running: false,
    errors: 0,
    rows: { 10100: white, 10101: black },
    products: {},
    ...shop,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "PUT") {
        puts.push({ url, body: JSON.parse(String(init.body)) });
        return refuse
          ? json({ detail: "x" }, 500)
          : new Response(null, { status: 204 });
      }
      return json(url.endsWith("/overview") ? { shopping } : answer);
    }),
  );
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter>
        <Offers data={data} write={write} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return puts;
}
const card = async (name: RegExp) =>
  (await screen.findByRole("heading", { name })).closest("article")!;

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("filters the gallery by text and availability", async () => {
  show();
  await card(/Weiß/);
  expect(screen.getByText("2 Varianten")).toBeTruthy();
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "schwarz" },
  });
  expect(screen.queryByRole("heading", { name: /Weiß/ })).toBeNull();
  fireEvent.click(screen.getByRole("checkbox", { name: "Lieferbar" }));
  expect(screen.getByText("0 Varianten")).toBeTruthy();
});

it("adds an unknown variant as a shopping-only line", async () => {
  const puts = show();
  fireEvent.click(
    within(await card(/Weiß/)).getByText("Auf die Einkaufsliste"),
  );
  await vi.waitFor(() => expect(puts).toHaveLength(1));
  expect(puts[0]).toEqual({
    url: "/api/v1/shopping/bambu/10100",
    body: { quantity: 1 },
  });
});

it("changes the linked product's manual quantity, never the automatic one", async () => {
  const puts = show({
    shop: { products: { 1: { sku: "10100", manual: null } } },
    shopping: [{ id: 1, stock: 0, need: 3, manual: 1, minimum: 2 }],
  });
  const actions = within(await card(/Weiß/));
  expect(actions.getByText("Auf der Liste · 3")).toBeTruthy();
  fireEvent.click(actions.getByRole("button", { name: /Eine Rolle/ }));
  await vi.waitFor(() => expect(puts).toHaveLength(1));
  expect(puts[0]).toEqual({
    url: "/api/v1/shopping/1",
    body: { quantity: 2 },
  });
});

it("reports a refused change on the card", async () => {
  show({ refuse: true });
  const actions = within(await card(/Weiß/));
  fireEvent.click(actions.getByText("Auf die Einkaufsliste"));
  expect(await actions.findByRole("alert")).toBeTruthy();
});

it("shows readers no controls and links only web addresses", async () => {
  show({
    write: false,
    shop: { rows: { 10100: { ...white, url: "data:text/html,x" } } },
  });
  const article = await card(/Weiß/);
  expect(within(article).queryByRole("button")).toBeNull();
  expect(within(article).queryByRole("link")).toBeNull();
});

it("retries a busy photo twice before hiding it", async () => {
  show();
  const article = await card(/Weiß/);
  const photo = () => article.querySelector("img");
  vi.useFakeTimers();
  for (const attempt of [1, 2]) {
    fireEvent.error(photo()!);
    await act(() => vi.advanceTimersByTimeAsync(10000));
    expect(photo()?.getAttribute("src")).toBe(
      "/api/v1/offers/10100/photo?try=" + attempt,
    );
  }
  fireEvent.error(photo()!);
  expect(photo()).toBeNull();
});

it("keeps the shopping list when the shop is switched off", async () => {
  show({
    shop: { enabled: false },
    shopping: [{ id: 1, stock: 0, need: 2 }],
  });
  expect(await screen.findByText("2 Spulen")).toBeTruthy();
  expect(screen.queryByRole("searchbox")).toBeNull();
});
