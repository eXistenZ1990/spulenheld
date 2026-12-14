import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Jobs, valid, type Job } from "./Jobs";

const job: Job = {
  id: 7,
  printer_id: 1,
  name: "Benchy",
  state: "finished",
  booking: "review",
  progress: 100,
  started: "2026-12-13T10:00:00",
  ended: "2026-12-13T11:00:00",
  usage: [{ slot_id: 1, spool_id: 3, grams: null }],
  grams: 0,
};
const data = {
  brands: [],
  locations: [],
  products: [{ id: 1, name: "Basic", material: "PLA" }],
  spools: [{ id: 3, number: "S-0003", product_id: 1 }],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("requires a spool and a non-negative weight for every entry", () => {
  expect(valid([{ spool_id: "3", grams: "12.5" }])).toBe(true);
  expect(valid([{ spool_id: "", grams: "1" }])).toBe(false);
  expect(valid([{ spool_id: "3", grams: "" }])).toBe(false);
  expect(valid([{ spool_id: "3", grams: "-1" }])).toBe(false);
});

it("lets a writer enter the usage of a print that needs review", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      return new Response(
        JSON.stringify(init?.method === "PUT" ? job : [job]),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        },
      );
    }),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Jobs printer={1} data={data} write />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  expect(await screen.findByText("Benchy")).toBeTruthy();
  expect(screen.getByText("Bitte prüfen")).toBeTruthy();
  fireEvent.click(screen.getByText("Verbrauch korrigieren"));
  const grams = screen.getByLabelText(/Verbrauch \(g\)/);
  const save = screen.getByText("Speichern") as HTMLButtonElement;
  expect(save.disabled).toBe(true);
  fireEvent.change(grams, { target: { value: "18" } });
  fireEvent.click(save);
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT")!;
  expect(put.url).toBe("/api/v1/jobs/7");
  expect(JSON.parse(String(put.init?.body))).toEqual({
    usage: [{ spool_id: 3, grams: 18 }],
  });
});

it("shows the cost of a booked print", async () => {
  const booked: Job = {
    ...job,
    booking: "booked",
    usage: [{ slot_id: 1, spool_id: 3, grams: 50 }],
    grams: 50,
    cost: 1.12,
    filament: 1,
    energy: 0.12,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(JSON.stringify([booked]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    ),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Jobs printer={1} data={data} write={false} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  expect(await screen.findByText(/1,12/)).toBeTruthy();
});
