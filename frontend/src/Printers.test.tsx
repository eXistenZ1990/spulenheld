import { it, expect } from "vitest";
import { refreshKeys, suggestions } from "./Printers";
it("ranks matching material then shade and excludes loaded spools", () => {
  const data: import("./data").Inventory = {
    locations: [],
    empties: [],
    brands: [],
    products: [
      { id: 1, material: "ABS", colors: ["#ffffff"] },
      { id: 2, material: "PLA", colors: ["#000000"] },
      { id: 3, material: "PLA", colors: ["#fefefe"] },
    ],
    spools: [
      { product_id: 1 },
      { product_id: 2 },
      { product_id: 3 },
      { product_id: 3, slot_id: 1 },
    ],
  };
  expect(
    suggestions(data, {
      id: 1,
      index: 0,
      active: false,
      spool: null,
      report: { material: "PLA", color: "#ffffff" },
    }).map((x) => x.r.product_id),
  ).toEqual([3, 2, 1]);
});

it("offers a tagged tray only spools without another tag", () => {
  const data: import("./data").Inventory = {
    locations: [],
    empties: [],
    brands: [],
    products: [{ id: 1, material: "PLA", colors: ["#ff0000"] }],
    spools: [
      { id: 1, product_id: 1 },
      { id: 2, product_id: 1, tray_uuid: "OTHER" },
      { id: 3, product_id: 1, tray_uuid: "tag" },
    ],
  };
  const slot = {
    id: 1,
    index: 0,
    active: false,
    spool: null,
    report: { material: "PLA", color: "#ff0000", uuid: "TAG" },
  };
  expect(suggestions(data, slot).map((x) => x.r.id)).toEqual([1, 3]);
});

it("reloads inventory only when more than printer state changed", () => {
  expect(refreshKeys(undefined, 3)).toContain("inventory");
  expect(refreshKeys(3, 3)).toEqual(["jobs"]);
  expect(refreshKeys(3, 4)).toEqual(
    expect.arrayContaining([
      "jobs",
      "inventory",
      "overview",
      "events",
      "dryings",
    ]),
  );
  // Older servers send no counter: everything reloads as before.
  expect(refreshKeys(3, undefined)).toContain("inventory");
});
