import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import {
  Plus,
  Printer,
  Radio,
  ScanSearch,
  Thermometer,
  Droplets,
} from "lucide-react";
import { t, api, lookup, place, title, type Inventory, type Row } from "./data";
import { Button } from "./ui/button";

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
type Device = {
  id: number;
  name: string;
  model: string;
  serial: string;
  host: string;
  extruders: number;
  verify: boolean;
  use_remain: boolean;
  status: string;
  fingerprint: string | null;
  units: Unit[];
};
type State = { printers: Device[]; removed: number[]; discovery: boolean };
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
        client.invalidateQueries({ queryKey: ["inventory"] });
        client.invalidateQueries({ queryKey: ["overview"] });
        client.invalidateQueries({ queryKey: ["events"] });
      };
      socket.onclose = (e) => {
        if (!done) {
          if (e.code === 1008)
            client.invalidateQueries({ queryKey: ["session"] });
          else timer = window.setTimeout(connect, 3000);
        }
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
  discovery,
  close,
}: {
  printer?: Device;
  discovery: boolean;
  close: () => void;
}) {
  const [form, set] = useState({
    ...{
      name: "",
      model: "",
      serial: "",
      host: "",
      extruders: 1,
      verify: true,
      use_remain: false,
    },
    ...printer,
    code: "",
    reset: false,
  });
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
        code,
        verify,
        use_remain,
        reset,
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
          code,
          verify,
          use_remain,
          reset,
        },
      );
    },
    onSuccess: close,
  });
  return (
    <form
      className="panel editor"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <h2>{printer ? t("edit") : t("addPrinter")}</h2>
      <p>{t("guide")}</p>
      <p>{t("where")}</p>
      {!printer &&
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
                onClick={() => set({ ...form, ...d })}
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
          ["name", "model", "host", "serial", "extruders", "code"] as const
        ).map((key) => (
          <label key={key}>
            {t(key)}
            <input
              readOnly={key === "serial" && !!printer}
              type={
                key === "code"
                  ? "password"
                  : key === "extruders"
                    ? "number"
                    : "text"
              }
              autoComplete={key === "code" ? "new-password" : "off"}
              required={
                key !== "code" ||
                !printer ||
                form.reset ||
                form.host !== printer.host ||
                (printer.verify && !form.verify)
              }
              placeholder={key === "code" && printer ? t("keep") : ""}
              value={form[key]}
              onChange={(e) => set({ ...form, [key]: e.target.value })}
            />
          </label>
        ))}
      </div>
      {printer && <p>{t("changeCode")}</p>}
      {(["use_remain", "verify", "reset"] as const).map(
        (k) =>
          (printer || k !== "reset") && (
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
      {!form.verify && <p role="alert">{t("insecure")}</p>}
      {printer?.fingerprint && (
        <p className="break-all">SHA-256 · {printer.fingerprint}</p>
      )}
      {save.error && <p role="alert">{save.error.message}</p>}
      <div className="flex gap-2">
        <Button disabled={save.isPending}>{t("save")}</Button>
        <Button type="button" variant="secondary" onClick={close}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}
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
      (r) => !r.slot_id && !["empty", "archived"].includes(String(r.status)),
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
      x.color.toLowerCase().includes(color.toLowerCase()) &&
      [x.r.number, title(data, "spools", x.r), place(data, x.r.location_id)]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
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
          {r.number} · {title(data, "spools", r)} · {color} · {r.remaining} g ·{" "}
          {r.percent}%
        </Button>
      ))}
    </div>
  );
}
export function Printers({ data, role }: { data: Inventory; role: string }) {
  const client = useQueryClient();
  const live = useQuery(query);
  const [editing, edit] = useState<Device | "new" | null>(null);
  const [selected, pick] = useState<number>();
  const refresh = () => {
    edit(null);
    pick(undefined);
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
  if (editing)
    return (
      <Wizard
        printer={editing === "new" ? undefined : editing}
        close={refresh}
        discovery={discovery}
      />
    );
  return (
    <div className="grid gap-5">
      <div className="flex gap-3 flex-wrap items-center justify-between">
        <h1>{t("printers")}</h1>
        {admin && (
          <Button onClick={() => edit("new")}>
            <Plus size={18} />
            {t("addPrinter")}
          </Button>
        )}
      </div>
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
          <Printer size={46} />
          <h2>{t("start")}</h2>
          <p>{t("guide")}</p>
        </div>
      )}
      {printers.map((p) => (
        <article className="panel device" key={p.id}>
          <div className="flex gap-3 items-center flex-wrap">
            <Printer />
            <div className="grow">
              <h2>{p.name}</h2>
              <p>
                {p.model} · {p.host}
              </p>
            </div>
            <b className="flex items-center gap-2">
              <Radio
                size={18}
                color={p.status === "online" ? "var(--accent)" : "currentColor"}
              />
              {t(p.status)}
            </b>
            {admin && (
              <>
                <Button variant="secondary" onClick={() => edit(p)}>
                  {t("edit")}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() =>
                    confirm(t("confirm")) &&
                    action.mutate({ url: "printers/" + p.id })
                  }
                >
                  {t("remove")}
                </Button>
              </>
            )}
          </div>
          {!p.units.length && <p>{t("noUnit")}</p>}
          {p.units.map((u) => {
            const chosen = u.slots.find(
              (s) =>
                s.id === selected &&
                !s.spool &&
                Object.keys(s.report).length > 0 &&
                !s.report.uuid,
            );
            return (
              <section key={u.id}>
                <div className="flex gap-3 items-center flex-wrap mb-3">
                  <b className="grow">{unitName(u)}</b>
                  {u.humidity != null && (
                    <>
                      <Droplets size={16} />
                      {t("humidity")} {u.humidity}
                    </>
                  )}
                  {u.temp != null && (
                    <>
                      <Thermometer size={16} />
                      {u.temp} °C
                    </>
                  )}
                </div>
                <div className="bays">
                  {u.slots.map((s) => {
                    const r = lookup(data, "spools", s.spool),
                      report = s.report,
                      full = !!Object.keys(report).length;
                    const inner = (
                      <>
                        <b>
                          {t("slot")} {s.index + 1}{" "}
                          {s.active && "· " + t("current")}
                        </b>
                        <div
                          className={full ? "reel" : "reel vacant"}
                          style={{ backgroundColor: report.color }}
                        />
                        <strong>
                          {report.material} {report.color}
                        </strong>
                        {r ? (
                          <span>
                            {r.number} · {r.remaining} g · {r.percent}%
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
                        disabled={
                          !write ||
                          !full ||
                          p.status !== "online" ||
                          action.isPending
                        }
                        onClick={() =>
                          report.uuid
                            ? action.mutate({
                                url: "slots/" + s.id + "/assign",
                                body: { uuid: report.uuid },
                              })
                            : pick(selected === s.id ? undefined : s.id)
                        }
                      >
                        {inner}
                      </button>
                    );
                  })}
                </div>
                {chosen && (
                  <Picker
                    key={chosen.id}
                    data={data}
                    slot={chosen}
                    choose={(r) =>
                      action.mutate({
                        url: "slots/" + chosen.id + "/assign",
                        body: { spool_id: r.id },
                      })
                    }
                  />
                )}
              </section>
            );
          })}
        </article>
      ))}
    </div>
  );
}
