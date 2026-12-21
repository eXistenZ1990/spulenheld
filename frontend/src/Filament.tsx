import { useId } from "react";

// Winding radii in the 200 x 170 drawing space: the full spool reaches just
// inside the flange rim, the empty one shows the bare core.
export const FULL_RADIUS = 59;
export const CORE_RADIUS = 30;
// Depth of the rounded back of the winding relative to its radius.
const PERSPECTIVE = 34 / 59;
// The flange windows show filament between these radii of the face.
const WINDOW_INNER = 45;
const WINDOW_OUTER = 54.5;
const WINDOW_CIRCUMFERENCE = 320.44;

/**
 * Radius of the remaining winding for a fill level from 0 to 1. The filament
 * volume is proportional to the ring area, so the radius follows its square
 * root: half the weight still covers the outer, wider turns.
 */
export function windingRadius(level: number): number {
  const fill = Number.isFinite(level) ? Math.min(1, Math.max(0, level)) : 1;
  const core = CORE_RADIUS * CORE_RADIUS;
  return Math.sqrt(core + fill * (FULL_RADIUS * FULL_RADIUS - core));
}

const round = (value: number) => Math.round(value * 100) / 100;

// The cylinder between the flanges, seen from the back flange's inner face.
function cylinder(radius: number): string {
  const top = round(85 - radius),
    bottom = round(85 + radius),
    depth = round(radius * PERSPECTIVE);
  return `M61 ${top}H142V${bottom}H61A${depth} ${round(radius)} 0 0 1 61 ${top}`;
}

type FilamentProps = {
  colors: string[];
  /** Remaining share of the filament, 0 to 1; a full spool when unknown. */
  level?: number;
};

// Local SVG paint servers keep multicolor windings independent across cards.
export function Filament({ colors, level = 1 }: FilamentProps) {
  const id = useId();
  const paint = (name: string) => "url(#" + id + name + ")";
  const shades = colors.length ? colors : ["#929395"];
  const radius = windingRadius(level);
  const wound = radius - CORE_RADIUS > 0.25;
  const seen = Math.min(radius, WINDOW_OUTER) - WINDOW_INNER;
  return (
    <svg className="filament" viewBox="0 0 200 170" aria-hidden="true">
      <defs>
        <linearGradient id={id + "thread"}>
          {shades.map((color, i) => (
            <stop
              key={i}
              offset={i / Math.max(1, shades.length - 1)}
              stopColor={color}
            />
          ))}
        </linearGradient>
        <linearGradient id={id + "light"} x2="0" y2="1">
          <stop stopOpacity=".33" />
          <stop offset=".18" stopColor="white" stopOpacity=".05" />
          <stop offset=".3" stopColor="white" stopOpacity=".45" />
          <stop offset=".48" stopOpacity="0" />
          <stop offset=".83" stopOpacity=".27" />
          <stop offset="1" stopOpacity=".7" />
        </linearGradient>
        <linearGradient id={id + "rim"} x2=".35" y2="1">
          <stop stopColor="#74767a" />
          <stop offset=".2" stopColor="#37383c" />
          <stop offset=".7" stopColor="#18191c" />
          <stop offset="1" stopColor="#424346" />
        </linearGradient>
        <pattern
          id={id + "lines"}
          width="2.4"
          height="120"
          patternUnits="userSpaceOnUse"
        >
          <path d="M1 0 V120" stroke="#000" opacity=".23" strokeWidth=".85" />
          <path d="M2 0 V120" stroke="white" opacity=".18" strokeWidth=".55" />
        </pattern>
      </defs>
      <g transform="rotate(22 100 85)">
        <ellipse
          cx="57"
          cy="85"
          rx="39"
          ry="70"
          fill={paint("rim")}
          stroke="#16171a"
          strokeWidth="3"
        />
        <ellipse cx="61" cy="85" rx="37" ry="69" fill="#222326" />
        <g data-part="core">
          <path d={cylinder(CORE_RADIUS)} fill="#2e2f33" />
          <path d={cylinder(CORE_RADIUS)} fill={paint("light")} />
        </g>
        {wound && (
          <g>
            <path
              data-part="winding"
              d={cylinder(radius)}
              fill={paint("thread")}
            />
            <path d={cylinder(radius)} fill={paint("lines")} />
            <path d={cylinder(radius)} fill={paint("light")} />
          </g>
        )}
        <ellipse
          cx="137"
          cy="85"
          rx="40"
          ry="70"
          fill={paint("rim")}
          stroke="#151518"
          strokeWidth="2"
        />
        <g transform="translate(143 85) scale(.56 1)">
          <circle
            r="69"
            fill={paint("rim")}
            stroke="#75767c"
            strokeWidth="1.5"
          />
          <circle r="63" stroke="#111215" fill="none" strokeWidth="2" />
          <g className="reel-windows">
            <circle
              r="51"
              stroke="#111215"
              fill="none"
              strokeWidth="13"
              strokeDasharray="49 31.11"
            />
            {seen > 0.25 && (
              <circle
                data-part="window-filament"
                r={round(WINDOW_INNER + seen / 2)}
                stroke={shades[0]}
                fill="none"
                strokeWidth={round(seen)}
                pathLength={WINDOW_CIRCUMFERENCE}
                strokeDasharray="46 34.11"
                strokeDashoffset="-1"
              />
            )}
          </g>
          <circle r="32" fill="#242529" stroke="#55565a" strokeWidth="2" />
          <circle r="21" fill="#090a0d" stroke="#616267" strokeWidth="2" />
          <path d="M-9 -18Q15 0 -9 18A20 20 0 0 0 -9 -18" fill="#3c3d41" />
        </g>
      </g>
    </svg>
  );
}

export function Gauge({
  percent,
  colors,
}: {
  percent: number;
  colors: string[];
}) {
  const fill =
    colors.length > 1
      ? "linear-gradient(90deg," + colors.join(",") + ")"
      : colors[0] || "var(--orange)";
  return (
    <span className="weight-track" aria-hidden="true">
      <i
        style={{
          width: Math.max(0, Math.min(100, percent)) + "%",
          background: fill,
        }}
      />
    </span>
  );
}
