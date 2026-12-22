import { inStock, type Inventory } from "./data";

export type Limits = { reserve_pct: number; reserve_grams: number };
export function required(used: number, limits: Limits) {
  return (
    Math.round(
      Math.max(
        used * (1 + limits.reserve_pct / 100),
        used + limits.reserve_grams,
      ) * 100,
    ) / 100
  );
}
export type Demand = {
  id: number;
  material: string;
  color: string;
  used: number;
};
export type Plate = { index: number; items: Demand[] };
export type Bay = {
  name: string;
  spool: number | null;
  occupied: boolean;
  active: boolean;
};
export type Machine = {
  id: number;
  name: string;
  status: string;
  bays: Bay[];
  elsewhere: number[];
};

function rgb(value: string) {
  return (
    value
      .trim()
      .match(/^#?([0-9a-f]{6})(?:[0-9a-f]{2})?$/i)?.[1]
      ?.toUpperCase() ?? ""
  );
}
export function parsePlates(xml: string): Plate[] {
  if (/<!DOCTYPE/i.test(xml)) throw Error();
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  if (
    doc.documentElement.tagName !== "config" ||
    doc.querySelector("parsererror")
  )
    throw Error();
  const plates: Plate[] = [];
  for (const node of doc.querySelectorAll("config > plate")) {
    const index = Number(
      node.querySelector('metadata[key="index"]')?.getAttribute("value") ??
        plates.length + 1,
    );
    const items: Demand[] = [];
    for (const f of node.querySelectorAll("filament")) {
      const raw = f.getAttribute("used_g")?.trim() ?? "";
      if (!/^\d+(?:\.\d+)?$/.test(raw) || Number(raw) > 1e6) throw Error();
      if (!Number(raw)) continue;
      const id = Number(f.getAttribute("id"));
      const material = f.getAttribute("type")?.trim() ?? "";
      const color = rgb(f.getAttribute("color") ?? "");
      if (
        !Number.isSafeInteger(id) ||
        id < 1 ||
        items.some((i) => i.id === id) ||
        !material ||
        !color ||
        items.length >= 32
      )
        throw Error();
      items.push({
        id,
        material,
        color,
        used: Math.max(0.01, Math.round(Number(raw) * 100) / 100),
      });
    }
    if (!items.length) continue;
    if (
      !Number.isSafeInteger(index) ||
      index < 1 ||
      plates.some((p) => p.index === index) ||
      plates.length >= 256
    )
      throw Error();
    plates.push({ index, items });
  }
  if (!plates.length) throw Error();
  return plates;
}

export async function readPlates(file: File) {
  const { ZipReader, BlobReader } =
    await import("@zip.js/zip.js/lib/zip-native.js");
  const reader = new ZipReader(new BlobReader(file), { useWebWorkers: false });
  const max = 5 * 1024 * 1024;
  let result: Plate[] | undefined;
  try {
    let count = 0;
    for await (const entry of reader.getEntriesGenerator()) {
      if (++count > 10000) throw Error();
      if (entry.filename !== "Metadata/slice_info.config") continue;
      if (
        result ||
        entry.directory ||
        entry.encrypted ||
        entry.uncompressedSize > max ||
        entry.compressedSize > max + 65536
      )
        throw Error();
      const bytes = new Uint8Array(entry.uncompressedSize);
      let position = 0;
      await entry.getData(
        new WritableStream<Uint8Array>({
          write(chunk) {
            bytes.set(chunk, position);
            position += chunk.length;
          },
        }),
        { checkSignature: true },
      );
      if (position !== bytes.length) throw Error();
      result = parsePlates(
        new TextDecoder("utf-8", { fatal: true }).decode(bytes),
      );
    }
    if (!result) throw Error();
    return result;
  } finally {
    await reader.close();
  }
}

// Rectangular Hungarian assignment. Each demand also has an unmatched column.
// Optimize the whole plate so a small job cannot take the only large spool.
function assign(cost: number[][]) {
  const n = cost.length,
    m = cost[0].length;
  const u = Array(n + 1).fill(0),
    v = Array(m + 1).fill(0),
    owner = Array(m + 1).fill(0),
    prev = Array(m + 1).fill(0);
  for (let i = 1; i <= n; i++) {
    owner[0] = i;
    let j = 0;
    const min = Array(m + 1).fill(Infinity),
      seen = new Set<number>();
    do {
      seen.add(j);
      const row = owner[j];
      let next = 0,
        delta = Infinity;
      for (let k = 1; k <= m; k++) {
        if (seen.has(k)) continue;
        const reduced = cost[row - 1][k - 1] - u[row] - v[k];
        if (reduced < min[k]) {
          min[k] = reduced;
          prev[k] = j;
        }
        if (min[k] < delta) {
          delta = min[k];
          next = k;
        }
      }
      for (let k = 0; k <= m; k++) {
        if (seen.has(k)) {
          u[owner[k]] += delta;
          v[k] -= delta;
        } else min[k] -= delta;
      }
      j = next;
    } while (owner[j]);
    do {
      const k = prev[j];
      owner[j] = owner[k];
      j = k;
    } while (j);
  }
  const result: number[] = [];
  for (let k = 1; k <= m; k++) if (owner[k]) result[owner[k] - 1] = k - 1;
  return result;
}
function distance(a: string, b: string) {
  return Math.hypot(
    ...[0, 2, 4].map(
      (i) => parseInt(a.slice(i, i + 2), 16) - parseInt(b.slice(i, i + 2), 16),
    ),
  );
}
// Fillers change how a filament prints; finishes such as Basic, Matte or HF do not.
const FILLERS = new Set(["CF", "GF"]);

/**
 * Compare materials by family and filler only, so the inventory's "PLA Basic"
 * or "PLA+" matches a slicer's "PLA", while "PLA-CF" stays its own material.
 */
export function materialKey(material: string) {
  const [family = "", ...rest] = material
    .toUpperCase()
    .replace(/\+/g, " ")
    .split(/[^A-Z0-9]+/)
    .filter(Boolean);
  const fillers = rest.filter((word) => FILLERS.has(word)).sort();
  return [family, ...fillers].join("-");
}

export function suggest(
  items: Demand[],
  data: Inventory,
  limits: Limits,
  dry: number[],
  machine?: Machine,
) {
  const bays = machine?.bays ?? [];
  const blocked = new Set(machine?.elsewhere);
  const products = new Map(data.products.map((p) => [p.id, p]));
  const stock = data.spools.filter(inStock).flatMap((row) => {
    const product = products.get(row.product_id);
    if (
      !product ||
      Number(product.diameter) !== 1.75 ||
      blocked.has(Number(row.id))
    )
      return [];
    const colors = Array.isArray(product.colors)
      ? product.colors.map(rgb).filter(Boolean)
      : [];
    const loaded = bays.find((b) => b.spool === row.id);
    return [
      {
        row,
        product,
        colors,
        loaded,
        warning: dry.includes(Number(row.id)),
        left: Number(row.remaining),
      },
    ];
  });
  const needs = items.map((item) => required(item.used, limits));
  const differences = items.map((item) =>
    stock.map((s) =>
      materialKey(String(s.product.material)) === materialKey(item.material)
        ? Math.min(...s.colors.map((c) => distance(c, item.color)))
        : Infinity,
    ),
  );
  // Prefer coverage, then exact RGB, then shade, drying status, loaded bays and smaller remainders.
  const choices = assign(
    items.map((_, i) =>
      stock
        .map((s, j) => {
          const d = differences[i][j];
          if (d > 45 || s.left < needs[i]) return 2e9;
          return (
            (d ? 1e6 : 0) +
            d * 100 +
            (s.warning ? 20 : 0) +
            (s.loaded ? 0 : 10) +
            s.left / (1 + s.left)
          );
        })
        .concat(items.map(() => 1e9)),
    ),
  );
  const picks = choices.map(
    (j) => stock[j] as (typeof stock)[number] | undefined,
  );
  const free = bays
    .filter((b) => !b.active && !picks.some((s) => s?.loaded === b))
    .sort((a, b) => Number(a.occupied) - Number(b.occupied));
  return items.map((item, i) => {
    const pick = picks[i];
    const best = Math.max(
      0,
      ...stock.map((s, j) => (differences[i][j] <= 45 ? s.left : 0)),
    );
    return {
      item,
      needed: needs[i],
      pick,
      approx: !!pick && differences[i][choices[i]] > 0,
      bay: pick && (pick.loaded ?? free.shift()),
      short: best && Math.max(0, needs[i] - best),
    };
  });
}
