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
  empties: [],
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

const item = {
  slot_id: 1,
  spool_id: 3,
  material: "PLA",
  color: "#FF0000",
  planned: 120,
  needed: 132,
  remaining: 85,
  backup: [],
};

function renderRunning(check: Job["check"]) {
  const running: Job = {
    ...job,
    state: "running",
    booking: "open",
    progress: 2,
    ended: null,
    usage: [],
    check,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(JSON.stringify([running]), {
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
}

it("confirms a running print with enough filament", async () => {
  renderRunning({ status: "ok", items: [{ ...item, state: "ok" }] });
  expect(await screen.findByText("Filament reicht")).toBeTruthy();
  expect(screen.queryByText(/gebraucht/)).toBeNull();
});

it("warns about a running print that lacks filament", async () => {
  renderRunning({ status: "short", items: [{ ...item, state: "short" }] });
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Filament reicht nicht",
  );
  expect(
    screen.getByText("S-0003 · Basic · PLA: 85 g da, 132 g gebraucht"),
  ).toBeTruthy();
});

it("names the spare spool when the AMS can continue", async () => {
  renderRunning({
    status: "backup",
    items: [{ ...item, state: "backup", backup: [3] }],
  });
  expect(await screen.findByText("Knapp, Ersatzspule im AMS")).toBeTruthy();
  expect(screen.getByText(/Ersatz: S-0003/)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("explains why a print could not be checked", async () => {
  renderRunning({ status: "unknown", reason: "file", items: [] });
  expect(
    await screen.findByText("Nicht prüfbar · Druckdatei nicht lesbar"),
  ).toBeTruthy();
});

it("rounds weights in the check", async () => {
  renderRunning({
    status: "short",
    items: [{ ...item, state: "short", remaining: 12.300000000000001 }],
  });
  expect(
    await screen.findByText("S-0003 · Basic · PLA: 12,3 g da, 132 g gebraucht"),
  ).toBeTruthy();
});

it("keeps the sliced grams of unassigned filaments and can book nothing", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  const unassigned: Job = {
    ...job,
    usage: [
      { slot_id: 1, spool_id: 3, grams: 5 },
      {
        slot_id: 2,
        spool_id: null,
        grams: 12,
        material: "PETG",
        color: "#00FF00",
      },
    ],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      return new Response(
        JSON.stringify(init?.method === "PUT" ? unassigned : [unassigned]),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        },
      );
    }),
  );
  vi.stubGlobal("confirm", () => true);
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Jobs printer={1} data={data} write />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByText("Verbrauch korrigieren"));
  const grams = screen.getAllByLabelText(
    /Verbrauch \(g\)/,
  ) as HTMLInputElement[];
  expect(grams.map((g) => g.value)).toEqual(["5", "12"]);
  expect(screen.getAllByText(/PETG #00FF00/)).toHaveLength(2);
  fireEvent.click(screen.getByText("Nichts verbraucht"));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT")!;
  expect(JSON.parse(String(put.init?.body))).toEqual({ usage: [] });
  // Jobs waiting for review stay listed beyond the newest ten.
  expect(calls.some((c) => c.url.includes("booking=review"))).toBe(true);
});

it("needs at least one row, so saving nothing goes through its confirmation", () => {
  expect(valid([])).toBe(false);
});

function show(shown: Job) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify([shown]))),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Jobs printer={1} data={data} write />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

it("asks for another spool when a booked one was deleted", async () => {
  show({
    ...job,
    booking: "booked",
    usage: [
      { slot_id: 1, spool_id: 3, grams: 10 },
      { slot_id: 2, spool_id: 99, grams: 5 },
    ],
  });
  expect(await screen.findByText(/Gelöschte Spule · 5 g/)).toBeTruthy();
  fireEvent.click(screen.getByText("Verbrauch korrigieren"));
  const selects = screen.getAllByRole("combobox") as HTMLSelectElement[];
  // Not spool 3 by accident, which the browser would pick for an unknown id.
  expect(selects.map((s) => s.value)).toEqual(["3", ""]);
  const save = screen.getByText("Speichern") as HTMLButtonElement;
  expect(save.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText("Zeile entfernen 2"));
  expect(save.disabled).toBe(false);
});

it("says why a print needs review", async () => {
  show({ ...job, usage: [{ slot_id: 1, spool_id: null, grams: 12 }] });
  expect(await screen.findByText(/Nicht jedes Filament/)).toBeTruthy();
  cleanup();
  show(job);
  expect(await screen.findByText(/Keine Slicer-Daten/)).toBeTruthy();
});
