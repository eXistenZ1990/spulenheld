import { it, expect, vi } from "vitest";
import { inStock } from "./data";

it("counts only usable spools as stock, like the dashboard", () => {
  expect(inStock({ status: "active", remaining: 300 })).toBe(true);
  expect(inStock({ status: "new", remaining: 1000 })).toBe(true);
  expect(inStock({ status: "active", remaining: 0 })).toBe(false);
  expect(inStock({ status: "empty", remaining: 20 })).toBe(false);
  expect(inStock({ status: "archived", remaining: 500 })).toBe(false);
});

it("names the reason of a conflict and the fields of invalid input", async () => {
  const { api } = await import("./data");
  const answer = (status: number, body: object) =>
    vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", answer(409, { detail: "conflict_in_use" }));
  await expect(api("brands/1", "DELETE")).rejects.toThrow(/noch verwendet/);
  vi.stubGlobal("fetch", answer(422, { fields: ["remaining", "tare"] }));
  await expect(api("spools", "POST", {})).rejects.toThrow(
    /Restgewicht.*Leergewicht/,
  );
  vi.unstubAllGlobals();
});

it("names channel failures in words", async () => {
  const { failure } = await import("./Notifications");
  expect(failure("auth")).toMatch(/Zugangsdaten abgelehnt/);
  expect(failure("SMTPDataError")).toBe("SMTPDataError");
});

it("counts a place together with everything inside it", async () => {
  const { within } = await import("./data");
  const data = {
    empties: [],
    brands: [],
    products: [],
    spools: [],
    locations: [
      { id: 1, parent_id: null },
      { id: 2, parent_id: 1 },
      { id: 3, parent_id: 2 },
      { id: 4, parent_id: null },
    ],
  };
  expect([...within(data, 1)].sort()).toEqual([1, 2, 3]);
  expect([...within(data, 4)]).toEqual([4]);
});

it("shows only web images", async () => {
  const { safeImage } = await import("./data");
  expect(safeImage("https://example.com/a.png")).toBe(
    "https://example.com/a.png",
  );
  expect(safeImage("javascript:alert(1)")).toBeUndefined();
  expect(safeImage("data:image/png;base64,xx")).toBeUndefined();
  expect(safeImage("")).toBeUndefined();
});

it("writes grams in the page language", async () => {
  const { grams } = await import("./data");
  document.documentElement.lang = "de";
  expect(grams(12.5)).toBe("12,5 g");
  expect(grams(1234.567)).toBe("1.234,57 g");
  document.documentElement.lang = "en";
  expect(grams(12.5)).toBe("12.5 g");
});

it("names an unreachable server in the page language", async () => {
  const { api } = await import("./data");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );
  await expect(api("spools", "POST", {})).rejects.toThrow(
    /Server nicht erreichbar/,
  );
  // A cancelled request is no connection problem.
  const cancelled = new DOMException("stop", "AbortError");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw cancelled;
    }),
  );
  await expect(api("catalog")).rejects.toBe(cancelled);
  vi.unstubAllGlobals();
});

it("finds every word of a search in any order", async () => {
  const { matches } = await import("./data");
  const name = "Evermint · Basic · PETG · Schwarz";
  expect(matches(name, "schwarz evermint")).toBe(true);
  expect(matches(name, "  PETG ")).toBe(true);
  expect(matches(name, "")).toBe(true);
  expect(matches(name, "schwarz pla")).toBe(false);
});
