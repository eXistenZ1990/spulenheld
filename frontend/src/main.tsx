import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  NavLink,
  Routes,
  Route,
  Navigate,
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import {
  Sparkles,
  Disc3,
  MapPin,
  ChevronRight,
  Layers3,
  Tag,
  CircleDashed,
  Warehouse,
  LogOut,
  Search,
  Plus,
  ArrowLeft,
  Copy,
  Pencil,
  Trash2,
  LayoutGrid,
  List,
} from "lucide-react";
import {
  api,
  EXPIRED,
  grams,
  number,
  t,
  fields,
  sections,
  inStock,
  safeImage,
  within,
  lookup,
  matches,
  place,
  title,
  type Section,
  type Row,
  type Inventory,
} from "./data";
import { Editor, fieldLabel } from "./Editor";
import { day, DryingPanel } from "./Drying";
import { Relogin } from "./Relogin";
import { Button } from "./ui/button";
import "./style.css";
import "./workshop.css";
import "./motion.css";
import { usePageMotion, openReel, useReelReturn } from "./pageMotion";
import { Finder } from "./Finder";
import { Filament, Gauge } from "./Filament";
import { Dashboard, History } from "./Dashboard";
import { Labels, Scanner, Tools } from "./Tools";
import {
  Printer,
  LayoutDashboard,
  ShoppingBasket,
  Eye,
  EyeOff,
  UserRound,
  LockKeyhole,
  ArrowRight,
  Database,
  ScanLine,
  QrCode,
  ChartLine,
} from "lucide-react";
import { Printers, useLive, Position } from "./Printers";
import { pageRole, signedIn, type SessionUser } from "./session";
import { BambuAssignment } from "./ShopControls";
import { Offers } from "./Offers";
import { Costs } from "./Costs";
import { BrandFirst, CatalogFilaments, CatalogMakers } from "./CatalogShelf";

const icons = {
  spools: Disc3,
  products: Layers3,
  brands: Tag,
  locations: Warehouse,
  empties: CircleDashed,
};
function Logo() {
  return (
    <div className="logo">
      <svg viewBox="0 0 40 40" width="36" height="36" aria-hidden="true">
        <g
          fill="none"
          stroke="currentColor"
          strokeWidth="3.7"
          strokeLinecap="round"
        >
          <circle cx="19" cy="19" r="16" />
          <circle cx="19" cy="19" r="10" />
          <circle cx="19" cy="19" r="4" />
          <path d="M19 35h18" />
        </g>
      </svg>
      Spulenheld
    </div>
  );
}
const systemMotion = window.matchMedia(
  "(prefers-reduced-motion: no-preference)",
);
function syncMotion() {
  const enabled =
    localStorage.getItem("motion") ?? String(systemMotion.matches);
  document.documentElement.dataset.motion = enabled;
}
syncMotion();
systemMotion.addEventListener("change", syncMotion);

