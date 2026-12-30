import { ZipWriter, Uint8ArrayWriter, TextReader } from "@zip.js/zip.js";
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
  // The catalog's other manufacturers follow the own brands and start a spool.
  const shelf = page.locator("details.catalog-shelf");
  await expect(shelf).toContainText("Weitere Hersteller aus dem Katalog");
  await expect(shelf.getByRole("link")).toHaveCount(0);
  await page.getByLabel("Suchen …").fill("esun");
  await shelf.getByRole("link", { name: /^eSUN/i }).first().click();
  await expect(maker.locator("option:checked")).toHaveText(/^eSUN/i);
  await expect(type).toBeVisible();
  await click("Filamente");
  await expect(shelf).toContainText("Filamente aus dem Katalog");
  await page.getByLabel("Suchen …").fill("esun petg");
  await expect(
    shelf.getByRole("list", { name: "Treffer im Katalog" }),
  ).toBeVisible();
  await click("Marken");
  await click("Marke anlegen");
  await page.getByLabel("Name").fill("TestBrand");
  await save();
  // A printed empty spool for refills, reached from the brands.
  await click("Marken");
  await click("Leerspulen");
  await click("Leerspule anlegen");
  await page.getByLabel("Name").fill("Gedruckt PETG");
  await page.getByLabel("Leergewicht (g)").fill("180");
  await save();
  await click("Filamente");
  await click("Filament anlegen");
  await page.getByLabel(/Marke/).selectOption({ index: 1 });
  await page.getByLabel("Name *", { exact: true }).fill("Basic");
  await page.getByLabel("Material").fill("PLA");
  const minimum = page.getByLabel("Mindestbestand (Spulen)");
  await expect(minimum).toBeVisible();
  await expect(minimum).toHaveValue("0");
  await minimum.fill("2");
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
  await page
    .getByLabel("Eigene Leerspule")
    .selectOption("Gedruckt PETG (180 g)");
  await page.getByLabel("Bruttogewicht (g)").fill("1180");
  await expect(page.getByLabel("Leergewicht (g)")).toHaveValue("180");
  await expect(page.getByLabel("Restgewicht (g)")).toHaveValue("1000");
  await save();
  // The name stays with the spool and is chosen again when editing.
  const details = page.locator("dl");
  await expect(details.getByText("Leerspule", { exact: true })).toBeVisible();
  await expect(details.getByText("Gedruckt PETG")).toBeVisible();
  await click("Bearbeiten");
  await expect(
    page.getByLabel("Eigene Leerspule").locator("option:checked"),
  ).toHaveText("Gedruckt PETG (180 g)");
  await page.getByLabel("Lagerort").selectOption({ index: 1 });
  await save();
  await expect(details.getByText("Gedruckt PETG")).toBeVisible();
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
  await page.emulateMedia({ reducedMotion: "reduce" });
  const motion = page.getByRole("button", { name: "Animationen" });
  const row = page.locator(".rows > a").first();
  await expect(motion).toHaveAttribute("aria-pressed", "false");
  await expect(row).toHaveCSS("animation-name", "none");
  await motion.click();
  await expect(row).toHaveCSS("animation-name", "arrive");
  await page.reload();
  await expect(motion).toHaveAttribute("aria-pressed", "true");
  await expect(row).toHaveCSS("animation-name", "arrive");
  await page.keyboard.press("Control+k");
  const finder = page.getByRole("dialog", { name: "Schnellsuche" });
  const input = finder.getByRole("textbox");
  await expect(input).toBeFocused();
  await expect(finder).toHaveCSS("animation-name", "reveal");
  await input.fill("PLA Box 1");
  await expect(finder.getByRole("link")).toHaveCount(1);
  await expect(finder.getByRole("link")).toContainText("Box 1");
  await page.keyboard.press("Escape");
  await expect(finder).toBeHidden();
  await page.getByRole("button", { name: "Schnellsuche" }).click();
  await expect(input).toHaveValue("");
  await input.fill("Box 1 PLA");
  await page.keyboard.press("ArrowDown");
  await expect(finder.getByRole("link")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(finder).toBeHidden();
  await expect(page.getByText("Box 1", { exact: true })).toBeVisible();
  await page.goBack();
  const observeFlight = () =>
    page.evaluate(
      () =>
        new Promise<boolean>((resolve) => {
          document.addEventListener("animationstart", (event) => {
            if (event.animationName === "launch") resolve(true);
          });
          setTimeout(() => resolve(false), 5000);
        }),
    );
  const card = page.getByRole("link").filter({ hasText: "Box 1" });
  const flight = observeFlight();
  await card.click();
  expect(await flight).toBe(true);
  await expect(page.locator(".detail .filament")).toHaveCSS(
    "view-transition-name",
    "selected-reel",
  );
  await expect(page.locator(".detail .reel-windows")).toHaveCSS(
    "animation-name",
    "reel-spin",
  );
  const returnFlight = observeFlight();
  await page
    .locator("main")
    .getByRole("link", { name: "Spulen", exact: true })
    .click();
  expect(await returnFlight).toBe(true);
  await expect(card.locator(".filament")).toHaveCSS(
    "view-transition-name",
    "selected-reel",
  );
  await page.getByRole("button", { name: "Kacheln", exact: true }).click();
  await page.getByLabel("Material", { exact: true }).selectOption("PLA");
  await card.scrollIntoViewIfNeeded();
  await expect(page.locator(".tiles .material-card")).toHaveCount(2);
  const frame = card.locator(".material-art");
  const departure = card.evaluate(
    (el) =>
      new Promise<number>((resolve) => {
        el.addEventListener(
          "click",
          () => resolve((el as HTMLElement).offsetTop - window.scrollY),
          { once: true },
        );
      }),
  );
  await frame.click();
  const top = await departure;
  await expect(page.locator(".detail .filament")).toBeVisible();
  await expect(page.locator("html")).not.toHaveAttribute(
    "data-reel-flight",
    "open",
  );
  const browserFlight = observeFlight();
  await page.goBack();
  expect(await browserFlight).toBe(true);
  await expect(card.locator(".filament")).toHaveCSS(
    "view-transition-name",
    "selected-reel",
  );
  await expect(page.locator("html")).not.toHaveAttribute(
    "data-reel-flight",
    "return",
  );
  await expect(page.getByLabel("Material", { exact: true })).toHaveValue("PLA");
  const landed = await card.evaluate(
    (el) => (el as HTMLElement).offsetTop - window.scrollY,
  );
  expect(Math.abs(top - landed)).toBeLessThan(2);
  await card.click();
  await page.getByLabel("Sprache").click();
  await expect(page.getByText("Edit", { exact: true })).toBeVisible();
  await page.getByRole("navigation").getByText("Overview").click();
  await page.getByRole("button", { name: "Plan a print" }).click();
  await page.getByLabel("Read local G-code / 3MF").setInputFiles({
    name: "plate.gcode",
    mimeType: "text/plain",
    buffer: Buffer.from("; filament used [g] = 125"),
  });
  await expect(page.getByLabel("Slicer estimate (g)")).toHaveValue("125");
  await expect(page.locator(".plan-total")).toContainText("137.5 g");
  await expect(page.locator(".plan-row").first()).toContainText(
    "After printing",
  );
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByLabel("Slicer estimate (g)").fill("90000");
  await expect(page.locator(".plan-row")).toContainText("Short by");
  const zip = new ZipWriter(new Uint8ArrayWriter(), { useWebWorkers: false });
  await zip.add(
    "Metadata/slice_info.config",
    new TextReader(`<config>
 <plate><metadata key="index" value="2"/><filament id="1" type="PLA" color="#00796BFF" used_g="40.5"/><filament id="3" type="PETG" color="#FF0000" used_g="50"/></plate>
 <plate><metadata key="index" value="4"/><filament id="2" type="PLA" color="#00796B" used_g="200"/></plate></config>`),
  );
  const upload = page.getByLabel("Read local G-code / 3MF");
  await upload.setInputFiles({
    name: "print.gcode.3mf",
    mimeType: "application/octet-stream",
    buffer: Buffer.from(await zip.close()),
  });
  await expect(page.locator(".ams-demand")).toHaveCount(2);
  await expect(page.locator(".ams-demand").first()).toContainText(
    "Same colour code",
  );
  await expect(page.locator(".ams-demand").last()).toContainText(
    "No additional matching",
  );
  await expect(page.locator(".plan-total")).toContainText("110.5 g");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByLabel("Build plate").selectOption("4");
  await expect(page.locator(".ams-demand")).toHaveCount(1);
  await expect(page.locator(".plan-total")).toContainText("220 g");
  await upload.setInputFiles({
    name: "broken.3mf",
    mimeType: "application/octet-stream",
    buffer: Buffer.from("invalid"),
  });
  await expect(page.getByText(/No readable plate data/)).toBeVisible();
  await expect(page.locator(".ams-demand")).toHaveCount(0);
});
