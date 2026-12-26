import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  Search,
  X,
  MapPin,
  Tag,
  CircleDashed,
  Compass,
} from "lucide-react";
import {
  grams,
  lookup,
  matches,
  place,
  sections,
  t,
  title,
  type Inventory,
} from "./data";
import { Filament } from "./Filament";
import { Button } from "./ui/button";

/** Per kind, so many spools in one place do not hide the place itself. */
const HITS_PER_KIND = 12;

function results(data: Inventory, query: string) {
  const pages = ["printers", "shopping", "costs", "tools"];
  const items = ["dashboard", ...sections, ...pages]
    .filter((key) => matches(t(key), query))
    .map((key) => ({
      path: "/" + key,
      name: t(key),
      hint: "",
      art: <Compass />,
    }));
  let cut = false;
  if (!query.trim()) return { items, cut };
  for (const key of sections) {
    let hits = 0;
    for (const row of data[key]) {
      const spool = key === "spools";
      const name = title(data, key, row);
      const hint = spool
        ? [
            row.number,
            grams(Number(row.remaining)),
            place(data, row.location_id),
          ].join(" · ")
        : t(key);
      if (!matches(name + " " + hint, query)) continue;
      if (hits === HITS_PER_KIND) {
        cut = true;
        break;
      }
      hits += 1;
      const product = spool
        ? lookup(data, "products", row.product_id)
        : key === "products"
          ? row
          : null;
      items.push({
        path: "/" + key + "/" + row.id,
        name,
        hint,
        art: product ? (
          <Filament
            colors={Array.isArray(product.colors) ? product.colors : []}
            level={spool ? Number(row.percent) / 100 : 1}
          />
        ) : key === "brands" ? (
          <Tag />
        ) : key === "empties" ? (
          <CircleDashed />
        ) : (
          <MapPin />
        ),
      });
    }
  }
  return { items, cut };
}

// The shortcut as the keyboard shows it.
const shortcut =
  (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl") + " K";

export function Finder({ data }: { data: Inventory }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const { items, cut } = open
    ? results(data, query)
    : { items: [], cut: false };
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (document.querySelector("dialog[open]:not(.finder)")) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (!e.repeat) setOpen((value) => !value);
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  useEffect(() => {
    if (open) dialog.current?.showModal();
    else dialog.current?.close();
  }, [open]);
  const close = () => {
    setOpen(false);
    setQuery("");
  };
  return (
    <>
      <Button
        variant="secondary"
        className="finder-trigger"
        // The name repeats the visible text, shortcut included (WCAG 2.5.3).
        aria-label={`${t("quickFind")} ${shortcut}`}
        aria-haspopup="dialog"
        aria-keyshortcuts="Control+k Meta+k"
        onClick={() => setOpen(true)}
      >
        <Search size={18} />
        <span>{t("quickFind")}</span> <kbd>{shortcut}</kbd>
      </Button>
      <dialog
        className="finder"
        ref={dialog}
        onClose={close}
        aria-label={t("quickFind")}
        onClick={(e) => {
          if (e.target === e.currentTarget) close();
        }}
        onKeyDown={(e) => {
          const root = e.currentTarget;
          const links = Array.from(root.querySelectorAll("a"));
          const index = links.findIndex((link) => link === e.target);
          if (
            e.target instanceof HTMLInputElement &&
            e.key === "Enter" &&
            !e.nativeEvent.isComposing
          )
            links[0]?.click();
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            const next = index + (e.key === "ArrowDown" ? 1 : -1);
            (links[next] ?? root.querySelector("input"))?.focus();
          }
        }}
      >
        <div className="finder-field">
          <Search size={21} />
          <input
            aria-label={t("quickFind")}
            placeholder={t("findHint")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <Button variant="ghost" aria-label={t("closeFinder")} onClick={close}>
            <X size={20} />
          </Button>
        </div>
        <div className="finder-list" key={query}>
          {items.map(({ path, name, hint, art }) => (
            <Link key={path} to={path} onClick={close}>
              <span>{art}</span>
              <div>
                {name}
                {hint && <small>{hint}</small>}
              </div>
              <ArrowUpRight size={17} />
            </Link>
          ))}
          {open && !items.length && <p role="status">{t("findEmpty")}</p>}
          {cut && <p role="status">{t("findCut")}</p>}
        </div>
      </dialog>
    </>
  );
}
