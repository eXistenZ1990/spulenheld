import { Fragment, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Printer, Radio, Search } from "lucide-react";
import { api, t } from "./data";
import { Button } from "./ui/button";

export type PrinterModel = {
  id: number;
  ref: string;
  manufacturer: string;
  series: string;
  name: string;
  full_name: string;
  model_id: string | null;
  connectable: boolean;
  /** How Spulenheld connects to this model, if it can. */
  protocol: "bambu" | "prusalink" | null;
  picture: boolean;
};
export type PrinterCatalog = {
  enabled: boolean;
  sources: CatalogSource[];
  models: PrinterModel[];
};
/** A profile library as `owner/repo`, e.g. OrcaSlicer/OrcaSlicer. */
type CatalogSource = { name?: string; synced: number | null; status: string };
type Maker = { name: string; count: number; connectable: boolean };
type Series = { name: string; count: number; first: PrinterModel };

const MIN_QUERY = 2;
const MAX_MATCHES = 60;
// While the first download runs the catalog is empty; check again shortly.
const EMPTY_POLL_MS = 15000;
const HOUR_MS = 3600000;
const DEFAULT_SOURCE = "OrcaSlicer/OrcaSlicer";

export const printerCatalogQuery = {
  queryKey: ["printer-catalog"],
  queryFn: ({ signal }: { signal?: AbortSignal }): Promise<PrinterCatalog> =>
    api("printer-catalog", "GET", undefined, signal),
  staleTime: HOUR_MS,
};

const collator = new Intl.Collator(undefined, {
  numeric: true,
  sensitivity: "base",
});

function modelCount(count: number): string {
  return `${count} ${t(count === 1 ? "printerCatalogModel" : "printerCatalogModelCount")}`;
}

/** Manufacturers, those Spulenheld can connect to first. */
export function makers(models: PrinterModel[]): Maker[] {
  const found = new Map<string, Maker>();
  for (const m of models) {
    const known = found.get(m.manufacturer);
    found.set(m.manufacturer, {
      name: m.manufacturer,
      count: (known?.count ?? 0) + 1,
      connectable: (known?.connectable ?? false) || m.connectable,
    });
  }
  return [...found.values()].sort(
    (a, b) =>
      Number(b.connectable) - Number(a.connectable) ||
      collator.compare(a.name, b.name),
  );
}

export function seriesOf(models: PrinterModel[], maker: string): Series[] {
  const found = new Map<string, Series>();
  for (const m of models.filter((x) => x.manufacturer === maker)) {
    const known = found.get(m.series);
    found.set(m.series, {
      name: m.series,
      count: (known?.count ?? 0) + 1,
      first: known?.first ?? m,
    });
  }
  return [...found.values()].sort((a, b) => collator.compare(a.name, b.name));
}

/** Models whose manufacturer, name or series contain every search word. */
export function matches(models: PrinterModel[], q: string): PrinterModel[] {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  return models
    .filter((m) => {
      const text = `${m.manufacturer} ${m.full_name} ${m.series}`.toLowerCase();
      return words.every((w) => text.includes(w));
    })
    .slice(0, MAX_MATCHES);
}

// Bambu discovery reports these older names instead of the profile model id
// (mirrors DEVICE_ALIASES in backend/app/printersync.py).
const DEVICE_ALIASES: Record<string, string> = {
  "3DPrinter-X1-Carbon": "BL-P001",
  "3DPrinter-X1": "BL-P002",
};

/** The catalog model a Bambu printer reports as its device code. */
export function byCode(
  models: PrinterModel[],
  code: string,
): PrinterModel | undefined {
  const id = DEVICE_ALIASES[code] ?? code;
  return id ? models.find((m) => m.model_id === id) : undefined;
}

/** Cloud devices may supply a profile code, a product name or a short name. */
export function cloudModel(models: PrinterModel[], value: string) {
  const name = value.trim();
  if (!name) return undefined;
  const bambu = models.filter((model) => model.protocol === "bambu");
  const code = byCode(bambu, name);
  if (code) return code;
  const normalize = (text: string) =>
    text
      .toLowerCase()
      .replace(/^bambu lab\s+/, "")
      .replace(/[\s-]/g, "");
  const wanted = normalize(name);
  const hits = bambu.filter(
    (m) => normalize(m.full_name) === wanted || normalize(m.name) === wanted,
  );
  return hits.length === 1 ? hits[0] : undefined;
}

/** Picture URL bound to one model, so a reused id never shows a cached one. */
export function pictureUrl(id: number, ref: string): string {
  return `/api/v1/printer-catalog/${id}/image?ref=${encodeURIComponent(ref)}`;
}

