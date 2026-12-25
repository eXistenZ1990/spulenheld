import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Users } from "./Accounts";
import { api, EXPIRED } from "./data";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lets admins change roles and explains a refused change", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (init?.method === "PUT") return new Response("{}", { status: 409 });
      return new Response(
        JSON.stringify([
          { id: 1, username: "admin", role: "admin" },
          { id: 2, username: "anna", role: "user" },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Users me="admin" />
    </QueryClientProvider>,
  );
  const role = (await screen.findByLabelText(
    "Rolle admin",
  )) as HTMLSelectElement;
  // Only other users can be deleted.
  expect(screen.getAllByText("Benutzer löschen")).toHaveLength(1);
  // One key press changes a select, so giving up the own role is confirmed.
  const ask = vi.fn(() => false);
  vi.stubGlobal("confirm", ask);
  fireEvent.change(role, { target: { value: "user" } });
  expect(ask).toHaveBeenCalledTimes(1);
  expect(role.value).toBe("admin");
  expect(calls.some((c) => c.init?.method === "PUT")).toBe(false);
  ask.mockReturnValue(true);
  fireEvent.change(role, { target: { value: "user" } });
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "Der letzte Admin und das eigene Konto bleiben erhalten.",
  );
  const put = calls.find((c) => c.init?.method === "PUT")!;
  expect(put.url).toBe("/api/v1/users/1");
  expect(JSON.parse(String(put.init?.body))).toEqual({ role: "user" });
});

it("reports an expired sign-in instead of reloading the page", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}", { status: 401 })),
  );
  const expired = vi.fn();
  window.addEventListener(EXPIRED, expired);
  await expect(api("spools")).rejects.toThrow();
  expect(expired).toHaveBeenCalledTimes(1);
  window.removeEventListener(EXPIRED, expired);
});

it("names throttled sign-ins", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}", { status: 429 })),
  );
  await expect(api("login", "POST", {})).rejects.toThrow("Zu viele Versuche");
});
