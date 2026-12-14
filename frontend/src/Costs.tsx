import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Coins,
  Gauge,
  Hourglass,
  PieChart,
  ReceiptEuro,
  TrendingUp,
  Trophy,
  Wallet,
} from "lucide-react";
import { api, t } from "./data";
import { BarChart, Legend, LineChart, type Series } from "./charts";
import { Button } from "./ui/button";

export type Day = {
  date: string;
  value: number;
  grams: number;
  cost: number;
  energy: number;
};
type Share = {
  key: string | null;
  grams: number;
  cost: number;
  color?: string;
};
export type Report = {
  value: number;
  unpriced: number;
  kwh_price: number | null;
  days: Day[];
  totals: {
    grams: number;
    cost: number;
    energy: number;
    per_day: number;
    failed: number;
    unpriced_grams: number;
  };
  top_job: { id: number; name: string; grams: number; cost: number } | null;
  breakdown: Record<"material" | "product" | "printer", Share[]>;
  months: { month: string; spent: number; used: number }[];
  runway: {
    product_id: number;
    name: string;
    grams: number;
    per_day: number;
    days: number;
  }[];
};
export type Bucket = "day" | "week" | "month";
type Limits = { grams: number; days: number; humidity: number };

const RANGES = [7, 30, 90, 365] as const;
const BUCKETS: Bucket[] = ["day", "week", "month"];
const VIEWS = ["material", "product", "printer"] as const;
const SPEND: Series[] = [
  { key: "cost", label: "filament", color: "var(--series-1)" },
  { key: "energy", label: "energy", color: "var(--series-2)" },
];
const MONTHLY: Series[] = [
  { key: "spent", label: "spent", color: "var(--series-1)" },
  { key: "used", label: "used", color: "var(--series-2)" },
];

const locale = () => localStorage.lang || "de";
const money = (v: number) =>
  v.toLocaleString(locale(), { style: "currency", currency: "EUR" });
const grams = (v: number) => v.toLocaleString(locale()) + " g";
const parse = (iso: string) => new Date(iso + "T00:00:00Z");
const capital = (s: string) => s[0].toUpperCase() + s.slice(1);
const named = (series: Series[]) =>
  series.map((s) => ({ ...s, label: t(s.label) }));
/** Replaces {{name}} placeholders in a translated text. */
export const fill = (key: string, values: Record<string, string | number>) =>
  Object.entries(values).reduce(
    (text, [k, v]) => text.replace(`{{${k}}}`, String(v)),
    t(key),
  );

/** Monday of the ISO week of a YYYY-MM-DD date. */
export function weekStart(iso: string): string {
  const d = parse(iso);
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
  return d.toISOString().slice(0, 10);
}

/** Sums days into weeks or months; the value is the one at the group's end. */
export function bucketize(days: Day[], bucket: Bucket): Day[] {
  if (bucket === "day") return days;
  const key = (d: Day) =>
    bucket === "week" ? weekStart(d.date) : d.date.slice(0, 7) + "-01";
  const groups = new Map<string, Day>();
  for (const d of days) {
    const k = key(d);
    const g = groups.get(k);
    groups.set(
      k,
      g
        ? {
            date: k,
            value: d.value,
            grams: g.grams + d.grams,
            cost: g.cost + d.cost,
            energy: g.energy + d.energy,
          }
        : { ...d, date: k },
    );
  }
  return [...groups.values()];
}

export function dayLabel(iso: string, bucket: Bucket = "day"): string {
  const options: Intl.DateTimeFormatOptions =
    bucket === "month"
      ? { month: "short", year: "2-digit", timeZone: "UTC" }
      : { day: "2-digit", month: "2-digit", timeZone: "UTC" };
  return parse(iso).toLocaleDateString(locale(), options);
}

function Segmented<T extends string | number>({
  label,
  options,
  value,
  name,
  onChange,
}: {
  label: string;
  options: readonly T[];
  value: T;
  name: (option: T) => string;
  onChange: (option: T) => void;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o}
          type="button"
          aria-pressed={o === value}
          onClick={() => onChange(o)}
        >
          {name(o)}
        </button>
      ))}
    </div>
  );
}

