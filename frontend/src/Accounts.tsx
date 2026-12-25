import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Users as UsersIcon } from "lucide-react";
import { api, t } from "./data";
import { Button } from "./ui/button";

type Account = { id: number; username: string; role: string };
const roles = ["admin", "user", "reader"] as const;
const roleName = (role: string) =>
  t("role" + role.slice(0, 1).toUpperCase() + role.slice(1));

/** Admins add users, change roles and passwords and remove users. */
export function Users({ me }: { me: string }) {
  const client = useQueryClient();
  const accounts = useQuery<Account[]>({
    queryKey: ["users"],
    queryFn: () => api("users"),
  });
  const [note, setNote] = useState("");
  const change = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, string> }) =>
      body.delete
        ? api("users/" + id, "DELETE")
        : api("users/" + id, "PUT", body),
    onSuccess: (_, { body }) => {
      setNote(body.password ? t("passwordSet") : "");
      // An admin who gives up their own role loses the admin pages at once.
      if (body.role) client.invalidateQueries({ queryKey: ["session"] });
      return client.invalidateQueries({ queryKey: ["users"] });
    },
  });
  const add = useMutation({
    mutationFn: (body: Record<string, string>) => api("users", "POST", body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
  return (
    <article className="panel">
      <h2>
        <UsersIcon />
        {t("accounts")}
      </h2>
      <p>{t("accountsHint")}</p>
      <ul className="grid gap-3">
        {accounts.data?.map((a) => (
          <li key={a.id} className="grid gap-2">
            <div className="flex gap-2 flex-wrap items-center">
              <strong className="grow">{a.username}</strong>
              <select
                aria-label={t("role") + " " + a.username}
                value={a.role}
                disabled={change.isPending}
                onChange={(e) => {
                  // One key press changes a select, and only another admin
                  // could give the role back.
                  if (a.username !== me || confirm(t("ownRoleConfirm")))
                    change.mutate({ id: a.id, body: { role: e.target.value } });
                }}
              >
                {roles.map((r) => (
                  <option key={r} value={r}>
                    {roleName(r)}
                  </option>
                ))}
              </select>
              {a.username !== me && (
                <Button
                  variant="ghost"
                  disabled={change.isPending}
                  onClick={() =>
                    confirm(t("removeAccountConfirm")) &&
                    change.mutate({ id: a.id, body: { delete: "1" } })
                  }
                >
                  {t("removeAccount")}
                </Button>
              )}
            </div>
            <form
              className="flex gap-2 flex-wrap"
              onSubmit={(e) => {
                e.preventDefault();
                const form = e.currentTarget;
                const password = String(new FormData(form).get("password"));
                change.mutate(
                  { id: a.id, body: { password } },
                  { onSuccess: () => form.reset() },
                );
              }}
            >
              <input
                type="password"
                name="password"
                required
                minLength={10}
                autoComplete="new-password"
                aria-label={t("newPassword") + " " + a.username}
                placeholder={t("newPassword")}
              />
              <Button variant="secondary" disabled={change.isPending}>
                <KeyRound size={16} />
                {t("setPassword")}
              </Button>
            </form>
          </li>
        ))}
      </ul>
      {note && <p role="status">{note}</p>}
      {change.error && (
        <p role="alert">
          {change.error.message === t("conflict")
            ? t("lastAdmin")
            : change.error.message}
        </p>
      )}
      <form
        className="grid gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const f = new FormData(form);
          add.mutate(
            {
              username: String(f.get("username")),
              password: String(f.get("password")),
              role: String(f.get("role")),
            },
            { onSuccess: () => form.reset() },
          );
        }}
      >
        <b>{t("addAccount")}</b>
        <label>
          {t("username")}
          <input name="username" required autoComplete="off" />
        </label>
        <label>
          {t("password")}
          <input
            type="password"
            name="password"
            required
            minLength={10}
            placeholder={t("hint")}
            autoComplete="new-password"
          />
        </label>
        <label>
          {t("role")}
          <select name="role" defaultValue="user">
            {roles.map((r) => (
              <option key={r} value={r}>
                {roleName(r)}
              </option>
            ))}
          </select>
        </label>
        <div>
          <Button disabled={add.isPending}>{t("addAccount")}</Button>
        </div>
        {add.error && <p role="alert">{add.error.message}</p>}
      </form>
    </article>
  );
}

/** Every user changes their own password; other sign-ins end. */
export function OwnPassword() {
  const save = useMutation({
    mutationFn: (body: Record<string, string>) =>
      api("account/password", "POST", body),
  });
  return (
    <article className="panel">
      <h2>
        <KeyRound />
        {t("ownPassword")}
      </h2>
      <form
        className="grid gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const f = new FormData(form);
          save.mutate(
            {
              current: String(f.get("current")),
              password: String(f.get("password")),
            },
            { onSuccess: () => form.reset() },
          );
        }}
      >
        <label>
          {t("currentPassword")}
          <input
            type="password"
            name="current"
            required
            autoComplete="current-password"
          />
        </label>
        <label>
          {t("newPassword")}
          <input
            type="password"
            name="password"
            required
            minLength={10}
            placeholder={t("hint")}
            autoComplete="new-password"
          />
        </label>
        <div>
          <Button disabled={save.isPending}>{t("save")}</Button>
        </div>
        {save.isSuccess && <p role="status">{t("ownPasswordSaved")}</p>}
        {save.error && <p role="alert">{save.error.message}</p>}
      </form>
    </article>
  );
}
