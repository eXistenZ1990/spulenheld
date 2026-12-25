import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History as Clock, Trash2 } from "lucide-react";
import { api, date, grams, lookup, t, title, type Inventory } from "./data";
import { Button } from "./ui/button";
import { FilamentCheck, type Check } from "./FilamentCheck";

export type Use = {
  slot_id: number | null;
  spool_id: number | null;
  grams: number | null;
  material?: string;
  color?: string;
};
export type Job = {
  id: number;
  printer_id: number;
  name: string;
  state: "running" | "finished" | "failed";
  booking: "open" | "pending" | "booked" | "review";
  progress: number;
  started: string;
  ended: string | null;
  usage: Use[];
  check?: Check | null;
  grams: number;
  cost?: number;
  filament?: number;
  energy?: number;
  unpriced?: boolean;
};
// hint names the sliced filament of an entry the booking could not assign.
type Draft = { spool_id: string; grams: string; hint?: string };

const money = (v: number) =>
  v.toLocaleString(localStorage.lang || "de", {
    style: "currency",
    currency: "EUR",
  });
const stateName = (job: Job) =>
  t(job.state === "failed" ? "printFailed" : job.state);

export function valid(drafts: Draft[]) {
  // No rows means "nothing used", which has its own confirmed button.
  return (
    drafts.length > 0 &&
    drafts.every(
      (d) =>
        Number(d.spool_id) > 0 &&
        d.grams.trim() !== "" &&
        Number(d.grams) >= 0 &&
        Number(d.grams) <= 100000,
    )
  );
}

