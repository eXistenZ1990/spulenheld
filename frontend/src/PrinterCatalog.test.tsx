import { beforeAll, afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import {
  byCode,
  cloudModel,
  makers,
  matches,
  seriesOf,
  PrinterPicker,
  type PrinterModel,
} from "./PrinterCatalog";
import { Printers } from "./Printers";

function model(
  id: number,
  manufacturer: string,
  series: string,
  name: string,
  extra: Partial<PrinterModel> = {},
): PrinterModel {
  return {
    id,
    ref: `${manufacturer}/${name}`,
    manufacturer,
    series,
    name,
    full_name: `${manufacturer} ${name}`,
    model_id: null,
    connectable: false,
    protocol: null,
    picture: true,
    ...extra,
  };
}

const bambu = { connectable: true, protocol: "bambu" as const };
const models = [
  model(1, "Bambu Lab", "A", "A1", { ...bambu, model_id: "N2S" }),
  model(2, "Bambu Lab", "P", "P1S", { ...bambu, model_id: "C12" }),
  model(3, "Bambu Lab", "P", "P2S", bambu),
  model(4, "Anycubic", "Kobra", "Kobra 3"),
  model(5, "Prusa", "MK", "MK4S", { picture: false }),
];
const catalog = {
  enabled: true,
  sources: [{ synced: 1765650000, status: "ok" }],
  models,
};
const empty = { printers: [], removed: [], discovery: false };
const inventory = {
  locations: [],
  empties: [],
  brands: [],
  products: [],
  spools: [],
};

type Call = { url: string; init?: RequestInit };

function stub(reply: (url: string, init?: RequestInit) => unknown): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      const answer = reply(url, init);
      if (answer instanceof Response) return answer;
      return new Response(JSON.stringify(answer), {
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

async function startWizard() {
  show(<Printers data={inventory} role="admin" />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Drucker hinzufügen" }),
  );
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

it("groups manufacturers, series and search matches", () => {
  expect(makers(models).map((m) => [m.name, m.count, m.connectable])).toEqual([
    ["Bambu Lab", 3, true],
    ["Anycubic", 1, false],
    ["Prusa", 1, false],
  ]);
  expect(
    seriesOf(models, "Bambu Lab").map((s) => [s.name, s.count, s.first.id]),
  ).toEqual([
    ["A", 1, 1],
    ["P", 2, 2],
  ]);
  expect(matches(models, "bambu p").map((m) => m.id)).toEqual([2, 3]);
  expect(matches(models, "kobra 3").map((m) => m.id)).toEqual([4]);
  expect(byCode(models, "C12")?.id).toBe(2);
  expect(byCode(models, "")).toBeUndefined();
});

it("walks from manufacturer to series to a model with pictures", async () => {
  stub(() => catalog);
  const onPick = vi.fn();
  show(<PrinterPicker onPick={onPick} onManual={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: /Bambu Lab/ }));
  fireEvent.click(screen.getByRole("button", { name: /Serie P/ }));
  const pictures = document.querySelectorAll("img.model-picture");
  expect([...pictures].map((i) => i.getAttribute("src"))).toEqual([
    "/api/v1/printer-catalog/2/image?ref=Bambu%20Lab%2FP1S",
    "/api/v1/printer-catalog/3/image?ref=Bambu%20Lab%2FP2S",
  ]);
  fireEvent.click(screen.getByRole("button", { name: /Bambu Lab P1S/ }));
  expect(onPick).toHaveBeenCalledWith(models[1]);
  // The trail leads back to the series and the manufacturers.
  fireEvent.click(screen.getByRole("button", { name: "Bambu Lab" }));
  expect(screen.getByRole("button", { name: /Serie A/ })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Hersteller" }));
  expect(screen.getByRole("button", { name: /Prusa/ })).toBeTruthy();
});

it("skips the series step for one series and searches all models", async () => {
  stub(() => catalog);
  show(<PrinterPicker onPick={vi.fn()} onManual={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: /Prusa/ }));
  // Models without a picture show a placeholder instead of a broken image.
  expect(document.querySelector("img.model-picture")).toBeNull();
  expect(screen.getByText("Verbindung folgt später")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Drucker suchen"), {
    target: { value: "kobra" },
  });
  expect(screen.getByRole("button", { name: /Anycubic Kobra 3/ })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Prusa MK4S/ })).toBeNull();
});

