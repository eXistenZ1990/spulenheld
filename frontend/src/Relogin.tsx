import { useLayoutEffect, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, t } from "./data";
import { Button } from "./ui/button";

/**
 * Asks for the password again over the current page, so forms keep their input.
 *
 * A native modal is the only thing that covers other open dialogs, such as the
 * printer wizard or a price alert; everything below stays inert and mounted.
 */
export function Relogin({
  username,
  done,
}: {
  username: string;
  done: () => void;
}) {
  const client = useQueryClient();
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const node = dialog.current!;
    // Chrome closes a dialog opened without a click together with the one
    // below it, so Escape must not reach either of them.
    const swallow = (e: KeyboardEvent) => {
      if (e.key === "Escape") e.preventDefault();
    };
    // Other close requests, such as Android's back gesture, open it again.
    const reopen = () => node.isConnected && node.showModal();
    node.showModal();
    window.addEventListener("keydown", swallow, true);
    node.addEventListener("close", reopen);
    return () => {
      window.removeEventListener("keydown", swallow, true);
      node.removeEventListener("close", reopen);
      node.close();
    };
  }, []);
  const auth = useMutation({
    mutationFn: (password: string) =>
      api("login", "POST", { username, password }),
    onSuccess: async () => {
      done();
      await client.invalidateQueries();
    },
  });
  return (
    <dialog
      ref={dialog}
      className="relogin"
      aria-labelledby="relogin-title"
      onCancel={(e) => e.preventDefault()}
    >
      <form
        className="panel grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          auth.mutate(String(new FormData(e.currentTarget).get("password")));
        }}
      >
        <p id="relogin-title">{t("expired")}</p>
        <label>
          {t("password")} · {username}
          <input
            type="password"
            name="password"
            required
            autoFocus
            autoComplete="current-password"
          />
        </label>
        {auth.error && <p role="alert">{auth.error.message}</p>}
        <div className="flex gap-2 flex-wrap">
          <Button disabled={auth.isPending}>{t("login")}</Button>
          <Button
            type="button"
            variant="ghost"
            onClick={() => window.location.reload()}
          >
            {t("logout")}
          </Button>
        </div>
      </form>
    </dialog>
  );
}
