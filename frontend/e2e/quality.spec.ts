import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";

// Run on a fresh, disposable demo project only. It claims the first account.
test.skip(!process.env.QUALITY_PROJECT, "Requires an isolated Compose demo");
test.use({ locale: "de-DE", timezoneId: "Europe/Berlin" });

const shots = process.env.MANUAL_SCREENSHOTS ? "../docs/handbuch/" : "";
const api = "/api/v1/";
const simulator = (...args: string[]) =>
  execFileSync(
    "docker",
    [
      "compose",
      "-p",
      process.env.QUALITY_PROJECT!,
      "--profile",
      "demo",
      "exec",
      "-T",
      "simulator",
      ...args,
    ],
    { cwd: "..", stdio: "pipe" },
  );
const simulate = (...args: string[]) =>
  simulator("python", "/demo/demo.py", ...args);
// The simulator seeds the demo printer only into a database without accounts.
const seeded = () => {
  try {
    simulator("test", "-f", "/tmp/slots.json");
    return true;
  } catch {
    return false;
  }
};

type Job = { state: string; booking: string; grams: number };

async function post(page: Page, path: string, data: object) {
  const res = await page.request.post(api + path, { data });
  expect(res.ok(), path + " " + res.status()).toBe(true);
  return res.json();
}

async function latestJob(page: Page): Promise<Job | undefined> {
  return (await (await page.request.get(api + "jobs?limit=1")).json())[0];
}

async function seed(page: Page) {
  await expect.poll(seeded, { timeout: 60000 }).toBe(true);
  const session = await (await page.request.get(api + "session")).json();
  expect(session.setup, "the instance must be fresh").toBe(true);
  await post(page, "setup", { username: "handbuch", password: randomUUID() });
  const brand = await post(page, "brands", {
    name: "Evermint",
    tare: 210,
    website: "https://example.org/",
  });
  const root = await post(page, "locations", { name: "Werkstatt" });
  const shelf = await post(page, "locations", {
    name: "Regal A",
    parent_id: root.id,
    description: "Fach 1–3",
  });
  const box = await post(page, "locations", {
    name: "Trockenbox",
    parent_id: root.id,
    humidity_note: "Silica, 15 %",
  });
  const products = [
    ["PETG", "Basic", "Schwarz", "#1B1B1B", 2],
    ["PLA", "Matte", "Salbei", "#7A9E7E", 1],
    ["TPU", "95A", "Rot", "#C62828", 0],
  ] as const;
  for (const [material, name, color_name, color, minimum] of products) {
    const p = await post(page, "products", {
      brand_id: brand.id,
      material,
      name,
      color_name,
      colors: [color],
      minimum,
      price: 24.9,
      shop: "https://example.org/shop",
    });
    await post(page, "spools", {
      product_id: p.id,
      initial: 1000,
      tare: 210,
      remaining: material === "TPU" ? 80 : 640,
      location_id: material === "TPU" ? box.id : shelf.id,
      status: "active",
      opened: material === "PETG" ? "2026-09-01" : null,
    });
  }
  // The simulator may still be starting; its AMS only exists after a report.
  let slot: number | undefined;
  await expect
    .poll(
      async () => {
        const d = await (await page.request.get(api + "printers")).json();
        const [printer] = d.printers;
        const ams = printer?.units.find(
          (u: { kind: string }) => u.kind !== "external",
        );
        slot = ams?.slots[1]?.id;
        return slot === undefined ? "no AMS" : printer.status;
      },
      { timeout: 60000 },
    )
    .toBe("online");
  await post(page, "slots/" + slot + "/assign", { spool_id: 2 });
  await post(page, "channels", {
    kind: "ntfy",
    name: "Werkstatt-Handy",
    target: "https://ntfy.example.org/spulenheld",
    enabled: false,
  });
}

async function printJob(page: Page, grams: string, end: "finish" | "fail") {
  simulate("print", "2", grams);
  await expect.poll(async () => (await latestJob(page))?.state).toBe("running");
  simulate("print", "progress", "50");
  simulate("print", end);
  await expect
    .poll(async () => (await latestJob(page))?.booking, { timeout: 20000 })
    .toBe("booked");
  return (await latestJob(page))!;
}

