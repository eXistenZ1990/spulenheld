import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { api, lookup, t, type Inventory, type Row } from "./data";
import { Button } from "./ui/button";

export type Drying = {
  id: number;
  date: string;
  hours: number | null;
  temp: number | null;
  dryer: string;
};
export type DryingLimit = { material: string; days: number };

/** Today as YYYY-MM-DD in the browser's time zone. */
export const today = () => new Date().toLocaleDateString("sv-SE");

/** "12 / 30 days in air", or why nothing is counted. */
export function exposureText(spool: Row): string {
  if (!spool.opened) return t("sealed");
  const days = Number(spool.exposed_days ?? 0).toLocaleString(lang());
  return spool.dry_limit_days
    ? `${days} / ${spool.dry_limit_days} ${t("inAir")}`
    : `${days} ${t("inAir")} (${t("noDeadline")})`;
}

/** The server decides, so the page agrees with the warning despite rounding. */
export function isDue(spool: Row): boolean {
  return spool.dry_due === true;
}

function Exposure({ spool }: { spool: Row }) {
  const limit = Number(spool.dry_limit_days);
  const share = limit ? Math.min(1, Number(spool.exposed_days) / limit) : 0;
  return (
    <div>
      <p>
        {exposureText(spool)}
        {isDue(spool) && <b> · {t("dueNow")}</b>}
      </p>
      {!!spool.opened && !!limit && (
        <div className="bar" role="presentation">
          <div style={{ width: 100 * share + "%" }} />
        </div>
      )}
    </div>
  );
}

const lang = () => localStorage.lang || "de";
/** A calendar date (YYYY-MM-DD) in the UI language, without time zone shifts. */
export const day = (value: string) =>
  new Date(value + "T00:00:00Z").toLocaleDateString(lang(), {
    timeZone: "UTC",
  });
const describe = (d: Drying) =>
  [
    day(d.date),
    d.hours != null && d.hours.toLocaleString(lang()) + " h",
    d.temp != null && d.temp + " °C",
    d.dryer,
  ]
    .filter(Boolean)
    .join(" · ");

const optional = (value: FormDataEntryValue | null) =>
  value === null || value === "" ? null : Number(value);

