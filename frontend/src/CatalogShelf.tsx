import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CatalogBrowser,
  MIN_QUERY,
  catalogReady,
  useCatalogInfo,
} from "./Catalog";
import { matches, number, t, type Row } from "./data";

const nameKey = (name: unknown) => String(name).trim().toLowerCase();

type ShelfProps = {
  title: string;
  count: number;
  hint: string;
  startsOpen: boolean;
  isSearching: boolean;
  isHidden?: boolean;
  children: ReactNode;
};

/**
 * Catalog entries below an own list. A search opens them; what the user opens
 * or closes is kept apart for searching and browsing, so a search that ends
 * returns to the state before it.
 */
function Shelf({
  title,
  count,
  hint,
  startsOpen,
  isSearching,
  isHidden = false,
  children,
}: ShelfProps) {
  const [browsing, setBrowsing] = useState<boolean | null>(null);
  const [searching, setSearching] = useState(true);
  if (isHidden) return null;
  const isOpen = isSearching ? searching : (browsing ?? startsOpen);
  return (
    <details className="panel catalog-shelf" open={isOpen}>
      <summary
        onClick={(e) => {
          // React holds the state; the browser must not toggle on its own.
          e.preventDefault();
          (isSearching ? setSearching : setBrowsing)(!isOpen);
        }}
      >
        {title} <small>{number(count)}</small>
      </summary>
      <div className="catalog-shelf-body">
        <p className="catalog-steps">{hint}</p>
        {children}
      </div>
    </details>
  );
}

type MakersProps = { brands: Row[]; q: string };

/** Catalog manufacturers without an own brand; each starts a new spool. */
export function CatalogMakers({ brands, q }: MakersProps) {
  const info = useCatalogInfo();
  if (!catalogReady(info.data)) return null;
  const own = new Set(brands.map((brand) => nameKey(brand.name)));
  const makers = (info.data?.manufacturers ?? []).filter(
    ({ name }) => !own.has(nameKey(name)) && matches(name, q.trim()),
  );
  return (
    <Shelf
      title={t("catalogMoreMakers")}
      count={makers.length}
      hint={t("catalogMakersHint")}
      startsOpen={!brands.length}
      isSearching={!!q.trim()}
      isHidden={!makers.length}
    >
      <ul className="catalog-colors catalog-makers">
        {makers.map(({ name, count }) => (
          <li key={name}>
            <Link to={"/spools/new?" + new URLSearchParams({ maker: name })}>
              <span>
                <strong>{name}</strong>
                <small>
                  {number(count)}{" "}
                  {t(count === 1 ? "singleProduct" : "catalogEntries")}
                </small>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Shelf>
  );
}

/** Asks for a brand first, unless the catalog below can add both at once. */
export function BrandFirst({ children }: { children: ReactNode }) {
  const info = useCatalogInfo();
  return info.isPending || catalogReady(info.data) ? null : children;
}

type FilamentsProps = { empty: boolean; q: string; material: string };

/** Catalog filaments below the own ones; a click takes one over. */
export function CatalogFilaments({ empty, q, material }: FilamentsProps) {
  const info = useCatalogInfo();
  const nav = useNavigate();
  // A pick that finishes after the user moved on must not pull them back.
  const isMounted = useRef(false);
  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);
  if (!catalogReady(info.data)) return null;
  return (
    <Shelf
      title={t("catalogFilaments")}
      count={info.data?.count ?? 0}
      hint={t("catalogFilamentsHint")}
      startsOpen={empty}
      isSearching={q.trim().length >= MIN_QUERY}
    >
      <CatalogBrowser
        filter={{ q, material }}
        onPick={(pick) => {
          if (isMounted.current) nav("/products/" + pick.product_id);
        }}
      />
    </Shelf>
  );
}
