import { it, expect } from "vitest";
import { suggestions } from "./Printers";
it("ranks matching material then shade and excludes loaded spools", () => {
  const data: import("./data").Inventory = {
    locations: [],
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
