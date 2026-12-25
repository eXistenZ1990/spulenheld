import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import {
  CloudDownload,
  ChevronRight,
  Plus,
  Pencil,
  Trash2,
  Layers3,
  Radio,
  ScanSearch,
  Thermometer,
  Droplets,
} from "lucide-react";
import {
  t,
  api,
  grams,
  lookup,
  matches,
  number,
  place,
  title,
  type Inventory,
  type Row,
} from "./data";
import { Button } from "./ui/button";
import { Filament, Gauge } from "./Filament";
import { PrinterDialog, type PrinterStep } from "./PrinterDialog";
import { CompleteService, ServiceHistory } from "./ServiceHistory";
import { Jobs } from "./Jobs";
import {
  ModelPicture,
  PrinterPicker,
  cloudModel,
  printerCatalogQuery,
  type PrinterModel,
} from "./PrinterCatalog";
import {
  CloudAccount,
  ModeChoice,
  cloudProblem,
  unlinked,
  type CloudState,
  type Connection,
  type Protocol,
} from "./CloudSetup";
import { ExternalAddress, type ExternalLink } from "./ExternalAddress";
import { PrusaProbe, PrusaStatus, type PrusaLive } from "./PrusaLink";

type Slot = {
  id: number;
  index: number;
  active: boolean;
  report: {
    uuid?: string;
    color?: string;
    material?: string;
    weight?: number;
    remain?: number;
  };
  spool: number | null;
};
type Unit = {
  id: number;
  index: number;
  kind: string;
  slots: Slot[];
  humidity: number | null;
  temp: number | null;
};
export type Maintenance = {
  id: number;
  name: string;
  days: number;
  hours: number;
  total_hours: number;
  day_limit: number;
  hour_limit: number;
  serviced: boolean;
  due: boolean;
};

type Device = {
  id: number;
  revision?: number;
  name: string;
  model: string;
  catalog_ref: string | null;
  catalog_id: number | null;
  catalog_model: string | null;
  serial: string;
  host: string;
  extruders: number;
  watts: number | null;
  purchased: string | null;
  service_checklist: string[];
  service_days: number;
  service_hours: number;
  verify: boolean;
  use_remain: boolean;
  files: boolean;
  status: string;
  connection: Connection;
  account_id: number | null;
  cloud: CloudState | null;
  fingerprint: string | null;
  external_code: string | null;
  external_link?: ExternalLink | null;
  /** PrusaLink user; only admins see it. */
  login: string | null;
  live: PrusaLive | null;
  units: Unit[];
};
type State = {
  printers: Device[];
  removed: number[];
  discovery: boolean;
  // Inventory counter of live messages; it stays put on printer telemetry.
  stock?: number;
};
const STOCK_KEYS = [
  "service-history",
  "inventory",
  "overview",
  "events",
  // Another user may have recorded a drying or changed deadlines.
  "spool",
  "dryings",
  "dryers",
  "drying-limits",
];

