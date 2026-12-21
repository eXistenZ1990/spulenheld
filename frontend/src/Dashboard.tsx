import { PrintPlanner } from "./PrintPlanner";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import {
  ShoppingBasket,
  TriangleAlert,
  CircleCheck,
  Plus,
  Disc3,
  Scale,
  Coins,
  Activity,
  Printer,
  ArrowUpRight,
} from "lucide-react";
import { api, date, grams, t, lookup, title, type Inventory } from "./data";
import { query, unitName, type Maintenance } from "./Printers";
import { Button } from "./ui/button";
import { needText, type CheckItem } from "./FilamentCheck";
import { DryingLimits, exposureText } from "./Drying";
type Entry = {
  id: number;
  spool_id: number;
  kind: string;
  created: string;
  // printer: external printers (Klipper / OctoPrint) that booked the usage.
  // printer_name: kept once that printer was deleted.
  data: { remaining: number; printer?: number; printer_name?: string };
};
type Limits = {
  grams: number;
  days: number;
  humidity: number;
  reserve_pct: number;
  reserve_grams: number;
};
type ShortJob = {
  id: number;
  name: string;
  printer_id: number;
  printer: string;
  items: CheckItem[];
};
type Overview = {
  maintenance: Maintenance[];
  count: number;
  grams: number;
  value: number;
  unpriced: number;
  materials: Record<string, number>;
  low: number[];
  dry: number[];
  exposure?: { id: number; exposed_days: number; dry_limit_days: number }[];
  shopping: { id: number; stock: number; need: number }[];
  short?: ShortJob[];
  review?: { id: number; name: string; printer_id: number; printer: string }[];
  events: Entry[];
  limits: Limits;
};
const eventName = (kind: string) =>
  t(["loaded", "dried"].includes(kind) ? kind + "Event" : kind);
