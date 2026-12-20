import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
test.skip(!process.env.DEMO_PROJECT, "Requires isolated Compose demo");
test("live RFID, manual assignment, removal, return and tag registration", async ({
  page,
}) => {
  const simulate = (...args: (string | number)[]) =>
    execFileSync(
      "docker",
      [
        "compose",
        "-p",
        process.env.DEMO_PROJECT!,
        "--profile",
        "demo",
        "exec",
        "-T",
        "simulator",
        "python",
        "/demo/demo.py",
        ...args.map(String),
      ],
      { cwd: ".." },
    );
  await page.goto("/");
  await page.getByLabel("Benutzername").waitFor();
  const setup = await page.getByText("Admin-Konto erstellen").isVisible();
  await page.getByLabel("Benutzername").fill("printer-test");
  await page
    .getByLabel("Passwort")
    .fill(process.env.DEMO_TEST_PASSWORD || randomUUID());
  await page
    .getByRole("button", { name: setup ? "Admin-Konto erstellen" : "Anmelden" })
    .click();
  await page.getByRole("navigation").getByText("Drucker").click();
  const slot = (n: number) =>
    page
      .locator(".bay")
      .filter({ hasText: "Platz " + n })
      .last();
  await expect(slot(1)).toContainText("620 g", { timeout: 10000 });
  await slot(2).click();
  await page.getByRole("button", { name: /S-0002/ }).click();
  await expect(slot(2)).toContainText("S-0002");
  simulate(2, "empty");
  await page.getByLabel("Wohin zurücklegen?").selectOption({ index: 1 });
  await expect(page.getByText("Zuletzt entnommen")).toHaveCount(0);
  simulate(1, "empty");
  await expect(slot(1)).toContainText("Leer");
  simulate(3, "rfid");
  await expect(slot(3)).toContainText("S-0001", { timeout: 9000 });
  simulate(4, "new");
  await expect(slot(4)).toContainText("Neue Bambu-Spule erkannt");
  await slot(4).click();
  await page
    .getByRole("button", { name: "Neue Spule aus dem Tag anlegen" })
    .click();
  await expect(slot(4)).toContainText("S-0003");
  // A print that needs more filament than the spool holds is flagged at start.
  simulate("print", 4, 5000);
  await expect(page.getByRole("alert")).toContainText("Filament reicht nicht", {
    timeout: 20000,
  });
  await expect(page.getByText(/S-0003 .*5\.500 g gebraucht/)).toBeVisible();
  simulate("print", "fail");
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.getByText("Bearbeiten").click();
  await expect(page.getByLabel("Zugangscode", { exact: true })).toHaveValue("");
});
