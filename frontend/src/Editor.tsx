import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  api,
  fields,
  lookup,
  numeric,
  t,
  title,
  type Inventory,
  type Row,
  type Section,
  type Value,
} from "./data";
import { Button } from "./ui/button";
import { CatalogPicker, type CatalogPick } from "./Catalog";
import { EmptyChoice } from "./EmptyChoice";

const refs: Record<string, Section> = {
  brand_id: "brands",
  parent_id: "locations",
  location_id: "locations",
  product_id: "products",
};
const required =
  "name brand_id product_id initial remaining tare material density diameter colors status".split(
    " ",
  );
const nullable =
  "tray_info_idx tray_uuid tag_uid nfc_id purchased opened dried".split(" ");
// Spool tags that printers and the app learn while a form may be open.
const tags = ["tray_uuid", "tag_uid", "nfc_id"];
const codes = (value: unknown) =>
  String(value ?? "")
    .split(/[\s,]+/)
    .filter(Boolean);
// Yes/no fields, shown as checkboxes.
export const flags = ["dry"];
/** Labels of fields whose key also names something else. */
export const fieldLabel = (key: string) => t(key === "dry" ? "dryPlace" : key);
const choices: Record<string, string[]> = {
  status: ["new", "active", "empty", "archived"],
  diameter: ["1.75", "2.85"],
};
export function Editor({
  data,
  k,
  row,
  copy,
}: {
  data: Inventory;
  k: Section;
  row?: Row;
  copy: boolean;
}) {
  const nav = useNavigate(),
    client = useQueryClient();
  // The brand list links here with a manufacturer of the catalog.
  const [params] = useSearchParams();
  const edit = row && !copy;
  const [v, set] = useState<Row>({
    initial: 1000,
    remaining: 1000,
    // The weight is the point of an own empty spool, so it is never assumed.
    tare: k === "empties" ? "" : 0,
    status: "new",
    density: 1.24,
    minimum: 0,
    diameter: 1.75,
    colors: "#00796b",
    ...row,
    ...(copy
      ? {
          tray_uuid: null,
          nfc_id: null,
          barcodes: [],
          tag_uid: null,
          opened: null,
          dried: null,
          remaining: row?.initial ?? 1000,
          status: "new",
        }
      : {}),
  });
  // Weight and barcodes as the form was opened. Live updates replace `row`
  // meanwhile, so comparing with it would undo usage booked in between.
  const [loaded] = useState(() => ({
    remaining: row?.remaining,
    barcodes: codes(row?.barcodes),
    tags: Object.fromEntries(
      tags.map((key) => [key, String(row?.[key] ?? "").trim()]),
    ),
  }));
  const [gross, weigh] = useState("");
  // The tare that applies again once the own empty spool is deselected; unknown
  // for a stored spool, where the brand's tare takes its place.
  const [without, setWithout] = useState<Value>(null);
  // While a catalog entry is taken over, the form is locked so the result
  // cannot overwrite newer input or be saved half-applied.
  const [picking, setPicking] = useState(false);
  const invalid = gross !== "" && Number(gross) < Number(v.tare);
  const keys = fields[k].split(" ");
  const mutation = useMutation({
    mutationFn: () => {
      const body: Row = {};
      for (const key of keys) {
        // Unchanged barcodes are left out so codes the app learned meanwhile are kept.
        if (
          key === "barcodes" &&
          edit &&
          codes(v[key]).join() === loaded.barcodes.join()
        )
          continue;
        // Unchanged tags are left out so tags a printer learned meanwhile are kept.
        if (
          edit &&
          k === "spools" &&
          tags.includes(key) &&
          String(v[key] ?? "").trim() === loaded.tags[key]
        )
          continue;
        const value = String(v[key] ?? "").trim();
        if (flags.includes(key)) {
          body[key] = v[key] === true;
          continue;
        }
        body[key] =
          key === "colors"
            ? value.split(",").map((s) => s.trim())
            : key === "barcodes"
              ? codes(value)
              : numeric.includes(key)
                ? value === ""
                  ? null
                  : Number(value)
                : nullable.includes(key) && !value
                  ? null
                  : value;
      }
      // An unchanged weight tells the server to keep usage booked meanwhile.
      if (edit && k === "spools" && body.remaining === Number(loaded.remaining))
        body.loaded_remaining = body.remaining;
      return api(edit ? k + "/" + row.id : k, edit ? "PUT" : "POST", body);
    },
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ["inventory"] });
      nav("/" + k + "/" + result.id);
    },
  });

  function brandTare(productId: Value): Value {
    const product = lookup(data, "products", productId);
    return lookup(data, "brands", product?.brand_id ?? null)?.tare ?? 0;
  }
  function change(key: string, value: string) {
    const update: Row = { [key]: value };
    if (key === "product_id" && !edit) {
      const product = lookup(data, "products", value);
      const tare = brandTare(value);
      if (v.empty_spool) setWithout(tare);
      else update.tare = tare;
      update.price = product?.price ?? null;
    }
    if (key === "tare") update.empty_spool = "";
    // A new spool is full, so its remaining weight follows the initial one.
    // An existing spool keeps its measured weight.
    if (
      key === "initial" &&
      !edit &&
      Number(v.remaining) === Number(v.initial) &&
      !gross
    )
      update.remaining = value;
    if (key === "remaining") weigh("");
    set({ ...v, ...update, ...weighed(update.tare) });
  }
  /** The remaining weight once the tare of a weighed spool changes. */
  function weighed(tare: Value | undefined): Row {
    return gross && tare != null
      ? { remaining: Math.max(0, +gross - Number(tare)) }
      : {};
  }
  function chooseEmpty(id: string) {
    const empty = lookup(data, "empties", id);
    if (empty && !v.empty_spool) setWithout(v.tare);
    const tare = empty ? empty.tare : (without ?? brandTare(v.product_id));
    set({ ...v, tare, empty_spool: empty?.name ?? "", ...weighed(tare) });
  }
  function pick(choice: CatalogPick) {
    weigh("");
    setWithout(choice.tare);
    set((prev) => ({
      ...prev,
      product_id: choice.product_id,
      initial: choice.initial,
      remaining: choice.initial,
      tare: prev.empty_spool ? prev.tare : choice.tare,
      price: choice.price,
    }));
  }
  // A place cannot sit inside itself or inside one of its own sub-places.
  const inside = new Set<number>(
    row && k === "locations" ? [Number(row.id)] : [],
  );
  for (let grew = true; grew;) {
    grew = false;
    for (const l of data.locations)
      if (!inside.has(Number(l.id)) && inside.has(Number(l.parent_id))) {
        inside.add(Number(l.id));
        grew = true;
      }
  }
  function field(key: string) {
    const ref = refs[key];
    const common = {
      value: String(v[key] ?? ""),
      required: required.includes(key),
      onChange: (e: { target: { value: string } }) =>
        change(key, e.target.value),
    };
    if (flags.includes(key))
      return (
        <label className="check" key={key}>
          <input
            type="checkbox"
            checked={v[key] === true}
            onChange={(e) => set({ ...v, [key]: e.target.checked })}
          />
          {fieldLabel(key)}
        </label>
      );
    return (
      <label key={key}>
        {t(key)}
        {common.required ? " *" : ""}
        {ref ? (
          <select {...common}>
            <option value="">—</option>
            {data[ref]
              .filter((r) => key !== "parent_id" || !inside.has(Number(r.id)))
              .map((r) => (
                <option key={String(r.id)} value={Number(r.id)}>
                  {title(data, ref, r)}
                </option>
              ))}
          </select>
        ) : choices[key] ? (
          <select {...common}>
            {choices[key].map((c) => (
              <option key={c} value={c}>
                {t(c)}
              </option>
            ))}
          </select>
        ) : key === "notes" || key === "description" ? (
          <textarea {...common} />
        ) : key === "colors" ? (
          <div className="flex gap-2">
            <input
              aria-label={t("firstColor")}
              type="color"
              value={common.value.split(",")[0].trim()}
              // Only the first color changes; further colors stay.
              onChange={(e) =>
                change(
                  key,
                  [e.target.value, ...common.value.split(",").slice(1)]
                    .map((c) => c.trim())
                    .join(", "),
                )
              }
            />
            <input
              aria-label={t("colors")}
              {...common}
              pattern="#[a-fA-F0-9]{6}(, *#[a-fA-F0-9]{6})*"
            />
          </div>
        ) : (
          <input
            {...common}
            type={
              key === "shop"
                ? "url"
                : numeric.includes(key)
                  ? "number"
                  : nullable.includes(key) && !key.includes("_")
                    ? "date"
                    : "text"
            }
            step={/(minimum|min|max|temp)$/.test(key) ? 1 : "any"}
            min={
              ["initial", "density"].includes(key) ||
              (k === "empties" && key === "tare")
                ? 0.001
                : 0
            }
            max={key === "minimum" ? 100000 : undefined}
            required={key === "minimum" || common.required}
          />
        )}
      </label>
    );
  }
  // The empty spool has a choice of its own next to the gross weight.
  const shown = keys.filter((key) => key !== "empty_spool");
  const cutoff = k === "spools" ? 6 : k === "products" ? 9 : shown.length;
  return (
    <>
      {k === "spools" && !row && (
        <CatalogPicker
          onPick={pick}
          onPending={setPicking}
          productId={Number(v.product_id) || null}
          initialMaker={params.get("maker") ?? ""}
        />
      )}
      <form
        className="panel editor"
        aria-busy={picking}
        onSubmit={(e) => {
          e.preventDefault();
          if (!picking) mutation.mutate();
        }}
      >
        <fieldset disabled={picking} className="contents">
          <div className="pair">
            {shown.slice(0, cutoff).map(field)}
            {k === "spools" && (
              <label>
                {t("gross")}
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={gross}
                  onChange={(e) => {
                    weigh(e.target.value);
                    if (e.target.value)
                      set({
                        ...v,
                        remaining: Math.max(
                          0,
                          +e.target.value - Number(v.tare),
                        ),
                      });
                  }}
                />
                {invalid && <span role="alert">{t("invalid")}</span>}
              </label>
            )}
            {k === "spools" && (
              <EmptyChoice
                empties={data.empties}
                name={String(v.empty_spool ?? "")}
                tare={Number(v.tare)}
                onChoose={chooseEmpty}
              />
            )}
          </div>
          {k === "products" && <p>{t("minimumHint")}</p>}
          {shown.length > cutoff && (
            <details>
              <summary>{t("more")}</summary>
              <div className="pair">{shown.slice(cutoff).map(field)}</div>
            </details>
          )}
          {mutation.error && <p role="alert">{mutation.error.message}</p>}
          <div className="flex gap-2">
            <Button disabled={invalid || mutation.isPending}>
              {t("save")}
            </Button>
            <Button variant="secondary" asChild>
              <Link to={edit ? "/" + k + "/" + row.id : "/" + k}>
                {t("cancel")}
              </Link>
            </Button>
          </div>
        </fieldset>
      </form>
    </>
  );
}
