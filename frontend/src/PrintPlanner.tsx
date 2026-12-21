import { readPlates, required, type Machine, type Plate } from "./amsPlan";
import { AmsPlan } from "./AmsPlanView";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Calculator, ChevronDown, FileUp, ArrowUpRight } from "lucide-react";
import { grams, inStock, place, title, t, type Inventory } from "./data";
import { Filament } from "./Filament";
import "./planner.css";

type Props = {
  data: Inventory;
  limits: { reserve_pct: number; reserve_grams: number };
  dry: number[];
  machines?: Machine[];
};

// Read slicer comments only. Reject per-tool lists and conflicting estimates.
export function slicedWeight(text: string) {
  const lines = text
    .split(/\r?\n/)
    .filter((line) => /^\s*;\s*filament used \[g\]/i.test(line));
  const weights = lines.map((line) =>
    Number(
      line.match(
        /^\s*;\s*filament used \[g\]\s*[:=]\s*(\d+(?:\.\d+)?)\s*$/i,
      )?.[1],
    ),
  );
  const value = weights[0];
  return value >= 0.000001 && value <= 1e6 && weights.every((w) => w === value)
    ? Math.ceil(Number(value + "e2")) / 100
    : null;
}

export function PrintPlanner(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <section className="panel planner">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Calculator size={21} />
        {t("planTitle")}
        <ChevronDown size={18} />
      </button>
      {open && <Plan {...props} />}
    </section>
  );
}

function Plan({ data, limits, dry, machines = [] }: Props) {
  const [plates, setPlates] = useState<Plate[]>([]);
  const [limit, setLimit] = useState(5);
  const [amount, setAmount] = useState("");
  const [material, setMaterial] = useState("");
  const [fileState, setFileState] = useState("");
  async function read(file: File) {
    setPlates([]);
    setAmount("");
    setFileState("planReading");
    try {
      if (/\.3mf$/i.test(file.name)) {
        setPlates(await readPlates(file));
        setFileState("");
        return;
      }
      const size = 256 * 1024;
      const head = await file.slice(0, size).text();
      const tail = file.size > size ? await file.slice(-size).text() : "";
      // Drop partial lines at the window edges.
      const weight = slicedWeight(
        file.size <= size
          ? head
          : head.slice(0, head.lastIndexOf("\n") + 1) +
              "\n" +
              tail.slice(tail.indexOf("\n") + 1),
      );
      if (weight) {
        setAmount(String(weight));
        setFileState("planRead");
        return;
      }
    } catch {
      /* Use the manual entry fallback for unreadable files. */
    }
    setFileState(/\.3mf$/i.test(file.name) ? "planZipError" : "planError");
  }
  const products = new Map(data.products.map((p) => [p.id, p]));
  const stock = data.spools.filter(inStock).flatMap((row) => {
    const product = products.get(row.product_id);
    return product
      ? [
          {
            row,
            product,
            left: Number(row.remaining),
            warning: dry.includes(Number(row.id)),
          },
        ]
      : [];
  });
  const materials = [
    ...new Set(stock.map((s) => String(s.product.material))),
  ].sort();
  const used = Number(amount.replace(",", "."));
  const valid = /^\d+(?:[.,]\d{1,2})?$/.test(amount) && used > 0 && used <= 1e6;
  const needed = required(used, limits);
  const matches = stock.filter(
    (s) => !material || s.product.material === material,
  );
  const fits = matches
    .filter((s) => s.left >= needed)
    .sort((a, b) => Number(a.warning) - Number(b.warning) || a.left - b.left);
  const results = fits.length
    ? fits
    : matches.sort((a, b) => b.left - a.left).slice(0, 1);
  const money = new Intl.NumberFormat(localStorage.lang || "de", {
    style: "currency",
    currency: "EUR",
  });
  return (
    <div className="plan-body">
      <p>{t("planHint")}</p>
      <div className="plan-inputs">
        {plates.length ? (
          <button
            type="button"
            className="cursor-pointer underline self-center"
            onClick={() => setPlates([])}
          >
            {t("planManual")}
          </button>
        ) : (
          <>
            <label>
              {t("planAmount")}
              <input
                inputMode="decimal"
                placeholder="125"
                value={amount}
                disabled={fileState === "planReading"}
                onChange={(e) => {
                  setPlates([]);
                  setAmount(e.target.value);
                  setFileState("");
                }}
              />
            </label>
            <label>
              {t("material")}
              <select
                value={material}
                onChange={(e) => setMaterial(e.target.value)}
              >
                <option value="">{t("planAll")}</option>
                {materials.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
          </>
        )}
        <label className="plan-file">
          <FileUp size={18} />
          {t("planFile")}
          <input
            className="sr-only"
            type="file"
            accept=".gcode,.gco,.3mf"
            disabled={fileState === "planReading"}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) void read(file);
            }}
          />
        </label>
      </div>
      {plates.length > 0 && (
        <AmsPlan
          plates={plates}
          machines={machines}
          data={data}
          limits={limits}
          dry={dry}
        />
      )}
      <div role="status">
        {fileState && <p>{t(fileState)}</p>}
        {amount && !valid && <p>{t("planInvalid")}</p>}
        {valid && (
          <div className="plan-total">
            <b>
              {fits.length} {t(fits.length === 1 ? "planFit" : "planFits")}
            </b>
            <span>
              {t("planNeed")} <strong>{grams(needed)}</strong> ·{" "}
              {t("planReserve")} {grams(needed - used)}
            </span>
          </div>
        )}
      </div>
      {valid &&
        results.slice(0, limit).map(({ row, product, left, warning }) => {
          const price = row.price ?? product.price;
          return (
            <Link
              className="plan-row"
              key={String(row.id)}
              to={"/spools/" + row.id}
            >
              <Filament
                colors={Array.isArray(product.colors) ? product.colors : []}
                level={Number(row.percent) / 100}
              />
              <div>
                <b>{title(data, "products", product)}</b>
                <p>
                  {row.number} · {place(data, row.location_id)} ·{" "}
                  {t(String(row.status))}
                </p>
                {warning && <strong>{t("planDry")}</strong>}
              </div>
              <div>
                <b>
                  {left >= needed
                    ? t("planLeft") + " " + grams(left - used)
                    : t("planMissing") + " " + grams(needed - left)}
                </b>
                <p>
                  {grams(left)} {t("planNow")}
                  {price != null &&
                    Number(row.initial) > 0 &&
                    " · ≈ " +
                      money.format(
                        (Number(price) * used) / Number(row.initial),
                      )}
                </p>
              </div>
              <ArrowUpRight size={18} />
            </Link>
          );
        })}
      {valid && results.length > limit && (
        <button
          type="button"
          className="underline cursor-pointer"
          onClick={() => setLimit(limit + 10)}
        >
          {t("planMore")}
        </button>
      )}
    </div>
  );
}
