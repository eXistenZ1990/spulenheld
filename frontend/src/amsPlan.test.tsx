import { it, expect } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AmsPlan } from "./AmsPlanView";
import { materialKey, parsePlates, suggest, type Machine } from "./amsPlan";
const limits = { reserve_pct: 10, reserve_grams: 10 };
const demand = { id: 1, material: "PLA", color: "FF0000", used: 40 };
const large = { ...demand, id: 2, used: 200 };
const product = { id: 1, material: "pla", colors: ["#ff0000"], diameter: 1.75 };
const data = {
  empties: [],
  brands: [],
  locations: [],
  products: [product],
  spools: [240, 60].map((remaining, i) => ({
    id: i + 1,
    number: "S" + (i + 1),
    remaining,
    product_id: 1,
    status: "new",
  })),
};
const empty = {
  name: "AMS 1 · 1",
  spool: null,
  active: false,
  occupied: false,
};
const machine: Machine = {
  id: 1,
  name: "A",
  status: "online",
  elsewhere: [],
  bays: [
    { ...empty, occupied: true, spool: 1 },
    { ...empty, name: "AMS 1 · 2" },
  ],
};
it("reads only used filaments, preserves slicer IDs and normalizes RGBA", () => {
  expect(
    parsePlates(
      '<config><plate/><plate><metadata key="index" value="3"/><filament id="1" color="#ff0000FF" type="PLA" used_g="40"/><filament used_g="0"/></plate></config>',
    ),
  ).toEqual([{ index: 3, items: [demand] }]);
  for (const xml of [
    "<config/>",
    "<!DOCTYPE config><config/>",
    "<config><plate><filament used_g='NaN'/></plate></config>",
  ])
    expect(() => parsePlates(xml)).toThrow();
});
it("keeps a loaded spool for the large demand and never reuses a spool or bay", () => {
  const rows = suggest(
    [demand, large, { ...large, id: 3, used: 300 }],
    data,
    limits,
    [],
    machine,
  );
  expect(rows.map((r) => r.pick?.row.id)).toEqual([2, 1, undefined]);
  expect(rows.map((r) => r.bay?.name)).toEqual([
    "AMS 1 · 2",
    "AMS 1 · 1",
    undefined,
  ]);
  expect(rows[2].short).toBe(90);
  expect(suggest([demand], data, limits, [], machine)[0].pick?.row.id).toBe(1);
  expect(suggest([demand], data, limits, [1], machine)[0].pick?.row.id).toBe(2);
});
it("flags close shades and excludes other materials, distant shades and incompatible diameters", () => {
  expect(
    suggest([{ ...demand, color: "FE0100" }], data, limits, [])[0].approx,
  ).toBe(true);
  for (const change of [
    { material: "PETG" },
    { colors: ["#00ff00"] },
    { diameter: 2.85 },
  ]) {
    expect(
      suggest(
        [demand],
        { ...data, products: [{ ...product, ...change }] },
        limits,
        [],
      )[0].pick,
    ).toBeUndefined();
  }
});
it("updates proposals when switching AMS and never suggests replacing the active slot", () => {
  render(
    <MemoryRouter>
      <AmsPlan
        plates={[{ index: 1, items: [demand, large] }]}
        machines={[
          machine,
          {
            ...machine,
            id: 2,
            name: "B",
            elsewhere: [1],
            bays: [{ ...empty, active: true, occupied: true }],
          },
        ]}
        data={data}
        dry={[]}
        limits={limits}
      />
    </MemoryRouter>,
  );
  expect(screen.getByText(/Geladen lassen/)).toBeTruthy();
  expect(screen.getByText(/Einlegen/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Drucker mit AMS"), {
    target: { value: "2" },
  });
  expect(screen.getByText(/Kein weiterer/)).toBeTruthy();
  expect(screen.getAllByRole("link")).toHaveLength(1);
});

it("matches material families but keeps fillers apart", () => {
  expect(materialKey("PLA Basic")).toBe("PLA");
  expect(materialKey("pla+")).toBe("PLA");
  expect(materialKey("PETG HF")).toBe(materialKey("PETG"));
  expect(materialKey("PLA-CF")).toBe("PLA-CF");
  expect(materialKey("PLA-CF")).not.toBe(materialKey("PLA"));
  expect(materialKey("PA6 CF")).toBe("PA6-CF");
});
