import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";

test.skip(!process.env.COMFORT_TEST, "Requires an isolated fresh database");
test("inventory, labels, warnings, backup restore and offline access", async ({
  page,
  context,
}, testInfo) => {
  test.setTimeout(65000);
  const password = process.env.TEMP_TEST_LOGIN || randomUUID();
  const account = { username: "test-user", password };
  const api = "/api/v1/";
  const setup = await (await page.request.get(api + "session")).json();
  const login = await page.request.post(
    api + (setup.setup ? "setup" : "login"),
    { data: account },
  );
  expect(login.ok()).toBe(true);
  if (setup.setup) {
    for (const [path, data] of [
      ["brands", { name: "Evermint" }],
      [
        "products",
        {
          name: "Basic",
          material: "PLA",
          brand_id: 1,
          colors: ["#008d80"],
          minimum: 3,
          shop: "https://example.org/",
          price: 20,
        },
      ],
      ["locations", { name: "Regal A" }],
      [
        "spools",
        {
          product_id: 1,
          initial: 1000,
          remaining: 500,
          tare: 220,
          opened: "2020-01-01",
        },
      ],
    ] as const)
      expect((await page.request.post(api + path, { data })).ok()).toBe(true);
    await page.request.put(api + "spools/1", {
      data: {
        product_id: 1,
        initial: 1000,
        remaining: 50,
        tare: 220,
        opened: "2020-01-01",
      },
    });
  }
  await page.goto("/dashboard");
  await expect(page.getByText("Nachkaufen 2", { exact: false })).toBeVisible();
  const shopping = page.locator("#shopping");
  for (const target of [1, 3]) {
    await shopping.getByText("Mindestbestand festlegen").click();
    await shopping.getByRole("combobox").selectOption("1");
    const minimum = shopping.getByLabel("Mindestbestand (Spulen)", {
      exact: true,
    });
    await expect(minimum).toHaveValue(target === 1 ? "3" : "1");
    await minimum.fill(String(target));
    await shopping.getByText("Speichern").click();
    await expect(
      shopping.getByText(
        target === 1 ? "Alle Mindestbestände sind gedeckt." : "Nachkaufen 2",
      ),
    ).toBeVisible();
    await expect(minimum).toBeHidden();
  }
  await shopping.getByText("Filament hinzufügen").click();
  await shopping.getByRole("combobox").selectOption("1");
  await shopping.getByLabel("Zusätzliche Spulen").fill("3");
  await shopping.getByText("Speichern").click();
  await expect(shopping.getByText("Nachkaufen 5")).toBeVisible();
  await page.reload();
  await expect(shopping.getByText("Automatisch 2 · Manuell 3")).toBeVisible();
  await shopping.getByText(/Bearbeiten/).click();
  await shopping.getByLabel("Zusätzliche Spulen").fill("1");
  await shopping.getByText("Speichern").click();
  await expect(shopping.getByText("Nachkaufen 3")).toBeVisible();
  await shopping.getByText(/Bearbeiten/).click();
  await shopping.getByText("Manuelle Menge entfernen").click();
  await expect(shopping.getByText("Nachkaufen 2")).toBeVisible();
  await expect(page.getByText(/S-0001 · Fast leer/)).toBeVisible();
  await expect(page.getByText(/Trocknung prüfen/)).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("dashboard.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.screenshot({
    path: testInfo.outputPath("mobile.png"),
    fullPage: true,
  });
  await page.goto("/s/1");
  await expect(page.locator(".chart circle")).toHaveCount(2);
  await page.getByText("QR-Etiketten", { exact: true }).click();
  const download = page.waitForEvent("download");
  await page.getByText("PDF herunterladen").click();
  const pdf = await download;
  const target = testInfo.outputPath("label");
  await pdf.saveAs(target + ".pdf");
  execFileSync("pdftoppm", [
    "-png",
    "-r",
    "220",
    "-singlefile",
    target + ".pdf",
    target,
  ]);
  await page.goto("/scan");
  await page.getByLabel("Foto auswählen").setInputFiles(target + ".png");
  await expect(page).toHaveURL(/spools\/1$/);
  await page.goto("/l/1");
  await expect(page.getByRole("heading", { name: "Regal A" })).toBeVisible();
  await page.goto("/tools");
  const saved = page.waitForResponse(
    (r) => r.url().endsWith("/backups") && r.request().method() === "POST",
  );
  await page.getByText("Jetzt sichern").click();
  const name = (await (await saved).json()).name;
  const backup = page.locator('a[href$="' + name + '"]');
  await expect(backup).toBeVisible();
  const raw = await (
    await page.request.get((await backup.getAttribute("href"))!)
  ).body();
  await page.request.delete(api + "spools/1");
  await page.locator('input[accept=".shb"]').setInputFiles({
    name: "demo.shb",
    mimeType: "application/octet-stream",
    buffer: raw,
  });
  page.once("dialog", (dialog) => dialog.accept());
  // The restore ends every session and reloads the page; sign in after that.
  const reloaded = page.waitForEvent("load");
  await page
    .locator("button")
    .filter({ hasText: "Sicherung wiederherstellen" })
    .click();
  await reloaded;
  await page.getByLabel("Benutzername").fill(account.username);
  await page.getByLabel("Passwort").fill(password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByText(/S-0001 · Fast leer/)).toBeVisible();
  await page.goto("/tools");
  await page.getByRole("checkbox", { name: "Offline lesen" }).click();
  await page.waitForFunction(
    () => localStorage["sh:spools"] && navigator.serviceWorker.controller,
  );
  await page.goto("/spools/1");
  await expect(page.locator(".chart circle")).toHaveCount(2);
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByText(/gespeicherter Stand/)).toBeVisible();
  await expect(page.locator(".chart circle")).toHaveCount(2);
  await expect(page.getByText("Bearbeiten")).toHaveCount(0);
  await context.setOffline(false);
});