function Metrics({ report, days }: { report: Report; days: number }) {
  const total = report.totals.cost + report.totals.energy;
  const top = report.top_job;
  const tiles = [
    [Wallet, t("valueNow"), money(report.value)],
    [ReceiptEuro, t("spentRange"), money(total)],
    [Gauge, t("perDay"), money(report.totals.per_day)],
    [Trophy, t("topJob"), top ? money(top.cost) : "–"],
  ] as const;
  return (
    <div className="metrics four">
      {tiles.map(([Icon, label, value], i) => (
        <div className="panel" key={label}>
          <Icon size={20} aria-hidden />
          <span>{label}</span>
          <strong>{value}</strong>
          {i === 0 && !!report.unpriced && (
            <small>{fill("unpricedHint", { count: report.unpriced })}</small>
          )}
          {i === 1 && (
            <small>
              {grams(report.totals.grams)} · {t("range" + days)}
            </small>
          )}
          {i === 3 && <small>{top ? top.name : t("noTopJob")}</small>}
        </div>
      ))}
    </div>
  );
}

function Spending({ report }: { report: Report }) {
  const [params, setParams] = useSearchParams();
  const count = report.days.length;
  const fallback: Bucket = count > 120 ? "month" : count > 31 ? "week" : "day";
  const chosen = params.get("bucket") as Bucket | null;
  const bucket = chosen && BUCKETS.includes(chosen) ? chosen : fallback;
  const points = bucketize(report.days, bucket).map((d) => ({
    label: dayLabel(d.date, bucket),
    values: { cost: d.cost, energy: d.energy },
  }));
  const series = named(SPEND);
  return (
    <article className="panel">
      <div className="panel-head">
        <h2>
          <Coins aria-hidden />
          {t("dailyCosts")}
        </h2>
        <Segmented
          label={t("bucket")}
          options={BUCKETS}
          value={bucket}
          name={(b) => t("bucket" + capital(b))}
          onChange={(b) => {
            const next = new URLSearchParams(params);
            next.set("bucket", b);
            setParams(next, { replace: true });
          }}
        />
      </div>
      <BarChart
        points={points}
        series={series}
        stacked
        format={money}
        title={t("dailyCosts")}
      />
      <Legend series={series} />
      {!!report.totals.failed && (
        <p>
          {t("failedCost")}: <b>{money(report.totals.failed)}</b>
        </p>
      )}
      {!!report.totals.unpriced_grams && (
        <p>
          {fill("unpricedGrams", {
            grams: report.totals.unpriced_grams.toLocaleString(locale()),
          })}
        </p>
      )}
    </article>
  );
}

const fallbackName = {
  material: "unknownProduct",
  product: "unknownProduct",
  printer: "manualUse",
};

function Breakdown({ report }: { report: Report }) {
  const [view, setView] = useState<(typeof VIEWS)[number]>("material");
  const rows = report.breakdown[view];
  // One unit per view: euros when anything is priced, else grams.
  const measure = rows.some((r) => r.cost > 0)
    ? (r: Share) => r.cost
    : (r: Share) => r.grams;
  const top = Math.max(1e-9, ...rows.map(measure));
  return (
    <article className="panel">
      <div className="panel-head">
        <h2>
          <PieChart aria-hidden />
          {t("breakdown")}
        </h2>
        <Segmented
          label={t("breakdown")}
          options={VIEWS}
          value={view}
          name={(v) => t("by" + capital(v))}
          onChange={setView}
        />
      </div>
      {!rows.length && <p>{t("noUsage")}</p>}
      {rows.map((r) => (
        <div key={(r.key ?? "") + "|" + (r.color ?? "")}>
          <div className="flex justify-between gap-3 flex-wrap">
            <b className="inline-flex items-center gap-2">
              {r.color && (
                <i
                  className="swatch"
                  style={{ background: r.color }}
                  aria-hidden
                />
              )}
              {r.key ?? t(fallbackName[view])}
            </b>
            <span>
              {money(r.cost)} · {grams(r.grams)}
            </span>
          </div>
          <div className="bar">
            <div
              style={{ width: (100 * Math.max(0, measure(r))) / top + "%" }}
            />
          </div>
        </div>
      ))}
    </article>
  );
}

function Runway({ report }: { report: Report }) {
  return (
    <article className="panel">
      <h2>
        <Hourglass aria-hidden />
        {t("runway")}
      </h2>
      {!report.runway.length && <p>{t("noUsage")}</p>}
      {report.runway.map((r) => (
        <Link
          className="line"
          to={"/products/" + r.product_id}
          key={r.product_id}
        >
          <div>
            <b>{r.name}</b>
            <p>
              {grams(r.grams)} · {r.per_day.toLocaleString(locale())} g/
              {t("bucketDay")}
            </p>
          </div>
          <b>{fill("runwayDays", { days: Math.floor(r.days) })}</b>
        </Link>
      ))}
      <p>{t("runwayHint")}</p>
    </article>
  );
}