it("credits every profile library the models come from", async () => {
  const sources = [
    { name: "OrcaSlicer/OrcaSlicer", synced: 1765650000, status: "ok" },
    { name: "bambulab/BambuStudio", synced: 1765650000, status: "ok" },
  ];
  stub(() => ({ ...catalog, sources }));
  show(<PrinterPicker onPick={vi.fn()} onManual={vi.fn()} />);
  const studio = await screen.findByRole("link", { name: "BambuStudio" });
  expect(studio.getAttribute("href")).toBe(
    "https://github.com/bambulab/BambuStudio",
  );
  expect(screen.getByRole("link", { name: "OrcaSlicer" })).toBeTruthy();
});

it("credits OrcaSlicer when the server names no library", async () => {
  stub(() => catalog);
  show(<PrinterPicker onPick={vi.fn()} onManual={vi.fn()} />);
  const orca = await screen.findByRole("link", { name: "OrcaSlicer" });
  expect(orca.getAttribute("href")).toBe(
    "https://github.com/OrcaSlicer/OrcaSlicer",
  );
});

it("tells the user when the catalog is still empty", async () => {
  stub(() => ({ ...catalog, models: [] }));
  const onManual = vi.fn();
  show(<PrinterPicker onPick={vi.fn()} onManual={onManual} />);
  expect(await screen.findByText(/noch nicht geladen/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /manuell eingeben/ }));
  expect(onManual).toHaveBeenCalled();
});

it("adds a printer of another vendor without a connection", async () => {
  const calls = stub((url, init) =>
    url.endsWith("printer-catalog")
      ? catalog
      : init?.method === "POST"
        ? { id: 1 }
        : empty,
  );
  await startWizard();
  fireEvent.click(await screen.findByRole("button", { name: /Prusa/ }));
  fireEvent.click(screen.getByRole("button", { name: /Prusa MK4S/ }));
  expect(screen.getByText(/noch keine Live-Verbindung/)).toBeTruthy();
  const radios = screen.getAllByRole("radio") as HTMLInputElement[];
  expect(radios.map((r) => r.labels?.[0]?.textContent)).toEqual([
    expect.stringMatching(/^Klipper \/ OctoPrint/),
    expect.stringMatching(/^Ohne Verbindung/),
  ]);
  expect(screen.getByRole("radio", { name: /Ohne Verbindung/ })).toHaveProperty(
    "checked",
    true,
  );
  nextStep();
  nextStep();
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "POST")).toBe(true),
  );
  const post = calls.find((c) => c.init?.method === "POST");
  expect(JSON.parse(String(post?.init?.body))).toMatchObject({
    name: "Prusa MK4S",
    model: "Prusa MK4S",
    catalog_ref: "Prusa/MK4S",
    connection: "none",
  });
});

it("keeps the connection choice for Bambu models", async () => {
  stub((url) => (url.endsWith("printer-catalog") ? catalog : empty));
  await startWizard();
  fireEvent.click(await screen.findByRole("button", { name: /Bambu Lab/ }));
  fireEvent.click(screen.getByRole("button", { name: /Serie A/ }));
  fireEvent.click(screen.getByRole("button", { name: /Bambu Lab A1/ }));
  expect(screen.getAllByRole("radio")).toHaveLength(4);
  const local = screen.getByRole("radio", { name: /Lokal/ });
  expect((local as HTMLInputElement).checked).toBe(true);
  expect(screen.getByText("Bambu Lab A1", { selector: "strong" })).toBeTruthy();
});

it("moves focus along the steps and blocks other vendors for linked printers", async () => {
  stub(() => catalog);
  show(<PrinterPicker connectableOnly onPick={vi.fn()} onManual={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: /Prusa/ }));
  expect(document.activeElement?.textContent).toBe("Prusa · Serie MK");
  const tile = screen.getByRole("button", { name: /Prusa MK4S/ });
  expect((tile as HTMLButtonElement).disabled).toBe(true);
});