export function ModelPicture({
  id,
  modelRef,
  size,
}: {
  id: number | null | undefined;
  modelRef: string | null | undefined;
  size: number;
}) {
  const [broken, setBroken] = useState(false);
  if (!id || !modelRef || broken)
    return (
      <span
        className="model-picture empty"
        style={{ width: size, height: size }}
        aria-hidden="true"
      >
        <Printer size={Math.round(size * 0.45)} />
      </span>
    );
  return (
    <img
      className="model-picture"
      src={pictureUrl(id, modelRef)}
      width={size}
      height={size}
      alt=""
      loading="lazy"
      onError={() => setBroken(true)}
    />
  );
}

/** The libraries the models come from; older servers send no names. */
function sourceNames(sources: CatalogSource[]): string[] {
  const named = sources.flatMap((s) => (s.name ? [s.name] : []));
  return named.length > 0 ? named : [DEFAULT_SOURCE];
}

function Credit({ catalog }: { catalog: PrinterCatalog }) {
  const client = useQueryClient();
  const sync = useMutation({
    mutationFn: (): Promise<PrinterCatalog> =>
      api("printer-catalog/sync", "POST"),
    onSuccess: (data) => client.setQueryData(["printer-catalog"], data),
  });
  const lang = document.documentElement.lang || undefined;
  const synced = Math.max(0, ...catalog.sources.map((s) => s.synced ?? 0));
  const failed = catalog.sources.some((s) => s.status === "error");
  const names = sourceNames(catalog.sources);
  return (
    <div className="catalog-credit">
      <span>
        {catalog.models.length.toLocaleString(lang)} {t("printerCatalogCount")}{" "}
        · {t("printerCatalogSource")}:{" "}
        {names.map((name, i) => (
          <Fragment key={name}>
            {i > 0 && ", "}
            <a
              href={`https://github.com/${name}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              {name.split("/")[1] ?? name}
            </a>
          </Fragment>
        ))}{" "}
        (AGPL-3.0)
        {synced > 0 &&
          ` · ${t("catalogSynced")} ${new Date(synced * 1000).toLocaleDateString(lang)}`}
        {failed && ` · ${t("catalogFailed")}`}
      </span>
      <Button
        type="button"
        variant="ghost"
        disabled={sync.isPending}
        onClick={() => sync.mutate()}
      >
        {sync.isPending ? t("loading") : t("catalogRefresh")}
      </Button>
      {sync.error && <span role="alert">{sync.error.message}</span>}
    </div>
  );
}

function ModelGrid({
  models,
  onPick,
  connectableOnly,
}: {
  models: PrinterModel[];
  onPick: (model: PrinterModel) => void;
  connectableOnly: boolean;
}) {
  return (
    <ul className="tile-grid" aria-label={t("printerCatalogModels")}>
      {models.map((m) => (
        <li key={m.id}>
          <button
            type="button"
            className="tile"
            disabled={connectableOnly && !m.connectable}
            onClick={() => onPick(m)}
          >
            <ModelPicture
              id={m.picture ? m.id : null}
              modelRef={m.ref}
              size={112}
            />
            <strong>{m.full_name}</strong>
            <small className={m.connectable ? "live" : ""}>
              {m.connectable && <Radio size={14} aria-hidden="true" />}
              {t(m.connectable ? "printerCatalogLive" : "printerCatalogLater")}
            </small>
          </button>
        </li>
      ))}
    </ul>
  );
}

function MakerGrid({
  models,
  onChoose,
}: {
  models: PrinterModel[];
  onChoose: (maker: string) => void;
}) {
  return (
    <ul className="maker-grid" aria-label={t("printerCatalogMakers")}>
      {makers(models).map((m) => (
        <li key={m.name}>
          <button type="button" onClick={() => onChoose(m.name)}>
            <strong>{m.name}</strong>
            <small>
              {modelCount(m.count)}
              {m.connectable && ` · ${t("printerCatalogLive")}`}
            </small>
          </button>
        </li>
      ))}
    </ul>
  );
}

function SeriesGrid({
  series,
  onChoose,
}: {
  series: Series[];
  onChoose: (series: string) => void;
}) {
  return (
    <ul className="tile-grid" aria-label={t("printerCatalogSeries")}>
      {series.map((s) => (
        <li key={s.name}>
          <button
            type="button"
            className="tile"
            onClick={() => onChoose(s.name)}
          >
            <ModelPicture
              id={s.first.picture ? s.first.id : null}
              modelRef={s.first.ref}
              size={112}
            />
            <strong>
              {t("printerCatalogSeries")} {s.name}
            </strong>
            <small>{modelCount(s.count)}</small>
          </button>
        </li>
      ))}
    </ul>
  );
}

function Trail({
  maker,
  series,
  onMakers,
  onSeries,
}: {
  maker: string;
  series: string;
  onMakers: () => void;
  onSeries: () => void;
}) {
  return (
    <nav className="trail" aria-label={t("printerCatalogBack")}>
      <button type="button" onClick={onMakers}>
        {t("printerCatalogMakers")}
      </button>
      <ChevronRight size={16} aria-hidden="true" />
      {series ? (
        <>
          <button type="button" onClick={onSeries}>
            {maker}
          </button>
          <ChevronRight size={16} aria-hidden="true" />
          <span aria-current="page">
            {t("printerCatalogSeries")} {series}
          </span>
        </>
      ) : (
        <span aria-current="page">{maker}</span>
      )}
    </nav>
  );
}

function Browser({
  models,
  onPick,
  connectableOnly,
}: {
  models: PrinterModel[];
  onPick: (model: PrinterModel) => void;
  connectableOnly: boolean;
}) {
  const [maker, setMaker] = useState("");
  const [series, setSeries] = useState("");
  const step = useRef<HTMLHeadingElement>(null);
  const place = `${maker}\n${series}`;
  const last = useRef(place);
  // The clicked tile disappears with each step; keep focus in the picker.
  useEffect(() => {
    if (last.current !== place) step.current?.focus();
    last.current = place;
  }, [place]);
  const groups = maker ? seriesOf(models, maker) : [];
  // A single series needs no extra step.
  const several = groups.length > 1;
  const shown = several ? series : (groups[0]?.name ?? "");
  const where = !maker
    ? t("printerCatalogMakers")
    : shown
      ? `${maker} · ${t("printerCatalogSeries")} ${shown}`
      : maker;
  const heading = (
    <h3 ref={step} tabIndex={-1} className="sr-only">
      {where}
    </h3>
  );
  if (!maker)
    return (
      <>
        {heading}
        <MakerGrid models={models} onChoose={setMaker} />
      </>
    );
  const trail = (
    <Trail
      maker={maker}
      series={several ? series : ""}
      onMakers={() => {
        setMaker("");
        setSeries("");
      }}
      onSeries={() => setSeries("")}
    />
  );
  return (
    <>
      {heading}
      {trail}
      {shown ? (
        <ModelGrid
          models={models.filter(
            (m) => m.manufacturer === maker && m.series === shown,
          )}
          onPick={onPick}
          connectableOnly={connectableOnly}
        />
      ) : (
        <SeriesGrid series={groups} onChoose={setSeries} />
      )}
    </>
  );
}

export function PrinterPicker({
  onPick,
  onManual,
  connectableOnly = false,
}: {
  onPick: (model: PrinterModel) => void;
  onManual: () => void;
  /** Editing a connected printer: other vendors cannot take over its link. */
  connectableOnly?: boolean;
}) {
  const [q, setQ] = useState("");
  const catalog = useQuery({
    ...printerCatalogQuery,
    refetchInterval: (state) =>
      state.state.data?.enabled && !state.state.data.models.length
        ? EMPTY_POLL_MS
        : false,
  });
  const models = catalog.data?.models ?? [];
  const searching = q.trim().length >= MIN_QUERY;
  const found = searching ? matches(models, q) : [];
  const capped = found.length >= MAX_MATCHES;
  const status = !searching
    ? ""
    : !found.length
      ? t("none")
      : capped
        ? `${MAX_MATCHES}+ ${t("printerCatalogModelCount")}`
        : modelCount(found.length);
  return (
    <section
      className="panel catalog printer-catalog"
      aria-labelledby="printer-catalog-title"
    >
      <div className="catalog-head">
        <h2 id="printer-catalog-title">{t("printerCatalogTitle")}</h2>
        <button type="button" className="link" onClick={onManual}>
          {t("printerCatalogManual")}
        </button>
      </div>
      {catalog.isPending && <p>{t("loading")}</p>}
      {catalog.error && (
        <p role="alert">
          {t("failed")}{" "}
          <Button
            type="button"
            variant="ghost"
            onClick={() => catalog.refetch()}
          >
            {t("retry")}
          </Button>
        </p>
      )}
      {catalog.data && !models.length && <p>{t("printerCatalogEmpty")}</p>}
      {!!models.length && (
        <>
          <label className="search">
            <Search size={18} aria-hidden="true" />
            <input
              type="search"
              value={q}
              maxLength={100}
              aria-label={t("printerCatalogSearch")}
              placeholder={t("printerCatalogHint")}
              onChange={(e) => setQ(e.target.value)}
            />
          </label>
          <p
            aria-live="polite"
            className={searching && !found.length ? "" : "sr-only"}
          >
            {status}
          </p>
          {searching ? (
            <>
              <ModelGrid
                models={found}
                onPick={onPick}
                connectableOnly={connectableOnly}
              />
              {capped && <p>{t("catalogMore")}</p>}
            </>
          ) : (
            <Browser
              models={models}
              onPick={onPick}
              connectableOnly={connectableOnly}
            />
          )}
        </>
      )}
      {catalog.data && <Credit catalog={catalog.data} />}
    </section>
  );
}
