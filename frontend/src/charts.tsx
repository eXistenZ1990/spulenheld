import { useState, type PointerEvent } from "react";

/** Small dependency-free SVG charts: one value line and (stacked) bars. */
export type Series = { key: string; label: string; color: string };
export type Point = { label: string; values: Record<string, number> };

const W = 640;
const H = 220;
const PAD = { left: 70, right: 12, top: 14, bottom: 30 };
const PLOT_W = W - PAD.left - PAD.right;
const PLOT_H = H - PAD.top - PAD.bottom;
const GAP = 2;
const RADIUS = 4;
const MAX_TICKS = 6;

/** Rounds a maximum up to 1, 2 or 5 times a power of ten. */
export function niceMax(value: number): number {
  if (!(value > 0)) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 5, 10].find((s) => s * power >= value) ?? 10;
  return step * power;
}

/** Bar with rounded data end, anchored to the baseline. */
export function roundedBar(
  x: number,
  y: number,
  w: number,
  h: number,
  rounded = true,
): string {
  const r = rounded ? Math.min(RADIUS, w / 2, h) : 0;
  return (
    `M${x},${y + h}V${y + r}` +
    (r ? `Q${x},${y} ${x + r},${y}` : "") +
    `H${x + w - r}` +
    (r ? `Q${x + w},${y} ${x + w},${y + r}` : "") +
    `V${y + h}Z`
  );
}

/** Indices of the x labels to print, evenly spaced. */
export function tickIndices(count: number, max = MAX_TICKS): number[] {
  if (count <= max) return [...Array(count).keys()];
  const step = (count - 1) / (max - 1);
  return [...Array(max).keys()].map((i) => Math.round(i * step));
}

const scale = (value: number, top: number) =>
  PAD.top + PLOT_H - (PLOT_H * Math.max(0, value)) / top;

type Format = (v: number) => string;

function Axes({ top, format }: { top: number; format: Format }) {
  return (
    <g className="axis">
      {[0, top / 2, top].map((v) => (
        <g key={v}>
          <path d={`M${PAD.left} ${scale(v, top)}H${W - PAD.right}`} />
          <text x={PAD.left - 8} y={scale(v, top) + 4} textAnchor="end">
            {format(v)}
          </text>
        </g>
      ))}
    </g>
  );
}

function XLabels({
  labels,
  at,
}: {
  labels: string[];
  at: (i: number) => number;
}) {
  return (
    <g className="axis">
      {tickIndices(labels.length).map((i) => (
        <text key={i} x={at(i)} y={H - 8} textAnchor="middle">
          {labels[i]}
        </text>
      ))}
    </g>
  );
}