function Energy({ report }: { report: Report }) {
  const client = useQueryClient();
  const overview = useQuery<{ limits: Limits }>({
    queryKey: ["overview"],
    queryFn: () => api("overview"),
  });
  const save = useMutation({
    mutationFn: (price: string) =>
      api("limits", "PUT", {
        ...overview.data?.limits,
        kwh_price: price === "" ? null : Number(price),
      }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["costs"] });
      client.invalidateQueries({ queryKey: ["overview"] });
    },
  });
  return (
    <details>
      <summary>{t("kwhPrice")}</summary>
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(String(new FormData(e.currentTarget).get("kwh_price")));
        }}
      >
        <label>
          {t("kwhPrice")}
          <input
            name="kwh_price"
            type="number"
            min={0}
            max={10}
            step={0.001}
            defaultValue={report.kwh_price ?? ""}
            onChange={() => save.reset()}
          />
        </label>
        <p>{t("energyHint")}</p>
        <Button disabled={!overview.data || save.isPending}>{t("save")}</Button>
        {save.isSuccess && <p>{t("saved")}</p>}
        {save.error && <p role="alert">{save.error.message}</p>}
      </form>
    </details>
  );
}

function Table({ days }: { days: Day[] }) {
  return (
    <details>
      <summary>{t("asTable")}</summary>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("dateColumn")}</th>
              <th>{t("valueColumn")}</th>
              <th>{t("gramsColumn")}</th>
              <th>{t("filament")}</th>
              <th>{t("energy")}</th>
            </tr>
          </thead>
          <tbody>
            {[...days].reverse().map((d) => (
              <tr key={d.date}>
                <td>
                  {parse(d.date).toLocaleDateString(locale(), {
                    timeZone: "UTC",
                  })}
                </td>
                <td>{money(d.value)}</td>
                <td>{d.grams.toLocaleString(locale())}</td>
                <td>{money(d.cost)}</td>
                <td>{money(d.energy)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Months({ report }: { report: Report }) {
  const series = named(MONTHLY);
  return (
    <article className="panel">
      <h2>
        <ReceiptEuro aria-hidden />
        {t("spentVsUsed")}
      </h2>
      <BarChart
        points={report.months.map((m) => ({
          label: dayLabel(m.month + "-01", "month"),
          values: { spent: m.spent, used: m.used },
        }))}
        series={series}
        stacked={false}
        format={money}
        title={t("spentVsUsed")}
      />
      <Legend series={series} />
    </article>
  );
}

export function Costs({ admin }: { admin: boolean }) {
  const [params, setParams] = useSearchParams();
  const requested = Number(params.get("days"));
  const days = RANGES.find((r) => r === requested) ?? 30;
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const report = useQuery<Report>({
    queryKey: ["costs", days, zone],
    queryFn: () => api(`costs?days=${days}&tz=${encodeURIComponent(zone)}`),
    refetchInterval: 60000,
  });
  const r = report.data;
  return (
    <div className="dashboard costs">
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1>{t("costs")}</h1>
          <p>{t("costsIntro")}</p>
        </div>
        <Segmented
          label={t("range")}
          options={RANGES}
          value={days}
          name={(d) => t("range" + d)}
          onChange={(d) => {
            const next = new URLSearchParams(params);
            next.set("days", String(d));
            setParams(next, { replace: true });
          }}
        />
      </div>
      {!r ? (
        <p>{t(report.error ? "failed" : "loading")}</p>
      ) : (
        <>
          <Metrics report={r} days={days} />
          <article className="panel">
            <h2>
              <TrendingUp aria-hidden />
              {t("valueHistory")}
            </h2>
            <LineChart
              points={r.days.map((d) => ({
                label: dayLabel(d.date),
                values: { value: d.value },
              }))}
              series={{
                key: "value",
                label: t("valueColumn"),
                color: "var(--series-1)",
              }}
              format={money}
              title={t("valueHistory")}
            />
          </article>
          <Spending report={r} />
          <div className="pair">
            <Breakdown report={r} />
            <Runway report={r} />
          </div>
          <Months report={r} />
          <article className="panel">
            {admin && <Energy report={r} />}
            <Table days={r.days} />
          </article>
        </>
      )}
    </div>
  );
}
