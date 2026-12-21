import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Notifications } from "./Notifications";

const channel = {
  id: 7,
  kind: "ntfy",
  name: "Werkstatt",
  target: "https://ntfy.sh/werkstatt",
  enabled: true,
  secret: true,
  status: "ok",
  checked: "2026-12-20T10:00:00",
};

type Call = { url: string; init?: RequestInit };
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function serve(answer: (call: Call) => Response | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const call = { url, init };
      calls.push(call);
      return answer(call) ?? json({ channels: [channel], smtp: true });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Notifications />
    </QueryClientProvider>,
  );
  return calls;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("saves an edited channel with only the fields the server accepts", async () => {
  const calls = serve((c) =>
    c.init?.method === "PUT" ? json(channel) : undefined,
  );
  fireEvent.click(await screen.findByText("Bearbeiten"));
  fireEvent.change(screen.getByDisplayValue("Werkstatt"), {
    target: { value: "Keller" },
  });
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() =>
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(true),
  );
  const put = calls.find((c) => c.init?.method === "PUT")!;
  expect(put.url).toBe("/api/v1/channels/7");
  expect(JSON.parse(String(put.init?.body))).toEqual({
    kind: "ntfy",
    name: "Keller",
    target: "https://ntfy.sh/werkstatt",
    enabled: true,
    // An empty token field keeps the stored token.
    secret: null,
  });
});

it("names the reason when saving a channel fails", async () => {
  serve((c) => (c.init?.method === "PUT" ? json({}, 409) : undefined));
  fireEvent.click(await screen.findByText("Bearbeiten"));
  fireEvent.click(screen.getByText("Speichern"));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Eintrag ist doppelt",
  );
});

it("shows failed tests and removals", async () => {
  serve((c) =>
    c.init?.method === "POST" || c.init?.method === "DELETE"
      ? json({}, 500)
      : undefined,
  );
  vi.stubGlobal("confirm", () => true);
  fireEvent.click(await screen.findByText("Test senden"));
  expect(await screen.findByRole("alert")).toBeTruthy();
  fireEvent.click(screen.getByText("Löschen"));
  await vi.waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(2));
});

it("confirms a successful test delivery", async () => {
  serve((c) =>
    c.init?.method === "POST" ? json({ ...channel, ok: true }) : undefined,
  );
  fireEvent.click(await screen.findByText("Test senden"));
  expect((await screen.findByRole("status")).textContent).toContain(
    "Werkstatt",
  );
});
