import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { bucketize, Costs, weekStart, type Day, type Report } from "./Costs";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const day = (date: string, cost: number, value = 10): Day => ({
  date,
  value,
  grams: cost * 50,
  cost,
  energy: 0.1,
});

const report: Report = {
  value: 42.5,
  unpriced: 2,
  kwh_price: 0.3,
  days: [day("2026-12-12", 1, 44), day("2026-12-13", 2, 42.5)],
  totals: {
    grams: 150,
    cost: 3,
    energy: 0.2,
    per_day: 1.6,
    failed: 0.4,
    unpriced_grams: 20,
  },
  top_job: { id: 1, name: "Benchy", grams: 12, cost: 0.5 },
  breakdown: {
    material: [{ key: "PLA", grams: 150, cost: 3 }],
    product: [{ key: "PLA Basic Blau", grams: 150, cost: 3, color: "#00f" }],
    printer: [{ key: null, grams: 150, cost: 3 }],
  },
  months: [{ month: "2026-12", spent: 20, used: 3 }],
  runway: [
    {
      product_id: 4,
      name: "PLA Basic Blau",
      grams: 800,
      per_day: 10,
      days: 80,
    },
  ],
};

it("starts a week on Monday", () => {
  expect(weekStart("2026-12-13")).toBe("2026-12-07");
  expect(weekStart("2026-12-07")).toBe("2026-12-07");
});

it("sums days into weeks and months and keeps the last value", () => {
  const days = [
    day("2026-11-30", 1, 5),
    day("2026-12-01", 2, 4),
    day("2026-12-07", 3, 3),
  ];
  expect(bucketize(days, "day")).toBe(days);
  expect(bucketize(days, "week").map((d) => [d.date, d.cost, d.value])).toEqual(
    [
      ["2026-11-30", 3, 4],
      ["2026-12-07", 3, 3],
    ],
  );
  expect(bucketize(days, "month").map((d) => [d.date, d.cost])).toEqual([
    ["2026-11-01", 1],
    ["2026-12-01", 5],
  ]);
});

function show(admin: boolean) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      const body = url.includes("overview")
        ? { limits: { grams: 100, days: 30, humidity: 4 } }
        : report;
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  render(
    <MemoryRouter initialEntries={["/costs"]}>
      <QueryClientProvider client={new QueryClient()}>
        <Costs admin={admin} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return calls;
}

it("shows value, spending, runway and hints", async () => {
  const calls = show(false);
  expect(await screen.findByText("Lagerwert jetzt")).toBeTruthy();
  expect(screen.getAllByText(/42,50/).length).toBeGreaterThan(0);
  expect(screen.getByText(/2 Spulen ohne Preis/)).toBeTruthy();
  expect(screen.getByText(/20 g Verbrauch ohne Preis/)).toBeTruthy();
  expect(screen.getByText("Benchy")).toBeTruthy();
  expect(screen.getByText("≈ 80 Tage")).toBeTruthy();
  expect(
    screen.getByRole("img", { name: "Lagerwert im Verlauf" }),
  ).toBeTruthy();
  expect(screen.queryByText("Strompreis (€/kWh)")).toBeNull();
  expect(calls[0]).toMatch(/costs\?days=30&tz=/);
});

it("switches the period and the breakdown", async () => {
  const calls = show(false);
  await screen.findByText("Lagerwert jetzt");
  fireEvent.click(screen.getByRole("button", { name: "90 Tage" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.includes("days=90"))).toBe(true),
  );
  fireEvent.click(await screen.findByRole("button", { name: "Drucker" }));
  expect(screen.getByText("Manuell gebucht")).toBeTruthy();
});

it("lets an admin save the electricity price without losing thresholds", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  show(true);
  const fetch = globalThis.fetch as ReturnType<typeof vi.fn>;
  fetch.mockImplementation(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const body = url.includes("overview")
      ? { limits: { grams: 100, days: 30, humidity: 4 } }
      : report;
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  fireEvent.click((await screen.findAllByText("Strompreis (€/kWh)"))[0]);
  const input = screen.getByLabelText("Strompreis (€/kWh)");
  fireEvent.change(input, { target: { value: "0.35" } });
  const save = screen.getByRole("button", { name: "Speichern" });
  await vi.waitFor(() =>
    expect((save as HTMLButtonElement).disabled).toBe(false),
  );
  fireEvent.click(save);
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT")!;
  expect(JSON.parse(String(put.init?.body))).toEqual({
    grams: 100,
    days: 30,
    humidity: 4,
    kwh_price: 0.35,
  });
});
