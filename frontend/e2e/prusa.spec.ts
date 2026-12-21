import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";

// Needs a fresh, disposable Compose demo project with the fake PrusaLink
// printer (service prusa): the test claims its first account.
test.skip(
  !process.env.PRUSA_TEST || !process.env.PRUSA_PROJECT,
  "Requires a fresh isolated demo deployment",
);

const prusa = (...args: (string | number)[]) =>
  execFileSync(
    "docker",
    [
      "compose",
      "-p",
      process.env.PRUSA_PROJECT!,
      "--profile",
      "demo",
      "exec",
      "-T",
      "prusa",
      "python",
      "/demo/prusalink.py",
      ...args.map(String),
    ],
    { cwd: ".." },
  );

test("a Prusa printer books a print over PrusaLink", async ({ page }) => {
  test.setTimeout(180_000);
  prusa("idle");
  await page.goto("/");
  await page.getByLabel("Benutzername").fill("prusa-test");
  await page.getByLabel("Passwort").fill(randomUUID());
  await page.getByRole("button", { name: "Admin-Konto erstellen" }).click();
  await expect(page.getByRole("navigation")).toBeVisible();

  const api = page.request;
  const brand = await (
    await api.post("/api/v1/brands", { data: { name: "Prusament", tare: 200 } })
  ).json();
  const product = await (
    await api.post("/api/v1/products", {
      data: {
        brand_id: brand.id,
        name: "Galaxy Black",
        material: "PLA",
        colors: ["#222222"],
      },
    })
  ).json();
  const spool = await (
    await api.post("/api/v1/spools", {
      data: {
        product_id: product.id,
        remaining: 500,
        initial: 1000,
        tare: 200,
      },
    })
  ).json();

  await page.getByRole("navigation").getByText("Drucker").click();
  const launch = page.getByRole("button", { name: "Drucker hinzufügen" });
  const setup = page.getByRole("dialog");
  await launch.click();
  await expect(setup).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(setup).toBeHidden();
  await expect(launch).toBeFocused();
  await launch.click();
  await expect(setup.getByPlaceholder(/MK4S/)).toBeVisible({ timeout: 30000 });
  await page.setViewportSize({ width: 390, height: 844 });
  // Pick the MK4S from the printer catalog; without a catalog (offline)
  // enter the model by hand.
  const search = page.getByPlaceholder(/MK4S/);
  const tile = page.getByRole("button", { name: /Prusa MK4S\b/ }).first();
  await search.fill("MK4S");
  const listed = await tile
    .waitFor({ state: "visible", timeout: 10_000 })
    .then(() => true)
    .catch(() => false);
  if (listed) {
    await tile.click();
  } else {
    await page.getByText(/manuell eingeben/).click();
  }
  await page.getByRole("radio", { name: /PrusaLink/ }).check();
  const dialog = page.getByRole("dialog", { name: "Drucker hinzufügen" });
  const next = dialog.getByRole("button", { name: "Weiter" });
  await expect(
    dialog.evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).resolves.toBe(true);
  await next.click();
  if (!listed)
    await dialog.getByLabel("Modell", { exact: true }).fill("Prusa MK4S");
  await dialog.getByLabel("Name", { exact: true }).fill("Werkstatt MK4S");
  await page.getByLabel(/IP oder Hostname/).fill("prusa:8080");
  await expect(page.getByLabel("Benutzer")).toHaveValue("maker");
  await page.getByLabel("Passwort oder API-Key").fill("demo-only");
  await page.getByRole("button", { name: "Verbindung testen" }).click();
  await expect(page.getByText(/Verbunden: Demo MK4S/)).toBeVisible();
  await next.click();
  await expect(
    dialog.getByText("Werkstatt MK4S", { exact: true }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Zurück" }).click();
  await expect(dialog.getByLabel("Name", { exact: true })).toHaveValue(
    "Werkstatt MK4S",
  );
  await next.click();
  await dialog.getByRole("button", { name: "Speichern" }).click();
  await expect(dialog).toBeHidden();
  await page.setViewportSize({ width: 1280, height: 720 });

  await expect(
    page.getByText("Eingelegte Spule", { exact: true }),
  ).toBeVisible();
  // The demo also has a Bambu printer: stay on the Prusa card.
  const card = page.locator("article").filter({ hasText: "Werkstatt MK4S" });
  await card.getByRole("button", { name: /Platz 1/ }).click();
  await card.getByRole("button", { name: new RegExp(spool.number) }).click();

  // The demo also seeds a Bambu printer; pick the Prusa one.
  const mk4s = async () =>
    (await (await api.get("/api/v1/printers")).json()).printers.find(
      (p: { connection: string }) => p.connection === "prusalink",
    );
  await expect
    .poll(async () => (await mk4s())?.status, { timeout: 60_000 })
    .toBe("online");
  const id = (await mk4s()).id;

  // The check at print start and the booking read the file metadata.
  prusa("print", 25);
  const jobs = async () =>
    await (await api.get(`/api/v1/jobs?printer_id=${id}`)).json();
  await expect
    .poll(async () => (await jobs())[0]?.check?.status, { timeout: 60_000 })
    .toBe("ok");
  // The job history can show the same state as the live status paragraph.
  const live = card.getByRole("paragraph");
  await expect(live.getByText("Druckt", { exact: true })).toBeVisible({
    timeout: 30_000,
  });
  prusa("progress", 60);
  prusa("finish");
  await expect
    .poll(
      async () =>
        (await (await api.get(`/api/v1/spools/${spool.id}`)).json()).remaining,
      { timeout: 60_000 },
    )
    .toBe(475);
  expect((await jobs())[0]).toMatchObject({
    state: "finished",
    booking: "booked",
  });
  await expect(live.getByText("Fertig", { exact: true })).toBeVisible({
    timeout: 30_000,
  });
});
