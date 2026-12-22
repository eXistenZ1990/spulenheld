import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { BambuAssignment, PriceBell } from "./ShopControls";
import type { Offer, Shop } from "./shop";

const green: Offer = {
  sku: "10501",
  name: "PLA Basic - Grün",
  series: "PLA Basic",
  price: 1999,
  available: true,
  activity: "",
  tiers: {},
  url: "",
  history: [[1000, 1999]],
  checked: 1000,
};
const shop: Shop = {
  enabled: true,
  channels: true,
  watches: {},
  checked: null,
  running: false,
  errors: 0,
  rows: { 10501: green },
  products: { 1: { sku: null, manual: null } },
};
const watched: Shop = {
  ...shop,
  watches: { 10501: { name: green.name, target: 1500, restock: false } },
};

function show(ui: ReactNode, answer = shop, status = 204) {
  const puts: { url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method !== "PUT") return new Response(JSON.stringify(answer));
      puts.push({ url, body: JSON.parse(String(init.body)) });
      return status === 204
        ? new Response(null, { status })
        : new Response("{}", { status });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>,
  );
  return puts;
}

beforeEach(() => {
  // jsdom does not implement modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("saves a target price in cents and closes the dialog", async () => {
  const puts = show(<PriceBell sku="10501" shop={shop} row={green} />);
  fireEvent.click(screen.getByRole("button", { name: /einrichten · PLA/ }));
  fireEvent.change(screen.getByLabelText(/Wunschpreis pro Rolle/), {
    target: { value: "12.35" },
  });
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(puts).toEqual([
    {
      url: "/api/v1/offers/10501/watch",
      body: { target: 1235, restock: false },
    },
  ]);
});

it("only needs a price when no restock notice is wanted", () => {
  show(<PriceBell sku="10501" shop={shop} row={green} />);
  fireEvent.click(screen.getByRole("button", { name: /einrichten/ }));
  const price = screen.getByLabelText<HTMLInputElement>(
    /Wunschpreis pro Rolle/,
  );
  expect(price.required).toBe(true);
  fireEvent.click(screen.getByRole("checkbox"));
  expect(price.required).toBe(false);
});

it("can only delete the alert of a variant the shop dropped", async () => {
  const puts = show(<PriceBell sku="10501" shop={watched} />);
  fireEvent.click(screen.getByRole("button", { name: /bearbeiten · PLA/ }));
  expect(screen.queryByText("Speichern")).toBeNull();
  fireEvent.click(screen.getByText("Alarm löschen"));
  await vi.waitFor(() => expect(puts).toHaveLength(1));
  expect(puts[0].body).toEqual({});
});

it("keeps the dialog open and names a failed save", async () => {
  show(<PriceBell sku="10501" shop={watched} row={green} />, watched, 500);
  fireEvent.click(screen.getByRole("button", { name: /bearbeiten/ }));
  expect(
    screen.getByLabelText<HTMLInputElement>(/Wunschpreis pro Rolle/).value,
  ).toBe("15");
  fireEvent.click(screen.getByText("Speichern"));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.getByRole("dialog")).toBeTruthy();
});

it("assigns a variant and offers the opt-out", async () => {
  const puts = show(<BambuAssignment id={1} write />);
  const choice = await screen.findByLabelText("Shop-Variante");
  const save = screen.getByText<HTMLButtonElement>("Speichern");
  expect(save.disabled).toBe(true);
  for (const value of ["10501", "-"]) {
    fireEvent.change(choice, { target: { value } });
    fireEvent.click(save);
    expect(await screen.findByRole("status")).toBeTruthy();
  }
  expect(puts).toEqual(
    ["10501", "-"].map((sku) => ({ url: "/api/v1/offers/1", body: { sku } })),
  );
});

it("lets readers see the assignment without changing it", async () => {
  show(<BambuAssignment id={1} write={false} />, {
    ...shop,
    products: { 1: { sku: "10501", manual: null } },
  });
  expect(await screen.findByText(/PLA Basic - Grün/)).toBeTruthy();
  expect(screen.queryByLabelText("Shop-Variante")).toBeNull();
});
