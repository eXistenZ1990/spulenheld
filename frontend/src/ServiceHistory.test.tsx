import { afterEach, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ServiceHistory } from "./ServiceHistory";

const entry = {
  id: 3,
  performed: "2026-12-01",
  hours: 120,
  notes: "Düse",
  checklist: [],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(entries: { current: object[] }) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      return new Response(
        JSON.stringify(init?.method === "GET" ? entries.current : { id: 3 }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }),
  );
  const client = new QueryClient();
  const { container } = render(
    <QueryClientProvider client={client}>
      <ServiceHistory tasks={[]} printer={1} purchased={null} write />
    </QueryClientProvider>,
  );
  const details = container.querySelector("details")!;
  details.open = true;
  fireEvent(details, new Event("toggle"));
  return { calls, client };
}

it("sends the entry as the form showed it", async () => {
  const { calls } = show({ current: [entry] });
  fireEvent.click(await screen.findByText("Wartung bearbeiten"));
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT")!;
  expect(JSON.parse(String(put.init?.body)).expected).toEqual({
    performed: "2026-12-01",
    hours: 120,
    notes: "Düse",
    checklist: [],
  });
});

it("leaves the edit mode when someone deletes the entry", async () => {
  const entries = { current: [entry] as object[] };
  const { client } = show(entries);
  fireEvent.click(await screen.findByText("Wartung bearbeiten"));
  expect(screen.queryByText("Wartung nachtragen")).toBeNull();
  entries.current = [];
  await act(() =>
    client.invalidateQueries({ queryKey: ["service-history", 1] }),
  );
  expect(await screen.findByRole("status")).toHaveProperty(
    "textContent",
    "Der bearbeitete Eintrag wurde inzwischen gelöscht.",
  );
  expect(screen.getByText("Wartung nachtragen")).toBeTruthy();
});

it("reloads the entry after a conflict instead of retrying the old copy", async () => {
  const entries = { current: [entry] as object[] };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "PUT"
        ? new Response(JSON.stringify({ detail: "conflict_changed" }), {
            status: 409,
          })
        : new Response(JSON.stringify(entries.current), { status: 200 }),
    ),
  );
  const { container } = render(
    <QueryClientProvider client={new QueryClient()}>
      <ServiceHistory tasks={[]} printer={1} purchased={null} write />
    </QueryClientProvider>,
  );
  const details = container.querySelector("details")!;
  details.open = true;
  fireEvent(details, new Event("toggle"));
  fireEvent.click(await screen.findByText("Wartung bearbeiten"));
  entries.current = [{ ...entry, notes: "Düse und Riemen" }];
  fireEvent.click(screen.getByText("Speichern"));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "inzwischen geändert",
  );
  // The form closed and the list shows the newer entry.
  expect(await screen.findByText("Düse und Riemen")).toBeTruthy();
  expect(screen.queryByText("Speichern")).toBeNull();
});
