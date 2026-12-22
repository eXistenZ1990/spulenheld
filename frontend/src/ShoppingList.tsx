import { quote, money, type Shop } from "./shop";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Copy, ShoppingBasket } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, lookup, safeLink, t, title, type Inventory } from "./data";
import { Button } from "./ui/button";

export type Deficit = {
  id: number;
  stock: number;
  need: number;
  manual?: number;
  minimum?: number;
  sku?: string;
  name?: string;
  url?: string;
};

type Option = { id: number; name: string; sku?: string; minimum?: number };

function ShoppingQuantity({
  options,
  current,
  minimum = false,
}: {
  options: Option[];
  current?: number;
  minimum?: boolean;
}) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState("");
  const product = options.find((p) => p.id === Number(selected));
  const mutation = useMutation({
    mutationFn: ({ id, quantity }: { id: number; quantity: number }) =>
      api(
        "shopping/" +
          (options[0].sku ? "bambu/" + options[0].sku : id) +
          (minimum ? "/minimum" : ""),
        "PUT",
        { quantity },
      ),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["overview"] }),
        minimum && client.invalidateQueries({ queryKey: ["inventory"] }),
      ]);
      setOpen(false);
    },
  });
  if (!options.length) return null;
  return (
    <details
      open={open}
      onToggle={(e) => {
        setOpen(e.currentTarget.open);
        if (!e.currentTarget.open) setSelected("");
      }}
      className="w-full"
    >
      <summary>
        {minimum
          ? t("setMinimum")
          : current
            ? t("shoppingManualQty") + " · " + current + " · " + t("edit")
            : "+ " + t("shoppingAdd")}
      </summary>
      {open && (
        <form
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            mutation.mutate({
              id: current ? options[0].id : Number(form.get("product")),
              quantity: Number(form.get("quantity")),
            });
          }}
        >
          {!current && (
            <label>
              {t("singleProduct")}
              <select
                name="product"
                required
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
              >
                <option value="" disabled>
                  —
                </option>
                {options.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {minimum && p.minimum
                      ? " · " + t("minimum") + " " + p.minimum
                      : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            {t(minimum ? "minimum" : "shoppingExtra")}
            <input
              key={minimum ? selected : ""}
              name="quantity"
              type="number"
              disabled={minimum && !product}
              min={minimum ? 0 : 1}
              max={100000}
              required
              defaultValue={minimum ? (product?.minimum ?? 0) : (current ?? 1)}
            />
          </label>
          <p>{t(minimum ? "minimumHint" : "shoppingHint")}</p>
          <div className="flex flex-wrap gap-2">
            <Button disabled={mutation.isPending}>{t("save")}</Button>
            {current && (
              <Button
                type="button"
                variant="secondary"
                disabled={mutation.isPending}
                onClick={() =>
                  mutation.mutate({ id: options[0].id, quantity: 0 })
                }
              >
                {t("shoppingRemove")}
              </Button>
            )}
          </div>
          {mutation.error && <p role="alert">{mutation.error.message}</p>}
        </form>
      )}
    </details>
  );
}

function CopyList({ text }: { text: string }) {
  const [result, setResult] = useState<"copied" | "manual">();
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setResult("copied");
    } catch {
      setResult("manual");
    }
  }
  return (
    <>
      <Button variant="secondary" onClick={copy}>
        <Copy size={17} />
        {t("shoppingCopy")}
      </Button>
      {result === "copied" && <p role="status">{t("shoppingCopied")}</p>}
      {result === "manual" && (
        <label>
          {t("shoppingManual")}
          <textarea
            className="w-full"
            readOnly
            rows={5}
            value={text}
            onFocus={(event) => event.target.select()}
          />
        </label>
      )}
    </>
  );
}

