import { useState } from "react";
import { PriceBell } from "./ShopControls";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, ShoppingBasket, Plus, Minus } from "lucide-react";
import { api, date, t, type Inventory } from "./data";
import { money, useShop, type Offer, type Shop } from "./shop";
import { Button } from "./ui/button";
import { ShoppingList, type Deficit } from "./ShoppingList";
import "./offers.css";

const day = (stamp: number) =>
  new Date(stamp * 1000).toLocaleDateString(localStorage.lang || "de");
function Trend({ row }: { row: Offer }) {
  const [days, setDays] = useState(30);
  const start = Math.max(row.history[0][0], row.checked - days * 86400);
  const first = Math.max(
    0,
    row.history.reduce((i, [stamp], j) => (stamp <= start ? j : i), 0),
  );
  const points = row.history.slice(first);
  const low = Math.min(...points.map((p) => p[1]));
  const high = Math.max(...points.map((p) => p[1]));
  const x = (time: number) =>
    (300 * Math.max(0, time - start)) / Math.max(1, row.checked - start);
  const y = (price: number) =>
    high === low ? 34 : 62 - (56 * (price - low)) / (high - low);
  return (
    <div className="grid gap-2">
      <select
        aria-label={t("offersHistory")}
        value={days}
        onChange={(e) => setDays(Number(e.target.value))}
      >
        {[30, 90, 365].map((n) => (
          <option key={n} value={n}>
            {n} {t("offersDays")}
          </option>
        ))}
      </select>
      <p>
        {t("offersLow")} · <b>{money(low)}</b>
      </p>
      {points.length > 1 && (
        <svg viewBox="0 0 300 70" aria-hidden="true">
          <path
            fill="none"
            stroke="var(--accent)"
            strokeWidth="2"
            d={
              "M0 " +
              y(points[0][1]) +
              points
                .slice(1)
                .map(([stamp, p]) => " H" + x(stamp) + " V" + y(p))
                .join("") +
              " H300"
            }
          />
        </svg>
      )}
      <div className="max-h-32 overflow-auto">
        {points.map(([stamp, price]) => (
          <div key={stamp} className="line">
            <span>{day(Math.max(start, stamp))}</span>
            <b>{money(price)}</b>
          </div>
        ))}
      </div>
    </div>
  );
}

type BasketEntry = { need: number; manual: number; product?: number };

function BasketControl({ row, entry }: { row: Offer; entry?: BasketEntry }) {
  const client = useQueryClient();
  const change = useMutation({
    mutationFn: (quantity: number) =>
      api("shopping/" + (entry?.product ?? "bambu/" + row.sku), "PUT", {
        quantity,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["overview"] }),
  });
  const manual = entry?.manual ?? 0;
  const need = entry?.need ?? 0;
  return (
    <div className="basket-actions">
      {need ? (
        <div className="flex items-center justify-between gap-1">
          <Button
            variant="secondary"
            aria-label={t("basketLess") + " · " + row.name}
            disabled={change.isPending || !manual}
            onClick={() => change.mutate(manual - 1)}
          >
            <Minus size={17} />
          </Button>
          <b aria-live="polite">
            {t("basketCount")} · {need}
          </b>
          <Button
            aria-label={t("basketMore") + " · " + row.name}
            disabled={change.isPending || manual >= 100000 || !!row.stale}
            onClick={() => change.mutate(manual + 1)}
          >
            <Plus size={17} />
          </Button>
        </div>
      ) : (
        <Button
          className="w-full"
          disabled={change.isPending || !!row.stale}
          onClick={() => change.mutate(1)}
        >
          <Plus size={17} />
          {t("basketAdd")}
        </Button>
      )}
      {change.error && <p role="alert">{change.error.message}</p>}
    </div>
  );
}

