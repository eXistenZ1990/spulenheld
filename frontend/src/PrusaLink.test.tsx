import { beforeAll, afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Inventory } from "./data";
import { Printers } from "./Printers";
import { otherModel, stateLabel } from "./PrusaLink";

const mk4s = {
  id: 5,
  ref: "Prusa/Prusa MK4S",
  manufacturer: "Prusa",
  series: "MK",
  name: "MK4S",
  full_name: "Prusa MK4S",
  model_id: null,
  connectable: true,
  protocol: "prusalink",
  picture: false,
};
const catalog = {
  enabled: true,
  sources: [{ synced: 1765650000, status: "ok" }],
  models: [mk4s],
};
const inventory = {
  locations: [],
  brands: [{ id: 1, name: "Prusament" }],
  products: [
    {
      id: 1,
      brand_id: 1,
      name: "Galaxy Black",
      material: "PLA",
      colors: ["#222222"],
    },
  ],
  spools: [
    {
      id: 3,
      number: "S-0003",
      product_id: 1,
      remaining: 640,
      percent: 64,
      status: "active",
      slot_id: null,
      location_id: null,
    },
  ],
} as unknown as Inventory;

function device(spool: number | null, live: object | null = null) {
  return {
    id: 2,
    name: "Werkstatt",
    model: "Prusa MK4S",
    catalog_ref: mk4s.ref,
    catalog_id: 5,
    catalog_model: mk4s.ref,
    serial: "",
    host: "mk4.local",
    extruders: 1,
    watts: null,
    verify: false,
    use_remain: false,
    files: false,
    status: "online",
    connection: "prusalink",
    account_id: null,
    cloud: null,
    fingerprint: null,
    external_code: null,
    login: "maker",
    live,
    units: [
      {
        id: 4,
        index: 0,
        kind: "prusa",
        humidity: null,
        temp: null,
        slots: [{ id: 9, index: 0, active: true, report: {}, spool }],
      },
    ],
  };
}

type Call = { url: string; init?: RequestInit };

function stub(reply: (url: string, init?: RequestInit) => unknown): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      return new Response(JSON.stringify(reply(url, init)), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

function show() {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Printers data={inventory} role="admin" />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

function bodyOf(calls: Call[], part: string) {
  const call = calls.find((c) => c.url.endsWith(part) && c.init?.body);
  return call ? JSON.parse(String(call.init?.body)) : undefined;
}

// jsdom does not implement the modal dialog methods.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});

function nextStep() {
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("adds a Prusa printer over PrusaLink with user and password", async () => {
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.includes("probe")
        ? {
            ok: true,
            printer: "MK4",
            firmware: "6.2.0",
            name: "Werkstatt",
            serial: "SN1",
            mmu: false,
          }
        : { printers: [], removed: [], discovery: false },
  );
  show();
  fireEvent.click(
    await screen.findByRole("button", { name: "Drucker hinzufügen" }),
  );
  fireEvent.click(await screen.findByRole("button", { name: /Prusa/ }));
  fireEvent.click(screen.getByRole("button", { name: /Prusa MK4S/ }));
  const radios = screen.getAllByRole("radio") as HTMLInputElement[];
  expect(radios.map((r) => r.labels?.[0]?.textContent)).toEqual([
    expect.stringMatching(/^PrusaLink/),
    expect.stringMatching(/^Klipper \/ OctoPrint/),
    expect.stringMatching(/^Ohne Verbindung/),
  ]);
  expect(radios[0].checked).toBe(true);
  nextStep();
  expect(screen.queryByLabelText("Seriennummer")).toBeNull();
  expect(screen.getByLabelText("Benutzer")).toHaveProperty("value", "maker");
  expect(screen.getByText(/unverschlüsseltes HTTP/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/IP oder Hostname/), {
    target: { value: "mk4.local" },
  });
  fireEvent.change(screen.getByLabelText("Passwort oder API-Key"), {
    target: { value: "secret" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Verbindung testen/ }));
  expect(await screen.findByText(/Verbunden: Werkstatt · MK4/)).toBeTruthy();
  expect(screen.getByText(/anderes Modell/)).toBeTruthy();
  expect(bodyOf(calls, "/probe")).toEqual({
    host: "mk4.local",
    login: "maker",
    code: "secret",
    printer_id: null,
  });
  nextStep();
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() => expect(bodyOf(calls, "/printers")).toBeTruthy());
  expect(bodyOf(calls, "/printers")).toMatchObject({
    connection: "prusalink",
    host: "mk4.local",
    login: "maker",
    code: "secret",
    catalog_ref: mk4s.ref,
  });
});

it("explains refused logins", async () => {
  stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.includes("probe")
        ? { ok: false, reason: "auth" }
        : { printers: [device(null)], removed: [], discovery: false },
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  fireEvent.click(screen.getByRole("button", { name: /Verbindung testen/ }));
  expect(await screen.findByText(/abgelehnt/)).toBeTruthy();
});

it("keeps the API key login of a saved printer", async () => {
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : {
          printers: [{ ...device(null), login: "" }],
          removed: [],
          discovery: false,
        },
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  expect(screen.getByLabelText("Benutzer")).toHaveProperty("value", "");
  expect(screen.getByLabelText("Passwort oder API-Key")).toHaveProperty(
    "required",
    false,
  );
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() => expect(bodyOf(calls, "/printers/2")).toBeTruthy());
  expect(bodyOf(calls, "/printers/2")).toMatchObject({ login: "", code: "" });
});

