import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { englishColors } from "./catalogLabels";
import { api, t } from "./data";
import { Button } from "./ui/button";

export type CatalogEntry = {
  id: number;
  ref: string;
  manufacturer: string;
  name: string;
  material: string;
  weight: number;
  spool_weight: number | null;
  diameter: number;
  colors: string[];
  finish: string;
  // Only set when listing the colors of one product line.
  line?: string;
  color?: string;
};
export type CatalogLine = { material: string; line: string; count: number };
export type CatalogPick = {
  product_id: number;
  initial: number;
  tare: number;
  price: number | null;
};
/** Search and material of a list the catalog is shown along with. */
export type CatalogFilter = { q: string; material: string };
type CatalogInfo = {
  enabled: boolean;
  count: number;
  manufacturers: { name: string; count: number }[];
  sources: CatalogSource[];
};
/** `name` is the feed's host; admins also get `url` and `message`. */
type CatalogSource = {
  name?: string;
  synced: number | null;
  status: string;
  url?: string;
  message?: string;
};

export const MIN_QUERY = 2;
const LIMIT = 40;
// The longest search the server accepts.
const MAX_QUERY = 100;
// A product line lists every color, size and refill; the server allows 500.
const COLOR_LIMIT = 500;
const DEBOUNCE_MS = 250;
// While the first download runs the catalog is empty; check again shortly.
const EMPTY_POLL_MS = 15000;
// Project names and pages of the default feeds, keyed by feed host.
const KNOWN_SOURCES: Record<string, [string, string]> = {
  "api.openfilamentdatabase.org": [
    "Open Filament Database",
    "https://openfilamentdatabase.org",
  ],
  "donkie.github.io": ["SpoolmanDB", "https://github.com/Donkie/SpoolmanDB"],
};
// The message a feed that shrank sharply fails with; a forced sync accepts it.
const SHRANK = "feed shrank";

export function catalogPath(
  q: string,
  manufacturer: string,
  material = "",
): string {
  const params = new URLSearchParams({ limit: String(LIMIT) });
  if (q.trim()) params.set("q", englishColors(q).slice(0, MAX_QUERY));
  if (manufacturer) params.set("manufacturer", manufacturer);
  if (material) params.set("material", material);
  return "catalog?" + params.toString();
}

export function linesPath(manufacturer: string): string {
  return "catalog/lines?" + new URLSearchParams({ manufacturer }).toString();
}

export function colorsPath(
  manufacturer: string,
  material: string,
  line: string,
): string {
  const params = new URLSearchParams({
    limit: String(COLOR_LIMIT),
    manufacturer,
    material,
    line,
  });
  return "catalog?" + params.toString();
}

// Select values must be strings; JSON keeps material and line apart safely.
function lineKey(l: Pick<CatalogLine, "material" | "line">): string {
  return JSON.stringify([l.material, l.line]);
}

function parseLineKey(key: string): { material: string; line: string } | null {
  if (!key) return null;
  const [material, line] = JSON.parse(key) as [string, string];
  return { material, line };
}

function byMaterial(lines: CatalogLine[]): [string, CatalogLine[]][] {
  const groups = new Map<string, CatalogLine[]>();
  const sorted = [...lines].sort((a, b) =>
    a.material.localeCompare(b.material),
  );
  for (const l of sorted)
    groups.set(l.material, [...(groups.get(l.material) ?? []), l]);
  return [...groups.entries()];
}

export function weight(grams: number): string {
  const lang = document.documentElement.lang || "de";
  return grams >= 1000
    ? (grams / 1000).toLocaleString(lang) + " kg"
    : grams.toLocaleString(lang) + " g";
}

function swatch(colors: string[]): string {
  return colors.length > 1
    ? `linear-gradient(90deg, ${colors.join(", ")})`
    : colors[0];
}

