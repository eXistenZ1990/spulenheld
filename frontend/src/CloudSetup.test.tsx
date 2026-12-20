import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { CloudAccount, ModeChoice, cloudProblem } from "./CloudSetup";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function wrap(node: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>{node}</QueryClientProvider>,
  );
}

it("explains the connection modes of a Bambu model with pros and cons", () => {
  const change = vi.fn();
  render(<ModeChoice value="local" onChange={change} protocol="bambu" />);
  expect(screen.getAllByText(/Vorteile|Pros/)).toHaveLength(2);
  expect(screen.getAllByText(/Nachteile|Cons/)).toHaveLength(2);
  fireEvent.click(screen.getAllByRole("radio")[1]);
  expect(change).toHaveBeenCalledWith("cloud");
});

it("offers PrusaLink only for Prusa models", () => {
  const change = vi.fn();
  const { unmount } = render(
    <ModeChoice value="prusalink" onChange={change} protocol="prusalink" />,
  );
  expect(screen.getAllByRole("radio")).toHaveLength(1);
  expect(screen.getByText("PrusaLink")).toBeTruthy();
  unmount();
  // Manual entry: every linked mode.
  render(<ModeChoice value="local" onChange={change} />);
  expect(screen.getAllByRole("radio")).toHaveLength(3);
  fireEvent.click(screen.getAllByRole("radio")[2]);
  expect(change).toHaveBeenCalledWith("prusalink");
});

it("names lockouts and expired tokens clearly", () => {
  expect(cloudProblem({ status: "online", message: "", retry_at: null })).toBe(
    null,
  );
  expect(
    cloudProblem({ status: "expired", message: "", retry_at: null }),
  ).toMatch(/abgelaufen|expired/);
  expect(
    cloudProblem({ status: "blocked", message: "http", retry_at: 2e9 }),
  ).toMatch(/gesperrt|blocked/);
});

it("asks for the emailed code and never resends the password", async () => {
  const sent: object[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      if (init.method === "POST") {
        sent.push(JSON.parse(String(init.body)));
        return new Response(
          JSON.stringify(
            sent.length === 1 ? { code_required: true } : { id: 4 },
          ),
          { status: sent.length === 1 ? 202 : 201 },
        );
      }
      return new Response("[]", { status: 200 });
    }),
  );
  const account = vi.fn();
  wrap(
    <CloudAccount accountId={null} onAccount={account} onDevice={vi.fn()} />,
  );
  const inputs = screen.getAllByRole("textbox");
  fireEvent.change(inputs[0], { target: { value: "me@example.com" } });
  fireEvent.change(document.querySelector("input[type=password]")!, {
    target: { value: "pw" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Anmelden|Sign in/ }));
  await screen.findByRole("status");
  fireEvent.change(screen.getAllByRole("textbox")[1], {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Anmelden|Sign in/ }));
  await waitFor(() => expect(account).toHaveBeenCalledWith(4));
  expect(sent[1]).toEqual({
    email: "me@example.com",
    region: "eu",
    code: "123456",
  });
});

it("removes an unused account and signs an expired one in with its address", async () => {
  const calls: { url: string; method?: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, method: init?.method });
      if (init?.method === "DELETE") return new Response(null, { status: 204 });
      return new Response(
        JSON.stringify([
          { id: 3, email: "old@example.com", region: "eu", status: "expired" },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }),
  );
  vi.stubGlobal("confirm", () => true);
  const account = vi.fn();
  wrap(<CloudAccount accountId={3} onAccount={account} onDevice={vi.fn()} />);
  const email = (await screen.findByDisplayValue(
    "old@example.com",
  )) as HTMLInputElement;
  expect(email.type).toBe("email");
  fireEvent.click(screen.getByRole("button", { name: "Konto entfernen" }));
  await waitFor(() => expect(account).toHaveBeenCalledWith(null));
  expect(
    calls.some(
      (c) => c.method === "DELETE" && c.url.endsWith("cloud/accounts/3"),
    ),
  ).toBe(true);
});