it("shows the live state and takes a spool by hand", async () => {
  const live = {
    state: "PRINTING",
    nozzle: 215.4,
    bed: 60,
    file: "Benchy.bgcode",
    progress: 42,
  };
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.includes("jobs")
        ? []
        : { printers: [device(null, live)], removed: [], discovery: false },
  );
  show();
  expect(await screen.findByText("Druckt")).toBeTruthy();
  expect(screen.getByText(/Benchy.bgcode · 42 %/)).toBeTruthy();
  expect(screen.getByText(/Düse 215 °C/)).toBeTruthy();
  expect(screen.getByText("Eingelegte Spule")).toBeTruthy();
  expect(screen.getByText(/Feld anklicken/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Platz 1|Slot 1/ }));
  fireEvent.click(await screen.findByRole("button", { name: /S-0003/ }));
  await vi.waitFor(() =>
    expect(bodyOf(calls, "/assign")).toEqual({ spool_id: 3 }),
  );
});

it("unloads a loaded Prusa spool", async () => {
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.includes("jobs")
        ? []
        : { printers: [device(3)], removed: [], discovery: false },
  );
  show();
  fireEvent.click(
    await screen.findByRole("button", { name: "Spule entnehmen" }),
  );
  await vi.waitFor(() => expect(bodyOf(calls, "/unload")).toEqual({}));
  expect(calls.find((c) => c.url.includes("unload"))?.url).toContain(
    "slots/9/unload",
  );
});

it("labels states and compares models", () => {
  expect(stateLabel("PAUSED")).toBe("Pausiert");
  expect(stateLabel("NEW_STATE")).toBe("NEW_STATE");
  expect(otherModel("MK4S", "Prusa MK4S")).toBe(false);
  expect(otherModel("MK4", "Prusa MK4S")).toBe(true);
  expect(otherModel("", "Prusa MK4S")).toBe(false);
});

it("lets a Prusa printer drop its connection but not switch to Bambu", async () => {
  stub((url) =>
    url.endsWith("printer-catalog")
      ? { ...catalog, models: [] }
      : {
          printers: [{ ...device(null), catalog_ref: null }],
          removed: [],
          discovery: false,
        },
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  const radios = screen.getAllByRole("radio") as HTMLInputElement[];
  expect(radios.map((r) => r.labels?.[0]?.textContent)).toEqual([
    expect.stringMatching(/^PrusaLink/),
    expect.stringMatching(/^Klipper \/ OctoPrint/),
    expect.stringMatching(/^Ohne Verbindung/),
  ]);
});

it("forgets a connection test when the address changes", async () => {
  stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.includes("probe")
        ? {
            ok: true,
            printer: "MK4S",
            firmware: "6.2.0",
            name: "W",
            serial: "",
            mmu: false,
          }
        : { printers: [device(null)], removed: [], discovery: false },
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  fireEvent.click(screen.getByRole("button", { name: /Verbindung testen/ }));
  expect(await screen.findByText(/Verbunden/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/IP oder Hostname/), {
    target: { value: "other.local" },
  });
  expect(screen.queryByText(/Verbunden/)).toBeNull();
});

it("keeps a manually entered Bambu printer on Bambu connections", async () => {
  const bambu = {
    ...device(null),
    name: "P1S",
    model: "P1S",
    catalog_ref: null,
    catalog_id: null,
    catalog_model: null,
    serial: "01P",
    connection: "local",
    login: "",
    units: [],
  };
  stub((url) =>
    url.endsWith("printer-catalog")
      ? { ...catalog, models: [] }
      : url.includes("jobs")
        ? []
        : { printers: [bambu], removed: [], discovery: false },
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  const names = (screen.getAllByRole("radio") as HTMLInputElement[]).map(
    (r) => r.labels?.[0]?.textContent ?? "",
  );
  expect(names.some((n) => n.startsWith("PrusaLink"))).toBe(false);
  expect(names).toHaveLength(2);
});