function useDebounced(value: string, delay: number): string {
  const [settled, settle] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => settle(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return settled;
}

/** Name and page of each feed the server names, in its order. */
function sourceLinks(sources: CatalogSource[]): [string, string][] {
  return sources.flatMap((s) =>
    s.name ? [KNOWN_SOURCES[s.name] ?? [s.name, `https://${s.name}`]] : [],
  );
}

function Credit({ info, admin }: { info: CatalogInfo; admin: boolean }) {
  const client = useQueryClient();
  const sync = useMutation({
    mutationFn: (force: boolean) =>
      api(force ? "catalog/sync?force=true" : "catalog/sync", "POST"),
    onSuccess: async (data) => {
      client.setQueryData(["catalog-info"], data);
      await client.invalidateQueries({ queryKey: ["catalog"] });
    },
  });
  const synced = Math.max(0, ...info.sources.map((s) => s.synced ?? 0));
  const failures = info.sources.filter((s) => s.status === "error");
  // Only admins get the messages; they may also accept a shrunk feed.
  const reasons = failures.flatMap((s) =>
    s.message ? [`${s.name ?? s.url ?? ""}: ${s.message}`] : [],
  );
  const shrank = failures.some((s) => s.message?.startsWith(SHRANK));
  const links = sourceLinks(info.sources);
  const lang = document.documentElement.lang || "de";
  return (
    <div className="catalog-credit">
      <span>
        {info.count.toLocaleString(lang)} {t("catalogEntries")}
        {links.length > 0 && ` · ${t("catalogSource")}: `}
        {links.map(([name, url], i) => (
          <span key={url}>
            {i > 0 && ", "}
            <a href={url} target="_blank" rel="noopener noreferrer">
              {name}
            </a>
          </span>
        ))}
        {synced > 0 &&
          ` · ${t("catalogSynced")} ${new Date(synced * 1000).toLocaleDateString(lang)}`}
        {failures.length > 0 && ` · ${t("catalogFailed")}`}
        {reasons.length > 0 && ` (${reasons.join("; ")})`}
      </span>
      {admin && (
        <Button
          type="button"
          variant="ghost"
          disabled={sync.isPending}
          onClick={() => sync.mutate(false)}
        >
          {sync.isPending ? t("loading") : t("catalogRefresh")}
        </Button>
      )}
      {admin && shrank && (
        <Button
          type="button"
          variant="ghost"
          disabled={sync.isPending}
          onClick={() => sync.mutate(true)}
        >
          {t("catalogForce")}
        </Button>
      )}
      {sync.error && <span role="alert">{sync.error.message}</span>}
    </div>
  );
}

function Results({
  entries,
  busy,
  onChoose,
}: {
  entries: CatalogEntry[];
  busy: boolean;
  onChoose: (entry: CatalogEntry) => void;
}) {
  if (!entries.length) return null;
  return (
    <>
      <ul className="catalog-results" aria-label={t("catalogResults")}>
        {entries.map((e) => (
          <li key={e.ref}>
            <button type="button" disabled={busy} onClick={() => onChoose(e)}>
              <span
                className="catalog-swatch"
                style={{ background: swatch(e.colors) }}
                aria-hidden="true"
              />
              <span>
                <strong>{e.manufacturer}</strong> {e.name}
                <small>
                  {[e.material, e.finish, weight(e.weight), e.diameter + " mm"]
                    .filter(Boolean)
                    .join(" · ")}
                  <span className="sr-only">
                    {" "}
                    · {t("color")} {e.colors.join(", ")}
                  </span>
                </small>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {entries.length >= LIMIT && <p>{t("catalogMore")}</p>}
    </>
  );
}

function Colors({
  entries,
  busy,
  onChoose,
}: {
  entries: CatalogEntry[];
  busy: boolean;
  onChoose: (entry: CatalogEntry) => void;
}) {
  if (!entries.length) return null;
  return (
    <>
      <ul className="catalog-colors" aria-label={t("catalogColors")}>
        {entries.map((e) => (
          <li key={e.ref}>
            <button type="button" disabled={busy} onClick={() => onChoose(e)}>
              <span
                className="catalog-swatch"
                style={{ background: swatch(e.colors) }}
                aria-hidden="true"
              />
              <span>
                <strong>{e.color || e.name}</strong>
                <small>
                  {[weight(e.weight), e.diameter + " mm", e.finish]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {entries.length >= COLOR_LIMIT && <p>{t("catalogMore")}</p>}
    </>
  );
}

function Status({
  active,
  pending,
  count,
  limit,
  label,
}: {
  active: boolean;
  pending: boolean;
  count: number | undefined;
  limit: number;
  label: string;
}) {
  // Announced politely so screen readers learn about new results.
  const message = !active
    ? ""
    : pending
      ? t("loading")
      : count === 0
        ? t("none")
        : count !== undefined
          ? `${count}${count >= limit ? "+" : ""} ${label}`
          : "";
  return (
    <p aria-live="polite" className={count === 0 ? "" : "sr-only"}>
      {message}
    </p>
  );
}

export function useCatalogInfo() {
  return useQuery<CatalogInfo>({
    queryKey: ["catalog-info"],
    queryFn: ({ signal }) => api("catalog/info", "GET", undefined, signal),
    refetchInterval: (state) =>
      state.state.data?.enabled && state.state.data.count === 0
        ? EMPTY_POLL_MS
        : false,
  });
}

/** Whether the catalog is turned on and has completed its first download. */
export function catalogReady(info: CatalogInfo | undefined): boolean {
  return !!info?.enabled && info.count > 0;
}

type BrowserProps = {
  onPick: (pick: CatalogPick) => void;
  onPending?: (pending: boolean) => void;
  productId?: number | null;
  initialMaker?: string;
  /** Replaces the own search field with the search of the list above. */
  filter?: CatalogFilter;
};

/** The catalog panel of the form for a new spool. */
export function CatalogPicker(props: Omit<BrowserProps, "filter">) {
  const info = useCatalogInfo();
  if (info.data && !info.data.enabled) return null;
  return (
    <section className="panel catalog" aria-labelledby="catalog-title">
      <div className="catalog-head">
        <h2 id="catalog-title">{t("catalogTitle")}</h2>
        <Link to="/products/new">{t("catalogManual")}</Link>
      </div>
      <CatalogBrowser {...props} />
    </section>
  );
}

export function CatalogBrowser({
  onPick,
  onPending,
  productId,
  initialMaker = "",
  filter,
}: BrowserProps) {
  const client = useQueryClient();
  const [typed, setTyped] = useState("");
  const [selected, setSelected] = useState(initialMaker);
  const [line, setLine] = useState("");
  const [picked, setPicked] = useState<{
    entry: CatalogEntry;
    product: number;
  } | null>(null);
  const query = useDebounced(filter ? filter.q : typed, DEBOUNCE_MS).trim();
  const info = useCatalogInfo();
  const session = useQuery<{ user?: { role?: string } }>({
    queryKey: ["session"],
    queryFn: () => api("session"),
  });
  const ready = catalogReady(info.data);
  const searching = ready && query.length >= MIN_QUERY;
  // A link or a refresh may name a manufacturer the catalog does not list.
  const listed = info.data?.manufacturers.some((m) => m.name === selected);
  const maker = listed ? selected : "";
  // A search from outside covers all manufacturers, so the choices step aside.
  const scope = filter ? "" : maker;
  const material = filter?.material ?? "";
  const choosing = ready && !(filter && searching);
  // Keys start with "catalog" so a sync or a failed pick refreshes them all.
  const lines = useQuery<CatalogLine[]>({
    queryKey: ["catalog", "lines", maker],
    queryFn: ({ signal }) => api(linesPath(maker), "GET", undefined, signal),
    enabled: ready && !!maker,
  });
  // A refresh may drop the chosen type; then the user chooses again.
  const types = lines.data?.filter((l) => !material || l.material === material);
  const offered = types?.some((l) => lineKey(l) === line) ?? false;
  const chosen = offered ? parseLineKey(line) : null;
  const browsing = ready && !!maker && !!chosen && !searching;
  const results = useQuery<CatalogEntry[]>({
    queryKey: ["catalog", "search", query, scope, material],
    queryFn: ({ signal }) =>
      api(catalogPath(query, scope, material), "GET", undefined, signal),
    enabled: searching,
  });
  const shades = useQuery<CatalogEntry[]>({
    queryKey: ["catalog", "colors", maker, chosen?.material, chosen?.line],
    queryFn: ({ signal }) =>
      api(
        colorsPath(maker, chosen?.material ?? "", chosen?.line ?? ""),
        "GET",
        undefined,
        signal,
      ),
    enabled: browsing,
  });
  const shown = searching ? results : shades;
  const choose = useMutation({
    mutationFn: (entry: CatalogEntry): Promise<CatalogPick> =>
      api("catalog/use", "POST", { ref: entry.ref }),
    onMutate: () => onPending?.(true),
    onSuccess: async (pick, entry) => {
      await client.invalidateQueries({ queryKey: ["inventory"] });
      setPicked({ entry, product: pick.product_id });
      onPick(pick);
    },
    onError: () => client.invalidateQueries({ queryKey: ["catalog"] }),
    onSettled: () => onPending?.(false),
  });
  const empty = info.data?.count === 0;
  // Only confirm while the form still holds the picked filament.
  const confirmed = picked && picked.product === productId ? picked : null;
  return (
    <>
      {info.error && (
        <p role="alert">
          {t("failed")}{" "}
          <Button type="button" variant="ghost" onClick={() => info.refetch()}>
            {t("retry")}
          </Button>
        </p>
      )}
      {info.isPending && <p>{t("loading")}</p>}
      {empty && <p>{t("catalogEmpty")}</p>}
      {choosing && (
        <>
          {!filter && <p className="catalog-steps">{t("catalogSteps")}</p>}
          <div className="pair">
            <label>
              {t("catalogMaker")}
              <select
                value={maker}
                onChange={(e) => {
                  setSelected(e.target.value);
                  setLine("");
                }}
              >
                <option value="">
                  {t(filter ? "catalogChooseMaker" : "catalogAllMakers")}
                </option>
                {info.data?.manufacturers.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name} ({m.count})
                  </option>
                ))}
              </select>
            </label>
            {maker && (
              <label>
                {t("catalogLine")}
                <select
                  value={chosen ? line : ""}
                  disabled={lines.isPending}
                  onChange={(e) => {
                    setLine(e.target.value);
                    // Show the colors even if a search was typed before.
                    setTyped("");
                  }}
                >
                  <option value="">
                    {lines.isPending ? t("loading") : t("catalogChooseLine")}
                  </option>
                  {byMaterial(types ?? []).map(([material, items]) => (
                    <optgroup key={material} label={material}>
                      {items.map((l) => (
                        <option key={lineKey(l)} value={lineKey(l)}>
                          {l.line} ({l.count})
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
            )}
          </div>
          {lines.error && <p role="alert">{t("failed")}</p>}
          {types?.length === 0 && <p>{t("none")}</p>}
          {!filter && (
            <label>
              {t("catalogSearch")}
              <input
                type="search"
                value={typed}
                maxLength={MAX_QUERY}
                placeholder={t("catalogHint")}
                onChange={(e) => setTyped(e.target.value)}
              />
            </label>
          )}
        </>
      )}
      <Status
        active={searching || browsing}
        pending={shown.isFetching}
        count={shown.data?.length}
        limit={searching ? LIMIT : COLOR_LIMIT}
        label={searching ? t("catalogResults") : t("catalogColors")}
      />
      {(searching || browsing) && shown.error && (
        <p role="alert">{t("failed")}</p>
      )}
      {searching && results.data && (
        <Results
          entries={results.data}
          busy={choose.isPending}
          onChoose={(entry) => choose.mutate(entry)}
        />
      )}
      {browsing && shades.data && (
        <Colors
          entries={shades.data}
          busy={choose.isPending}
          onChoose={(entry) => choose.mutate(entry)}
        />
      )}
      {choose.error && <p role="alert">{choose.error.message}</p>}
      {confirmed && (
        <p role="status">
          {t("catalogPicked")}: {confirmed.entry.manufacturer}{" "}
          {confirmed.entry.name} ({weight(confirmed.entry.weight)})
        </p>
      )}
      {info.data && (
        <Credit info={info.data} admin={session.data?.user?.role === "admin"} />
      )}
    </>
  );
}
