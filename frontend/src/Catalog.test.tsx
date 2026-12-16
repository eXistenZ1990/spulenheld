import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import {
  CatalogPicker,
  catalogPath,
  weight,
  type CatalogEntry,
} from "./Catalog";
import { Editor } from "./Editor";

const entry: CatalogEntry = {
  id: 9,
  ref: "ofd.example:ofd_9",
  manufacturer: "Bambu Lab",
  name: "PLA Matte Charcoal",
  material: "PLA",
  weight: 1000,
  spool_weight: 250,
  diameter: 1.75,
  colors: ["#000000"],
  finish: "",
};
const info = {
  enabled: true,
  count: 2,
  manufacturers: [{ name: "Bambu Lab", count: 2 }],
  sources: [{ synced: 1765650000, status: "ok" }],
};
const pick = { product_id: 4, initial: 1000, tare: 250, price: 19.9 };

type Reply = (url: string, init?: RequestInit) => unknown;

function respond(url: string): unknown {
  if (url.endsWith("catalog/info")) return info;
  if (url.endsWith("session")) return { user: { role: "user" } };
  if (url.endsWith("catalog/use")) return pick;
  return [entry];
}

function stub(reply: Reply, delay?: Promise<void>) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (delay && url.endsWith("catalog/use")) await delay;
      return new Response(JSON.stringify(reply(url, init)), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

function show(ui: ReactNode) {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>
    </MemoryRouter>,
  );
}

async function search(text: string) {
  fireEvent.change(await screen.findByLabelText("Filament suchen"), {
    target: { value: text },
  });
  return screen.findByText("PLA Matte Charcoal");
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("builds the search path and formats weights", () => {
  expect(catalogPath(" pla ", "Bambu Lab")).toBe(
    "catalog?limit=40&q=pla&manufacturer=Bambu+Lab",
  );
  expect(catalogPath("", "")).toBe("catalog?limit=40");
  expect(weight(1000)).toBe("1 kg");
  expect(weight(250)).toBe("250 g");
});

it("searches the catalog and hands the chosen spool to the form", async () => {
  const calls = stub(respond);
  const onPick = vi.fn();
  show(<CatalogPicker onPick={onPick} productId={4} />);
  expect(await screen.findByText(/Open Filament Database/)).toBeTruthy();
  expect(screen.getByText(/Filament manuell anlegen/)).toBeTruthy();
  expect(screen.queryByText("Jetzt aktualisieren")).toBeNull();
  fireEvent.click(await search("charcoal"));
  await vi.waitFor(() => expect(onPick).toHaveBeenCalledWith(pick));
  const use = calls.find((c) => c.url === "/api/v1/catalog/use")!;
  expect(JSON.parse(String(use.init?.body))).toEqual({ ref: entry.ref });
  expect(calls.some((c) => c.url.includes("q=charcoal"))).toBe(true);
  expect((await screen.findByRole("status")).textContent).toContain(
    "PLA Matte Charcoal",
  );
  expect(screen.getByText(/#000000/).className).toBe("sr-only");
});

it("hides the confirmation once the form holds another filament", async () => {
  stub(respond);
  show(<CatalogPicker onPick={() => {}} productId={7} />);
  fireEvent.click(await search("charcoal"));
  await vi.waitFor(() =>
    expect(document.querySelector("button[disabled]")).toBeNull(),
  );
  expect(screen.queryByRole("status")).toBeNull();
});

it("locks the spool form until the picked entry is applied", async () => {
  let release = () => {};
  const delay = new Promise<void>((resolve) => (release = resolve));
  stub(respond, delay);
  const data = {
    products: [
      { id: 1, brand_id: 1, name: "Old", price: 39.99 },
      { id: 4, brand_id: 1, name: "Charcoal from catalog", price: 19.9 },
    ],
    brands: [{ id: 1, tare: 200 }],
    locations: [],
    spools: [],
  };
  show(<Editor data={data} copy={false} k="spools" />);
  const product = screen.getByRole("combobox", { name: "Filament *" });
  fireEvent.change(product, { target: { value: "1" } });
  fireEvent.click(await search("charcoal"));
  const save = screen.getByText("Speichern") as HTMLButtonElement;
  await vi.waitFor(() => expect(save.closest("fieldset")?.disabled).toBe(true));
  release();
  await vi.waitFor(() =>
    expect(save.closest("fieldset")?.disabled).toBe(false),
  );
  expect((product as HTMLSelectElement).value).toBe("4");
  const price = screen.getByLabelText(/Preis/) as HTMLInputElement;
  expect(price.value).toBe("19.9");
  expect((screen.getByLabelText(/Leergewicht/) as HTMLInputElement).value).toBe(
    "250",
  );
});

it("waits for the first download and offers a retry on errors", async () => {
  stub((url) =>
    url.endsWith("catalog/info")
      ? { enabled: true, count: 0, manufacturers: [], sources: [] }
      : { user: { role: "admin" } },
  );
  show(<CatalogPicker onPick={() => {}} />);
  expect(screen.queryByLabelText("Filament suchen")).toBeNull();
  expect(await screen.findByText(/noch nicht geladen/)).toBeTruthy();
  expect(screen.queryByLabelText("Filament suchen")).toBeNull();
  expect(await screen.findByText("Jetzt aktualisieren")).toBeTruthy();
});

it("enables the first search only after the catalog has entries", async () => {
  const calls = stub((url) => {
    if (url.endsWith("catalog/info")) return { ...info, count: 0 };
    if (url.endsWith("session")) return { user: { role: "admin" } };
    if (url.endsWith("catalog/sync")) return info;
    return respond(url);
  });
  show(<CatalogPicker onPick={() => {}} />);
  expect(screen.queryByLabelText("Filament suchen")).toBeNull();
  fireEvent.click(await screen.findByText("Jetzt aktualisieren"));
  expect(await search("charcoal")).toBeTruthy();
  expect(calls.filter((c) => c.url.includes("q=charcoal"))).toHaveLength(1);
});

it("disappears when the catalog is turned off", async () => {
  stub((url) =>
    url.endsWith("catalog/info")
      ? { enabled: false, count: 5, manufacturers: [], sources: [] }
      : { user: { role: "admin" } },
  );
  show(<CatalogPicker onPick={() => {}} />);
  await vi.waitFor(() => expect(document.querySelector(".catalog")).toBeNull());
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(document.querySelector(".catalog")).toBeNull();
});