export function ShoppingList({
  data,
  items,
  write = false,
  embedded = false,
  shop,
}: {
  data: Inventory;
  items: Deficit[];
  write?: boolean;
  embedded?: boolean;
  shop?: Shop;
}) {
  const locale = localStorage.lang || "de";
  const manualIds = new Set(items.filter((r) => r.manual).map((r) => r.id));
  const choices = write
    ? data.products
        .map((p) => ({
          id: Number(p.id),
          name: title(data, "products", p),
          minimum: Number(p.minimum ?? 0),
        }))
        .sort((a, b) => a.name.localeCompare(b.name, locale))
    : [];
  const eur = new Intl.NumberFormat(locale, {
    style: "currency",
    currency: "EUR",
  });
  const { lines, hints } = quote(items, shop);
  const rows = items
    .flatMap((item) => {
      // A product the inventory has not reloaded yet still shows its line.
      const p = lookup(data, "products", item.id);
      const offer = lines.get(item.id);
      const unitPrice = offer?.row.available ? offer.unit / 100 : p?.price;
      const cost = typeof unitPrice === "number" ? unitPrice * item.need : null;
      return [
        {
          ...item,
          name: p
            ? title(data, "products", p)
            : item.sku
              ? "Bambu · " + item.name
              : (item.name ?? "#" + item.id),
          offer,
          shop: safeLink(offer?.row.url ?? item.url ?? p?.shop) ?? "",
          cost,
        },
      ];
    })
    .sort(
      (a, b) =>
        Number(b.stock === 0) - Number(a.stock === 0) ||
        b.need - a.need ||
        a.name.localeCompare(b.name, locale),
    );
  const count = items.reduce((sum, r) => sum + r.need, 0);
  const priced = rows.filter((r) => r.cost !== null);
  const total = priced.reduce((sum, r) => sum + (r.cost ?? 0), 0);
  const saving = rows.reduce(
    (sum, r) =>
      sum +
      (r.offer?.row.available
        ? (r.offer.row.price - r.offer.unit) * r.need
        : 0),
    0,
  );
  const estimate = priced.length
    ? t(
        priced.length === items.length ? "shoppingEstimate" : "shoppingPartial",
      ) +
      " " +
      eur.format(total)
    : "";
  const quantity = count + " " + t(count === 1 ? "singleSpool" : "spools");
  const text = [
    t("shopping") + " · " + quantity,
    ...rows.map((r) =>
      [
        r.need +
          " × " +
          r.name +
          " · " +
          (r.cost === null ? t("shoppingUnknown") : eur.format(r.cost)),
        r.shop,
      ]
        .filter(Boolean)
        .join("\n"),
    ),
    estimate,
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <article className="panel" id="shopping">
      {!embedded && (
        <h2>
          <ShoppingBasket />
          {t("shopping")}
        </h2>
      )}
      {!embedded && shop?.enabled && (
        <Link className="inline-flex items-center gap-1" to="/shopping">
          {t("offersTitle")} <ArrowUpRight size={16} />
        </Link>
      )}
      {embedded && (
        <h2>
          <ShoppingBasket />
          {t("basketCount")}
        </h2>
      )}
      {write &&
        (data.products.length ? (
          <>
            <ShoppingQuantity options={choices} minimum />
            <ShoppingQuantity
              options={choices.filter((p) => !manualIds.has(p.id))}
            />
          </>
        ) : (
          <Link to="/products/new">{t("addproducts")}</Link>
        ))}
      {!items.length ? (
        <p>{t(embedded ? "basketEmpty" : "covered")}</p>
      ) : (
        <>
          <div className="flex flex-wrap justify-between gap-2 rounded-xl bg-[var(--soft)] p-3">
            <strong>{quantity}</strong>
            {estimate && <b>{estimate}</b>}
          </div>
          {items.some(
            (i) =>
              shop?.rows?.[i.sku ?? shop.products?.[i.id]?.sku ?? ""]?.stale,
          ) && <p role="status">{t("offersUnavailable")}</p>}
          {!!lines.size && (!embedded || saving > 0) && (
            <p>
              {saving > 0 && (
                <b>
                  {t("offersSave")} {money(saving)}
                  {!embedded && " · "}
                </b>
              )}
              {!embedded && (
                <>
                  {t("offersHelp")} {t("offersFallback")}
                </>
              )}
            </p>
          )}
          {hints.map((h) => (
            <div
              className="grid gap-1 rounded-xl border border-[var(--line)] p-3"
              key={h.name}
            >
              <b>
                {t("offersMore")} {h.extra} · {t("offersFrom")} {h.next}{" "}
                {t("spools")}
              </b>
              <p>
                {t("offersExample")} {h.extra} × {h.name}
              </p>
              <strong>
                {t("offersDifference")} {h.delta > 0 ? "+" : ""}
                {money(h.delta)}
              </strong>
            </div>
          ))}
          <ul>
            {rows.map((r) => (
              <li className="line py-2" key={r.id}>
                {r.offer?.row.photo && (
                  <img
                    className="basket-photo"
                    src={"/api/v1/offers/" + r.offer.row.sku + "/photo"}
                    loading="lazy"
                    alt=""
                    onError={(e) => (e.currentTarget.hidden = true)}
                  />
                )}
                <div className="min-w-0 flex-1 basis-44">
                  {r.sku ? (
                    <b>{r.name}</b>
                  ) : (
                    <>
                      <Link to={"/products/" + r.id}>
                        <b>{r.name}</b>
                      </Link>
                      <p>
                        {t("shoppingStock")} {r.stock} /{" "}
                        {r.minimum ?? r.stock + r.need}
                      </p>
                      {!!r.manual && (
                        <p>
                          {t("shoppingAutomatic")} {r.need - r.manual} ·{" "}
                          {t("shoppingManualQty")} {r.manual}
                        </p>
                      )}
                    </>
                  )}
                  {r.offer && (
                    <p>
                      {!r.sku && "Bambu · " + r.offer.row.name + " · "}
                      {r.offer.row.available ? (
                        <>
                          {r.offer.unit < r.offer.row.price && (
                            <del className="mr-1">
                              {money(r.offer.row.price)}
                            </del>
                          )}
                          {money(r.offer.unit)} {t("offersEach")}
                        </>
                      ) : (
                        t("offersSold")
                      )}
                    </p>
                  )}
                  {!r.sku && r.stock === 0 && (
                    <strong className="block">{t("shoppingEmpty")}</strong>
                  )}
                </div>
                <div className="basket-line-total grid gap-1">
                  <b>
                    {t("buy")} {r.need}
                  </b>
                  <span>
                    {r.cost === null
                      ? t("shoppingUnknown")
                      : eur.format(r.cost)}
                  </span>
                  {r.shop && (
                    <a
                      className="inline-flex items-center gap-1"
                      href={r.shop}
                      target="_blank"
                      rel="noreferrer"
                      aria-label={t("shop") + " · " + r.name}
                    >
                      {t("shop")}
                      <ArrowUpRight size={17} />
                    </a>
                  )}
                </div>
                {write && !!r.manual && (
                  <ShoppingQuantity
                    key={r.manual}
                    options={[r]}
                    current={r.manual}
                  />
                )}
              </li>
            ))}
          </ul>
          <CopyList key={text} text={text} />
        </>
      )}
    </article>
  );
}
