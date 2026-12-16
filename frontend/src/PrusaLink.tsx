import { useMutation } from "@tanstack/react-query";
import { PlugZap, Thermometer } from "lucide-react";
import i18n from "i18next";
import { t, api } from "./data";
import { Button } from "./ui/button";

/** Live view of a Prusa printer, polled by the server. */
export type PrusaLive = {
  state: string;
  nozzle: number | null;
  bed: number | null;
  file: string;
  progress: number | null;
};

type ProbeResult =
  | {
      ok: true;
      printer: string;
      firmware: string;
      name: string;
      serial: string;
      mmu: boolean;
    }
  | { ok: false; reason: "auth" | "unreachable" };

type ProbeProps = {
  host: string;
  login: string;
  code: string;
  printerId?: number;
  /** Model name the user chose, to warn about a different printer. */
  model: string;
};

/** Printer states have labels; unknown future states show as reported. */
export function stateLabel(state: string): string {
  const key = "prusa_" + state;
  return i18n.exists(key) ? t(key) : state;
}

/** Whether the reported model (e.g. "MK4S") differs from the chosen one. */
export function otherModel(reported: string, chosen: string): boolean {
  const simple = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, "");
  const wanted = simple(chosen);
  return !!reported && !!wanted && !wanted.endsWith(simple(reported));
}

/** Reads version and info from PrusaLink; never controls the printer. */
export function PrusaProbe({
  host,
  login,
  code,
  printerId,
  model,
}: ProbeProps) {
  const probe = useMutation({
    mutationFn: (): Promise<ProbeResult> =>
      api("printers/probe", "POST", {
        host,
        login,
        code,
        printer_id: code ? null : (printerId ?? null),
      }),
  });
  const result = probe.data;
  const canProbe = !!host && (!!code || !!printerId);
  return (
    <div className="grid gap-2">
      <div>
        <Button
          type="button"
          variant="secondary"
          disabled={!canProbe || probe.isPending}
          onClick={() => probe.mutate()}
        >
          <PlugZap size={18} />
          {probe.isPending ? t("loading") : t("prusaProbe")}
        </Button>
      </div>
      {result?.ok && (
        <p role="status">
          {t("prusaProbeOk")}: {result.name || result.printer} ·{" "}
          {result.printer} · {result.firmware}
          {result.serial && ` · ${result.serial}`}
        </p>
      )}
      {result?.ok && otherModel(result.printer, model) && (
        <p role="alert">{t("prusaProbeOther")}</p>
      )}
      {result?.ok && result.mmu && <p>{t("prusaProbeMmu")}</p>}
      {result && !result.ok && (
        <p role="alert">
          {t(
            result.reason === "auth"
              ? "prusaProbeAuth"
              : "prusaProbeUnreachable",
          )}
        </p>
      )}
      {probe.error && <p role="alert">{probe.error.message}</p>}
    </div>
  );
}

/** State, file, progress and temperatures of a Prusa printer. */
export function PrusaStatus({ live }: { live: PrusaLive }) {
  const progress =
    live.progress === null ? "" : ` · ${Math.round(live.progress)} %`;
  return (
    <p className="flex gap-3 items-center flex-wrap">
      <b>{stateLabel(live.state)}</b>
      {live.file && (
        <span>
          {live.file}
          {progress}
        </span>
      )}
      {live.nozzle !== null && (
        <span className="flex items-center gap-1">
          <Thermometer size={16} aria-hidden="true" />
          {t("prusaNozzle")} {Math.round(live.nozzle)} °C
        </span>
      )}
      {live.bed !== null && (
        <span>
          {t("prusaBed")} {Math.round(live.bed)} °C
        </span>
      )}
    </p>
  );
}
