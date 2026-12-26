import { afterEach, it, expect } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { PrintPlanner, slicedWeight } from "./PrintPlanner";

afterEach(cleanup);
it("only accepts one unambiguous slicer estimate in grams", () => {
  expect(slicedWeight("G1 X2\r\n; filament used [g] = 20.011\r\n")).toBe(20.02);
  expect(slicedWeight("; filament used [g]: 1.1")).toBe(1.1);
  for (const text of [
    "; filament used [mm] = 120",
    "; filament used [g] = 0",
    "; filament used [g] = 3, 8",
    "; filament used [g] = 4\n; filament used [g] = 5",
  ])
    expect(slicedWeight(text)).toBeNull();
});
it("uses stock, reserve, drying and price when planning without changing spools", () => {
  const spools = [120, 130, 140, 125, 200, 300].map((remaining, id) => ({
    id,
    number: "S" + id,
    remaining,
    initial: 1000,
    status: id === 4 ? "empty" : id === 5 ? "archived" : "new",
    product_id: id === 2 ? 2 : 1,
    price: id === 3 ? 30 : null,
  }));
  render(
    <MemoryRouter>
      <PrintPlanner
        limits={{ reserve_pct: 20, reserve_grams: 15 }}
        dry={[0]}
        data={{
          empties: [],
          brands: [],
          locations: [],
          products: [
            { id: 1, material: "PLA", price: 20 },
            { id: 2, material: "PETG" },
          ],
          spools,
        }}
      />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Druck planen" }));
  const amount = screen.getByLabelText("Slicer-Verbrauch (g)");
  const enter = (value: string) =>
    fireEvent.change(amount, { target: { value } });
  enter("100");
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "PLA" } });
  const links = screen.getAllByRole("link");
  expect(links.map((l) => l.getAttribute("href"))).toEqual([
    "/spools/3",
    "/spools/1",
    "/spools/0",
  ]);
  expect(links[0].textContent).toContain("3,00");
  expect(links[1].textContent).toContain("2,00");
  expect(links[2].textContent).toContain("Trocknung empfohlen");
  enter("10,5");
  expect(screen.getByText("25,5 g")).toBeTruthy();
  enter("200");
  expect(screen.getByRole("link").textContent).toContain("Es fehlen 110 g");
  enter("-1");
  expect(screen.queryByRole("link")).toBeNull();
  expect(spools[0].remaining).toBe(120);
});