function DryingForm({ spool, product }: { spool: number; product?: Row }) {
  const client = useQueryClient();
  const dryers = useQuery<string[]>({
    queryKey: ["dryers"],
    queryFn: () => api("dryers"),
  });
  const save = useMutation({
    mutationFn: (body: object) =>
      api("spools/" + spool + "/dryings", "POST", body),
    onSuccess: () =>
      Promise.all(
        ["inventory", "overview", "events", "dryings", "dryers", "spool"].map(
          (key) => client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  });
  return (
    <details>
      <summary>{t("dryNow")}</summary>
      <form
        className="pair"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          save.mutate({
            date: form.get("date") || null,
            hours: optional(form.get("hours")),
            temp: optional(form.get("temp")),
            dryer: String(form.get("dryer") ?? ""),
          });
        }}
      >
        <label>
          {t("dryDate")}
          <input name="date" type="date" max={today()} defaultValue={today()} />
        </label>
        <label>
          {t("dryHours")}
          <input
            name="hours"
            type="number"
            min={0.1}
            max={72}
            step="any"
            defaultValue={String(product?.drying_hours ?? "")}
          />
        </label>
        <label>
          {t("dryTemp")}
          <input
            name="temp"
            type="number"
            min={30}
            max={120}
            step={1}
            defaultValue={String(product?.drying_temp ?? "")}
          />
        </label>
        <label>
          {t("dryer")}
          <input name="dryer" maxLength={64} list="dryers" />
          <datalist id="dryers">
            {(dryers.data || []).map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
        </label>
        <div>
          <Button disabled={save.isPending}>{t("drySave")}</Button>
          {save.isSuccess && <p>{t("saved")}</p>}
          {save.error && <p role="alert">{save.error.message}</p>}
        </div>
      </form>
    </details>
  );
}

export function DryingPanel({
  data,
  spool,
  write,
}: {
  data: Inventory;
  spool: Row;
  write: boolean;
}) {
  const client = useQueryClient();
  const id = Number(spool.id);
  // The time in air grows every minute; the inventory the page holds does not.
  const fresh = useQuery<Row>({
    queryKey: ["spool", id],
    queryFn: () => api("spools/" + id),
    refetchInterval: 60000,
  });
  const current = fresh.data ?? spool;
  const history = useQuery<Drying[]>({
    queryKey: ["dryings", id],
    queryFn: () => api("spools/" + id + "/dryings"),
  });
  const remove = useMutation({
    mutationFn: (did: number) =>
      api("spools/" + id + "/dryings/" + did, "DELETE"),
    onSuccess: () =>
      Promise.all(
        ["inventory", "overview", "dryings", "spool"].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  });
  return (
    <section>
      <h2>{t("dryings")}</h2>
      <Exposure spool={current} />
      {write && (
        <DryingForm
          spool={id}
          product={lookup(data, "products", spool.product_id)}
        />
      )}
      {history.data && !history.data.length && <p>{t("noDryings")}</p>}
      {history.error && <p role="alert">{t("failed")}</p>}
      <div className="history">
        {(history.data || []).map((d) => (
          <div className="line" key={d.id}>
            <span>{describe(d)}</span>
            {write && (
              <Button
                variant="ghost"
                aria-label={t("remove") + " " + day(d.date)}
                disabled={remove.isPending}
                onClick={() => confirm(t("confirm")) && remove.mutate(d.id)}
              >
                <Trash2 size={16} />
              </Button>
            )}
          </div>
        ))}
      </div>
      {remove.error && <p role="alert">{remove.error.message}</p>}
    </section>
  );
}

export function DryingLimits() {
  const client = useQueryClient();
  const stored = useQuery<DryingLimit[]>({
    queryKey: ["drying-limits"],
    queryFn: () => api("drying-limits"),
  });
  const [rows, setRows] = useState<DryingLimit[] | null>(null);
  const shown = rows ?? stored.data ?? [];
  const save = useMutation({
    mutationFn: (items: DryingLimit[]) =>
      api("drying-limits", "PUT", { items }),
    onSuccess: (result: DryingLimit[]) => {
      setRows(null);
      client.setQueryData(["drying-limits"], result);
      client.invalidateQueries({ queryKey: ["overview"] });
      client.invalidateQueries({ queryKey: ["inventory"] });
    },
  });
  const edit = (index: number, change: Partial<DryingLimit>) => {
    save.reset();
    setRows(shown.map((row, i) => (i === index ? { ...row, ...change } : row)));
  };
  return (
    <details>
      <summary>{t("dryingLimits")}</summary>
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(shown);
        }}
      >
        <p>{t("dryingLimitsHint")}</p>
        {stored.isPending && <p>{t("loading")}</p>}
        {stored.error && <p role="alert">{t("failed")}</p>}
        <fieldset disabled={!stored.data} className="contents">
          {shown.map((row, index) => (
            <div className="flex gap-2 items-end" key={index}>
              <label>
                {t("material")}
                <input
                  required
                  maxLength={40}
                  value={row.material}
                  onChange={(e) => edit(index, { material: e.target.value })}
                />
              </label>
              <label>
                {t("dryingDays")}
                <input
                  type="number"
                  required
                  min={0}
                  max={3650}
                  // A cleared field stays empty, so "required" asks for a
                  // value instead of quietly switching the deadline off.
                  value={Number.isNaN(row.days) ? "" : row.days}
                  onChange={(e) =>
                    edit(index, {
                      days:
                        e.target.value === "" ? NaN : Number(e.target.value),
                    })
                  }
                />
              </label>
              <Button
                type="button"
                variant="ghost"
                aria-label={t("removeMaterial") + " " + row.material}
                onClick={() => {
                  save.reset();
                  setRows(shown.filter((_, i) => i !== index));
                }}
              >
                <Trash2 size={16} />
              </Button>
            </div>
          ))}
          <div className="flex gap-2 flex-wrap">
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                save.reset();
                setRows([...shown, { material: "", days: 30 }]);
              }}
            >
              <Plus size={16} />
              {t("addMaterial")}
            </Button>
            <Button disabled={!stored.data || save.isPending}>
              {t("save")}
            </Button>
          </div>
        </fieldset>
        {save.isSuccess && <p>{t("saved")}</p>}
        {save.error && <p role="alert">{save.error.message}</p>}
      </form>
    </details>
  );
}
