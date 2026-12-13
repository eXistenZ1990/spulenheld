import { expect, it } from "vitest";
import { qrPath } from "./Tools";
it("opens only recognized inventory routes and never navigates to scanned hosts", () => {
  expect(qrPath("https://example.test/s/42")).toBe("/spools/42");
  expect(qrPath("/l/7")).toBe("/locations/7");
  expect(qrPath("javascript:alert(1)")).toBeNull();
  expect(qrPath("https://example.test/login")).toBeNull();
});
