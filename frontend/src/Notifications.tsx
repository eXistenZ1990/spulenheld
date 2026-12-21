import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { api, t } from "./data";
import { Button } from "./ui/button";

type Kind = "webhook" | "ntfy" | "email";
export type Channel = {
  id: number;
  kind: Kind;
  name: string;
  target: string;
  enabled: boolean;
  secret: boolean;
  status: string;
  checked: string | null;
};
type Form = {
  kind: Kind;
  name: string;
  target: string;
  secret: string;
  enabled: boolean;
};
const blank: Form = {
  kind: "ntfy",
  name: "",
  target: "",
  secret: "",
  enabled: true,
};

function Editor({ channel, close }: { channel?: Channel; close: () => void }) {
  const client = useQueryClient();
  // Only the fields the server accepts: it refuses unknown ones such as id.
  const [form, setForm] = useState<Form>(
    channel
      ? {
          kind: channel.kind,
          name: channel.name,
          target: channel.target,
          enabled: channel.enabled,
          secret: "",
        }
      : blank,
  );
  const save = useMutation({
    mutationFn: () =>
      api(
        channel ? "channels/" + channel.id : "channels",
        channel ? "PUT" : "POST",
        {
          kind: form.kind,
          name: form.name,
          target: form.target,
          enabled: form.enabled,
          // An empty field keeps the stored token when editing.
          secret: form.secret || (channel ? null : ""),
        },
      ),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["channels"] });
      close();
    },
  });
  const mail = form.kind === "email";
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <div className="pair">
        <label>
          {t("kind")}
          <select
            value={form.kind}
            onChange={(e) => setForm({ ...form, kind: e.target.value as Kind })}
          >
            {(["ntfy", "webhook", "email"] as const).map((k) => (
              <option key={k} value={k}>
                {t(k)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("name")}
          <input
            required
            maxLength={120}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </label>
      </div>
      <label>
        {t(mail ? "targetMail" : "targetUrl")}
        <input
          required
          type={mail ? "email" : "url"}
          placeholder={mail ? "" : "https://ntfy.sh/…"}
          value={form.target}
          onChange={(e) => setForm({ ...form, target: e.target.value })}
        />
      </label>
      {!mail && (
        <label>
          {t("token")}
          <input
            type="password"
            autoComplete="new-password"
            placeholder={channel?.secret ? t("keep") : ""}
            value={form.secret}
            onChange={(e) => setForm({ ...form, secret: e.target.value })}
          />
        </label>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={form.enabled}
          onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
        />
        {t("enabled")}
      </label>
      {save.error && <p role="alert">{save.error.message}</p>}
      <div className="flex gap-2 flex-wrap">
        <Button disabled={save.isPending}>{t("save")}</Button>
        <Button type="button" variant="ghost" onClick={close}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

/** The server's failure kind in words; older entries keep their raw name. */
export function failure(status: string) {
  const key = "channel_" + status;
  return t(key) === key ? status : t(key);
}

function Status({ channel }: { channel: Channel }) {
  if (!channel.status) return null;
  const ok = channel.status === "ok";
  return (
    <span className={"badge " + (ok ? "booked" : "review")}>
      {ok
        ? t("channelOk")
        : `${t("channelError")} · ${failure(channel.status)}`}
    </span>
  );
}

export function Notifications() {
  const client = useQueryClient();
  const [editing, setEditing] = useState<Channel | "new" | null>(null);
  const channels = useQuery<{ channels: Channel[]; smtp: boolean }>({
    queryKey: ["channels"],
    queryFn: () => api("channels"),
  });
  const refresh = () => client.invalidateQueries({ queryKey: ["channels"] });
  const test = useMutation<Channel & { ok: boolean }, Error, number>({
    mutationFn: (id: number) => api(`channels/${id}/test`, "POST"),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => api("channels/" + id, "DELETE"),
    onSuccess: refresh,
  });
  // Feedback for the last test, also when the badge did not change.
  const tested = test.data && (
    <p role={test.data.ok ? "status" : "alert"}>
      {test.data.ok
        ? `${t("testSent")}: ${test.data.name}`
        : `${t("channelError")} · ${failure(test.data.status)}`}
    </p>
  );
  const list = channels.data?.channels ?? [];
  return (
    <article className="panel">
      <h2>
        <Bell />
        {t("notifications")}
      </h2>
      <p>{t("notifyHint")}</p>
      {channels.data && !channels.data.smtp && <p>{t("smtpMissing")}</p>}
      {channels.error && <p role="alert">{t("failed")}</p>}
      {channels.data && !list.length && <p>{t("noChannels")}</p>}
      {tested}
      {test.error && <p role="alert">{test.error.message}</p>}
      {remove.error && <p role="alert">{remove.error.message}</p>}
      <ul className="jobs">
        {list.map((c) => (
          <li key={c.id}>
            {editing !== "new" && editing?.id === c.id ? (
              <Editor channel={c} close={() => setEditing(null)} />
            ) : (
              <>
                <div className="flex gap-3 flex-wrap items-baseline">
                  <strong className="grow">
                    {c.name} · {t(c.kind)}
                  </strong>
                  {!c.enabled && <span className="badge">{t("inactive")}</span>}
                  <Status channel={c} />
                </div>
                <p className="break-all">{c.target}</p>
                <div className="flex gap-2 flex-wrap">
                  <Button
                    variant="secondary"
                    disabled={test.isPending}
                    onClick={() => test.mutate(c.id)}
                  >
                    {t("sendTest")}
                  </Button>
                  <Button variant="secondary" onClick={() => setEditing(c)}>
                    {t("edit")}
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => confirm(t("confirm")) && remove.mutate(c.id)}
                  >
                    {t("remove")}
                  </Button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
      {editing === "new" ? (
        <Editor close={() => setEditing(null)} />
      ) : (
        <Button onClick={() => setEditing("new")}>{t("addChannel")}</Button>
      )}
    </article>
  );
}
