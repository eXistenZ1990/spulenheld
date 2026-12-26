import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import {
  CatalogPicker,
  catalogPath,
  colorsPath,
  linesPath,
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
  sources: [
    { name: "api.openfilamentdatabase.org", synced: 1765650000, status: "ok" },
  ],
};
const pick = { product_id: 4, initial: 1000, tare: 250, price: 19.9 };
const lines = [
  { material: "PETG", line: "PETG HF", count: 1 },
  { material: "PLA", line: "PLA Matte", count: 2 },
];
const shades: CatalogEntry[] = [
  { ...entry, line: "PLA Matte", color: "Charcoal" },
  {
    ...entry,
    id: 10,
    ref: "ofd.example:ofd_10",
    name: "PLA Matte Charcoal",
    weight: 250,
    line: "PLA Matte",
    color: "Charcoal",
  },
];

type Reply = (url: string, init?: RequestInit) => unknown;

function respond(url: string): unknown {
  if (url.endsWith("catalog/info")) return info;
  if (url.endsWith("session")) return { user: { role: "user" } };
  if (url.endsWith("catalog/use")) return pick;
  if (url.includes("catalog/lines")) return lines;
  if (url.includes("line=")) return shades;
  return [entry];
}

async function chooseLine(name: string) {
  fireEvent.change(await screen.findByLabelText("Hersteller"), {
    target: { value: "Bambu Lab" },
  });
  const select = await screen.findByLabelText("Filamentart");
  const option = (await screen.findByRole("option", {
    name,
  })) as HTMLOptionElement;
  fireEvent.change(select, { target: { value: option.value } });
  return select as HTMLSelectElement;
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
  // The feeds are English; common German color words are translated.
  expect(catalogPath("PLA Matte Schwarz", "")).toBe(
    "catalog?limit=40&q=PLA+Matte+black",
  );
  expect(catalogPath("dunkelgrau WEISS grün", "")).toBe(
    "catalog?limit=40&q=dark+gray+white+green",
  );
  expect(linesPath("Bambu Lab")).toBe("catalog/lines?manufacturer=Bambu+Lab");
  expect(colorsPath("Bambu Lab", "PLA", "PLA Matte")).toBe(
    "catalog?limit=500&manufacturer=Bambu+Lab&material=PLA&line=PLA+Matte",
  );
  expect(weight(1000)).toBe("1 kg");
  expect(weight(250)).toBe("250 g");
});

it("picks a spool by manufacturer, filament type and color", async () => {
  const calls = stub(respond);
  const onPick = vi.fn();
  show(<CatalogPicker onPick={onPick} productId={4} />);
  expect(screen.queryByLabelText("Filamentart")).toBeNull();
  await chooseLine("PLA Matte (2)");
  expect(screen.getByRole("group", { name: "PETG" })).toBeTruthy();
  const colors = await screen.findByRole("list", { name: "Farben" });
  const tiles = colors.querySelectorAll("button");
  expect(tiles).toHaveLength(2);
  expect(tiles[0].textContent).toContain("Charcoal");
  expect(tiles[1].textContent).toContain("250 g");
  expect(calls.some((c) => c.url.endsWith("material=PLA&line=PLA+Matte"))).toBe(
    true,
  );
  fireEvent.click(tiles[1]);
  await vi.waitFor(() => expect(onPick).toHaveBeenCalledWith(pick));
  const use = calls.find((c) => c.url === "/api/v1/catalog/use")!;
  expect(JSON.parse(String(use.init?.body))).toEqual({ ref: shades[1].ref });
});

it("starts over with the filament type when the manufacturer changes", async () => {
  stub(respond);
  show(<CatalogPicker onPick={() => {}} />);
  await chooseLine("PLA Matte (2)");
  expect(await screen.findByRole("list", { name: "Farben" })).toBeTruthy();
  const maker = screen.getByLabelText("Hersteller");
  fireEvent.change(maker, { target: { value: "" } });
  expect(screen.queryByLabelText("Filamentart")).toBeNull();
  expect(screen.queryByRole("list", { name: "Farben" })).toBeNull();
  fireEvent.change(maker, { target: { value: "Bambu Lab" } });
  const line = (await screen.findByLabelText(
    "Filamentart",
  )) as HTMLSelectElement;
  expect(line.value).toBe("");
  expect(screen.queryByRole("list", { name: "Farben" })).toBeNull();
});

it("prefers the free search over the color list", async () => {
  stub(respond);
  show(<CatalogPicker onPick={() => {}} />);
  await chooseLine("PLA Matte (2)");
  expect(await screen.findByRole("list", { name: "Farben" })).toBeTruthy();
  await search("charcoal");
  expect(screen.queryByRole("list", { name: "Farben" })).toBeNull();
  expect(screen.getByRole("list", { name: "Treffer im Katalog" })).toBeTruthy();
});

