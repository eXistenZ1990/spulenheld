import { TriangleAlert } from "lucide-react";
import { lookup, t, title, type Inventory } from "./data";

export type CheckItem = {
  slot_id: number | null;
  spool_id: number | null;
  material: string;
  color: string;
  planned: number;
  needed: number;
  remaining: number | null;
  state: "ok" | "short" | "backup" | "unknown";
  backup: number[];
};
export type Check = {
  status: CheckItem["state"];
  reason?: "file" | "slot" | "error";
  items: CheckItem[];
};
type Props = { check: Check; data: Inventory };

const STATUS = {
  ok: "checkOk",
  short: "checkShort",
  backup: "checkBackup",
  unknown: "checkUnknown",
} as const;
const REASON = { file: "checkFile", slot: "checkSlot", error: "checkError" };

export function fill(text: string, values: Record<string, string | number>) {
  return text.replace(/\{(\w+)\}/g, (all, key: string) =>
    key in values ? String(values[key]) : all,
  );
}

export function spoolName(data: Inventory, id: number | null): string {
  const row = lookup(data, "spools", id);
  return row ? `${row.number} · ${title(data, "spools", row)}` : `#${id}`;
}

const grams = (value: number) =>
  value.toLocaleString(localStorage.lang || "de", { maximumFractionDigits: 1 });

export function needText(data: Inventory, item: CheckItem): string {
  return fill(t("checkNeed"), {
    spool: spoolName(data, item.spool_id),
    remaining: grams(item.remaining ?? 0),
    needed: grams(item.needed),
  });
}

/** Result of the filament check of a running print. It only warns, nothing is booked. */
export function FilamentCheck({ check, data }: Props) {
  const warn = check.status === "short" || check.status === "backup";
  const reason = check.reason && check.status === "unknown";
  const tight = check.items.filter(
    (i) => i.state === "short" || i.state === "backup",
  );
  return (
    <div className="grid gap-1">
      <span
        className={"badge check " + check.status}
        role={check.status === "short" ? "alert" : undefined}
      >
        {warn && <TriangleAlert size={14} aria-hidden />}
        {t(STATUS[check.status])}
        {reason && ` · ${t(REASON[check.reason!])}`}
      </span>
      {tight.map((item) => (
        <p key={`${item.slot_id}-${item.spool_id}`}>
          {needText(data, item)}
          {item.state === "backup" &&
            ` · ${fill(t("checkSpare"), {
              spools: item.backup.map((id) => spoolName(data, id)).join(", "),
            })}`}
        </p>
      ))}
    </div>
  );
}
