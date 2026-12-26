import { afterEach, beforeEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { Finder } from "./Finder";
import type { Inventory } from "./data";

const { showModal, close } = HTMLDialogElement.prototype;
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});
afterEach(() => {
  cleanup();
  Object.assign(HTMLDialogElement.prototype, { showModal, close });
});

function search(data: Inventory, value: string) {
  render(
    <MemoryRouter>
      <Finder data={data} />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: /Schnellsuche/ }));
  fireEvent.change(screen.getByRole("textbox"), { target: { value } });
}

it("shows a place next to the many spools stored in it", () => {
  const spools = Array.from({ length: 50 }, (_, i) => ({
    id: i + 1,
    number: `S-${i + 1}`,
    product_id: 1,
    location_id: 7,
    remaining: 812.47,
    percent: 81,
  }));
  const products = [{ id: 1, name: "Basic", material: "PLA", colors: [] }];
  const locations = [{ id: 7, name: "Regal A", parent_id: null }];
  search({ empties: [], brands: [], products, spools, locations }, "regal a");
  const paths = screen.getAllByRole("link").map((a) => a.getAttribute("href"));
  expect(paths).toContain("/locations/7");
  expect(paths.length).toBeLessThan(50);
  expect(screen.getByRole("status").textContent).toMatch(/Weitere Treffer/);
});

it("finds the shopping list like every other page", () => {
  search(
    { empties: [], brands: [], products: [], spools: [], locations: [] },
    "einkauf",
  );
  expect(screen.getByRole("link").getAttribute("href")).toBe("/shopping");
});
