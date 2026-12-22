import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test.skip(
  !process.env.SHOP_TEST || process.env.TEST_URL !== "http://127.0.0.1:18089",
  "Fresh Bambu demo only",
);
test("match a real EU variant, set watch, verify shopping discount", async ({
  page,
}) => {
  test.setTimeout(150000);
  const api = "/api/v1/";
  const request = page.request;
  expect((await request.get(api + "session").then((r) => r.json())).setup).toBe(
    true,
  );
  expect(
    (
      await request.post(api + "setup", {
        data: { username: "test-user", password: randomUUID() },
      })
    ).ok(),
  ).toBe(true);
  for (const [path, data] of [
    ["brands", { name: "Bambu Lab" }],
    [
      "products",
      {
        brand_id: 1,
        name: "Basic",
        material: "PLA",
        colors: ["#ffffff"],
        minimum: 4,
      },
    ],
  ] as const)
    expect((await request.post(api + path, { data })).ok()).toBe(true);
  await expect
    .poll(
      async () =>
        !!(await request.get(api + "offers").then((r) => r.json())).checked,
      { timeout: 100000 },
    )
    .toBe(true);
  await page.goto("/dashboard");
  await page.getByRole("navigation").getByText("Einkaufsliste").click();
  await expect(page.getByText("Bambu-Filamente")).toBeVisible();
  const card = page.locator(".offer-card").first();
  await card.getByText("Auf die Einkaufsliste").click();
  await expect(card).toContainText("Auf der Liste · 1");
  await card.getByRole("button", { name: /Eine Rolle hinzufügen/ }).click();
  await expect(card).toContainText("Auf der Liste · 2");
  await page.reload();
  await expect(card).toContainText("Auf der Liste · 2");
  expect(
    await request.get(api + "products").then((r) => r.json()),
  ).toHaveLength(1);
  // Assigning a variant belongs to the filament's own page (checked below).
  await expect(page.locator(".shop-assignment")).toHaveCount(0);
  await card.getByRole("button", { name: /Preisalarm einrichten/ }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Wunschpreis pro Rolle").fill("10");
  await dialog.getByLabel(/erneuter Verfügbarkeit/).check();
  await dialog.getByText("Speichern").click();
  await expect(dialog).toBeHidden();
  await page.reload();
  await card.getByRole("button", { name: /Preisalarm bearbeiten/ }).click();
  await expect(dialog.getByLabel("Wunschpreis pro Rolle")).toHaveValue("10");
  await dialog.getByText("Alarm löschen").click();
  await expect(
    card.getByRole("button", { name: /Preisalarm einrichten/ }),
  ).toBeVisible();
  await page.goto("/products/1");
  await page.getByText("Bambu-Shop zuordnen").click();
  const variant = page.getByLabel("Shop-Variante");
  const sku = await variant
    .locator("option")
    .filter({ hasText: /PLA Basic .*10100.*Nachfüll/ })
    .first()
    .getAttribute("value");
  await variant.selectOption(sku!);
  await page.locator(".shop-assignment").getByText("Speichern").click();
  await expect(page.locator(".shop-assignment [role=status]")).toBeVisible();
  await page.getByRole("navigation").getByText("Einkaufsliste").click();
  await page.getByRole("searchbox").fill("ABS");
  const photo = page.locator(".offer-photo img").first();
  await photo.scrollIntoViewIfNeeded();
  await expect
    .poll(
      () => photo.evaluate((img) => (img as HTMLImageElement).naturalWidth),
      { timeout: 20000 },
    )
    .toBeGreaterThan(0);
  await page
    .locator(".offer-grid")
    .last()
    .evaluate((el) => el.scrollIntoView());
  await expect
    .poll(
      () =>
        page
          .locator(".offer-photo img")
          .evaluateAll(
            (images) =>
              images.filter((img) => (img as HTMLImageElement).naturalWidth > 0)
                .length,
          ),
      { timeout: 20000 },
    )
    .toBeGreaterThanOrEqual(3);
  await page.screenshot({ path: test.info().outputPath("cards.png") });
  await page.getByRole("searchbox").fill("10100");
  await expect(page.locator(".offers article").first()).toBeVisible();
  await page.setViewportSize({ width: 375, height: 800 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.getByText(/Liste anzeigen/).click();
  await expect(page.locator("#shopping")).toContainText("6 Spulen");
  await page.goto("/dashboard");
  await expect(page.locator("#shopping")).toContainText("10100");
  await expect(page.locator("#shopping")).toContainText("Ersparnis");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
});
