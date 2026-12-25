import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { pageRole, signedIn } from "./session";
import { useLive } from "./Printers";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const anna = { username: "anna", role: "admin" };

it("keeps the page when a session ends while it is open", () => {
  // Signed in: nothing to ask.
  expect(signedIn(anna, undefined, false)).toEqual({ user: anna, lost: false });
  // The server forgot the session: ask for the password over the page.
  expect(signedIn(null, anna, false)).toEqual({ user: anna, lost: true });
  // Never signed in on this page: the sign-in page.
  expect(signedIn(null, undefined, false)).toEqual({
    user: undefined,
    lost: false,
  });
  // A reset installation asks for a new admin instead.
  expect(signedIn(null, anna, true)).toEqual({ user: undefined, lost: false });
});

it("keeps the role of an open page while the connection is down", () => {
  const cached = { username: "anna", role: "reader" };
  expect(pageRole(anna, anna, false)).toBe("admin");
  // The offline copy always says "reader"; open forms must not vanish.
  expect(pageRole(cached, anna, true)).toBe("admin");
  // A page loaded offline knows no other role and stays read-only.
  expect(pageRole(cached, undefined, true)).toBe("reader");
  expect(pageRole(undefined, undefined, false)).toBe("reader");
});

it("reconnects the live socket after a refused connection", () => {
  vi.useFakeTimers();
  const sockets: { onclose?: (e: { code: number }) => void }[] = [];
  vi.stubGlobal(
    "WebSocket",
    class {
      onclose?: (e: { code: number }) => void;
      onmessage?: unknown;
      constructor() {
        sockets.push(this);
      }
      close() {}
    },
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ user: anna }))),
  );
  function Live() {
    useLive(true);
    return null;
  }
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Live />
    </QueryClientProvider>,
  );
  expect(sockets).toHaveLength(1);
  // Policy violation: an ended session or a proxy rewriting the origin.
  sockets[0].onclose?.({ code: 1008 });
  vi.advanceTimersByTime(30_000);
  expect(sockets).toHaveLength(2);
});
