import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import {
  BarChart,
  LineChart,
  niceMax,
  roundedBar,
  tickIndices,
} from "./charts";

afterEach(cleanup);

const euro = (v: number) => v.toFixed(2) + " €";

it("rounds the axis maximum to 1, 2 or 5 steps", () => {
  expect(niceMax(0)).toBe(1);
  expect(niceMax(3.2)).toBe(5);
  expect(niceMax(17)).toBe(20);
  expect(niceMax(100)).toBe(100);
  expect(niceMax(101)).toBe(200);
});

it("draws bars with a rounded data end only when asked", () => {
  expect(roundedBar(0, 10, 20, 30)).toBe(
    "M0,40V14Q0,10 4,10H16Q20,10 20,14V40Z",
  );
  expect(roundedBar(0, 10, 20, 30, false)).toBe("M0,40V10H20V40Z");
});

it("spreads at most six x labels evenly", () => {
  expect(tickIndices(3)).toEqual([0, 1, 2]);
  expect(tickIndices(30)).toEqual([0, 6, 12, 17, 23, 29]);
});

it("shows a tooltip for the hovered bar", () => {
  render(
    <BarChart
      title="Kosten"
      stacked
      format={euro}
      series={[
        { key: "cost", label: "Filament", color: "red" },
        { key: "energy", label: "Strom", color: "blue" },
      ]}
      points={[
        { label: "01.12.", values: { cost: 2, energy: 0.5 } },
        { label: "02.12.", values: { cost: 0, energy: 0 } },
      ]}
    />,
  );
  const svg = screen.getByRole("img", { name: "Kosten" });
  svg.getBoundingClientRect = () => ({ left: 0, width: 640 }) as DOMRect;
  fireEvent.pointerMove(svg.querySelector("rect:last-of-type")!, {
    clientX: 100,
  });
  const tip = screen.getByRole("status");
  expect(tip.textContent).toContain("01.12.");
  expect(tip.textContent).toContain("Filament 2.00 €");
  expect(tip.textContent).toContain("Strom 0.50 €");
});

it("draws one line with a crosshair on hover", () => {
  render(
    <LineChart
      title="Wert"
      format={euro}
      series={{ key: "value", label: "Lagerwert", color: "teal" }}
      points={[
        { label: "a", values: { value: 10 } },
        { label: "b", values: { value: 12 } },
      ]}
    />,
  );
  const svg = screen.getByRole("img", { name: "Wert" });
  svg.getBoundingClientRect = () => ({ left: 0, width: 640 }) as DOMRect;
  fireEvent.pointerMove(svg.querySelector("rect:last-of-type")!, {
    clientX: 630,
  });
  expect(screen.getByRole("status").textContent).toContain("Lagerwert 12.00 €");
  fireEvent.pointerLeave(svg.querySelector("rect:last-of-type")!);
  expect(screen.queryByRole("status")).toBeNull();
});