it("lets an unconnected printer get a serial when it is connected", async () => {
  const unconnected = {
    id: 7,
    name: "Werkstatt",
    model: "Bambu Lab A1",
    catalog_ref: "Bambu Lab/A1",
    catalog_id: 1,
    catalog_model: "Bambu Lab/A1",
    serial: "",
    host: "",
    extruders: 1,
    verify: false,
    use_remain: false,
    files: false,
    status: "offline",
    connection: "none",
    account_id: null,
    cloud: null,
    fingerprint: null,
    units: [],
  };
  stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : { printers: [unconnected], removed: [], discovery: false },
  );
  show(<Printers data={inventory} role="admin" />);
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  fireEvent.click(screen.getByRole("radio", { name: /Lokal/ }));
  const serial = screen.getByLabelText("Seriennummer") as HTMLInputElement;
  expect(serial.readOnly).toBe(false);
});

it("maps older Bambu discovery names to catalog models", () => {
  const x1c = model(9, "Bambu Lab", "X", "X1 Carbon", {
    ...bambu,
    model_id: "BL-P001",
  });
  expect(byCode([x1c], "3DPrinter-X1-Carbon")?.id).toBe(9);
});

const linked = {
  id: 3,
  name: "Werkbank",
  model: "C12",
  catalog_ref: null,
  catalog_id: 2,
  catalog_model: "Bambu Lab/P1S",
  serial: "01P",
  host: "p.local",
  extruders: 1,
  verify: true,
  use_remain: false,
  files: true,
  status: "online",
  connection: "local",
  account_id: null,
  cloud: null,
  fingerprint: null,
  units: [],
};

it("lets an edited printer leave an inferred model for manual entry", async () => {
  const calls = stub((url, init) =>
    url.endsWith("printer-catalog")
      ? catalog
      : init?.method === "PUT"
        ? { id: 3 }
        : { printers: [linked], removed: [], discovery: false },
  );
  show(<Printers data={inventory} role="admin" />);
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  expect(await screen.findByText("Bambu Lab P1S")).toBeTruthy();
  fireEvent.click(
    screen.getByRole("button", { name: "Anderes Modell wählen" }),
  );
  expect(document.activeElement?.tagName).toBe("H1");
  fireEvent.click(screen.getByRole("button", { name: /manuell eingeben/ }));
  expect(document.activeElement?.tagName).toBe("H2");
  expect(screen.queryByText("Bambu Lab P1S")).toBeNull();
  fireEvent.change(screen.getByLabelText("Modell"), {
    target: { value: "Eigenbau" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT");
  expect(JSON.parse(String(put?.init?.body))).toMatchObject({
    model: "Eigenbau",
    catalog_ref: null,
  });
});

it("recognises each discovered device anew unless a model was chosen", async () => {
  const devices = [
    { serial: "01P", name: "Links", host: "10.0.0.2", model: "C12" },
    { serial: "03A", name: "Rechts", host: "10.0.0.3", model: "N2S" },
  ];
  stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.endsWith("discovery")
        ? devices
        : { printers: [], removed: [], discovery: true },
  );
  await startWizard();
  fireEvent.click(
    await screen.findByRole("button", { name: /manuell eingeben/ }),
  );
  nextStep();
  fireEvent.click(screen.getByRole("button", { name: "Im LAN suchen" }));
  fireEvent.click(await screen.findByRole("button", { name: /Links/ }));
  expect(screen.getByText("Bambu Lab P1S")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Rechts/ }));
  expect(screen.getByText("Bambu Lab A1")).toBeTruthy();
  expect(screen.queryByText("Bambu Lab P1S")).toBeNull();
});