function Settings() {
  const [motion, setMotion] = useState(
    document.documentElement.dataset.motion === "true",
  );
  useEffect(() => {
    const update = () =>
      setMotion(document.documentElement.dataset.motion === "true");
    systemMotion.addEventListener("change", update);
    return () => systemMotion.removeEventListener("change", update);
  }, []);
  const { i18n } = useTranslation();
  useEffect(() => {
    document.documentElement.lang = i18n.language;
  }, [i18n.language]);
  return (
    <div className="flex items-center gap-1">
      <Button
        variant="ghost"
        className="motion-switch"
        aria-label={t("animations")}
        aria-pressed={motion}
        title={t(motion ? "disableMotion" : "enableMotion")}
        onClick={() => {
          if (!motion === systemMotion.matches)
            localStorage.removeItem("motion");
          else localStorage.setItem("motion", String(!motion));
          syncMotion();
          setMotion(!motion);
        }}
      >
        <Sparkles size={19} />
      </Button>
      <Button
        variant="ghost"
        aria-label={t("language") + ": " + i18n.language.toUpperCase()}
        onClick={() => {
          localStorage.lang = i18n.language === "de" ? "en" : "de";
          i18n.changeLanguage(localStorage.lang);
        }}
      >
        {i18n.language.toUpperCase()}
      </Button>
    </div>
  );
}
function Login({ setup }: { setup: boolean }) {
  const [visible, setVisible] = useState(false);
  const auth = useMutation({
    mutationFn: (body: Row) => api(setup ? "setup" : "login", "POST", body),
    onSuccess: () => location.reload(),
  });
  return (
    <div className="gate">
      <header>
        <Logo />
        <Settings />
      </header>
      <div className="login">
        <div className="art" aria-hidden="true">
          <div className="orbit" />
          <div className="hero-spool" />
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            auth.mutate({
              username: String(f.get("username")),
              password: String(f.get("password")),
            });
          }}
        >
          <div className="login-kicker">
            {t(setup ? "firstSetup" : "access")}
          </div>
          <h1>
            {t(setup ? "welcome" : "returning")}
            <span>.</span>
          </h1>
          <p>{t(setup ? "intro" : "signInHint")}</p>
          <label>
            {t("username")}
            <span className="credential">
              <UserRound size={18} />
              <input name="username" required autoComplete="username" />
            </span>
          </label>
          <label>
            {t("password")}
            <span className="credential">
              <LockKeyhole size={18} />
              <input
                type={visible ? "text" : "password"}
                name="password"
                required
                minLength={10}
                placeholder={t("hint")}
                autoComplete={setup ? "new-password" : "current-password"}
              />
              <button
                type="button"
                aria-label={t(visible ? "maskInput" : "revealInput")}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={19} /> : <Eye size={19} />}
              </button>
            </span>
          </label>
          {auth.error && <p role="alert">{auth.error.message}</p>}
          <Button disabled={auth.isPending}>
            {t(setup ? "setup" : "login")}
            <ArrowRight size={19} />
          </Button>
        </form>
      </div>
    </div>
  );
}
function Summary({ data, k, r }: { data: Inventory; k: Section; r: Row }) {
  const p =
    k === "products"
      ? r
      : k === "spools"
        ? lookup(data, "products", r.product_id)
        : null;
  const Icon = icons[k];
  if (p) {
    const colors = Array.isArray(p.colors) ? p.colors : [];
    const brand = lookup(data, "brands", p.brand_id);
    const spool = k === "spools";
    const count = spool
      ? 0
      : data.spools.filter((x) => x.product_id === p.id).length;
    return (
      <div className="material-card">
        <div
          className="material-art"
          style={
            { "--thread": colors[0] || "var(--orange)" } as React.CSSProperties
          }
        >
          <Filament
            colors={colors}
            level={spool ? Number(r.percent) / 100 : 1}
          />
          <span className="material-key">{p.material}</span>
          {spool && <span className="serial">{r.number}</span>}
        </div>
        <div className="material-info">
          <div className="material-title">
            <b>
              {[p.name, p.variant, p.color_name].filter(Boolean).join(" · ")}
            </b>
            <ChevronRight size={17} />
          </div>
          <p>
            {[brand?.name, p.material, ...colors].filter(Boolean).join(" · ")}
          </p>
          {spool ? (
            <>
              <div className="weight">
                <strong>{grams(Number(r.remaining))}</strong>
                <span>{Math.round(Number(r.percent))}%</span>
              </div>
              <Gauge percent={Number(r.percent)} colors={colors} />
              <div className="storage">
                <span>
                  {r.slot_id ? (
                    <>
                      <Printer size={15} />
                      <Position id={Number(r.slot_id)} />
                    </>
                  ) : (
                    <>
                      <MapPin size={15} />
                      {place(data, r.location_id)}
                    </>
                  )}
                </span>
                <b>{t(String(r.status))}</b>
              </div>
            </>
          ) : (
            <div className="storage">
              <span>Ø {number(Number(p.diameter))} mm</span>
              <b>
                {count} {t(count === 1 ? "singleSpool" : "spools")}
              </b>
            </div>
          )}
        </div>
      </div>
    );
  }
  // Spools on shelves inside this place count too.
  const inside = k === "locations" ? within(data, r.id) : new Set<number>();
  const related =
    k === "brands"
      ? data.products.filter((x) => x.brand_id === r.id)
      : data.spools.filter(
          (x) => !x.slot_id && inside.has(Number(x.location_id)),
        );
  const count = related.length;
  return (
    <div className="summary">
      <span className="category-mark">
        <Icon size={24} />
      </span>
      <div className="grow min-w-0">
        <b>{title(data, k, r)}</b>
        <p>
          {k === "locations"
            ? r.description
            : k === "empties"
              ? [grams(Number(r.tare)), r.notes].filter(Boolean).join(" · ")
              : r.website}
        </p>
      </div>
      {(k === "locations" || k === "brands") && (
        <div className="category-total">
          <span aria-hidden="true">
            {related.slice(0, 6).map((x) => {
              const colors = (
                k === "brands" ? x : lookup(data, "products", x.product_id)
              )?.colors;
              return Array.isArray(colors) && colors[0] ? (
                <i key={String(x.id)} style={{ background: colors[0] }} />
              ) : null;
            })}
          </span>
          {count}{" "}
          {t(
            k === "brands"
              ? count === 1
                ? "singleProduct"
                : "products"
              : count === 1
                ? "singleSpool"
                : "spools",
          )}
        </div>
      )}
      <ChevronRight className="summary-arrow" size={18} />
    </div>
  );
}
function Page({
  data,
  k,
  write,
}: {
  data: Inventory;
  k: Section;
  write: boolean;
}) {
  const { id: routeId, action } = useParams(),
    { id, origin } = useReelReturn(k, routeId, action),
    nav = useNavigate(),
    client = useQueryClient();
  const [q, search] = useState(""),
    [material, setMaterial] = useState(""),
    // Spools default to what is in stock; archived and empty ones stay reachable.
    [status, setStatus] = useState("stock"),
    [grid, toggle] = useState(() =>
      localStorage["layout-" + k]
        ? localStorage["layout-" + k] === "grid"
        : k === "spools" || k === "products",
    );
  const row = lookup(data, k, id ?? null);
  // Page outlives record changes, so the mutation remembers its record.
  const del = useMutation({
    mutationFn: (record: string) => api(k + "/" + record, "DELETE"),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["inventory"] });
      nav("/" + k);
    },
  });
  // Spools no longer need a filament first: the catalog picker creates one.
  const need = k === "products" && !data.brands.length ? "brands" : null;
  const add = (
    <Button asChild>
      <Link to={"/" + k + "/new"}>
        <Plus size={19} />
        {t("add" + k)}
      </Link>
    </Button>
  );
  if (id) {
    const form = id === "new" || !!action;
    return (
      <>
        <Link className="flex gap-2 items-center mb-5" to={"/" + k}>
          <ArrowLeft size={17} />
          {t(k)}
        </Link>
        <h1>
          {id === "new"
            ? t("add" + k)
            : !row
              ? t("missing")
              : action
                ? t(action)
                : String(row.number || row.name)}
        </h1>
        {form && write && (row || id === "new") ? (
          need ? (
            <div className="panel blank">
              <p>{t("first")}</p>
              <Button asChild>
                <Link to={"/" + need + "/new"}>{t("add" + need)}</Link>
              </Button>
            </div>
          ) : (
            <Editor
              // A new key per record and action starts the form afresh.
              key={k + "/" + id + "/" + action}
              data={data}
              row={row}
              k={k}
              copy={action === "copy"}
            />
          )
        ) : (
          row && (
            <div className="panel detail">
              <Summary {...{ data, k, r: row }} />
              {write && (
                <div className="flex gap-2 flex-wrap">
                  <Button asChild>
                    <Link to="edit">
                      <Pencil size={16} />
                      {t("edit")}
                    </Link>
                  </Button>
                  {k === "spools" && (
                    <Button variant="secondary" asChild>
                      <Link to="copy">
                        <Copy size={16} />
                        {t("copy")}
                      </Link>
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    onClick={() => confirm(t("confirm")) && del.mutate(id)}
                  >
                    <Trash2 size={16} />
                    {t("remove")}
                  </Button>
                </div>
              )}
              {(k === "spools" || k === "locations") && (
                <Button asChild variant="secondary">
                  <Link to={"/labels/" + k + "/" + row.id}>
                    <QrCode size={18} />
                    {t("labels")}
                  </Link>
                </Button>
              )}
              {k === "spools" && (
                <DryingPanel data={data} spool={row} write={write} />
              )}
              {k === "products" && (
                <BambuAssignment id={Number(row.id)} write={write} />
              )}
              {k === "spools" && <History id={Number(row.id)} />}
              {del.error && del.variables === id && (
                <p role="alert">{del.error.message}</p>
              )}
              <dl className="pair">
                {fields[k]
                  .split(" ")
                  .filter((key) => {
                    // The material card already shows the storage location unless loaded.
                    if (k === "spools" && key === "location_id" && !row.slot_id)
                      return false;
                    const value = row[key];
                    if (Array.isArray(value)) return value.length > 0;
                    return value != null && value !== "";
                  })
                  .map((key) => (
                    <div key={key}>
                      <dt>{fieldLabel(key)}</dt>
                      <dd>
                        {key === "image_url" && safeImage(row[key]) ? (
                          <img
                            className="product-image"
                            src={safeImage(row[key])}
                            alt={title(data, k, row)}
                            loading="lazy"
                            referrerPolicy="no-referrer"
                          />
                        ) : key === "product_id" ? (
                          title(data, k, row)
                        ) : key === "brand_id" ? (
                          lookup(data, "brands", row[key])?.name
                        ) : ["location_id", "parent_id"].includes(key) ? (
                          place(data, row[key])
                        ) : key === "status" ? (
                          t(String(row[key]))
                        ) : typeof row[key] === "boolean" ? (
                          t(row[key] ? "yes" : "no")
                        ) : Array.isArray(row[key]) ? (
                          (row[key] as string[]).join(", ")
                        ) : typeof row[key] === "number" ? (
                          number(row[key])
                        ) : ["purchased", "opened", "dried"].includes(key) ? (
                          day(String(row[key]))
                        ) : (
                          String(row[key])
                        )}
                      </dd>
                    </div>
                  ))}
                {k === "spools" && (
                  <div>
                    <dt>{t("length")}</dt>
                    <dd>{number(Number(row.meters))} m</dd>
                  </div>
                )}
              </dl>
            </div>
          )
        )}
      </>
    );
  }
  const productFor = (r: Row) =>
    k === "products"
      ? r
      : k === "spools"
        ? lookup(data, "products", r.product_id)
        : undefined;
  const materials = Array.from(
    new Set(
      data[k].map((r) => String(productFor(r)?.material || "")).filter(Boolean),
    ),
  ).sort();
  const rows = data[k].filter(
    (r) =>
      (!material || productFor(r)?.material === material) &&
      (k !== "spools" ||
        !status ||
        (status === "stock" ? inStock(r) : r.status === status)) &&
      matches(
        [
          title(data, k, r),
          ...Object.values(r),
          String(productFor(r)?.colors ?? ""),
          // Only spools have a storage location and a status.
          ...(k === "spools"
            ? [place(data, r.location_id), t(String(r.status))]
            : []),
        ].join(" "),
        q,
      ),
  );
  const Icon = icons[k];
  return (
    <>
      {k === "empties" && (
        <Link className="flex gap-2 items-center mb-5" to="/brands">
          <ArrowLeft size={17} />
          {t("brands")}
        </Link>
      )}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1>
          {t(k)} <small>{rows.length}</small>
        </h1>
        <div className="flex gap-2 flex-wrap">
          {k === "brands" && (
            <Button asChild variant="secondary">
              <Link to="/empties">
                <CircleDashed size={18} />
                {t("empties")}
              </Link>
            </Button>
          )}
          {write && add}
        </div>
      </div>
      {k === "empties" && <p>{t("emptiesHint")}</p>}
      {k === "spools" && (
        <p>
          {t("total")} ·{" "}
          {(
            data.spools
              .filter(inStock)
              .reduce((n, r) => n + Number(r.remaining), 0) / 1000
          ).toLocaleString(document.documentElement.lang)}{" "}
          kg
        </p>
      )}
      <div className="toolbar inventory-tools">
        <div className="relative grow">
          <Search className="absolute left-3 top-3" size={19} />
          <input
            aria-label={t("search")}
            style={{ paddingLeft: 40 }}
            placeholder={t("search")}
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </div>
        {materials.length > 0 && (
          <select
            aria-label={t("material")}
            value={material}
            onChange={(e) => setMaterial(e.target.value)}
          >
            <option value="">{t("allMaterials")}</option>
            {materials.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        )}
        {k === "spools" && (
          <select
            aria-label={t("status")}
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="stock">{t("inStockOnly")}</option>
            <option value="">{t("allStatuses")}</option>
            {["new", "active", "empty", "archived"].map((s) => (
              <option key={s} value={s}>
                {t(s)}
              </option>
            ))}
          </select>
        )}
        <div className="segmented">
          {[true, false].map((isGrid) => (
            <button
              type="button"
              aria-label={t(isGrid ? "grid" : "list")}
              aria-pressed={grid === isGrid}
              key={String(isGrid)}
              onClick={() => {
                toggle(isGrid);
                localStorage["layout-" + k] = isGrid ? "grid" : "list";
              }}
            >
              {isGrid ? <LayoutGrid size={18} /> : <List size={19} />}
            </button>
          ))}
        </div>
      </div>
      {!rows.length ? (
        <div className="blank panel">
          {!q && !material && k === "spools" && !data.spools.length ? (
            <div className="hero-spool" />
          ) : (
            <Icon size={50} />
          )}
          <h2>{t(data[k].length ? "none" : "start")}</h2>
          {!q && write && need && (
            <BrandFirst>
              <p>{t("first")}</p>
              <Button asChild>
                <Link to={"/" + need + "/new"}>{t("add" + need)}</Link>
              </Button>
            </BrandFirst>
          )}
        </div>
      ) : (
        <div className={grid ? "tiles" : "rows panel"}>
          {rows.map((r) => (
            <Link
              className={grid ? "panel" : ""}
              key={String(r.id)}
              onClick={(event) => openReel(event, nav, origin)}
              to={"/" + k + "/" + r.id}
            >
              <Summary {...{ data, k, r }} />
            </Link>
          ))}
        </div>
      )}
      {write && k === "brands" && <CatalogMakers brands={data.brands} q={q} />}
      {write && k === "products" && (
        <CatalogFilaments
          empty={!data.products.length}
          q={q}
          material={material}
        />
      )}
    </>
  );
}
function Retry() {
  return (
    <div className="blank">
      <p>{t("failed")}</p>
      <Button onClick={() => location.reload()}>{t("retry")}</Button>
    </div>
  );
}
function ShortLink({ type }: { type: string }) {
  const { id } = useParams();
  return <Navigate to={"/" + type + "/" + id} replace />;
}
function App() {
  usePageMotion();
  const client = useQueryClient();
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const off = () => setOnline(false);
    // Fetch again instead of reloading the page, which would empty open forms.
    const on = () => {
      setOnline(true);
      client.invalidateQueries();
    };
    window.addEventListener("offline", off);
    window.addEventListener("online", on);
    return () => {
      window.removeEventListener("offline", off);
      window.removeEventListener("online", on);
    };
  }, [client]);
  useTranslation();
  const location = useLocation();
  const session = useQuery({
    queryKey: ["session"],
    queryFn: () => api("session"),
  });
  // The last signed-in user, so an ended session keeps the page mounted.
  const [last, setLast] = useState<SessionUser>();
  const current: SessionUser | null | undefined = session.data?.user;
  // A saved offline copy says "reader", which is not the user's real role.
  const saved = !!session.data?.offline;
  if (current && !saved && current !== last) setLast(current);
  const { user, lost } = signedIn(current, last, !!session.data?.setup);
  const offline = !online || saved;
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    const expire = () => setExpired(true);
    window.addEventListener(EXPIRED, expire);
    return () => window.removeEventListener(EXPIRED, expire);
  }, []);
  const asking = expired || lost;
  const role = pageRole(user, last, saved);
  useLive(!!user && !offline && !asking);
  const inventory = useQuery<Inventory>({
    queryKey: ["inventory"],
    enabled: !!user,
    queryFn: async () =>
      Object.fromEntries(
        await Promise.all(sections.map(async (k) => [k, await api(k)])),
      ) as Inventory,
  });
  // A failed refresh keeps the loaded page (and open forms, for example while
  // the session is renewed); only a first load without data asks to retry.
  if (
    (session.isError && !session.data) ||
    (inventory.isError && !inventory.data)
  )
    return <Retry />;
  if (session.isPending) return <p>{t("loading")}</p>;
  if (!user) return <Login setup={session.data.setup} />;
  return (
    <div className="shell">
      {asking && (
        <Relogin username={user.username} done={() => setExpired(false)} />
      )}
      <aside>
        <Logo />
        <nav>
          <NavLink to="/dashboard" data-short={t("shortDash")}>
            <LayoutDashboard size={21} />
            {t("dashboard")}
          </NavLink>
          {sections.map((k) => {
            // A short list, reached from the brands and the spool form.
            if (k === "empties") return null;
            const Icon = icons[k];
            return (
              <NavLink
                data-short={t(
                  k === "products"
                    ? "shortProducts"
                    : k === "locations"
                      ? "shortPlaces"
                      : k,
                )}
                key={k}
                to={"/" + k}
              >
                <Icon size={21} />
                {t(k)}
              </NavLink>
            );
          })}
          <NavLink
            to="/printers"
            className="nav-break"
            data-short={t("printers")}
          >
            <Printer size={21} />
            {t("printers")}
          </NavLink>
          <NavLink to="/shopping" data-short={t("shortShopping")}>
            <ShoppingBasket size={21} />
            {t("shopping")}
          </NavLink>
          <NavLink to="/costs" data-short={t("costs")}>
            <ChartLine size={21} />
            {t("costs")}
          </NavLink>
          <NavLink to="/tools" data-short={t("shortTools")}>
            <Database size={21} />
            {t("tools")}
          </NavLink>
        </nav>
      </aside>
      <section>
        <header>
          {inventory.data && !expired && <Finder data={inventory.data} />}
          <b className="account">
            <span aria-hidden="true">
              {user.username.slice(0, 1).toUpperCase()}
            </span>
            {user.username}
          </b>
          <Button
            asChild
            variant="ghost"
            aria-label={t("scanQr")}
            title={t("scanQr")}
          >
            <Link to="/scan">
              <ScanLine size={21} />
            </Link>
          </Button>
          <Settings />
          <Button
            disabled={offline}
            variant="ghost"
            aria-label={t("logout")}
            onClick={async () => {
              await api("logout", "POST");
              window.location.reload();
            }}
          >
            <LogOut size={18} />
          </Button>
        </header>
        <main>
          {offline && (
            <p role="status" className="mb-4">
              {t(role === "reader" ? "offlineHint" : "offlineKept")}
            </p>
          )}
          {inventory.data ? (
            <Routes>
              <Route
                path="/dashboard"
                element={
                  <Dashboard
                    data={inventory.data}
                    admin={role === "admin"}
                    write={role !== "reader"}
                  />
                }
              />
              <Route
                path="/offers"
                element={
                  <Navigate to={"/shopping" + location.search} replace />
                }
              />
              <Route
                path="/shopping"
                element={
                  <Offers data={inventory.data} write={role !== "reader"} />
                }
              />
              <Route
                path="/costs"
                element={<Costs admin={role === "admin"} />}
              />
              <Route
                path="/tools"
                element={<Tools role={role} username={user.username} />}
              />
              <Route path="/scan" element={<Scanner />} />
              <Route
                path="/labels/:kind/:id?"
                element={
                  <Labels key={location.pathname} data={inventory.data} />
                }
              />
              <Route path="/s/:id" element={<ShortLink type="spools" />} />
              <Route path="/l/:id" element={<ShortLink type="locations" />} />
              <Route
                path="/printers"
                element={<Printers data={inventory.data} role={role} />}
              />
              {sections.map((k) => (
                <Route
                  key={k}
                  path={"/" + k + "/:id?/:action?"}
                  element={
                    <Page
                      key={
                        k === "spools" || k === "products"
                          ? k
                          : location.pathname
                      }
                      k={k}
                      write={role !== "reader"}
                      data={inventory.data}
                    />
                  }
                />
              ))}
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          ) : (
            t("loading")
          )}
        </main>
      </section>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider
    client={
      new QueryClient({
        // Without "always" a save during a connection drop would wait silently
        // and be sent later instead of reporting the problem.
        defaultOptions: {
          queries: { networkMode: "always", retry: 1 },
          mutations: { networkMode: "always" },
        },
      })
    }
  >
    <BrowserRouter useTransitions={false}>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);

if (import.meta.env.PROD && "serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js");