/** Queries a live message makes stale: jobs always, the rest on stock changes. */
export function refreshKeys(previous: number | undefined, stock?: number) {
  const unchanged = stock !== undefined && previous === stock;
  return unchanged ? ["jobs"] : ["jobs", ...STOCK_KEYS];
}
export const query = {
  queryKey: ["devices"],
  queryFn: async (): Promise<State> => api("printers"),
  refetchInterval: 30000,
};
export function useLive(enabled: boolean) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled) return;
    let socket: WebSocket,
      timer: number,
      stock: number | undefined,
      done = false;
    function connect() {
      socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/v1/live",
      );
      socket.onmessage = (event) => {
        const state: State = JSON.parse(event.data);
        client.setQueryData(query.queryKey, state);
        for (const key of refreshKeys(stock, state.stock))
          client.invalidateQueries({ queryKey: [key] });
        stock = state.stock;
      };
      socket.onclose = (e) => {
        if (done) return;
        // 1008: the session ended (the page then asks for the password and
        // stops this hook) or a proxy changed the origin; try again later.
        if (e.code === 1008)
          client.invalidateQueries({ queryKey: ["session"] });
        timer = window.setTimeout(connect, e.code === 1008 ? 30000 : 3000);
      };
    }
    connect();
    return () => {
      done = true;
      clearTimeout(timer);
      socket.close();
    };
  }, [client, enabled]);
}
export function unitName(u: Unit) {
  if (u.kind === "prusa") return t("prusaUnit");
  return u.kind === "external"
    ? t("external") + (u.index === -1 ? "" : " " + -u.index)
    : u.kind + " " + (u.index >= 128 ? u.index - 127 : u.index + 1);
}
export function Position({ id }: { id: number }) {
  const { data } = useQuery(query);
  for (const p of data?.printers ?? [])
    for (const u of p.units) {
      const slot = u.slots.find((s) => s.id === id);
      if (slot)
        return (
          <>
            {p.name} · {unitName(u)} · {slot.index + 1}
          </>
        );
    }
  return t("loaded");
}
function Wizard({
  printer,
  totalHours,
  discovery,
  close,
}: {
  printer?: Device;
  totalHours?: number;
  discovery: boolean;
  close: () => void;
}) {
  const [checklist, setChecklist] = useState(
    printer?.service_checklist?.join("\n") ?? "",
  );
  const tasks = checklist
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const invalidTasks =
    tasks.length > 100 ||
    tasks.some((task) => Array.from(task).length > 150) ||
    new Set(tasks).size !== tasks.length;
  const [reading, setReading] = useState("");
  const [intervals, setIntervals] = useState({
    service_days: String(printer?.service_days ?? 180),
    service_hours: String(printer?.service_hours ?? 500),
  });
  const [form, set] = useState({
    ...{
      name: "",
      model: "",
      serial: "",
      host: "",
      extruders: 1,
      watts: null as number | null,
      purchased: null as string | null,
      verify: true,
      use_remain: false,
      files: true,
      connection: "local" as Connection,
      account_id: null as number | null,
      catalog_ref: null as string | null,
    },
    ...printer,
    // API-key printers keep their empty user; others start with the default.
    login:
      printer?.connection === "prusalink" ? (printer.login ?? "") : "maker",
    code: "",
    reset: false,
  });
  const wasUnlinked = !printer || unlinked(printer.connection);
  // What closing the dialog would throw away, compared with how it opened.
  const draft = JSON.stringify({ form, reading, intervals, checklist });
  const [pristine] = useState(draft);
  const [step, setStep] = useState<PrinterStep>(
    printer ? "connection" : "model",
  );
  // Manual entry hides any catalog model, also one inferred from the device.
  const [cloudImport, setCloudImport] = useState(false);
  const [manual, setManual] = useState(false);
  // A model the user picked or typed is kept when a device is chosen later.
  const [explicit, setExplicit] = useState(!!printer?.catalog_ref);
  // A name the user typed is kept; filled-in names follow the device or model.
  const [named, setNamed] = useState(!!printer);
  const heading = useRef<HTMLHeadingElement>(null);
  const shownStep = useRef(step);
  useEffect(() => {
    // The clicked control disappears with the step; move focus along.
    if (shownStep.current !== step) heading.current?.focus();
    shownStep.current = step;
  }, [step]);
  const catalog = useQuery(printerCatalogQuery);
  const models = catalog.data?.models ?? [];
  const inferred =
    printer && !form.catalog_ref && form.model === printer.model
      ? models.find((m) => m.id === printer.catalog_id)
      : undefined;
  const chosen = manual
    ? undefined
    : (models.find((m) => m.ref === form.catalog_ref) ?? inferred);
  // Other vendors have no protocol here yet: they are added unconnected.
  const fixed = !!chosen && !chosen.connectable;
  const cloud = form.connection === "cloud";
  const prusa = form.connection === "prusalink";
  const external = form.connection === "external";
  const none = unlinked(form.connection);
  // The serial of a connected printer is fixed; unconnected ones get a real one.
  const serialFixed = !wasUnlinked;
  const choose = (m: PrinterModel) => {
    setManual(false);
    setExplicit(true);
    set((f) => ({
      ...f,
      ...(!printer && f.catalog_ref !== m.ref
        ? { code: "", serial: "", host: "", account_id: null }
        : {}),
      model: m.full_name,
      catalog_ref: m.ref,
      name: named ? f.name : m.full_name,
      // Other vendors can only be external or unconnected.
      connection: !m.connectable
        ? f.connection === "external"
          ? "external"
          : "none"
        : linkedMode(m.protocol, f.connection, !printer),
    }));
    setStep("connection");
  };
  // Discovery reports device codes such as "C12"; the cloud also product names.
  const recognise = (code: string) => {
    const known = cloudModel(models, code);
    return { model: known?.full_name ?? code, catalog_ref: known?.ref ?? null };
  };
  /** Model fields for a newly selected device, unless the user chose one. */
  const fromDevice = (code: string) => {
    if (explicit && form.model)
      return { model: form.model, catalog_ref: form.catalog_ref };
    const found = recognise(code);
    // Filled in from this device: the next device may replace it again.
    setExplicit(false);
    // A recognised device shows its catalog model even after manual entry.
    if (found.catalog_ref) setManual(false);
    return found;
  };
  const scan = useMutation({
    mutationFn: async (): Promise<
      Pick<Device, "host" | "name" | "serial" | "model">[]
    > => api("discovery"),
  });
  const save = useMutation({
    mutationFn: () => {
      const {
        name,
        model,
        serial,
        host,
        extruders,
        watts,
        code,
        verify,
        use_remain,
        files,
        reset,
        connection,
        account_id,
        catalog_ref,
        login,
      } = form;
      return api(
        printer ? "printers/" + printer.id : "printers",
        printer ? "PUT" : "POST",
        {
          name,
          model,
          serial,
          host,
          extruders: Number(extruders),
          purchased: form.purchased || null,
          ...(reading !== "" && { meter_hours: Number(reading) }),
          service_checklist: tasks,
          service_days: Number(intervals.service_days),
          service_hours: Number(intervals.service_hours),
          watts: watts === null || String(watts) === "" ? null : Number(watts),
          code,
          verify,
          use_remain,
          files,
          reset,
          connection,
          catalog_ref,
          login: connection === "prusalink" ? login : "",
          account_id: connection === "cloud" ? account_id : null,
          // The server refuses the edit if someone saved after this form opened.
          ...(printer && { revision: printer.revision }),
        },
      );
    },
    onSuccess: close,
  });
  const hasCatalog = catalog.data?.enabled !== false;
  const active = step === "model" && !hasCatalog ? "connection" : step;
  const picker = (
    <PrinterPicker
      connectableOnly={serialFixed}
      onPick={choose}
      onManual={() => {
        setManual(true);
        set((f) => ({ ...f, catalog_ref: null }));
        setStep("connection");
      }}
    />
  );
  const modelControls = (
    <>
      {chosen && (
        <div className="chosen-model">
          <ModelPicture
            key={chosen.ref}
            id={chosen.id}
            modelRef={chosen.ref}
            size={72}
          />
          <div className="grow">
            <strong>{chosen.full_name}</strong>
            <small>{chosen.manufacturer}</small>
          </div>
          {catalog.data?.enabled && (
            <Button
              type="button"
              variant="ghost"
              onClick={() => setStep("model")}
            >
              {t("printerCatalogChange")}
            </Button>
          )}
          {/* Also reachable while the catalog is switched off. */}
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              setManual(true);
              set((f) => ({ ...f, catalog_ref: null }));
            }}
          >
            {t("printerCatalogEnterManually")}
          </Button>
        </div>
      )}
      {!chosen && catalog.data?.enabled && (
        <Button type="button" variant="ghost" onClick={() => setStep("model")}>
          {t("printerCatalogTitle")}
        </Button>
      )}
    </>
  );
  const connectionControls = (
    <>
      {fixed && <p>{t("printerCatalogUnconnectable")}</p>}
      <ModeChoice
        value={form.connection}
        // An empty Prusa printer may drop its connection; Bambu printers not.
        allowNone={wasUnlinked || printer?.connection === "prusalink"}
        allowLinked={!fixed}
        protocol={chosen ? chosen.protocol : savedProtocol(printer)}
        onChange={(connection) =>
          // Cloud printers store verify/files off; restore safe local defaults.
          set({
            ...form,
            connection,
            ...(!printer && connection !== form.connection
              ? { code: "", serial: "", host: "", account_id: null }
              : {}),
            ...(connection === "local" ? { verify: true, files: true } : {}),
          })
        }
      />
      {external && <p>{t("externalGuide")}</p>}
    </>
  );
  const accountPicker = (
    <CloudAccount
      accountId={form.account_id}
      selectedSerial={form.serial}
      importOnly={cloudImport}
      onAccount={(account_id) =>
        set((f) => ({
          ...f,
          account_id,
          ...(!printer && (cloudImport || !explicit)
            ? { model: "", catalog_ref: null, name: named ? f.name : "" }
            : {}),
          // A serial picked from another account must not be saved here.
          serial: serialFixed ? f.serial : "",
        }))
      }
      onDevice={(d) => {
        // The import starts without a model; a picked one is kept otherwise.
        const fields = fromDevice(d.model);
        set((f) => ({
          ...f,
          // The serial of an existing printer cannot change.
          serial: serialFixed ? f.serial : d.serial,
          name: named ? f.name : d.name,
          ...fields,
        }));
      }}
    />
  );
  const details = (
    <>
      {none ? null : prusa ? (
        <>
          <p>{t("prusaGuide")}</p>
          <p>{t("prusaPlain")}</p>
        </>
      ) : cloud ? (
        cloudImport ? null : (
          accountPicker
        )
      ) : (
        <>
          <p>{t("guide")}</p>
          <p>{t("where")}</p>
        </>
      )}
      {!printer &&
        form.connection === "local" &&
        (discovery ? (
          <>
            <Button
              type="button"
              variant="secondary"
              disabled={scan.isPending}
              onClick={() => scan.mutate()}
            >
              <ScanSearch />
              {scan.isPending ? t("loading") : t("scan")}
            </Button>
            {scan.data?.map((d) => (
              <Button
                variant="secondary"
                key={d.serial}
                type="button"
                onClick={() =>
                  set({
                    ...form,
                    ...d,
                    name: named ? form.name : d.name,
                    ...fromDevice(d.model),
                  })
                }
              >
                {d.name} · {d.host}
              </Button>
            ))}
            {scan.data?.length === 0 && <p>{t("none")}</p>}
            {scan.error && <p role="alert">{t("failed")}</p>}
          </>
        ) : (
          <p>{t("noDiscovery")}</p>
        ))}
      <div className="pair">
        {(
          [
            "name",
            "model",
            "host",
            "serial",
            "extruders",
            "login",
            "code",
          ] as const
        )
          .filter((key) => !(key === "model" && chosen))
          .filter((key) => shownField(key, form.connection))
          .map((key) => (
            <label key={key}>
              {t(prusa ? (prusaFields[key] ?? key) : key)}
              <input
                min={key === "extruders" ? 1 : undefined}
                max={key === "extruders" ? 8 : undefined}
                readOnly={key === "serial" && serialFixed}
                type={
                  key === "code"
                    ? "password"
                    : key === "extruders"
                      ? "number"
                      : "text"
                }
                autoComplete={key === "code" ? "new-password" : "off"}
                required={
                  key === "login"
                    ? false
                    : key !== "code" ||
                      !printer ||
                      form.reset ||
                      form.host !== printer.host ||
                      form.connection !== printer.connection ||
                      (prusa && form.login !== (printer.login ?? "")) ||
                      (printer.verify && !form.verify)
                }
                placeholder={key === "code" && printer ? t("keep") : ""}
                value={form[key]}
                onChange={(e) => {
                  // Clearing a field hands it back to the device.
                  if (key === "model") setExplicit(!!e.target.value);
                  if (key === "name") setNamed(!!e.target.value);
                  set({ ...form, [key]: e.target.value });
                }}
              />
            </label>
          ))}
      </div>
      {prusa && (
        <PrusaProbe
          // A new address or login must be tested again.
          key={[form.host, form.login, form.code].join("\n")}
          host={form.host}
          login={form.login}
          code={form.code}
          printerId={
            printer?.connection === "prusalink" && form.host === printer.host
              ? printer.id
              : undefined
          }
          model={form.model}
        />
      )}
    </>
  );
  const options = (
    <>
      <label>
        {t("watts")}
        <input
          type="number"
          min={0}
          max={5000}
          value={form.watts ?? ""}
          onChange={(e) =>
            set({
              ...form,
              watts: e.target.value === "" ? null : Number(e.target.value),
            })
          }
        />
      </label>
      <fieldset className="grid gap-3 min-w-0">
        <legend>{t("serviceSettings")}</legend>
        <div className="pair">
          <label>
            {t("purchased")}
            <input
              type="date"
              max={new Date().toLocaleDateString("sv-SE")}
              value={form.purchased ?? ""}
              onChange={(e) =>
                set({ ...form, purchased: e.target.value || null })
              }
            />
          </label>
          <label>
            {t("meterHours")}
            <input
              type="number"
              min={0}
              max={1000000}
              step="0.01"
              value={reading}
              placeholder={String(totalHours ?? 0)}
              aria-describedby="meter-help"
              onChange={(e) => setReading(e.target.value)}
            />
          </label>
        </div>
        <small id="meter-help">{t("meterHelp")}</small>
        <div className="pair">
          {(["service_days", "service_hours"] as const).map((key) => (
            <label key={key}>
              {t(key)}
              <input
                type="number"
                required
                min={1}
                max={key === "service_days" ? 36500 : 1000000}
                value={intervals[key]}
                onChange={(e) =>
                  setIntervals({ ...intervals, [key]: e.target.value })
                }
              />
            </label>
          ))}
        </div>
        <label>
          {t("service_checklist")}
          <textarea
            rows={4}
            value={checklist}
            placeholder={t("checklistExample")}
            aria-describedby="checklist-help"
            aria-invalid={invalidTasks}
            ref={(field) =>
              field?.setCustomValidity(invalidTasks ? t("checklistLimit") : "")
            }
            onChange={(event) => setChecklist(event.target.value)}
          />
        </label>
        <small id="checklist-help">{t("checklistHelp")}</small>
        {invalidTasks && <p role="alert">{t("checklistLimit")}</p>}
      </fieldset>
      {printer && form.connection === "local" && <p>{t("changeCode")}</p>}
      {cloud && <p>{t("cloudNoFiles")}</p>}
      {(["use_remain", "files", "verify", "reset"] as const).map(
        (k) =>
          !none &&
          !prusa &&
          (printer || k !== "reset") &&
          (!cloud || k === "use_remain") && (
            <label className="check" key={k}>
              <input
                type="checkbox"
                checked={form[k]}
                onChange={(e) => set({ ...form, [k]: e.target.checked })}
              />
              {t(k)}
            </label>
          ),
      )}
      {form.connection === "local" && !form.verify && (
        <p role="alert">{t("insecure")}</p>
      )}
      {form.connection === "local" && printer?.fingerprint && (
        <p className="break-all">SHA-256 · {printer.fingerprint}</p>
      )}
    </>
  );
  if (!printer) {
    const mode = {
      local: "modeLocal",
      cloud: "modeCloud",
      none: "modeNone",
      external: "modeExternal",
      prusalink: "modePrusa",
    }[form.connection];
    return (
      <PrinterDialog
        step={active}
        hasCatalog={hasCatalog}
        cloudImport={cloudImport}
        change={(next) => {
          save.reset();
          if (next === "model") setCloudImport(false);
          setStep(next);
        }}
        close={close}
        dirty={draft !== pristine}
        save={() => save.mutate()}
        busy={save.isPending}
        blocked={
          (active === "connection" &&
            cloudImport &&
            (!form.account_id || !form.serial)) ||
          (active === "printerDetails" && cloud && !form.account_id)
        }
        error={save.error?.message}
      >
        {active === "model" && (
          <>
            <button
              type="button"
              className="cloud-import"
              onClick={() => {
                setCloudImport(true);
                setManual(false);
                setExplicit(false);
                set((f) => ({
                  ...f,
                  connection: "cloud",
                  code: "",
                  host: "",
                  serial: "",
                  model: "",
                  name: named ? f.name : "",
                  catalog_ref: null,
                }));
                setStep("connection");
              }}
            >
              <CloudDownload size={25} />
              <span>
                <strong>{t("cloudImport")}</strong>
                <small>{t("cloudImportHint")}</small>
              </span>
              <ChevronRight size={19} />
            </button>
            {picker}
          </>
        )}
        {(active === "connection" || active === "printerDetails") && chosen && (
          <div className="chosen-model">
            <ModelPicture id={chosen.id} modelRef={chosen.ref} size={56} />
            <strong>{chosen.full_name}</strong>
          </div>
        )}
        {active === "connection" &&
          (cloudImport ? accountPicker : connectionControls)}
        {active === "printerDetails" && details}
        {active === "printerReview" && (
          <>
            <div className="setup-review">
              {chosen && (
                <ModelPicture id={chosen.id} modelRef={chosen.ref} size={96} />
              )}
              <div>
                <strong>{form.name}</strong>
                <p>{form.model}</p>
                <p>
                  {t(mode)}
                  {!none && !cloud && " · " + form.host}
                </p>
              </div>
            </div>
            {options}
          </>
        )}
      </PrinterDialog>
    );
  }
  if (active === "model")
    return (
      <div className="grid gap-3">
        <h1 ref={heading} tabIndex={-1}>
          {t("edit")}
        </h1>
        {picker}
        <div>
          <Button type="button" variant="secondary" onClick={close}>
            {t("cancel")}
          </Button>
        </div>
      </div>
    );
  return (
    <form
      className="panel editor"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <h2 ref={heading} tabIndex={-1}>
        {printer ? t("edit") : t("addPrinter")}
      </h2>
      {modelControls}
      {connectionControls}
      {details}
      {options}
      {save.error && <p role="alert">{save.error.message}</p>}
      <div className="flex gap-2">
        <Button disabled={save.isPending || (cloud && !form.account_id)}>
          {t("save")}
        </Button>
        <Button type="button" variant="secondary" onClick={close}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}