function Card({
  row: r,
  shop,
  write,
  entry,
}: {
  row: Offer;
  shop: Shop;
  write: boolean;
  entry?: BasketEntry;
}) {
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const low = Math.min(...r.history.map((p) => p[1]));
  const parts = r.name.replace(r.series + " - ", "").split(" / ");
  const colorIndex = Math.max(
    0,
    parts.findIndex((part) => /\(\d{5}\)/.test(part)),
  );
  const [color] = parts.splice(colorIndex, 1);
  const showPhoto = (r.photo || r.swatch) && !failed;
  return (
    <article className="panel offer-card">
      {write && <PriceBell shop={shop} row={r} sku={r.sku} />}
      <a
        className="offer-product"
        href={r.url}
        target="_blank"
        rel="noreferrer"
      >
        {showPhoto && (
          <div className="offer-photo">
            <img
              src={"/api/v1/offers/" + r.sku + "/photo"}
              alt=""
              loading="lazy"
              decoding="async"
              width={448}
              height={448}
              onError={() => setFailed(true)}
            />
          </div>
        )}
        <div className="offer-meta">
          <b>{r.series}</b>
          <span className={r.available && !r.stale ? "in-stock" : ""}>
            {t(
              r.stale
                ? "offersStale"
                : r.available
                  ? "offersAvailable"
                  : "offersSold",
            )}
          </span>
        </div>
        <h2>
          {color} <ArrowUpRight className="inline" size={17} />
        </h2>
        <p>{parts.join(" · ")}</p>
      </a>
      <strong className="text-xl">
        {money(r.price)} <small>{t("offersEach")}</small>
      </strong>
      {!r.stale && r.available && (
        <div className="offer-tiers">
          {Object.entries(r.tiers).map(([qty, price]) => (
            <span className="tier" key={qty}>
              <b>{qty}+</b> <span>{money(price)}</span>{" "}
              <small>−{Math.round(100 * (1 - price / r.price))}%</small>
            </span>
          ))}
        </div>
      )}
      {!r.stale &&
        r.history.length > 1 &&
        r.history[r.history.length - 2][1] > r.price && (
          <p>
            {t("offersDrop")} ·{" "}
            <del>{money(r.history[r.history.length - 2][1])}</del> →{" "}
            {money(r.price)}
          </p>
        )}
      {!r.stale && r.history.length > 1 && low === r.price && (
        <b>
          {t("offersLow")} · {day(r.history[0][0])} – {day(r.checked)}
        </b>
      )}
      {write && <BasketControl row={r} entry={entry} />}
      <details onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary>
          {t("offersHistory")} · {t("offersSince")} {day(r.history[0][0])}
        </summary>
        {open && <Trend row={r} />}
      </details>
    </article>
  );
}