it("clears an earlier search when a filament type is chosen", async () => {
  stub(respond);
  show(<CatalogPicker onPick={() => {}} />);
  await search("charcoal");
  await chooseLine("PLA Matte (2)");
  expect(await screen.findByRole("list", { name: "Farben" })).toBeTruthy();
  expect(
    (screen.getByLabelText("Filament suchen") as HTMLInputElement).value,
  ).toBe("");
});

it("drops a filament type that a catalog refresh removed", async () => {
  let offered = lines;
  stub((url) => {
    if (url.endsWith("session")) return { user: { role: "admin" } };
    if (url.endsWith("catalog/sync")) return info;
    if (url.includes("catalog/lines")) return offered;
    return respond(url);
  });
  show(<CatalogPicker onPick={() => {}} />);
  const select = await chooseLine("PLA Matte (2)");
  expect(await screen.findByRole("list", { name: "Farben" })).toBeTruthy();
  offered = lines.filter((l) => l.line !== "PLA Matte");
  fireEvent.click(screen.getByText("Jetzt aktualisieren"));
  await vi.waitFor(() =>
    expect(screen.queryByRole("option", { name: "PLA Matte (2)" })).toBeNull(),
  );
  expect(select.value).toBe("");
  expect(screen.queryByRole("list", { name: "Farben" })).toBeNull();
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
    empties: [],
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

it("keeps an own empty spool when a catalog entry is picked later", async () => {
  stub(respond);
  const data = {
    products: [{ id: 4, brand_id: 1, name: "Charcoal", price: 19.9 }],
    brands: [{ id: 1, tare: 200 }],
    locations: [],
    spools: [],
    empties: [{ id: 7, name: "Printed", tare: 180 }],
  };
  show(<Editor data={data} copy={false} k="spools" />);
  const own = screen.getByLabelText(/^Eigene Leerspule/) as HTMLSelectElement;
  const tare = screen.getByLabelText(/^Leergewicht/) as HTMLInputElement;
  fireEvent.change(own, { target: { value: "7" } });
  fireEvent.click(await search("charcoal"));
  const product = screen.getByRole("combobox", { name: "Filament *" });
  await vi.waitFor(() =>
    expect((product as HTMLSelectElement).value).toBe("4"),
  );
  expect(tare.value).toBe("180");
  // Without it, the weight from the catalog applies.
  fireEvent.change(own, { target: { value: "" } });
  expect(tare.value).toBe("250");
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

it("credits the sources the server names", async () => {
  stub((url) =>
    url.endsWith("catalog/info")
      ? {
          ...info,
          sources: [
            { name: "api.openfilamentdatabase.org", synced: 1, status: "ok" },
            { name: "filaments.example", synced: 1, status: "ok" },
          ],
        }
      : respond(url),
  );
  show(<CatalogPicker onPick={() => {}} />);
  const known = await screen.findByRole("link", {
    name: "Open Filament Database",
  });
  expect(known.getAttribute("href")).toBe("https://openfilamentdatabase.org");
  const other = screen.getByRole("link", { name: "filaments.example" });
  expect(other.getAttribute("href")).toBe("https://filaments.example");
  expect(screen.queryByText(/SpoolmanDB/)).toBeNull();
});

it("shows admins why an update failed and lets them accept a shrunk feed", async () => {
  const failed = {
    ...info,
    sources: [
      {
        name: "api.openfilamentdatabase.org",
        url: "https://api.openfilamentdatabase.org/spoolman/filaments.json",
        synced: 1,
        status: "error",
        message: "feed shrank from 900 to 10 entries",
      },
    ],
  };
  const calls = stub((url) => {
    if (url.endsWith("catalog/info")) return failed;
    if (url.endsWith("session")) return { user: { role: "admin" } };
    if (url.includes("catalog/sync")) return info;
    return respond(url);
  });
  show(<CatalogPicker onPick={() => {}} />);
  expect(
    await screen.findByText(/feed shrank from 900 to 10 entries/),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Trotzdem übernehmen" }));
  await vi.waitFor(() => expect(screen.queryByText(/feed shrank/)).toBeNull());
  const forced = calls.find((c) => c.url.endsWith("catalog/sync?force=true"));
  expect(forced?.init?.method).toBe("POST");
});

it("tells readers only that the update failed", async () => {
  stub((url) =>
    url.endsWith("catalog/info")
      ? { ...info, sources: [{ ...info.sources[0], status: "error" }] }
      : respond(url),
  );
  show(<CatalogPicker onPick={() => {}} />);
  expect(
    await screen.findByText(/Letzte Aktualisierung fehlgeschlagen/),
  ).toBeTruthy();
  expect(screen.queryByText("Trotzdem übernehmen")).toBeNull();
});
