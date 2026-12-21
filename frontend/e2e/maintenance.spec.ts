import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

// Claims the first account on a disposable local installation.
test.skip(
  process.env.MAINTENANCE_TEST !== "1" ||
    process.env.TEST_URL !== "http://127.0.0.1:18088",
  "Requires an isolated maintenance test installation",
);

test("custom printer maintenance survives reload and service", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Benutzername").fill("maintenance-test");
  await page.getByLabel("Passwort").fill(randomUUID());
  await page.getByRole("button", { name: "Admin-Konto erstellen" }).click();
  await expect(page.getByRole("navigation")).toBeVisible();
  const created = await page.request.post("/api/v1/printers", {
    data: { connection: "none", name: "Werkbank", model: "Test" },
  });
  expect(created.ok()).toBeTruthy();
  await page.goto("/printers");
  const edit = page.getByRole("button", { name: "Bearbeiten", exact: true });
  await edit.click();
  const checklist = page.getByRole("textbox", {
    name: "Wartungscheckliste",
    exact: true,
  });
  await checklist.fill("Riemen prüfen\nFührungen reinigen");
  await page.getByLabel("Kaufdatum").fill("2020-01-02");
  const meter = page.getByLabel("Bisherige Druckstunden (gesamt)");
  await meter.fill("800");
  await page.getByLabel("Wartungsintervall (Tage)").fill("365");
  await page.getByLabel("Wartungsintervall (Druckstunden)").fill("750");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Wartung fällig", { exact: true })).toBeVisible();
  await page.reload();
  await expect(
    page.getByText(/Seit Kauf .*800\/750 Druckstunden/),
  ).toBeVisible();
  await page.getByText("Wartungshistorie", { exact: true }).click();
  await page.getByRole("button", { name: "Wartung nachtragen" }).click();
  await page.getByLabel("Wartungsdatum").fill("2024-03-02");
  await page.getByLabel("Druckstunden bei Wartung (gesamt)").fill("712.5");
  await page.getByLabel("Notizen").fill("Riemen geprüft");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Riemen geprüft")).toBeVisible();
  await expect(
    page.getByText(/Seit letzter Wartung .*87\/750 Druckstunden/),
  ).toBeVisible();
  const editService = page.getByRole("button", { name: "Wartung bearbeiten" });
  await editService.click();
  await expect(page.getByLabel("Notizen")).toHaveValue("Riemen geprüft");
  await expect(page.getByLabel("Wartungsdatum")).toHaveValue("2024-03-02");
  await expect(
    page.getByLabel("Druckstunden bei Wartung (gesamt)"),
  ).toHaveValue("712.5");
  await page.getByLabel("Wartungsdatum").fill("2024-04-01");
  await page.getByLabel("Druckstunden bei Wartung (gesamt)").fill("720.5");
  await page.getByLabel("Notizen").fill("Riemen gespannt");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(
    page.getByText(/Seit letzter Wartung .*79\/750 Druckstunden/),
  ).toBeVisible();
  await expect(page.getByText("Riemen gespannt")).toBeVisible();
  await page.getByRole("button", { name: "Wartung erledigt" }).click();
  await page.getByRole("checkbox", { name: "Führungen reinigen" }).check();
  await expect(page.getByText("1/2 erledigt")).toBeVisible();
  await page.getByLabel("Notizen (optional)").fill("Düse gewechselt");
  await page.getByRole("button", { name: "Wartung speichern" }).click();
  await expect(page.getByText("Düse gewechselt")).toBeVisible();
  await expect(
    page.getByText(/Seit letzter Wartung .*0\/365 Tage .*0\/750 Druckstunden/),
  ).toBeVisible();
  await expect(page.getByText("Gesamt · 800 h")).toBeVisible();
  await page.reload();
  await page.getByText("Wartungshistorie", { exact: true }).click();
  await expect(page.locator("details time").first()).toHaveText(
    new Date().toLocaleDateString("de"),
  );
  await expect(editService).toHaveCount(2);
  await expect(page.getByText("Düse gewechselt")).toBeVisible();
  await expect(page.getByText("Riemen gespannt")).toBeVisible();
  await expect(page.getByText(/720,5 h/)).toBeVisible();
  await expect(
    page.locator('details time[datetime="2024-04-01"]'),
  ).toBeVisible();
  await edit.click();
  await expect(page.getByLabel("Kaufdatum")).toHaveValue("2020-01-02");
  await expect(meter).toHaveAttribute("placeholder", "800");
  await expect(checklist).toHaveValue("Riemen prüfen\nFührungen reinigen");
  await checklist.fill("Düse prüfen");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(edit).toBeVisible();
  await page.reload();
  await page.getByText("Wartungshistorie", { exact: true }).click();
  await expect(page.getByText("✓ Führungen reinigen")).toBeVisible();
  await expect(page.getByText("✓ Riemen prüfen")).toHaveCount(0);
  await editService.first().click();
  await expect(
    page.getByRole("checkbox", { name: "Führungen reinigen" }),
  ).toBeChecked();
  await page.getByRole("checkbox", { name: "Riemen prüfen" }).check();
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("✓ Riemen prüfen")).toBeVisible();
  await page.getByRole("button", { name: "Wartung erledigt" }).click();
  await expect(
    page.getByRole("checkbox", { name: "Düse prüfen" }),
  ).not.toBeChecked();
  await expect(
    page.getByRole("checkbox", { name: "Riemen prüfen" }),
  ).toHaveCount(0);
});
