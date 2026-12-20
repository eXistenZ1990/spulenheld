import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Copy, RefreshCw } from "lucide-react";
import { t, api, date } from "./data";
import { Button } from "./ui/button";

export type ExternalLink = {
  connected: boolean;
  last: string | null;
  base: string | null;
};
type Props = {
  printerId: number;
  code: string | null;
  isAdmin: boolean;
  link?: ExternalLink | null;
};
const LOCAL = /^(localhost|127\.|\[::1\]$|::1$)/;

/** The base URL Moonraker and OctoPrint use; they append /api/v1/... */
export function externalUrl(code: string, origin = location.origin): string {
  return `${origin}/d/${code}`;
}

export function moonrakerSnippet(url: string): string {
  return `[spoolman]\nserver: ${url}\nsync_rate: 5`;
}

/** Address card of an external (Klipper / OctoPrint) printer. */
export function ExternalAddress({ printerId, code, isAdmin, link }: Props) {
  const client = useQueryClient();
  // The copied address; a new address no longer counts as copied.
  const [copied, setCopied] = useState<string | null>(null);
  const renew = useMutation({
    mutationFn: () => api(`printers/${printerId}/address`, "POST", {}),
    onSuccess: () => client.invalidateQueries({ queryKey: ["devices"] }),
  });
  if (!isAdmin || !code) return <p>{t("externalAdminOnly")}</p>;
  // PUBLIC_URL wins: the browser's own address may be one the printer cannot reach.
  const url = externalUrl(code, link?.base || location.origin);
  const local = !link?.base && LOCAL.test(location.hostname);
  const isCopied = copied === url;
  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(url);
    } catch {
      setCopied(null);
    }
  };
  const handleRenew = () => {
    if (confirm(t("externalRenewConfirm"))) renew.mutate();
  };
  return (
    <section className="grid gap-2" aria-label={t("externalAddress")}>
      <b>{t("externalAddress")}</b>
      <div className="flex gap-2 items-center flex-wrap">
        <code className="break-all">{url}</code>
        <Button type="button" variant="secondary" onClick={handleCopy}>
          <Copy size={16} />
          {isCopied ? t("externalCopied") : t("externalCopy")}
        </Button>
        <Button
          type="button"
          variant="ghost"
          disabled={renew.isPending}
          onClick={handleRenew}
        >
          <RefreshCw size={16} />
          {t("externalRenew")}
        </Button>
      </div>
      {local && <p role="alert">{t("externalLocal")}</p>}
      {link && (
        <p role="status">
          {link.connected ? t("externalConnected") : t("externalWaiting")}
          {link.last && ` · ${t("externalLast")} ${date(link.last)}`}
        </p>
      )}
      <p>{t("externalMoonraker")}</p>
      <pre className="break-all whitespace-pre-wrap">
        {moonrakerSnippet(url)}
      </pre>
      <p>{t("externalOctoPrint")}</p>
      <p>{t("externalBooking")}</p>
      {renew.error && <p role="alert">{renew.error.message}</p>}
    </section>
  );
}