/** A connected printer keeps its protocol; manual new entries offer both. */
function savedProtocol(printer?: Device): Protocol | undefined {
  if (!printer || unlinked(printer.connection)) return undefined;
  return printer.connection === "prusalink" ? "prusalink" : "bambu";
}
/** Linked connection for a connectable model: its protocol decides. */
function linkedMode(
  protocol: "bambu" | "prusalink" | null,
  current: Connection,
  isNew: boolean,
): Connection {
  if (current === "external" || (current === "none" && !isNew)) return current;
  if (protocol === "prusalink") return "prusalink";
  return current === "prusalink" || current === "none" ? "local" : current;
}
type Field =
  "name" | "model" | "host" | "serial" | "extruders" | "login" | "code";
/** Form fields per connection. */
function shownField(key: Field, connection: Connection) {
  if (connection === "none" || connection === "external")
    return key === "name" || key === "model";
  if (connection === "cloud")
    return key !== "host" && key !== "code" && key !== "login";
  if (connection === "prusalink")
    return key !== "serial" && key !== "extruders";
  return key !== "login";
}
/** PrusaLink wording for shared fields. */
const prusaFields: Partial<Record<Field, string>> = {
  host: "prusaHost",
  login: "prusaLogin",
  code: "prusaSecret",
};
function distance(a: string, b: string) {
  return Math.hypot(
    ...[1, 3, 5].map(
      (i) => parseInt(a.slice(i, i + 2), 16) - parseInt(b.slice(i, i + 2), 16),
    ),
  );
}
export function suggestions(data: Inventory, slot: Slot) {
  return data.spools
    .filter(
      (r) =>
        !r.slot_id &&
        !["empty", "archived"].includes(String(r.status)) &&
        // A tagged tray takes spools without a tag or with this one.
        (!slot.report.uuid ||
          !r.tray_uuid ||
          String(r.tray_uuid).toUpperCase() === slot.report.uuid.toUpperCase()),
    )
    .map((r) => {
      const p = lookup(data, "products", r.product_id)!;
      const material = String(p.material);
      const colors = p.colors as string[];
      const score =
        (material.toUpperCase() === slot.report.material?.toUpperCase()
          ? 0
          : 500) +
        (slot.report.color
          ? Math.min(...colors.map((c) => distance(c, slot.report.color!)))
          : 0);
      return {
        r,
        score,
        material,
        color: [p.color_name, ...colors].filter(Boolean).join(" "),
      };
    })
    .sort((a, b) => a.score - b.score);
}
function Picker({
  data,
  slot,
  choose,
}: {
  data: Inventory;
  slot: Slot;
  choose: (r: Row) => void;
}) {
  const [q, set] = useState(""),
    [material, filter] = useState(""),
    [color, shade] = useState("");
  const choices = suggestions(data, slot);
  const rows = choices.filter(
    (x) =>
      (!material || material === x.material) &&
      matches(x.color, color) &&
      matches(
        [
          x.r.number,
          title(data, "spools", x.r),
          place(data, x.r.location_id),
        ].join(" "),
        q,
      ),
  );
  return (
    <div className="grid gap-3 mt-4">
      <b>{t("suggestions")}</b>
      <div className="pair">
        <input
          placeholder={t("search")}
          aria-label={t("search")}
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        <select
          aria-label={t("material")}
          value={material}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">{t("material")}</option>
          {[...new Set(choices.map((c) => c.material))].map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
        <input
          placeholder={t("color")}
          aria-label={t("color")}
          value={color}
          onChange={(e) => shade(e.target.value)}
        />
      </div>
      {!rows.length && <p>{t("none")}</p>}
      {rows.map(({ r, color }) => (
        <Button
          key={Number(r.id)}
          variant="secondary"
          onClick={() => choose(r)}
        >
          {r.number} · {title(data, "spools", r)} · {color} ·{" "}
          {grams(Number(r.remaining))} · {number(Number(r.percent))}%
        </Button>
      ))}
    </div>
  );
}
export function Printers({ data, role }: { data: Inventory; role: string }) {
  const client = useQueryClient();
  const live = useQuery(query);
  const overview = useQuery<{ maintenance: Maintenance[] }>({
    queryKey: ["overview"],
    queryFn: () => api("overview"),
    refetchInterval: 60000,
  });
  const [editing, edit] = useState<Device | "new" | null>(null);
  const [selected, pick] = useState<number>();
  const refresh = () => {
    edit(null);
    pick(undefined);
    client.invalidateQueries({ queryKey: ["service-history"] });
    client.invalidateQueries({ queryKey: ["devices"] });
    client.invalidateQueries({ queryKey: ["inventory"] });
    client.invalidateQueries({ queryKey: ["overview"] });
    client.invalidateQueries({ queryKey: ["events"] });
  };
  const action = useMutation({
    mutationFn: ({ url, body }: { url: string; body?: object }) =>
      api(url, body ? "POST" : "DELETE", body),
    onSuccess: refresh,
  });
  if (!live.data) return <p>{t(live.error ? "failed" : "loading")}</p>;
  const { printers, removed, discovery } = live.data;
  const admin = role === "admin",
    write = role !== "reader";
  if (editing && editing !== "new")
    return (
      <Wizard
        printer={editing}
        totalHours={
          overview.data?.maintenance?.find((item) => item.id === editing.id)
            ?.total_hours
        }
        close={refresh}
        discovery={discovery}
      />
    );
  return (
    <div className="grid gap-5">
      <div className="flex gap-3 flex-wrap items-center justify-between">
        <h1>
          {t("printers")} <small>{printers.length}</small>
        </h1>
        {admin && (
          <Button aria-haspopup="dialog" onClick={() => edit("new")}>
            <Plus size={18} />
            {t("addPrinter")}
          </Button>
        )}
      </div>
      {admin && editing === "new" && (
        <Wizard close={refresh} discovery={discovery} />
      )}
      {action.error && <p role="alert">{action.error.message}</p>}
      {!!removed.length && (
        <div className="panel p-5 grid gap-3">
          <h2>{t("recent")}</h2>
          {removed.map((id) => {
            const r = lookup(data, "spools", id);
            return (
              r && (
                <div className="pair" key={id}>
                  <Link to={"/spools/" + id}>
                    {r.number} · {title(data, "spools", r)}
                  </Link>
                  {write &&
                    (data.locations.length ? (
                      <select
                        aria-label={t("putBack")}
                        value=""
                        onChange={(e) =>
                          action.mutate({
                            url: "spools/" + id + "/return",
                            body: { location_id: Number(e.target.value) },
                          })
                        }
                      >
                        <option disabled value="">
                          {t("putBack")}
                        </option>
                        {data.locations.map((l) => (
                          <option key={Number(l.id)} value={Number(l.id)}>
                            {place(data, l.id)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <Link to="/locations/new">{t("addlocations")}</Link>
                    ))}
                </div>
              )
            );
          })}
        </div>
      )}
      {!printers.length && (
        <div className="panel blank">
          <div className="printer-art" aria-hidden="true" />
          <h2>{t("start")}</h2>
          <p>{t("guide")}</p>
        </div>
      )}
      {printers.map((p) => (
        <article className="panel device" key={p.id}>
          <div className="machine-head">
            <ModelPicture
              key={p.catalog_model}
              id={p.catalog_id}
              modelRef={p.catalog_model}
              size={118}
            />
            <div className="grow">
              <h2>{p.name}</h2>
              <p>
                {p.model} ·{" "}
                {p.connection === "none"
                  ? t("unconnected")
                  : p.connection === "external"
                    ? t("externalVia")
                    : p.connection === "cloud"
                      ? t("cloudVia")
                      : p.host}
              </p>
            </div>
            {!unlinked(p.connection) && (
              <b className={"connection " + p.status}>
                <Radio size={18} />
                {t(p.status)}
              </b>
            )}
            {admin && (
              <>
                <Button variant="secondary" onClick={() => edit(p)}>
                  <Pencil size={16} />
                  {t("edit")}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() =>
                    confirm(t("confirm")) &&
                    action.mutate({ url: "printers/" + p.id })
                  }
                >
                  <Trash2 size={16} />
                  {t("remove")}
                </Button>
              </>
            )}
          </div>
          {overview.data?.maintenance
            ?.filter((item) => item.id === p.id)
            .map((item) => (
              <div key={item.id} className="flex flex-wrap items-center gap-3">
                {item.due && (
                  <strong role="alert">{t("maintenanceDue")}</strong>
                )}
                <span>
                  {t(
                    item.serviced
                      ? "maintenanceLast"
                      : p.purchased
                        ? "sincePurchase"
                        : "maintenanceStart",
                  )}{" "}
                  · {item.days}/{item.day_limit} {t("maintenanceDays")} ·{" "}
                  {item.hours}/{item.hour_limit} {t("maintenanceHours")}
                </span>
                {item.total_hours != null && (
                  <small>
                    {t("totalHours")} ·{" "}
                    {item.total_hours.toLocaleString(localStorage.lang || "de")}{" "}
                    h
                  </small>
                )}
                {write && (
                  <CompleteService
                    printer={p.id}
                    name={p.name}
                    tasks={p.service_checklist}
                  />
                )}
              </div>
            ))}
          <ServiceHistory
            tasks={p.service_checklist}
            printer={p.id}
            purchased={p.purchased}
            write={write}
          />
          {cloudProblem(p.cloud) && <p role="alert">{cloudProblem(p.cloud)}</p>}
          {p.connection === "prusalink" && p.live && (
            <PrusaStatus live={p.live} />
          )}
          {p.connection === "external" ? (
            <ExternalAddress
              printerId={p.id}
              code={p.external_code}
              link={p.external_link}
              isAdmin={admin}
            />
          ) : p.connection === "none" ? (
            <p>{t("unconnectedNote")}</p>
          ) : (
            !p.units.length && <p>{t("noUnit")}</p>
          )}
          {p.units.map((u) => {
            // Prusa printers report no spool: any empty bay takes one by hand.
            const manual = u.kind === "prusa";
            const chosen = u.slots.find(
              (s) =>
                s.id === selected &&
                !s.spool &&
                (manual || Object.keys(s.report).length > 0),
            );
            const loaded = manual ? u.slots.find((s) => s.spool) : undefined;
            // Spools put into an AMS slot by hand can be taken out by hand;
            // tagged ones leave when the printer reports them gone.
            const handPlaced = manual
              ? []
              : u.slots.filter((s) => s.spool && !s.report.uuid);
            return (
              <section key={u.id}>
                <div className="unit-head">
                  <Layers3 size={19} />
                  <b className="grow">{unitName(u)}</b>
                  {u.humidity != null && (
                    <span>
                      <Droplets size={16} />
                      {t("humidity")} {u.humidity}
                    </span>
                  )}
                  {u.temp != null && (
                    <span>
                      <Thermometer size={16} />
                      {u.temp} °C
                    </span>
                  )}
                </div>
                <div className="bays">
                  {u.slots.map((s) => {
                    const r = lookup(data, "spools", s.spool),
                      report = s.report,
                      full = !!Object.keys(report).length,
                      product = r
                        ? lookup(data, "products", r.product_id)
                        : undefined,
                      colors = report.color
                        ? [report.color]
                        : Array.isArray(product?.colors)
                          ? product.colors
                          : [];
                    // The AMS reports -1 when it cannot measure the spool.
                    const level = r
                      ? Number(r.percent) / 100
                      : report.remain !== undefined && report.remain >= 0
                        ? report.remain / 100
                        : 1;
                    const inner = (
                      <>
                        <b>
                          {t("slot")} {s.index + 1}{" "}
                          {s.active && "· " + t("current")}
                        </b>
                        {full || r ? (
                          <Filament colors={colors} level={level} />
                        ) : (
                          <span className="vacancy" aria-hidden="true" />
                        )}
                        <strong>
                          {report.material || product?.material}{" "}
                          {report.color || colors.join(" / ")}
                        </strong>
                        {r ? (
                          <span>
                            {r.number} · {grams(Number(r.remaining))} ·{" "}
                            {number(Number(r.percent))}%
                            <Gauge
                              percent={Number(r.percent)}
                              colors={colors}
                            />
                          </span>
                        ) : report.uuid ? (
                          <span>
                            {t("detected")} · {report.weight || 1000} g<br />
                            {t("addspools")}
                          </span>
                        ) : (
                          <span>{t(full ? "unknown" : "empty")}</span>
                        )}
                      </>
                    );
                    const cls =
                      "bay " +
                      (s.active ? "current " : "") +
                      (s.id === selected ? "chosen" : "");
                    return s.spool ? (
                      <Link
                        className={cls}
                        key={s.id}
                        to={"/spools/" + s.spool}
                      >
                        {inner}
                      </Link>
                    ) : (
                      <button
                        key={s.id}
                        className={cls}
                        aria-pressed={s.id === selected}
                        disabled={
                          !write ||
                          (!manual && (!full || p.status !== "online")) ||
                          action.isPending
                        }
                        onClick={() =>
                          pick(selected === s.id ? undefined : s.id)
                        }
                      >
                        {inner}
                      </button>
                    );
                  })}
                </div>
                {manual && !loaded && write && !chosen && (
                  <p>{t("prusaPick")}</p>
                )}
                {loaded && write && (
                  <div className="mt-3">
                    <Button
                      variant="secondary"
                      disabled={action.isPending}
                      onClick={() =>
                        action.mutate({
                          url: "slots/" + loaded.id + "/unload",
                          body: {},
                        })
                      }
                    >
                      {t("prusaUnload")}
                    </Button>
                  </div>
                )}
                {write && handPlaced.length > 0 && (
                  <div className="flex gap-2 flex-wrap mt-3">
                    {handPlaced.map((s) => (
                      <Button
                        key={s.id}
                        variant="secondary"
                        disabled={action.isPending}
                        onClick={() =>
                          action.mutate({
                            url: "slots/" + s.id + "/unload",
                            body: {},
                          })
                        }
                      >
                        {t("unloadSlot").replace("{}", String(s.index + 1))}
                      </Button>
                    ))}
                  </div>
                )}
                {chosen?.report.uuid && (
                  <div className="grid gap-2 mt-4">
                    <p>{t("tagChoice")}</p>
                    <div>
                      <Button
                        disabled={action.isPending}
                        onClick={() =>
                          action.mutate({
                            url: "slots/" + chosen.id + "/assign",
                            body: { uuid: chosen.report.uuid },
                          })
                        }
                      >
                        {t("createFromTag")}
                      </Button>
                    </div>
                  </div>
                )}
                {chosen && (
                  <Picker
                    key={chosen.id}
                    data={data}
                    slot={chosen}
                    choose={(r) =>
                      action.mutate({
                        url: "slots/" + chosen.id + "/assign",
                        body: chosen.report.uuid
                          ? { spool_id: r.id, uuid: chosen.report.uuid }
                          : { spool_id: r.id },
                      })
                    }
                  />
                )}
              </section>
            );
          })}
          {!unlinked(p.connection) && (
            <Jobs printer={p.id} data={data} write={write} />
          )}
        </article>
      ))}
    </div>
  );
}