it("hands cleared fields back to the next discovered device", async () => {
  const devices = [
    { serial: "01P", name: "Links", host: "10.0.0.2", model: "C12" },
    { serial: "03A", name: "Rechts", host: "10.0.0.3", model: "N2S" },
  ];
  stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : url.endsWith("discovery")
        ? devices
        : { printers: [], removed: [], discovery: true },
  );
  await startWizard();
  fireEvent.click(
    await screen.findByRole("button", { name: /manuell eingeben/ }),
  );
  nextStep();
  const model = screen.getByLabelText("Modell");
  fireEvent.change(model, { target: { value: "Eigenbau" } });
  fireEvent.change(model, { target: { value: "" } });
  fireEvent.change(screen.getByLabelText("Name"), {
    target: { value: "Keller" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Im LAN suchen" }));
  fireEvent.click(await screen.findByRole("button", { name: /Links/ }));
  fireEvent.click(screen.getByRole("button", { name: /Rechts/ }));
  expect(screen.getByText("Bambu Lab A1")).toBeTruthy();
  expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe(
    "Keller",
  );
});

it("offers manual entry while the catalog is switched off", async () => {
  stub((url) =>
    url.endsWith("printer-catalog")
      ? { ...catalog, enabled: false }
      : { printers: [linked], removed: [], discovery: false },
  );
  show(<Printers data={inventory} role="admin" />);
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  expect(await screen.findByText("Bambu Lab P1S")).toBeTruthy();
  expect(
    screen.queryByRole("button", { name: "Anderes Modell wählen" }),
  ).toBeNull();
  fireEvent.click(
    screen.getByRole("button", { name: "Modell selbst eingeben" }),
  );
  expect(screen.getByLabelText("Modell")).toBeTruthy();
  expect(screen.queryByText("Bambu Lab P1S")).toBeNull();
});

it("adds a printer of another vendor as Klipper / OctoPrint printer", async () => {
  const calls = stub((url, init) =>
    url.endsWith("printer-catalog")
      ? catalog
      : init?.method === "POST"
        ? { id: 1 }
        : empty,
  );
  await startWizard();
  fireEvent.click(await screen.findByRole("button", { name: /Prusa/ }));
  fireEvent.click(screen.getByRole("button", { name: /Prusa MK4S/ }));
  fireEvent.click(screen.getByRole("radio", { name: /Klipper/ }));
  expect(screen.getByText(/Druckerkarte eine Adresse/)).toBeTruthy();
  expect(screen.queryByLabelText("Seriennummer")).toBeNull();
  nextStep();
  nextStep();
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "POST")).toBe(true),
  );
  const post = calls.find((c) => c.init?.method === "POST");
  expect(JSON.parse(String(post?.init?.body))).toMatchObject({
    catalog_ref: "Prusa/MK4S",
    connection: "external",
  });
});

it("shows the address of an external printer instead of AMS and jobs", async () => {
  const voron = {
    id: 8,
    name: "Voron",
    model: "Voron 2.4",
    catalog_ref: null,
    catalog_id: null,
    catalog_model: null,
    serial: "",
    host: "",
    extruders: 1,
    watts: null,
    verify: false,
    use_remain: false,
    files: false,
    status: "offline",
    connection: "external",
    account_id: null,
    cloud: null,
    fingerprint: null,
    external_code: "abc234defg",
    units: [],
  };
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : { printers: [voron], removed: [], discovery: false },
  );
  show(<Printers data={inventory} role="admin" />);
  const address = await screen.findByText(/\/d\/abc234defg$/);
  expect(address.tagName).toBe("CODE");
  expect(screen.getByText(/server: http.*\/d\/abc234defg/)).toBeTruthy();
  expect(screen.getByText(/über Klipper \/ OctoPrint/)).toBeTruthy();
  expect(screen.queryByText("Noch keine AMS-Daten")).toBeNull();
  expect(calls.some((c) => c.url.includes("jobs"))).toBe(false);
});

it("validates manual entries without a catalog and discards a cancelled draft", async () => {
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? { ...catalog, enabled: false, models: [] }
      : empty,
  );
  await startWizard();
  const dialog = await screen.findByRole("dialog", {
    name: "Drucker hinzufügen",
  });
  fireEvent.click(
    await screen.findByRole("radio", { name: /Ohne Verbindung/ }),
  );
  expect(dialog.querySelectorAll("ol li")).toHaveLength(3);
  nextStep();
  nextStep();
  expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Name"), {
    target: { value: "Werkstatt" },
  });
  fireEvent.change(screen.getByLabelText("Modell"), {
    target: { value: "Eigenbau" },
  });
  nextStep();
  expect(screen.getByText("Werkstatt")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Zurück" }));
  expect(screen.getByLabelText("Name")).toHaveProperty("value", "Werkstatt");
  // A filled-in draft is only discarded after confirmation.
  const ask = vi.fn(() => false);
  vi.stubGlobal("confirm", ask);
  fireEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
  expect(ask).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("dialog")).toBeTruthy();
  ask.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(calls.some((c) => c.init?.method === "POST")).toBe(false);
});

