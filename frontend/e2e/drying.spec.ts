import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

// Needs a fresh, disposable Compose project: the test claims its first account.
test.skip(!process.env.DRYING_TEST, "Requires a fresh isolated deployment");

const daysAgo = (days: number) =>
  new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);

test("drying a spool clears its drying warning", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Benutzername").fill("drying-test");
  await page.getByLabel("Passwort").fill(randomUUID());
  await page.getByRole("button", { name: "Admin-Konto erstellen" }).click();
  await expect(page.getByRole("navigation")).toBeVisible();

  const api = page.request;
  const brand = await (
    await api.post("/api/v1/brands", { data: { name: "Flex", tare: 200 } })
  ).json();
  const product = await (
    await api.post("/api/v1/products", {
      data: {
        brand_id: brand.id,
        name: "Soft",
        material: "TPU 95A",
        colors: ["#336699"],
        drying_temp: 50,
        drying_hours: 6,
      },
    })
  ).json();
  const spool = await (
    await api.post("/api/v1/spools", {
      data: {
        product_id: product.id,
        initial: 1000,
        remaining: 700,
        tare: 200,
        opened: daysAgo(40),
      },
    })
  ).json();

  // TPU may stay in air for 10 days by default; this spool has 40.
  await page.goto("/dashboard");
  const warning = page.getByRole("link", {
    name: new RegExp(spool.number + " · Trocknung prüfen"),
  });
  await expect(warning).toContainText("/ 10 Tage an der Luft");

  await warning.click();
  await page.getByText("Getrocknet …").click();
  await expect(page.getByLabel("Temperatur (°C)")).toHaveValue("50");
  await page.getByLabel("Trockner").fill("Trockenbox");
  await page.getByRole("button", { name: "Trockengang speichern" }).click();
  await expect(page.getByText("0 / 10 Tage an der Luft")).toBeVisible();
  await expect(page.getByText(/· 6 h · 50 °C · Trockenbox/)).toBeVisible();

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  await expect(warning).toHaveCount(0);

  // A location can be marked dry in the form.
  await page.goto("/locations/new");
  await page.getByLabel("Name *").fill("Trockenbox");
  await page.getByLabel(/Trocken \(Trockenbox/).check();
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Ja", { exact: true })).toBeVisible();
});
