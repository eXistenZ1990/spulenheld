import { it, expect, vi, afterEach } from "vitest";
import {
  render,
  fireEvent,
  screen,
  cleanup,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { DryingLimits, DryingPanel, exposureText, isDue } from "./Drying";
import { Editor } from "./Editor";
import type { Inventory, Row } from "./data";

type Call = { url: string; method: string; body: unknown };

/** Answers GET requests from `answers` and records every request. */
function serve(answers: Record<string, unknown>) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({
        url,
        method,
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
      });
      const path = url.replace("/api/v1/", "");
      const body =
        method === "GET" ? (answers[path] ?? []) : (answers[method] ?? {});
      return new Response(JSON.stringify(body), {
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

function show(node: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>{node}</QueryClientProvider>
    </MemoryRouter>,
  );
}

const data: Inventory = {
  products: [{ id: 1, material: "PETG", drying_temp: 65, drying_hours: 4 }],
  brands: [],
  locations: [],
  spools: [],
};
const spool: Row = {
  id: 7,
  product_id: 1,
  opened: "2026-01-01",
  exposed_days: 12.5,
  dry_limit_days: 30,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("describes the time in air and when drying is due", () => {
  expect(exposureText(spool)).toBe("12,5 / 30 Tage an der Luft");
  expect(exposureText({ ...spool, dry_limit_days: null })).toBe(
    "12,5 Tage an der Luft (keine Frist)",
  );
  expect(exposureText({ ...spool, opened: null })).toMatch(/^Verschlossen/);
  expect(isDue(spool)).toBe(false);
  expect(isDue({ ...spool, exposed_days: 31 })).toBe(true);
  expect(isDue({ ...spool, exposed_days: 31, dry_limit_days: null })).toBe(
    false,
  );
});

it("records a drying with the catalog values prefilled", async () => {
  const calls = serve({ "spools/7/dryings": [], dryers: ["Box A"] });
  show(<DryingPanel data={data} spool={spool} write />);
  expect(screen.getByText("12,5 / 30 Tage an der Luft")).toBeTruthy();
  await screen.findByText("Noch keine Trockengänge erfasst.");
  fireEvent.click(screen.getByText("Getrocknet …"));
  const temp = screen.getByLabelText("Temperatur (°C)") as HTMLInputElement;
  const hours = screen.getByLabelText("Dauer (h)") as HTMLInputElement;
  expect([temp.value, hours.value]).toEqual(["65", "4"]);
  fireEvent.change(screen.getByLabelText("Trockner"), {
    target: { value: "Box A" },
  });
  fireEvent.click(screen.getByText("Trockengang speichern"));
  await waitFor(() =>
    expect(calls.some((c) => c.method === "POST")).toBe(true),
  );
  const post = calls.find((c) => c.method === "POST")!;
  expect(post.url).toBe("/api/v1/spools/7/dryings");
  expect(post.body).toMatchObject({ hours: 4, temp: 65, dryer: "Box A" });
  expect((post.body as { date: string }).date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});

it("lists dryings and lets editors delete one", async () => {
  vi.stubGlobal("confirm", () => true);
  const calls = serve({
    "spools/7/dryings": [
      { id: 3, date: "2026-02-01", hours: 4, temp: 65, dryer: "Box A" },
      { id: 2, date: "2026-01-15", hours: null, temp: null, dryer: "" },
    ],
  });
  show(<DryingPanel data={data} spool={spool} write />);
  await screen.findByText("2026-02-01 · 4 h · 65 °C · Box A");
  expect(screen.getByText("2026-01-15")).toBeTruthy();
  fireEvent.click(screen.getByLabelText("Löschen 2026-02-01"));
  await waitFor(() =>
    expect(calls.some((c) => c.method === "DELETE")).toBe(true),
  );
  expect(calls.find((c) => c.method === "DELETE")!.url).toBe(
    "/api/v1/dryings/3",
  );
});

it("hides drying controls from readers", async () => {
  serve({ "spools/7/dryings": [] });
  show(<DryingPanel data={data} spool={spool} write={false} />);
  await screen.findByText("Noch keine Trockengänge erfasst.");
  expect(screen.queryByText("Getrocknet …")).toBeNull();
});

it("edits, adds and removes drying deadlines", async () => {
  const calls = serve({
    "drying-limits": [
      { material: "PLA", days: 60 },
      { material: "TPU", days: 10 },
    ],
    PUT: [
      { material: "PETG", days: 20 },
      { material: "PLA", days: 45 },
    ],
  });
  show(<DryingLimits />);
  fireEvent.click(screen.getByText("Trocknungsfristen je Material"));
  const days = await screen.findAllByLabelText("Tage");
  fireEvent.change(days[0], { target: { value: "45" } });
  fireEvent.click(screen.getByLabelText("Material entfernen TPU"));
  fireEvent.click(screen.getByText("Material hinzufügen"));
  fireEvent.change(screen.getAllByLabelText("Material")[1], {
    target: { value: "PETG" },
  });
  fireEvent.change(screen.getAllByLabelText("Tage")[1], {
    target: { value: "20" },
  });
  fireEvent.click(screen.getByText("Speichern"));
  await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
  expect(calls.find((c) => c.method === "PUT")!.body).toEqual({
    items: [
      { material: "PLA", days: 45 },
      { material: "PETG", days: 20 },
    ],
  });
});

it("saves the dry flag of a location as a boolean", async () => {
  const calls = serve({ POST: { id: 4 } });
  show(<Editor data={data} k="locations" copy={false} />);
  fireEvent.change(screen.getByLabelText("Name *"), {
    target: { value: "Box" },
  });
  fireEvent.click(screen.getByLabelText(/Trocken \(Trockenbox/));
  fireEvent.click(screen.getByText("Speichern"));
  await waitFor(() => expect(calls.length).toBe(1));
  expect(calls[0].body).toMatchObject({ name: "Box", dry: true });
});