export function Offers({ data, write }: { data: Inventory; write: boolean }) {
  const query = useShop();
  const shop = query.data;
  const overview = useQuery<{ shopping: Deficit[] }>({
    queryKey: ["overview"],
    queryFn: () => api("overview"),
  });
  const [listOpen, setListOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [series, setSeries] = useState("");
  const [type, setType] = useState("");
  const [scope, setScope] = useState("");
  const [stock, setStock] = useState(false);
  const [drop, setDrop] = useState(false);
  const [discount, setDiscount] = useState(false);
  const [limit, setLimit] = useState(24);
  if (!overview.data) return <p>{t(overview.error ? "failed" : "loading")}</p>;
  const items = overview.data.shopping;
  const count = items.reduce((n, i) => n + i.need, 0);
  const list = (
    <div className="shopping-pane dashboard">
      <ShoppingList
        data={data}
        items={items}
        shop={shop}
        write={write}
        embedded
      />
    </div>
  );
  if (!shop?.enabled)
    return (
      <section className="grid gap-4">
        <h1>{t("shopping")}</h1>
        {list}
        <p>
          {t(
            query.error
              ? "offersUnavailable"
              : shop
                ? "offersOff"
                : "offersWait",
          )}
        </p>
      </section>
    );
  const basket = new Map<string, BasketEntry>();
  // Reuse a linked product only when the choice is unambiguous.
  for (const [product, p] of Object.entries(shop.products)) {
    if (!p.sku) continue;
    basket.set(p.sku, {
      manual: 0,
      need: 0,
      product: basket.has(p.sku) ? undefined : Number(product),
    });
  }
  for (const item of items) {
    const sku = item.sku ?? shop.products[item.id]?.sku;
    if (!sku) continue;
    const entry = basket.get(sku) ?? { manual: 0, need: 0 };
    entry.need += item.need;
    if (item.sku || item.id === entry.product) {
      entry.manual = item.manual ?? 0;
      if (item.sku) entry.product = undefined;
    }
    basket.set(sku, entry);
  }
  const rows = Object.values(shop.rows).sort((a, b) =>
    a.name.localeCompare(b.name),
  );
  const used = new Set(
    data.spools.map((s) => shop.products[Number(s.product_id)]?.sku),
  );
  const visible = rows.filter(
    (r) =>
      (!series || r.series === series) &&
      (!type ||
        (type === "offersRefill"
          ? /nachfüll|refill/i
          : /mit spule|with spool/i
        ).test(r.name)) &&
      (!scope ||
        (scope === "alarmFilter"
          ? !!shop.watches[r.sku]
          : scope === "offersUsed"
            ? used.has(r.sku)
            : basket.get(r.sku)?.need)) &&
      (!stock || (r.available && !r.stale)) &&
      (!discount || (!r.stale && r.available && !!r.activity)) &&
      (!drop ||
        (!r.stale &&
          r.available &&
          r.history.length > 1 &&
          r.history[r.history.length - 2][1] > r.price)) &&
      r.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  return (
    <section className="shopping-page">
      <div className="basket-head">
        <h1>
          <ShoppingBasket size={26} />
          {t("shopping")}
        </h1>
        <button
          className="basket-toggle"
          onClick={() => {
            setListOpen(!listOpen);
            if (!listOpen) window.scrollTo(0, 0);
          }}
          aria-expanded={listOpen}
        >
          {t(listOpen ? "basketClose" : "basketView")} · {count}
        </button>
        <b>
          {count} {t(count === 1 ? "singleSpool" : "spools")}
        </b>
      </div>
      <div className="basket-layout">
        <div className="basket-side" data-open={listOpen}>
          {list}
        </div>
        <div className="offers grid gap-4">
          <div className="flex flex-wrap justify-between items-center gap-3">
            <h2>{t("basketBrowse")}</h2>
            <a
              href="https://eu.store.bambulab.com/de/pages/filament-sale"
              target="_blank"
              rel="noreferrer"
            >
              {t("offersCampaign")} ↗
            </a>
          </div>

          <p>
            {shop.checked
              ? t("offersStatus") + " · " + date(shop.checked)
              : t("offersWait")}{" "}
          </p>
          {(shop.errors > 0 || rows.some((r) => r.stale)) && (
            <p role="alert">{t("offersUnavailable")}</p>
          )}
          {write &&
            Object.entries(shop.watches)
              .filter(([sku]) => !shop.rows[sku])
              .map(([sku, watch]) => (
                <div key={sku} className="line">
                  {watch.name} · {t("offersStale")}
                  <PriceBell sku={sku} shop={shop} />
                </div>
              ))}
          <div className="panel grid gap-3" onChange={() => setLimit(24)}>
            <div className="offer-grid">
              <input
                type="search"
                aria-label={t("offersSearch")}
                placeholder={t("offersSearch")}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select
                aria-label={t("material")}
                value={series}
                onChange={(e) => setSeries(e.target.value)}
              >
                <option value="">{t("offersSeries")}</option>
                {[...new Set(rows.map((r) => r.series))].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
              <select
                aria-label={t("offersType")}
                value={type}
                onChange={(e) => setType(e.target.value)}
              >
                <option value="">{t("offersType")}</option>
                {["offersRefill", "offersSpool"].map((k) => (
                  <option key={k} value={k}>
                    {t(k)}
                  </option>
                ))}
              </select>
              <select
                aria-label={t("offersAll")}
                value={scope}
                onChange={(e) => setScope(e.target.value)}
              >
                <option value="">{t("offersAll")}</option>
                {["offersList", "offersUsed", "alarmFilter"].map((k) => (
                  <option key={k} value={k}>
                    {t(k)}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex gap-4 flex-wrap">
              <label>
                <input
                  type="checkbox"
                  checked={stock}
                  onChange={(e) => setStock(e.target.checked)}
                />{" "}
                {t("offersAvailable")}
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={discount}
                  onChange={(e) => setDiscount(e.target.checked)}
                />{" "}
                {t("offersDiscount")}
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={drop}
                  onChange={(e) => setDrop(e.target.checked)}
                />{" "}
                {t("offersDrop")}
              </label>
              <b className="ml-auto">
                {visible.length} {t("offersResults")}
              </b>
            </div>
          </div>
          <div className="offer-grid">
            {visible.slice(0, limit).map((r) => (
              <Card
                key={r.sku}
                row={r}
                shop={shop}
                entry={basket.get(r.sku)}
                write={write}
              />
            ))}
          </div>
          <p>
            {t("offersHelp")} {t("offersFallback")}
          </p>
          {limit < visible.length && (
            <Button variant="secondary" onClick={() => setLimit(limit + 24)}>
              {t("offersNext")}
            </Button>
          )}
        </div>
      </div>
    </section>
  );
}