const pages = [
  ["dashboard", "/dashboard"],
  ["spools", "/spools"],
  ["spool", "/spools/2"],
  ["spool-edit", "/spools/2/edit"],
  ["products", "/products"],
  ["locations", "/locations"],
  ["printers", "/printers"],
  ["tools", "/tools"],
  ["labels", "/labels/spools"],
] as const;

async function open(page: Page, path: string) {
  await page.goto(path);
  await page.locator("h1").first().waitFor();
  await page.waitForLoadState("networkidle");
  // Entrance animations fade text in; axe would measure it half transparent.
  await page.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter(
          (a) =>
            a.playState === "running" &&
            a.effect?.getComputedTiming().endTime !== Infinity,
        )
        .map((a) => a.finished),
    ),
  );
}

test("accessibility, print usage, screenshots and performance", async ({
  page,
}, testInfo) => {
  test.setTimeout(240000);
  await page.goto("/");
  await seed(page);

  const finished = await printJob(page, "18.5", "finish");
  expect(finished.grams).toBe(18.5);
  const failed = await printJob(page, "10", "fail");
  expect(failed.state).toBe("failed");
  expect(failed.grams).toBe(5);
  const spool = await (await page.request.get(api + "spools/2")).json();
  expect(spool.remaining).toBe(976.5);

  const violations: string[] = [];
  await page.addInitScript(() => {
    localStorage.theme = "light";
  });
  for (const theme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: theme });
    for (const [name, path] of pages) {
      await page.setViewportSize({ width: 1280, height: 860 });
      await open(page, path);
      await expect(page.locator("html")).toHaveCSS("color-scheme", "dark");
      const result = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      for (const v of result.violations)
        violations.push(
          `${theme} ${path}: ${v.id} – ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`,
        );
      if (shots && theme === "light")
        await page.screenshot({ path: `${shots}${name}.png`, fullPage: true });
    }
  }
  if (shots) {
    await page.emulateMedia({ colorScheme: "light" });
    await page.setViewportSize({ width: 390, height: 844 });
    await open(page, "/printers");
    await page.screenshot({ path: `${shots}mobile-printers.png` });
  }
  expect(violations, violations.join("\n")).toEqual([]);

  await page.keyboard.press("Tab");
  const focused = await page.evaluate(
    () => document.activeElement?.tagName ?? "",
  );
  expect(["A", "BUTTON", "INPUT", "SELECT"]).toContain(focused);

  const spools = Array.from({ length: 1000 }, (_, i) => ({
    id: i + 1,
    product_id: 1,
    initial: 1000,
    tare: 210,
    remaining: (i * 37) % 1000,
    status: "active",
  }));
  const products = [
    { id: 1, brand_id: 1, name: "Load", material: "PLA", colors: ["#336699"] },
  ];
  const brands = [{ id: 1, name: "Evermint" }];
  const imported = await page.request.post(api + "import/json?preview=false", {
    data: JSON.stringify({ brands, products, spools, locations: [] }),
    headers: { "Content-Type": "application/octet-stream" },
  });
  expect(imported.ok()).toBe(true);

  const metrics: Record<string, number> = {};
  for (const path of ["spools", "overview", "printers", "jobs"]) {
    const start = Date.now();
    expect((await page.request.get(api + path)).ok()).toBe(true);
    metrics["api_" + path + "_ms"] = Date.now() - start;
  }
  await page.setViewportSize({ width: 1280, height: 860 });
  for (const [name, path] of [
    ["dashboard", "/dashboard"],
    ["spools", "/spools"],
  ]) {
    const start = Date.now();
    await open(page, path);
    metrics["page_" + name + "_ms"] = Date.now() - start;
  }
  metrics.spools = (
    await (await page.request.get(api + "spools")).json()
  ).length;
  mkdirSync("test-results", { recursive: true });
  writeFileSync(
    "test-results/quality-metrics.json",
    JSON.stringify(metrics, null, 2),
  );
  await testInfo.attach("metrics", {
    body: JSON.stringify(metrics),
    contentType: "application/json",
  });
  for (const [key, value] of Object.entries(metrics))
    if (key.startsWith("api_")) expect(value, key).toBeLessThan(2000);
    else if (key.startsWith("page_")) expect(value, key).toBeLessThan(6000);
});
