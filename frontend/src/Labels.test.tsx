import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Labels } from "./Tools";
import type { Inventory } from "./data";

afterEach(cleanup);

const spool = (id: number, status = "active", remaining = 500) => ({
  id,
  number: `S-${id}`,
  product_id: 1,
  status,
  remaining,
});
const data: Inventory = {
  empties: [],
  brands: [],
  locations: [],
  products: [{ id: 1, name: "Basic", material: "PLA" }],
  spools: [spool(1), spool(2, "archived"), spool(3, "empty", 0)],
};

function show(inventory: Inventory, path = "/labels/spools") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={new QueryClient()}>
        <Routes>
          <Route
            path="/labels/:kind/:id?"
            element={<Labels data={inventory} />}
          />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

it("offers labels for spools in stock and the others on request", () => {
  show(data);
  fireEvent.click(screen.getByLabelText("Alle (0/1)"));
  expect(screen.getByLabelText("Alle (1/1)")).toBeTruthy();
  expect(screen.queryByText(/S-2/)).toBeNull();
  const everything = screen.getByLabelText(/leere und archivierte/);
  fireEvent.click(everything);
  fireEvent.click(screen.getByLabelText("Alle (1/3)"));
  // Hiding them again also takes them out of the selection.
  fireEvent.click(everything);
  expect(screen.getByLabelText("Alle (1/1)")).toBeTruthy();
});

it("keeps an archived spool opened from its own page", () => {
  show(data, "/labels/spools/2");
  const everything = screen.getByLabelText(/leere und archivierte/);
  fireEvent.click(everything);
  fireEvent.click(screen.getByLabelText(/S-3/));
  fireEvent.click(everything);
  expect(screen.queryByLabelText(/S-3/)).toBeNull();
  expect((screen.getByLabelText(/S-2/) as HTMLInputElement).checked).toBe(true);
});

it("explains why too many labels cannot be printed", () => {
  const spools = Array.from({ length: 501 }, (_, i) => spool(i + 1));
  show({ ...data, spools });
  fireEvent.click(screen.getByLabelText("Alle (0/501)"));
  expect(screen.getByRole("status").textContent).toMatch(/höchstens 500/);
});