export function Legend({ series }: { series: Series[] }) {
  return (
    <ul className="legend">
      {series.map((s) => (
        <li key={s.key}>
          <i style={{ background: s.color }} aria-hidden />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

function useHover(count: number, band: boolean) {
  const [index, setIndex] = useState<number | null>(null);
  const move = (e: PointerEvent<SVGRectElement>) => {
    const svg = e.currentTarget.ownerSVGElement;
    if (!svg) return;
    const box = svg.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * W - PAD.left;
    const raw = band
      ? Math.floor((x / PLOT_W) * count)
      : Math.round((x / PLOT_W) * (count - 1));
    setIndex(Math.min(count - 1, Math.max(0, raw)));
  };
  return { index, move, leave: () => setIndex(null) };
}

function Overlay({ hover }: { hover: ReturnType<typeof useHover> }) {
  return (
    <rect
      x={PAD.left}
      y={PAD.top}
      width={PLOT_W}
      height={PLOT_H}
      fill="transparent"
      onPointerMove={hover.move}
      onPointerLeave={hover.leave}
    />
  );
}

function Tip({
  x,
  point,
  series,
  format,
}: {
  x: number;
  point: Point;
  series: Series[];
  format: Format;
}) {
  const left = (100 * x) / W;
  return (
    <div
      className="tip"
      role="status"
      style={{
        left: left + "%",
        transform: `translateX(${left > 60 ? "-100%" : "0"})`,
      }}
    >
      <b>{point.label}</b>
      {series.map((s) => (
        <span key={s.key}>
          <i style={{ background: s.color }} aria-hidden />
          {s.label} {format(point.values[s.key] ?? 0)}
        </span>
      ))}
    </div>
  );
}

export function LineChart({
  points,
  series,
  format,
  title,
}: {
  points: Point[];
  series: Series;
  format: Format;
  title: string;
}) {
  const hover = useHover(points.length, false);
  const top = niceMax(Math.max(...points.map((p) => p.values[series.key])));
  const at = (i: number) =>
    PAD.left +
    (points.length > 1 ? (PLOT_W * i) / (points.length - 1) : PLOT_W / 2);
  const coords = points.map((p, i) => [
    at(i),
    scale(p.values[series.key], top),
  ]);
  const line = coords
    .map(([cx, cy], i) => (i ? "L" : "M") + cx + " " + cy)
    .join("");
  const base = PAD.top + PLOT_H;
  const first = coords[0]?.[0] ?? PAD.left;
  const last = coords.at(-1)?.[0] ?? PAD.left;
  const active = hover.index;
  return (
    <div className="plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        <Axes top={top} format={format} />
        <path
          d={`${line}L${last} ${base}L${first} ${base}Z`}
          fill={series.color}
          opacity={0.12}
        />
        <path d={line} fill="none" stroke={series.color} strokeWidth={2} />
        {active !== null && (
          <>
            <path
              className="crosshair"
              d={`M${at(active)} ${PAD.top}V${base}`}
            />
            <circle
              cx={coords[active][0]}
              cy={coords[active][1]}
              r={5}
              fill={series.color}
              stroke="var(--panel)"
              strokeWidth={2}
            />
          </>
        )}
        <XLabels labels={points.map((p) => p.label)} at={at} />
        <Overlay hover={hover} />
      </svg>
      {active !== null && (
        <Tip
          x={at(active)}
          point={points[active]}
          series={[series]}
          format={format}
        />
      )}
    </div>
  );
}

type Bar = { key: string; color: string; d: string };

function grouped(
  p: Point,
  series: Series[],
  x: number,
  width: number,
  top: number,
): Bar[] {
  const base = PAD.top + PLOT_H;
  const w = (width - GAP * (series.length - 1)) / series.length;
  return series.map((s, k) => {
    const v = Math.max(0, p.values[s.key] ?? 0);
    const left = x - width / 2 + k * (w + GAP);
    const d = v ? roundedBar(left, scale(v, top), w, base - scale(v, top)) : "";
    return { key: s.key, color: s.color, d };
  });
}

function stack(
  p: Point,
  series: Series[],
  x: number,
  width: number,
  top: number,
): Bar[] {
  let floor = 0;
  const last = series.reduce(
    (found, s, k) => ((p.values[s.key] ?? 0) > 0 ? k : found),
    -1,
  );
  return series.map((s, k) => {
    const v = Math.max(0, p.values[s.key] ?? 0);
    const bottom = scale(floor, top) - (floor ? GAP : 0);
    floor += v;
    const h = bottom - scale(floor, top);
    const d =
      v && h > 0
        ? roundedBar(x - width / 2, bottom - h, width, h, k === last)
        : "";
    return { key: s.key, color: s.color, d };
  });
}

export function BarChart({
  points,
  series,
  stacked,
  format,
  title,
}: {
  points: Point[];
  series: Series[];
  stacked: boolean;
  format: Format;
  title: string;
}) {
  const hover = useHover(points.length, true);
  const heights = points.map((p) =>
    stacked
      ? series.reduce((sum, s) => sum + Math.max(0, p.values[s.key] ?? 0), 0)
      : Math.max(...series.map((s) => p.values[s.key] ?? 0)),
  );
  const top = niceMax(Math.max(0, ...heights));
  const band = PLOT_W / Math.max(1, points.length);
  const width = Math.max(2, Math.min(band * 0.72, stacked ? 30 : 44));
  const at = (i: number) => PAD.left + band * i + band / 2;
  const active = hover.index;
  return (
    <div className="plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        <Axes top={top} format={format} />
        {active !== null && (
          <rect
            className="highlight"
            x={at(active) - band / 2}
            y={PAD.top}
            width={band}
            height={PLOT_H}
          />
        )}
        {points.map((p, i) =>
          (stacked ? stack : grouped)(p, series, at(i), width, top).map(
            (b) => b.d && <path key={i + b.key} d={b.d} fill={b.color} />,
          ),
        )}
        <XLabels labels={points.map((p) => p.label)} at={at} />
        <Overlay hover={hover} />
      </svg>
      {active !== null && (
        <Tip
          x={at(active)}
          point={points[active]}
          series={series}
          format={format}
        />
      )}
    </div>
  );
}