it("matches Bambu cloud product names and codes without guessing other models", () => {
  expect(cloudModel(models, "C12")?.ref).toBe("Bambu Lab/P1S");
  expect(cloudModel(models, "Bambu Lab P1S")?.ref).toBe("Bambu Lab/P1S");
  expect(cloudModel(models, " a1 ")?.ref).toBe("Bambu Lab/A1");
  expect(cloudModel(models, "MK4S")).toBeUndefined();
  expect(cloudModel(models, "A1 mini")).toBeUndefined();
});

it("imports a cloud device without choosing a model and clears it on account changes", async () => {
  const calls = stub((url, init) => {
    if (url.endsWith("printer-catalog")) return catalog;
    if (url.endsWith("cloud/accounts"))
      return [1, 2].map((id) => ({
        id,
        email: "account" + id + "@example.org",
        region: "eu",
        status: "online",
      }));
    if (url.endsWith("/devices"))
      return [
        { serial: "ABC", name: "Werkbank", model: "P1S", online: true },
        { serial: "XYZ", name: "Keller", model: "N2S", online: false },
      ];
    return init?.method === "POST" ? { id: 2 } : empty;
  });
  await startWizard();
  fireEvent.click(
    await screen.findByRole("button", { name: /Aus Bambu Cloud/ }),
  );
  expect(screen.queryByRole("radio")).toBeNull();
  await screen.findByRole("option", { name: /account1/ });
  const account = screen.getByRole("combobox", { name: "Bambu-Konto" });
  const next = screen.getByRole("button", { name: "Weiter" });
  fireEvent.change(account, { target: { value: "1" } });
  expect(next).toHaveProperty("disabled", true);
  const load = () =>
    fireEvent.click(
      screen.getByRole("button", { name: "Drucker aus dem Konto laden" }),
    );
  load();
  fireEvent.click(await screen.findByRole("button", { name: /Werkbank/ }));
  expect(screen.getByText("Bambu Lab P1S")).toBeTruthy();
  fireEvent.change(account, { target: { value: "2" } });
  expect(screen.queryByText("Bambu Lab P1S")).toBeNull();
  expect(next).toHaveProperty("disabled", true);
  load();
  fireEvent.click(await screen.findByRole("button", { name: /Keller/ }));
  nextStep();
  expect(screen.getByLabelText("Name")).toHaveProperty("value", "Keller");
  expect(screen.getByLabelText("Seriennummer")).toHaveProperty("value", "XYZ");
  expect(screen.getByText("Bambu Lab A1")).toBeTruthy();
  nextStep();
  expect(calls.some((c) => c.init?.method === "POST")).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "POST")).toBe(true),
  );
  const post = calls.find((c) => c.init?.method === "POST");
  expect(JSON.parse(String(post?.init?.body))).toMatchObject({
    name: "Keller",
    model: "Bambu Lab A1",
    catalog_ref: "Bambu Lab/A1",
    serial: "XYZ",
    account_id: 2,
    connection: "cloud",
  });
});

it("keeps a picked catalog model when a cloud device reports another one", async () => {
  const calls = stub((url, init) => {
    if (url.endsWith("printer-catalog")) return catalog;
    if (url.endsWith("cloud/accounts"))
      return [{ id: 1, email: "a@example.org", region: "eu", status: "ok" }];
    if (url.endsWith("/devices"))
      return [{ serial: "XYZ", name: "Keller", model: "N2S", online: true }];
    return init?.method === "POST" ? { id: 2 } : empty;
  });
  await startWizard();
  fireEvent.click(await screen.findByRole("button", { name: /Bambu Lab/ }));
  fireEvent.click(screen.getByRole("button", { name: /Serie P/ }));
  fireEvent.click(screen.getByRole("button", { name: /Bambu Lab P1S/ }));
  fireEvent.click(screen.getByRole("radio", { name: /Bambu Cloud/ }));
  nextStep();
  await screen.findByRole("option", { name: /a@example/ });
  fireEvent.change(screen.getByRole("combobox", { name: "Bambu-Konto" }), {
    target: { value: "1" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Drucker aus dem Konto laden" }),
  );
  fireEvent.click(await screen.findByRole("button", { name: /Keller/ }));
  expect(
    screen.getByText("Bambu Lab P1S", { selector: "strong" }),
  ).toBeTruthy();
  nextStep();
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "POST")).toBe(true),
  );
  const post = calls.find((c) => c.init?.method === "POST");
  expect(JSON.parse(String(post?.init?.body))).toMatchObject({
    name: "Keller",
    model: "Bambu Lab P1S",
    catalog_ref: "Bambu Lab/P1S",
    serial: "XYZ",
  });
});

