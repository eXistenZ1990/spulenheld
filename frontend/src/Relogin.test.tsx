import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Relogin } from "./Relogin";

// jsdom does not implement the modal dialog methods.
const { showModal, close } = HTMLDialogElement.prototype;
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = vi.fn(function (
    this: HTMLDialogElement,
  ) {
    this.open = true;
  });
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  Object.assign(HTMLDialogElement.prototype, { showModal, close });
});

function show(done = () => {}) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <Relogin username="anna" done={done} />
    </QueryClientProvider>,
  );
}

it("covers other dialogs and cannot be dismissed", () => {
  const { unmount } = show();
  const dialog = screen.getByRole("dialog", {
    name: /Anmeldung ist abgelaufen/,
  }) as HTMLDialogElement;
  expect(dialog.showModal).toHaveBeenCalledTimes(1);
  expect(fireEvent(dialog, new Event("cancel", { cancelable: true }))).toBe(
    false,
  );
  // Escape would also close the dialog below, wherever the focus is.
  expect(fireEvent.keyDown(document.body, { key: "Escape" })).toBe(false);
  expect(fireEvent.keyDown(document.body, { key: "a" })).toBe(true);
  // Other close requests cannot be prevented a second time.
  dialog.close();
  expect(dialog.open).toBe(true);
  unmount();
  expect(dialog.open).toBe(false);
  expect(fireEvent.keyDown(document.body, { key: "Escape" })).toBe(true);
});

it("continues once the password is accepted", async () => {
  const done = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}")),
  );
  show(done);
  fireEvent.change(screen.getByLabelText(/Passwort/), {
    target: { value: "secret-password" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Anmelden" }));
  await vi.waitFor(() => expect(done).toHaveBeenCalledTimes(1));
});