function Correction({
  job,
  data,
  close,
}: {
  job: Job;
  data: Inventory;
  close: () => void;
}) {
  const client = useQueryClient();
  // Unassigned filaments and those of deleted spools keep their grams; only the
  // spool is missing. The deleted one's id would silently show another spool.
  const [drafts, setDrafts] = useState<Draft[]>(() =>
    job.usage
      .filter((u) => u.spool_id || u.grams)
      .map((u) => {
        const known = !!lookup(data, "spools", u.spool_id);
        const filament = [u.material, u.color].filter(Boolean).join(" ");
        return {
          spool_id: known ? String(u.spool_id) : "",
          grams: u.grams == null ? "" : String(u.grams),
          hint: known ? undefined : u.spool_id ? t("deletedSpool") : filament,
        };
      }),
  );
  const save = useMutation({
    mutationFn: (usage: Draft[]) =>
      api("jobs/" + job.id, "PUT", {
        usage: usage.map((d) => ({
          spool_id: Number(d.spool_id),
          grams: Number(d.grams),
        })),
      }),
    onSuccess: () => {
      for (const key of ["jobs", "inventory", "overview", "events"])
        client.invalidateQueries({ queryKey: [key] });
      close();
    },
  });
  const change = (i: number, patch: Partial<Draft>) =>
    setDrafts(drafts.map((d, n) => (n === i ? { ...d, ...patch } : d)));
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(drafts);
      }}
    >
      {drafts.map((d, i) => (
        <div className="pair" key={i}>
          <label>
            {t("singleSpool")}
            {d.hint && ` · ${d.hint}`}
            <select
              required
              value={d.spool_id}
              onChange={(e) => change(i, { spool_id: e.target.value })}
            >
              <option value="" disabled>
                {t("singleSpool")}
              </option>
              {data.spools
                .filter(
                  (r) => r.status !== "archived" || d.spool_id === String(r.id),
                )
                .map((r) => (
                  <option key={Number(r.id)} value={Number(r.id)}>
                    {r.number} · {title(data, "spools", r)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {t("usedGrams")}
            <input
              type="number"
              min="0"
              max="100000"
              step="0.01"
              required
              value={d.grams}
              onChange={(e) => change(i, { grams: e.target.value })}
            />
          </label>
          {drafts.length > 1 && (
            <Button
              type="button"
              variant="ghost"
              aria-label={`${t("removeUse")} ${i + 1}`}
              onClick={() => setDrafts(drafts.filter((_, n) => n !== i))}
            >
              <Trash2 size={16} />
              {t("removeUse")}
            </Button>
          )}
        </div>
      ))}
      <div className="flex gap-2 flex-wrap">
        <Button
          type="button"
          variant="secondary"
          onClick={() => setDrafts([...drafts, { spool_id: "", grams: "" }])}
        >
          {t("addUse")}
        </Button>
        <Button disabled={!valid(drafts) || save.isPending}>{t("save")}</Button>
        <Button
          type="button"
          variant="ghost"
          disabled={save.isPending}
          onClick={() => confirm(t("nothingUsedConfirm")) && save.mutate([])}
        >
          {t("nothingUsed")}
        </Button>
        <Button type="button" variant="ghost" onClick={close}>
          {t("cancel")}
        </Button>
      </div>
      {save.error && <p role="alert">{save.error.message}</p>}
    </form>
  );
}

function Heading() {
  return (
    <h3 className="flex items-center gap-2 font-bold">
      <Clock size={16} aria-hidden />
      {t("jobs")}
    </h3>
  );
}

export function Jobs({
  printer,
  data,
  write,
}: {
  printer: number;
  data: Inventory;
  write: boolean;
}) {
  const [open, setOpen] = useState<number>();
  // The newest ten, plus every older job still waiting for review.
  const jobs = useQuery<Job[]>({
    queryKey: ["jobs", printer],
    queryFn: async () => {
      const [recent, waiting]: Job[][] = await Promise.all([
        api(`jobs?printer_id=${printer}&limit=10`),
        api(`jobs?printer_id=${printer}&booking=review&limit=500`),
      ]);
      const seen = new Set(recent.map((j) => j.id));
      return [...recent, ...waiting.filter((j) => !seen.has(j.id))];
    },
  });
  if (!jobs.data?.length)
    return (
      <section className="grid gap-2">
        <Heading />
        <p>
          {t(jobs.error ? "failed" : jobs.isPending ? "loading" : "noJobs")}
        </p>
      </section>
    );
  return (
    <section className="grid gap-3">
      <Heading />
      <ul className="jobs">
        {jobs.data.map((job) => (
          <li key={job.id}>
            <div className="flex gap-3 flex-wrap items-baseline">
              <strong className="grow break-all">{job.name}</strong>
              <span>{date(job.started)}</span>
              <span>
                {job.state === "running"
                  ? `${stateName(job)} · ${job.progress} %`
                  : stateName(job)}
              </span>
              {job.state !== "running" && (
                <span className={"badge " + job.booking}>
                  {t(job.booking)}
                  {job.booking === "booked" && ` · ${grams(job.grams)}`}
                </span>
              )}
              {!!job.cost && (
                <span
                  title={`${t("filament")} ${money(job.filament ?? 0)} · ${t("energy")} ${money(job.energy ?? 0)}`}
                >
                  {money(job.cost)}
                  {job.unpriced && ` · ${t("jobCostUnpriced")}`}
                </span>
              )}
            </div>
            {job.usage.map((u, i) => {
              const r = lookup(data, "spools", u.spool_id);
              return (
                <p key={i}>
                  {r ? (
                    <Link to={"/spools/" + u.spool_id}>
                      {r.number} · {title(data, "spools", r)}
                    </Link>
                  ) : (
                    t(u.spool_id ? "deletedSpool" : "unassignedUse") +
                    (u.material ? ` · ${u.material} ${u.color ?? ""}` : "")
                  )}
                  {u.grams != null && ` · ${grams(u.grams)}`}
                </p>
              );
            })}
            {job.state === "running" && job.check && (
              <FilamentCheck check={job.check} data={data} />
            )}
            {job.booking === "review" && (
              <p>
                {t(
                  job.usage.some((u) => u.grams) ? "reviewPart" : "reviewHint",
                )}
              </p>
            )}
            {write &&
              ["booked", "review"].includes(job.booking) &&
              (open === job.id ? (
                <Correction
                  job={job}
                  data={data}
                  close={() => setOpen(undefined)}
                />
              ) : (
                <Button variant="secondary" onClick={() => setOpen(job.id)}>
                  {t("correct")}
                </Button>
              ))}
          </li>
        ))}
      </ul>
    </section>
  );
}
