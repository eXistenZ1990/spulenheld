import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cloud, Network, Unplug, Waypoints, Wifi } from "lucide-react";
import { t, api } from "./data";
import { Button } from "./ui/button";

export type Connection = "local" | "cloud" | "none" | "external" | "prusalink";
/** Protocol of a catalog model; null for vendors without one here. */
export type Protocol = "bambu" | "prusalink" | null;
/** Connections without a device link here: no serial, host or AMS. */
export const unlinked = (c: Connection) => c === "none" || c === "external";
export type CloudState = {
  status: string;
  message: string;
  retry_at: number | null;
};
export type CloudDevice = {
  serial: string;
  name: string;
  model: string;
  online: boolean;
};
type Account = {
  id: number;
  email: string;
  region: string;
  status: string;
  retry_at: number | null;
};
const regions = {
  eu: "cloudRegionEu",
  us: "cloudRegionUs",
  cn: "cloudRegionCn",
};

/** Explain why the cloud link is down, or null while it works. */
export function cloudProblem(state: CloudState | null | undefined) {
  if (!state || !["expired", "blocked", "error"].includes(state.status))
    return null;
  const text = t("cloud_" + state.status);
  if (state.status === "expired" || !state.retry_at) return text;
  const at = new Date(state.retry_at * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
  return `${text} ${t("cloudRetry")}: ${at}`;
}

/**
 * Connection modes with pros and cons. `allowNone` offers the unlinked modes
 * (none, external); `allowLinked` the linked modes (Bambu local and cloud,
 * PrusaLink) that fit the model's protocol.
 */
export function ModeChoice({
  value,
  onChange,
  allowNone = false,
  allowLinked = true,
  protocol,
}: {
  value: Connection;
  onChange: (mode: Connection) => void;
  allowNone?: boolean;
  allowLinked?: boolean;
  /** The chosen model's protocol; undefined (manual entry) offers both. */
  protocol?: Protocol;
}) {
  const modes = [
    { mode: "local", Icon: Network, title: "modeLocal", prefix: "local" },
    { mode: "cloud", Icon: Cloud, title: "modeCloud", prefix: "cloud" },
    { mode: "prusalink", Icon: Wifi, title: "modePrusa", prefix: "prusalink" },
    {
      mode: "external",
      Icon: Waypoints,
      title: "modeExternal",
      prefix: "external",
    },
    { mode: "none", Icon: Unplug, title: "modeNone", prefix: "none" },
  ] as const;
  return (
    <fieldset className="modes">
      <legend>{t("connection")}</legend>
      {modes
        .filter(({ mode }) =>
          unlinked(mode) ? allowNone : allowLinked && speaks(mode, protocol),
        )
        .map(({ mode, Icon, title, prefix }) => (
          <label
            key={mode}
            className={"mode" + (value === mode ? " chosen" : "")}
          >
            <span className="flex items-center gap-2">
              <input
                type="radio"
                name="connection"
                checked={value === mode}
                onChange={() => onChange(mode)}
              />
              <Icon size={18} />
              <b>{t(title)}</b>
            </span>
            <small>
              <b>{t("pros")}:</b> {t(prefix + "Pros")}
            </small>
            <small>
              <b>{t("cons")}:</b> {t(prefix + "Cons")}
            </small>
          </label>
        ))}
    </fieldset>
  );
}

/** Whether a linked mode fits the model's protocol. */
export function speaks(mode: Connection, protocol?: Protocol) {
  if (protocol === undefined) return true;
  return mode === "prusalink" ? protocol === "prusalink" : protocol === "bambu";
}

function SignIn({
  onDone,
  email = "",
  region = "eu",
}: {
  onDone: (id: number) => void;
  email?: string;
  region?: string;
}) {
  const client = useQueryClient();
  // An expired account signs in again with its own address and region.
  const [form, set] = useState({
    email,
    password: "",
    region,
    code: "",
  });
  const [codeStep, setCodeStep] = useState(false);
  const signIn = useMutation({
    mutationFn: (): Promise<{ id?: number; code_required?: boolean }> =>
      api(
        "cloud/accounts",
        "POST",
        codeStep
          ? { email: form.email, region: form.region, code: form.code }
          : { email: form.email, region: form.region, password: form.password },
      ),
    onSuccess: (result) => {
      set((f) => ({ ...f, password: "", code: "" }));
      if (result.code_required) return setCodeStep(true);
      setCodeStep(false);
      client.invalidateQueries({ queryKey: ["cloud-accounts"] });
      if (result.id) onDone(result.id);
    },
  });
  return (
    <div className="grid gap-3">
      <div className="pair">
        <label>
          {t("cloudEmail")}
          <input
            type="email"
            autoComplete="username"
            value={form.email}
            readOnly={codeStep}
            onChange={(e) => set({ ...form, email: e.target.value })}
          />
        </label>
        <label>
          {t("cloudRegion")}
          <select
            value={form.region}
            disabled={codeStep}
            onChange={(e) => set({ ...form, region: e.target.value })}
          >
            {Object.entries(regions).map(([value, label]) => (
              <option key={value} value={value}>
                {t(label)}
              </option>
            ))}
          </select>
        </label>
        {codeStep ? (
          <label>
            {t("cloudCode")}
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              value={form.code}
              onChange={(e) => set({ ...form, code: e.target.value.trim() })}
            />
          </label>
        ) : (
          <label>
            {t("cloudPassword")}
            <input
              type="password"
              autoComplete="current-password"
              value={form.password}
              onChange={(e) => set({ ...form, password: e.target.value })}
            />
          </label>
        )}
      </div>
      {codeStep && <p role="status">{t("cloudCodeSent")}</p>}
      <p>{t("cloudPasswordNote")}</p>
      {signIn.error && <p role="alert">{signIn.error.message}</p>}
      <div className="flex gap-2">
        <Button
          type="button"
          variant="secondary"
          disabled={
            signIn.isPending ||
            !form.email ||
            !(codeStep ? form.code : form.password)
          }
          onClick={() => signIn.mutate()}
        >
          {signIn.isPending ? t("loading") : t("cloudSignIn")}
        </Button>
        {codeStep && (
          <Button
            type="button"
            variant="ghost"
            onClick={() => setCodeStep(false)}
          >
            {t("back")}
          </Button>
        )}
      </div>
    </div>
  );
}

export function CloudAccount({
  accountId,
  selectedSerial,
  importOnly = false,
  onAccount,
  onDevice,
}: {
  accountId: number | null;
  selectedSerial?: string;
  importOnly?: boolean;
  onAccount: (id: number | null) => void;
  onDevice: (device: CloudDevice) => void;
}) {
  const accounts = useQuery({
    queryKey: ["cloud-accounts"],
    queryFn: (): Promise<Account[]> => api("cloud/accounts"),
  });
  const list = useMutation({
    mutationFn: (): Promise<CloudDevice[]> =>
      api(`cloud/accounts/${accountId}/devices`),
  });
  const client = useQueryClient();
  const chosen = accounts.data?.find((a) => a.id === accountId);
  const signIn = !chosen || chosen.status === "expired";
  // Printers still using the account refuse the removal (409).
  const remove = useMutation({
    mutationFn: () => api(`cloud/accounts/${accountId}`, "DELETE"),
    onSuccess: () => {
      onAccount(null);
      return client.invalidateQueries({ queryKey: ["cloud-accounts"] });
    },
  });
  return (
    <section className="grid gap-3">
      <label>
        {t("cloudAccount")}
        <select
          value={accountId ?? ""}
          onChange={(e) => {
            // Devices belong to the previous account; never offer them again.
            list.reset();
            onAccount(e.target.value ? Number(e.target.value) : null);
          }}
        >
          <option value="">{t("cloudNewAccount")}</option>
          {accounts.data?.map((a) => (
            <option key={a.id} value={a.id}>
              {a.email} · {t(regions[a.region as keyof typeof regions])}
            </option>
          ))}
        </select>
      </label>
      {chosen && cloudProblem({ ...chosen, message: "" }) && (
        <p role="alert">{cloudProblem({ ...chosen, message: "" })}</p>
      )}
      {signIn && (
        <SignIn
          key={chosen?.id ?? "new"}
          onDone={onAccount}
          email={chosen?.email}
          region={chosen?.region}
        />
      )}
      {chosen && (
        <div>
          <Button
            type="button"
            variant="ghost"
            disabled={remove.isPending}
            onClick={() => confirm(t("cloudRemoveConfirm")) && remove.mutate()}
          >
            {t("cloudRemove")}
          </Button>
          {remove.error && (
            <p role="alert">
              {remove.error.message === t("conflict")
                ? t("cloudRemoveInUse")
                : remove.error.message}
            </p>
          )}
        </div>
      )}
      {chosen && !signIn && (
        <>
          <Button
            type="button"
            variant="secondary"
            disabled={list.isPending}
            onClick={() => list.mutate()}
          >
            <Cloud />
            {list.isPending ? t("loading") : t("cloudDevices")}
          </Button>
          {list.data?.map((d) => (
            <Button
              key={d.serial}
              aria-pressed={selectedSerial === d.serial}
              type="button"
              variant="secondary"
              onClick={() => onDevice(d)}
            >
              {d.name} · {d.model} · {t(d.online ? "online" : "offline")}
            </Button>
          ))}
          {list.data?.length === 0 && <p>{t("none")}</p>}
          {list.error && <p role="alert">{list.error.message}</p>}
        </>
      )}
      {!importOnly && !selectedSerial && <p>{t("cloudSerialHint")}</p>}
    </section>
  );
}