export function History({ id }: { id: number }) {
  const events = useQuery<Entry[]>({
    queryKey: ["events", id],
    queryFn: () => api("spools/" + id + "/events"),
  });
  const devices = useQuery(query);
  const printerName = (e: Entry) =>
    devices.data?.printers.find((p) => p.id === e.data.printer)?.name ??
    e.data.printer_name;
  const entries = (events.data || [])
    .filter((e) => Number.isFinite(e.data.remaining))
    .reverse()
    .filter(
      (e, i, a) =>
        i === 0 ||
        e.kind === "weighed" ||
        e.data.remaining !== a[i - 1].data.remaining,
    );
  const top = Math.max(1, ...entries.map((e) => e.data.remaining));
  const first = Date.parse(entries[0]?.created + "Z");
  const span = Date.parse(entries.at(-1)?.created + "Z") - first;
  const points = entries.map((e, i) => ({
    x:
      18 +
      464 *
        (span
          ? (Date.parse(e.created + "Z") - first) / span
          : i / Math.max(1, entries.length - 1)),
    y: 132 - (110 * e.data.remaining) / top,
    e,
  }));
  return (
    <section>
      <h2>{t("history")}</h2>
      {!points.length ? (
        <p>
          {t(
            events.isLoading
              ? "loading"
              : events.error
                ? "failed"
                : "noHistory",
          )}
        </p>
      ) : (
        <>
          <svg
            className="chart"
            viewBox="0 0 500 155"
            role="img"
            aria-label={t("history")}
          >
            {[22, 77, 132].map((y) => (
              <path
                key={y}
                d={"M18 " + y + "H482"}
                stroke="var(--line)"
                strokeDasharray="4 5"
              />
            ))}
            <polyline
              stroke="var(--accent)"
              fill="none"
              strokeWidth="3"
              points={points.map((p) => p.x + "," + p.y).join(" ")}
            />
            {points.map(({ x, y, e }) => (
              <circle
                key={e.id}
                cx={x}
                cy={y}
                r={5}
                fill="var(--accent)"
                stroke="var(--panel)"
              >
                <title>
                  {date(e.created)} · {e.data.remaining} g
                </title>
              </circle>
            ))}
          </svg>
          <div className="history">
            {entries.reverse().map((e) => (
              <div className="line" key={e.id}>
                <span>
                  {date(e.created)} · {eventName(e.kind)}
                  {printerName(e) && " · " + printerName(e)}
                </span>
                <b>{grams(Number(e.data.remaining))}</b>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
const RULES = [
  ["grams", 0, 100000],
  ["days", 0, 36500],
  ["humidity", 1, 5],
  ["reserve_pct", 0, 100],
  ["reserve_grams", 0, 500],
] as const;
function Rules({ limits }: { limits: Limits }) {
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: (body: object) => api("limits", "PUT", body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["overview"] }),
  });
  return (
    <details>
      <summary>{t("limits")}</summary>
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate(Object.fromEntries(new FormData(e.currentTarget)));
        }}
      >
        {RULES.map(([key, min, max]) => (
          <label key={key}>
            {t(key === "humidity" ? "humidityLimit" : key)}
            <input
              name={key}
              type="number"
              min={min}
              max={max}
              required
              defaultValue={limits[key]}
              onChange={() => mutation.reset()}
            />
          </label>
        ))}
        <Button disabled={mutation.isPending}>{t("save")}</Button>
        {mutation.isSuccess && <p>{t("saved")}</p>}
        {mutation.error && <p role="alert">{mutation.error.message}</p>}
      </form>
    </details>
  );
}
export function Dashboard({
  data,
  admin,
  write,
}: {
  data: Inventory;
  admin: boolean;
  write: boolean;
}) {
  const info = useQuery<Overview>({
    queryKey: ["overview"],
    queryFn: () => api("overview"),
    refetchInterval: 60000,
  });
  const devices = useQuery(query);
  const o = info.data;
  if (!o) return <p>{t(info.error ? "failed" : "loading")}</p>;
  const locale = localStorage.lang || "de";
  const units = (devices.data?.printers || []).flatMap((p) =>
    p.units.map((u) => ({ p, u })),
  );
  const wet = units.filter(
    ({ u, p }) =>
      p.status === "online" && Number(u.humidity) >= o.limits.humidity,
  );
  const slots = units.flatMap(({ p, u }) =>
    u.slots
      .filter((s) => s.spool || Object.keys(s.report).length)
      .map((s) => ({ p, u, s })),
  );
  const materials = Object.entries(o.materials).sort((a, b) => b[1] - a[1]);
  const short = o.short ?? [];
  const review = o.review ?? [];
  const due = o.maintenance?.filter((item) => item.due) ?? [];
  const alerts =
    due.length +
    o.low.length +
    o.dry.length +
    wet.length +
    o.shopping.length +
    short.length +
    review.length;
  return (
    <div className="dashboard">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1>{t("dashboard")}</h1>
        {write && (
          <Button asChild>
            <Link
              to={
                data.products.length
                  ? "/spools/new"
                  : data.brands.length
                    ? "/products/new"
                    : "/brands/new"
              }
            >
              <Plus size={18} />
              {t(
                data.products.length
                  ? "addspools"
                  : data.brands.length
                    ? "addproducts"
                    : "addbrands",
              )}
            </Link>
          </Button>
        )}
      </div>
      <div className="metrics stock-hero">
        <i aria-hidden="true" className="hero-spool" />
        {[
          [
            Disc3,
            t("stock"),
            o.count + " " + t(o.count === 1 ? "singleSpool" : "spools"),
          ],
          [Scale, t("total"), (o.grams / 1000).toLocaleString(locale) + " kg"],
          [
            Coins,
            t("stockValue"),
            o.value.toLocaleString(locale, {
              style: "currency",
              currency: "EUR",
            }),
          ],
        ].map(([Icon, label, value], i) => (
          <Link className="panel" to="/spools" key={i}>
            <Icon size={20} />
            <span>{String(label)}</span>
            <strong>{String(value)}</strong>
            {i === 2 && !!o.unpriced && (
              <small>
                {o.unpriced} {t("unpriced")}
              </small>
            )}
          </Link>
        ))}
      </div>
      {o.count > 0 && (
        <PrintPlanner
          machines={(devices.data?.printers ?? [])
            .map((p) => ({
              id: p.id,
              name: p.name,
              status: p.status,
              bays: p.units
                .filter((u) => u.kind.startsWith("AMS"))
                .flatMap((u) =>
                  u.slots.map((s) => ({
                    name: unitName(u) + " · " + (s.index + 1),
                    spool: s.spool,
                    active: s.active,
                    occupied:
                      s.spool !== null || Object.keys(s.report).length > 0,
                  })),
                ),
              elsewhere: slots
                .filter((x) => x.p.id !== p.id || !x.u.kind.startsWith("AMS"))
                .flatMap((x) => (x.s.spool === null ? [] : [x.s.spool])),
            }))
            .filter((m) => m.bays.length)}
          data={data}
          limits={o.limits}
          dry={o.dry}
        />
      )}
      <div className="pair">
        <article className="panel">
          <h2>
            <Disc3 />
            {t("materials")}
          </h2>
          {!materials.length && (
            <div className="empty-stock">
              <Disc3 size={54} strokeWidth={1.2} />
              <p>{t(data.products.length ? "start" : "noStock")}</p>
            </div>
          )}
          {materials.map(([name, count], index) => (
            <div key={name}>
              <div className="flex justify-between">
                <b>{name}</b>
                <span>{count}</span>
              </div>
              <div className="bar">
                <div
                  style={{
                    background: "var(--mix-" + (index % 5) + ")",
                    width: (100 * count) / o.count + "%",
                  }}
                />
              </div>
            </div>
          ))}
        </article>
        <article className="panel">
          <h2>
            <TriangleAlert />
            {t("alerts")} <small>{alerts}</small>
          </h2>
          {!alerts && (
            <p className="all-clear">
              <CircleCheck size={18} />
              {t("noAlerts")}
            </p>
          )}
          {due.map((item) => (
            <Link className="line" to="/printers" key={"service" + item.id}>
              <span>
                {item.name} · {t("maintenanceDue")}
              </span>
              <b>
                {item.days} {t("maintenanceDays")} · {item.hours}{" "}
                {t("maintenanceHours")}
              </b>
            </Link>
          ))}
          {short.map((job) => (
            <Link className="line" to="/printers" key={"short" + job.id}>
              <span>
                {job.printer} · {job.name} · {t("checkShort")}
              </span>
              <b>{job.items.map((i) => needText(data, i)).join("; ")}</b>
            </Link>
          ))}
          {review.map((job) => (
            <Link className="line" to="/printers" key={"review" + job.id}>
              <span>
                {job.printer} · {job.name} · {t("review")}
              </span>
            </Link>
          ))}
          {(["low", "dry"] as const).map((key) =>
            o[key].map((id) => {
              const r = lookup(data, "spools", id);
              return (
                r && (
                  <Link className="line" to={"/spools/" + id} key={key + id}>
                    <span>
                      {r.number} · {t(key)}
                    </span>
                    <b>
                      {key === "low"
                        ? grams(Number(r.remaining))
                        : exposureText({
                            ...r,
                            ...o.exposure?.find((x) => x.id === id),
                          })}
                    </b>
                  </Link>
                )
              );
            }),
          )}
          {wet.map(({ p, u }) => (
            <Link className="line" to="/printers" key={u.id}>
              {p.name} · {unitName(u)}
              <b>
                {t("wet")} · {u.humidity}
              </b>
            </Link>
          ))}
          {!!o.shopping.length && (
            <a href="#shopping" className="line">
              {t("minimum")} ↓
              <b>
                {o.shopping.length}{" "}
                {t(o.shopping.length === 1 ? "singleProduct" : "products")}
              </b>
            </a>
          )}
          {admin && <Rules limits={o.limits} />}
          {admin && <DryingLimits />}
        </article>
        <article className="panel" id="shopping">
          <h2>
            <ShoppingBasket />
            {t("shopping")}
          </h2>
          {!o.shopping.length && <p>{t("covered")}</p>}
          {o.shopping.map((item) => {
            const p = lookup(data, "products", item.id);
            return (
              p && (
                <div className="line" key={item.id}>
                  <Link to={"/products/" + p.id}>
                    <b>{title(data, "products", p)}</b>
                    <p>
                      {item.stock} / {p.minimum} · {t("buy")} {item.need}
                    </p>
                  </Link>
                  {p.shop && (
                    <a
                      className="inline-flex gap-1"
                      href={String(p.shop)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {t("shop")}
                      <ArrowUpRight size={17} />
                    </a>
                  )}
                </div>
              )
            );
          })}
          <p>{t("minimumHint")}</p>
        </article>
        <article className="panel">
          <h2>
            <Printer />
            {t("live")}
          </h2>
          {!slots.length && <p>{t("noSlots")}</p>}
          {slots.map(({ p, u, s }) => (
            <Link className="line" to="/printers" key={s.id}>
              <div>
                <b>
                  {p.name} · {unitName(u)} · {s.index + 1}
                </b>
                <p>
                  {s.report.material} {s.report.color} · {t(p.status)}{" "}
                  {s.active && p.status === "online" ? "· " + t("current") : ""}
                </p>
              </div>
              <b>
                {lookup(data, "spools", s.spool)?.number ||
                  t(s.report.uuid ? "detected" : "unknown")}
              </b>
            </Link>
          ))}
        </article>
      </div>
      <article className="panel">
        <h2>
          <Activity />
          {t("recentEvents")}
        </h2>
        {!o.events.length && <p>{t("start")}</p>}
        {o.events.map((e) => (
          <div className="line" key={e.id}>
            <Link
              to={e.kind === "deleted" ? "/spools" : "/spools/" + e.spool_id}
            >
              S-{String(e.spool_id).padStart(4, "0")} · {eventName(e.kind)}
            </Link>
            <p>{date(e.created)}</p>
          </div>
        ))}
      </article>
    </div>
  );
}