it("resets both maintenance counters after confirmation", async () => {
  let serviced = false;
  const path = "printers/" + linked.id + "/maintenance";
  const calls = stub((url) => {
    if (url.endsWith(path)) {
      serviced = true;
      return { id: linked.id };
    }
    if (url.endsWith("overview"))
      return {
        maintenance: [
          {
            id: linked.id,
            days: serviced ? 0 : 80,
            hours: serviced ? 0 : 500,
            day_limit: 180,
            hour_limit: 500,
            due: !serviced,
            serviced,
          },
        ],
      };
    return {
      ...empty,
      printers: [
        { ...linked, service_checklist: ["Riemen prüfen", "Düse reinigen"] },
      ],
    };
  });
  show(<Printers data={inventory} role="admin" />);
  expect(await screen.findByText("Wartung fällig")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Wartung erledigt" }));
  fireEvent.change(screen.getByLabelText("Notizen (optional)"), {
    target: { value: "Abbruch" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
  expect(serviced).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Wartung erledigt" }));
  fireEvent.change(screen.getByLabelText("Notizen (optional)"), {
    target: { value: "Düse gereinigt" },
  });
  fireEvent.click(screen.getByRole("checkbox", { name: "Düse reinigen" }));
  expect(screen.getByText("1/2 erledigt")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Wartung speichern" }));
  expect(
    await screen.findByText(
      /Seit letzter Wartung · 0\/180 Tage · 0\/500 Druckstunden/,
    ),
  ).toBeTruthy();
  expect(screen.queryByText("Wartung fällig")).toBeNull();
  expect(
    JSON.parse(
      String(calls.find((call) => call.url.endsWith(path))?.init?.body),
    ),
  ).toEqual({ notes: "Düse gereinigt", completed: ["Düse reinigen"] });
  expect(calls.find((call) => call.url.endsWith(path))?.init?.method).toBe(
    "POST",
  );
});

it("saves purchase date, current meter and custom service limits", async () => {
  const calls = stub((url) =>
    url.endsWith("printer-catalog")
      ? catalog
      : {
          ...empty,
          printers: [{ ...linked, service_days: 60, service_hours: 250 }],
        },
  );
  show(<Printers data={inventory} role="admin" />);
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  const days = screen.getByLabelText(
    "Wartungsintervall (Tage)",
  ) as HTMLInputElement;
  expect(days.value).toBe("60");
  fireEvent.change(days, { target: { value: "120" } });
  fireEvent.change(screen.getByLabelText("Wartungsintervall (Druckstunden)"), {
    target: { value: "400" },
  });
  fireEvent.change(screen.getByLabelText("Kaufdatum"), {
    target: { value: "2023-02-01" },
  });
  fireEvent.change(screen.getByLabelText("Bisherige Druckstunden (gesamt)"), {
    target: { value: "710.5" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT");
  expect(JSON.parse(String(put?.init?.body))).toMatchObject({
    purchased: "2023-02-01",
    service_days: 120,
    service_hours: 400,
    meter_hours: 710.5,
  });
});

it("sends the revision the edit form was opened with and names a conflict", async () => {
  const calls = stub((url, init) =>
    url.endsWith("printer-catalog")
      ? catalog
      : init?.method === "PUT"
        ? new Response(JSON.stringify({ detail: "conflict_changed" }), {
            status: 409,
          })
        : { ...empty, printers: [{ ...linked, revision: 4 }] },
  );
  show(<Printers data={inventory} role="admin" />);
  fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  expect(
    await screen.findByText(/inzwischen geändert/, undefined, {
      timeout: 3000,
    }),
  ).toBeTruthy();
  const put = calls.find((c) => c.init?.method === "PUT");
  expect(JSON.parse(String(put?.init?.body)).revision).toBe(4);
});
