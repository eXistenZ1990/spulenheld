import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

// Needs a fresh, disposable Compose project: the test claims its first account.
test.skip(!process.env.EXTERNAL_TEST, "Requires a fresh isolated deployment");

test("an external printer books usage like Moonraker", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Benutzername").fill("external-test");
  await page.getByLabel("Passwort").fill(randomUUID());
  await page.getByRole("button", { name: "Admin-Konto erstellen" }).click();
  await expect(page.getByRole("navigation")).toBeVisible();

  const api = page.request;
  const brand = await (
    await api.post("/api/v1/brands", { data: { name: "Acme", tare: 200 } })
  ).json();
  const product = await (
    await api.post("/api/v1/products", {
      data: {
        brand_id: brand.id,
        name: "Basic",
        material: "PLA",
        colors: ["#ff0000"],
        price: 20,
      },
    })
  ).json();
  const spool = await (
    await api.post("/api/v1/spools", {
      data: {
        product_id: product.id,
        remaining: 1000,
        initial: 1000,
        tare: 200,
      },
    })
  ).json();
  const printer = await api.post("/api/v1/printers", {
    data: { name: "Voron", model: "Voron 2.4", connection: "external" },
  });
  expect(printer.status()).toBe(201);

  await page.getByRole("navigation").getByText("Drucker").click();
  const address = page.locator("code").filter({ hasText: "/d/" });
  await expect(address).toBeVisible();
  await expect(page.getByText("server: ")).toContainText("[spoolman]");
  const base = (await address.textContent())!.trim();

  // What Moonraker does: check the spool, then report extruded length.
  expect((await api.get(`${base}/api/v1/spool/${spool.id}`)).status()).toBe(
    200,
  );
  for (let i = 0; i < 3; i++) {
    const booked = await api.put(`${base}/api/v1/spool/${spool.id}/use`, {
      data: { use_length: 1000 },
    });
    expect(booked.status()).toBe(200);
  }
  const events = await (
    await api.get(`/api/v1/spools/${spool.id}/events`)
  ).json();
  const external = events.filter(
    (e: { source: string }) => e.source === "external",
  );
  expect(external).toHaveLength(1);
  expect(external[0].data.grams).toBeCloseTo(8.94, 1);

  await page.goto(`/spools/${spool.id}`);
  await expect(page.getByText(/Druckverbrauch gebucht · Voron/)).toBeVisible();
  await expect(page.getByText("991,06 g").first()).toBeVisible();

  await page.goto("/costs");
  await page
    .getByRole("group", { name: "Verbrauch nach" })
    .getByRole("button", { name: "Drucker" })
    .click();
  await expect(page.getByText("Voron", { exact: true })).toBeVisible();
});
