import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { Inventory } from "./data";
import { ShoppingList, type Deficit } from "./ShoppingList";

const data: Inventory = {
  empties: [],
  brands: [],
  locations: [],
  spools: [],
  products: [
    { id: 1, name: "Basic", price: 12.5, shop: "https://example.org/" },
    { id: 2, name: "Silk", price: null },
    { id: 3, name: "Sample", price: 0 },
  ],
};
function show(items: Deficit[]) {
  render(
    <MemoryRouter>
      <ShoppingList data={data} items={items} />
    </MemoryRouter>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("copies empty stock first and identifies partial prices", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  show([
    { id: 1, stock: 1, need: 3 },
    { id: 2, stock: 0, need: 1 },
  ]);
  expect(screen.getByText("4 Spulen")).toBeTruthy();
  expect(screen.getByText("Teilsumme 37,50 €")).toBeTruthy();
  expect(screen.getAllByRole("listitem")[0].textContent).toContain("Silk");
  fireEvent.click(screen.getByRole("button"));
  await screen.findByText("Liste kopiert");
  expect(writeText.mock.calls[0][0]).toMatch(
    /1 × Silk · Preis fehlt\n3 × Basic · 37,50\s€\nhttps:\/\/example.org\//,
  );
});
it("offers manual copying and counts zero as a known price", async () => {
  vi.stubGlobal("navigator", {});
  show([{ id: 3, stock: 0, need: 1 }]);
  expect(screen.getByText("Geschätzt 0,00 €")).toBeTruthy();
  fireEvent.click(screen.getByRole("button"));
  expect(
    ((await screen.findByRole("textbox")) as HTMLTextAreaElement).value,
  ).toContain("1 Spule\n1 × Sample");
});
it("has no copy action when all targets are met", () => {
  show([]);
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByText("Alle Mindestbestände sind gedeckt.")).toBeTruthy();
});

it("shows manual demand above the target without offering readers edits", () => {
  show([{ id: 1, stock: 4, minimum: 0, manual: 2, need: 2 }]);
  expect(screen.getByText("Bestand / Minimum 4 / 0")).toBeTruthy();
  expect(screen.getByText("Automatisch 0 · Manuell 2")).toBeTruthy();
  expect(screen.getByText("Geschätzt 25,00 €")).toBeTruthy();
  expect(screen.queryByText(/Bearbeiten/)).toBeNull();
  expect(screen.queryByText(/Filament hinzufügen/)).toBeNull();
});

it("lists a product the inventory has not loaded yet and never links unsafe shops", () => {
  const unsafe: Inventory = {
    ...data,
    products: [{ id: 1, name: "Basic", price: 10, shop: "data:text/html,x" }],
  };
  render(
    <MemoryRouter>
      <ShoppingList
        data={unsafe}
        items={[
          { id: 1, stock: 0, need: 1 },
          { id: 9, stock: 0, need: 2, name: "Neu" },
        ]}
      />
    </MemoryRouter>,
  );
  expect(screen.queryByText("Lädt …")).toBeNull();
  expect(screen.getByText("3 Spulen")).toBeTruthy();
  expect(screen.getByText("Neu")).toBeTruthy();
  expect(screen.queryByRole("link", { name: /Shop/ })).toBeNull();
});
