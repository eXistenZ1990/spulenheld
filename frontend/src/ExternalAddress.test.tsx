import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import {
  ExternalAddress,
  externalUrl,
  moonrakerSnippet,
} from "./ExternalAddress";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(ui: ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>,
  );
}

function stubFetch() {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      return new Response(JSON.stringify({ external_code: "new" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

it("builds the address and the moonraker.conf block", () => {
  const url = externalUrl("abc234defg", "http://spulenheld:8080");
  expect(url).toBe("http://spulenheld:8080/d/abc234defg");
  expect(moonrakerSnippet(url)).toBe(
    "[spoolman]\nserver: http://spulenheld:8080/d/abc234defg\nsync_rate: 5",
  );
});

it("hides the address from users who are not admins", () => {
  show(<ExternalAddress printerId={1} code={null} isAdmin={false} />);
  expect(screen.getByText(/nur Admins|only admins/i)).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

it("copies the address", async () => {
  const writeText = vi.fn(async () => undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  show(<ExternalAddress printerId={1} code="abc234defg" isAdmin />);
  fireEvent.click(screen.getByRole("button", { name: /kopieren|copy/i }));
  await screen.findByText(/Kopiert|Copied/);
  expect(writeText).toHaveBeenCalledWith(externalUrl("abc234defg"));
});

it("asks before replacing the address", async () => {
  const calls = stubFetch();
  const ask = vi.fn(() => false);
  vi.stubGlobal("confirm", ask);
  show(<ExternalAddress printerId={3} code="abc234defg" isAdmin />);
  const renew = screen.getByRole("button", {
    name: /neu erzeugen|new address/i,
  });
  fireEvent.click(renew);
  expect(ask).toHaveBeenCalledOnce();
  expect(calls).toHaveLength(0);
  ask.mockReturnValue(true);
  fireEvent.click(renew);
  await vi.waitFor(() => expect(calls).toHaveLength(1));
  expect(calls[0].url).toContain("printers/3/address");
  expect(calls[0].init?.method).toBe("POST");
});

it("does not show an old address as copied after a new one", async () => {
  const writeText = vi.fn(async () => undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  const client = new QueryClient();
  const { rerender } = render(
    <QueryClientProvider client={client}>
      <ExternalAddress printerId={1} code="abc234defg" isAdmin />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: /kopieren|copy/i }));
  await screen.findByText(/Kopiert|Copied/);
  rerender(
    <QueryClientProvider client={client}>
      <ExternalAddress printerId={1} code="xyz234defg" isAdmin />
    </QueryClientProvider>,
  );
  expect(screen.queryByText(/Kopiert|Copied/)).toBeNull();
});

it("shows the link state, prefers the public address and warns about localhost", () => {
  stubFetch();
  show(
    <ExternalAddress
      printerId={1}
      code="abc234defg"
      isAdmin
      link={{ connected: true, last: "2026-12-20T10:00:00", base: null }}
    />,
  );
  expect(screen.getByText(/Moonraker ist verbunden/)).toBeTruthy();
  // jsdom serves the page from localhost, which the printer cannot reach.
  expect(
    screen.getByText(/localhost/, { selector: "[role=alert]" }),
  ).toBeTruthy();
  cleanup();
  show(
    <ExternalAddress
      printerId={1}
      code="abc234defg"
      isAdmin
      link={{ connected: false, last: null, base: "https://spulen.example" }}
    />,
  );
  expect(screen.getByText("https://spulen.example/d/abc234defg")).toBeTruthy();
  expect(screen.getByText(/Noch keine Verbindung/)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});
