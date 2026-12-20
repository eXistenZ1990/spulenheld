import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { CORE_RADIUS, FULL_RADIUS, Filament, windingRadius } from "./Filament";

const winding = (container: HTMLElement) =>
  container.querySelector("[data-part=winding]")?.getAttribute("d") ?? "";

test("a full spool keeps the full winding and an empty one shows the core", () => {
  expect(windingRadius(1)).toBe(FULL_RADIUS);
  expect(windingRadius(0)).toBe(CORE_RADIUS);
});

test("the winding radius follows the filament volume, not the gauge", () => {
  const half = windingRadius(0.5);
  // Half the weight lies in the outer, wider turns, so the radius drops less than halfway.
  expect(half).toBeGreaterThan((FULL_RADIUS + CORE_RADIUS) / 2);
  expect(half).toBeLessThan(FULL_RADIUS);
  expect(windingRadius(0.25)).toBeLessThan(half);
});

test("levels outside 0 to 1 and invalid numbers are clamped", () => {
  expect(windingRadius(1.4)).toBe(FULL_RADIUS);
  expect(windingRadius(-0.2)).toBe(CORE_RADIUS);
  expect(windingRadius(Number.NaN)).toBe(FULL_RADIUS);
});

test("the drawn winding shrinks with the remaining weight", () => {
  const full = render(<Filament colors={["#ff0000"]} />).container;
  const low = render(<Filament colors={["#ff0000"]} level={0.1} />).container;
  expect(winding(full)).toContain("M61 26H142V144");
  expect(winding(low)).not.toBe(winding(full));
});

test("an empty spool draws no winding and no filament in the flange windows", () => {
  const { container } = render(<Filament colors={["#ff0000"]} level={0} />);
  expect(container.querySelector("[data-part=winding]")).toBeNull();
  expect(container.querySelector("[data-part=window-filament]")).toBeNull();
  expect(container.querySelector("[data-part=core]")).not.toBeNull();
});
