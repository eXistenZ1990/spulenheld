import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

test.skip(
  !process.env.KEEP_INPUT_TEST ||
    process.env.TEST_URL !== "http://127.0.0.1:18088",
  "Fresh disposable installation only",
);

const username = "keeper";
const password = randomUUID();

/** Ends the session behind an open page, as an expiry would. */
async function endSession(page: Page) {
  await page.context().clearCookies();
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(prompt(page)).toBeVisible();
}
const prompt = (page: Page) =>
  page.getByRole("dialog", { name: /Anmeldung ist abgelaufen/ });
async function signInAgain(page: Page) {
  // Typing without a click proves that the prompt took the focus.
  await page.keyboard.type(password);
  await page.keyboard.press("Enter");
  await expect(prompt(page)).toHaveCount(0);
}

test("open forms survive connection drops and ended sessions", async ({
  page,
  context,
}) => {
  const request = page.request;
  const setup = { data: { username, password } };
  expect((await request.post("/api/v1/setup", setup)).ok()).toBe(true);
  await request.post("/api/v1/brands", { data: { name: "Marke" } });
  const product = {
    name: "Basic",
    brand_id: 1,
    material: "PLA",
    colors: ["#ff6600"],
  };
  await request.post("/api/v1/products", { data: product });
  const spool = {
    product_id: 1,
    initial: 1000,
    tare: 200,
    remaining: 812.47,
    price: 19.99,
    purchased: "2026-12-01",
  };
  expect((await request.post("/api/v1/spools", { data: spool })).ok()).toBe(
    true,
  );

  // Numbers and dates follow the page language.
  await page.goto("/spools/1");
  await expect(page.getByText("812,47 g").first()).toBeVisible();
  await expect(page.getByText("19,99", { exact: true })).toBeVisible();
  await expect(page.getByText("1.12.2026", { exact: true })).toBeVisible();

  // A connection drop keeps the form; saving explains the problem.
  await page.goto("/spools/1/edit");
  const more = page.locator("form summary").last();
  await more.click();
  const notes = page.getByLabel("Notizen");
  await notes.fill("Bitte behalten");
  await context.setOffline(true);
  await expect(page.getByText(/Eingaben bleiben erhalten/)).toBeVisible();
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText(/Server nicht erreichbar/)).toBeVisible();
  await expect(notes).toHaveValue("Bitte behalten");
  await context.setOffline(false);
  await expect(page.getByText(/Eingaben bleiben erhalten/)).toHaveCount(0);
  await expect(notes).toHaveValue("Bitte behalten");

  // So does an ended session.
  await endSession(page);
  await signInAgain(page);
  await expect(notes).toHaveValue("Bitte behalten");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(/\/spools\/1$/);
  await expect(page.getByText("Bitte behalten")).toBeVisible();

  // The prompt covers another modal dialog and cannot be dismissed.
  await page.goto("/printers");
  await page.getByRole("button", { name: "Drucker hinzufügen" }).first().click();
  const wizard = page.locator("dialog.printer-setup");
  await expect(wizard).toBeVisible();
  await endSession(page);
  for (let i = 0; i < 3; i++) await page.keyboard.press("Escape");
  await expect(prompt(page)).toBeVisible();
  await signInAgain(page);
  await expect(wizard).toBeVisible();
});
