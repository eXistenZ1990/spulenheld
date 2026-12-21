import { useLayoutEffect, useEffect, useRef, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, Check, Printer, X } from "lucide-react";
import { t, EXPIRED } from "./data";
import { Button } from "./ui/button";
import "./printerDialog.css";

const stages = [
  "model",
  "connection",
  "printerDetails",
  "printerReview",
] as const;
export type PrinterStep = (typeof stages)[number];

export function PrinterDialog({
  step,
  hasCatalog,
  cloudImport,
  change,
  close,
  save,
  busy,
  blocked,
  error,
  dirty = false,
  children,
}: {
  step: PrinterStep;
  hasCatalog: boolean;
  cloudImport: boolean;
  change: (step: PrinterStep) => void;
  close: () => void;
  save: () => void;
  busy: boolean;
  blocked: boolean;
  error?: string;
  /** Typed-in values that closing would throw away. */
  dirty?: boolean;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const steps = hasCatalog || cloudImport ? stages : stages.slice(1);
  const index = steps.indexOf(step);
  const next = steps[index + 1];
  const previous = steps[index - 1];
  // A stray Escape or click must not throw away a filled-in draft.
  const leave = () => {
    if (!dirty || confirm(t("discardSetup"))) close();
  };
  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  useEffect(() => {
    window.addEventListener(EXPIRED, close);
    return () => window.removeEventListener(EXPIRED, close);
  }, [close]);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [step]);
  return (
    <dialog
      ref={dialog}
      className="printer-setup"
      aria-labelledby="setup-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) leave();
      }}
    >
      <div className="setup-top">
        <div className="flex items-center gap-3">
          <span className="setup-icon">
            <Printer size={23} />
          </span>
          <h2 id="setup-title" className="grow">
            {t("addPrinter")}
          </h2>
          <Button
            type="button"
            disabled={busy}
            variant="ghost"
            aria-label={t("closeSetup")}
            onClick={leave}
          >
            <X size={20} />
          </Button>
        </div>
        <ol>
          {steps.map((label, i) => (
            <li
              key={label}
              aria-current={label === step ? "step" : undefined}
              className={i < index ? "done" : ""}
            >
              <span>{i < index ? <Check size={15} /> : i + 1}</span>
              {t(
                label === "model"
                  ? "setupStart"
                  : label === "connection"
                    ? cloudImport
                      ? "cloudAccount"
                      : "setupLink"
                    : label,
              )}
            </li>
          ))}
        </ol>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (busy || blocked || step === "model") return;
          if (next) change(next);
          else save();
        }}
      >
        <div className="setup-scroll" key={step}>
          <h3
            className={step === "model" ? "sr-only" : undefined}
            ref={heading}
            tabIndex={-1}
          >
            {t(
              cloudImport && step === "connection"
                ? "cloudChoose"
                : "setup_" + step,
            )}
          </h3>
          {children}
        </div>
        <div className="setup-bottom">
          {error && <p role="alert">{error}</p>}
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={leave}
            >
              {t("cancel")}
            </Button>
            <div className="grow" />
            {previous && (
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => change(previous)}
              >
                <ArrowLeft size={17} />
                {t("back")}
              </Button>
            )}
            {step !== "model" && (
              <Button key={step} type="submit" disabled={busy || blocked}>
                {busy ? t("loading") : next ? t("setupNext") : t("save")}
                {next ? <ArrowRight size={17} /> : <Check size={17} />}
              </Button>
            )}
          </div>
        </div>
      </form>
    </dialog>
  );
}
