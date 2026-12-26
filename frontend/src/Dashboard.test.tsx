import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Dashboard, History } from "./Dashboard";

const data = {
  empties: [],
  brands: [],
  locations: [],
  products: [{ id: 1, name: "Basic", material: "PLA" }],
  spools: [{ id: 3, number: "S-0003", product_id: 1 }],
};
const overview = {
  count: 1,
  grams: 85,
  value: 0,
  unpriced: 0,
  materials: { PLA: 1 },
  maintenance: [{ id: 1, name: "P1S", due: true, days: 90, hours: 501 }],
  low: [],
  dry: [],
  shopping: [],
  events: [],
  limits: {
    grams: 100,
    days: 30,
    humidity: 4,
    reserve_pct: 15,
    reserve_grams: 20,
  },
  review: [{ id: 4, name: "Benchy", printer_id: 2, printer: "X1" }],
  short: [
    {
      id: 9,
      name: "Halterung",
      printer_id: 1,
      printer: "P1S",
      items: [
        {
          slot_id: 1,
          spool_id: 3,
          material: "PLA",
          color: "#FF0000",
          planned: 120,
          needed: 132,
          remaining: 85,
          state: "short",
          backup: [],
        },
      ],
    },
  ],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists prints without enough filament and edits the reserve", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async (url: string) =>
        new Response(
          JSON.stringify(
            url.endsWith("overview") ? overview : { printers: [] },
          ),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
    ),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Dashboard data={data} admin write={false} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  expect(
    await screen.findByText("P1S · Halterung · Filament reicht nicht"),
  ).toBeTruthy();
  expect(
    screen.getByText("S-0003 · Basic · PLA: 85 g da, 132 g gebraucht"),
  ).toBeTruthy();
  expect(screen.getByText("X1 · Benchy · Bitte prüfen")).toBeTruthy();
  expect(screen.getByText("P1S · Wartung fällig")).toBeTruthy();
  const pct = screen.getByLabelText(
    "Reserve beim Druckstart (%)",
  ) as HTMLInputElement;
  const grams = screen.getByLabelText(
    "Mindestreserve beim Druckstart (g)",
  ) as HTMLInputElement;
  expect([pct.value, pct.max, grams.value, grams.max]).toEqual([
    "15",
    "100",
    "20",
    "500",
  ]);
});

it("names the external printer that booked usage in the spool history", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const body = url.includes("events")
        ? [
            {
              id: 2,
              spool_id: 1,
              kind: "printed",
              created: "2026-12-14T10:05:00",
              data: { remaining: 990, printer: 8 },
            },
            {
              id: 1,
              spool_id: 1,
              kind: "created",
              created: "2026-12-14T10:00:00",
              data: { remaining: 1000 },
            },
          ]
        : { printers: [{ id: 8, name: "Voron", units: [] }], removed: [] };
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <History id={1} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  expect(
    await screen.findByText(/Druckverbrauch gebucht · Voron/),
  ).toBeTruthy();
});
