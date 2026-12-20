import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("set up a fresh test installation, create and move a spool", async ({
  page,
}) => {
  await page.goto("/");
  const click = async (name: string) =>
    page.getByText(name, { exact: true }).first().click();
  const save = async () => {
    await click("Speichern");
    await expect(page.getByRole("link", { name: "Bearbeiten" })).toBeVisible();
  };
  await page.getByLabel("Benutzername").fill("browser-test");
  await page.getByLabel("Passwort").fill(randomUUID());
  await click("Admin-Konto erstellen");
  // The first spool comes from the catalog before any filament exists.
  // The fresh instance downloads the catalog first, which needs internet.
  test.setTimeout(180_000);
  await page.getByRole("navigation").getByText("Spulen").click();
  await click("Spule anlegen");
  const catalogSearch = page.getByLabel("Filament suchen");
  await expect(catalogSearch).toBeVisible({ timeout: 120_000 });
  // Manufacturer, then filament type, then color.
  const maker = page.getByRole("combobox", { name: "Hersteller", exact: true });
  await maker.selectOption("Bambu Lab");
  const type = page.getByRole("combobox", { name: "Filamentart", exact: true });
  const basic = type.getByRole("option", { name: /^PLA Basic \(/ });
  await expect(basic).toHaveCount(1);
  await type.selectOption((await basic.getAttribute("value"))!);
  const colors = page.getByRole("list", { name: "Farben" });
  await expect(colors.getByRole("button").first()).toBeVisible();
  // The free search still works as a shortcut and takes precedence.
  await catalogSearch.fill("bambu pla basic");
  await expect(
    page.getByRole("list", { name: "Treffer im Katalog" }),
  ).toBeVisible();
  await expect(colors).toHaveCount(0);
  await catalogSearch.fill("");
  await colors.getByRole("button").first().click();
  await expect(page.getByRole("status")).toContainText("Übernommen");
  await save();
  await click("Marken");
  await click("Marke anlegen");
  await page.getByLabel("Name").fill("TestBrand");
  await save();
  await click("Filamente");
  await click("Filament anlegen");
  await page.getByLabel(/Marke/).selectOption({ index: 1 });
  await page.getByLabel("Name *", { exact: true }).fill("Basic");
  await page.getByLabel("Material").fill("PLA");
  await save();
  await click("Lagerorte");
  await click("Lagerort anlegen");
  await page.getByLabel("Name").fill("Box 1");
  await save();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("navigation").getByText("Spulen").click();
  await click("Spule anlegen");
  await page
    .getByRole("combobox", { name: "Filament *", exact: true })
    .selectOption({ index: 1 });
  await save();
  await click("Bearbeiten");
  await page.getByLabel("Lagerort").selectOption({ index: 1 });
  await save();
  await page.reload();
  await expect(page.getByText("Box 1", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("navigation").getByText("Spulen").click();
  await page.getByLabel("Material", { exact: true }).selectOption("PLA");
  await expect(page.locator(".tiles .material-card")).toHaveCount(2);
  await page.getByRole("button", { name: "Liste", exact: true }).click();
  await page.reload();
  await expect(page.locator(".rows .material-card")).toHaveCount(2);
  await page.getByRole("link").filter({ hasText: "Box 1" }).click();
  await page.getByLabel("Sprache").click();
  await expect(page.getByText("Edit", { exact: true })).toBeVisible();
});
