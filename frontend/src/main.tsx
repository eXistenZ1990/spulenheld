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
  Disc3,
  Layers3,
  Tag,
  Warehouse,
  LogOut,
  Search,
  Plus,
  ChevronRight,
  ArrowLeft,
  Monitor,
  Sun,
  Moon,
  Copy,
  Pencil,
  Trash2,
  LayoutGrid,
  List,
} from "lucide-react";
import {
  api,
  t,
  fields,
  sections,
  lookup,
  place,
  title,
  type Section,
  type Row,
  type Inventory,
} from "./data";
import { Editor, fieldLabel } from "./Editor";
import { DryingPanel } from "./Drying";
import { Button } from "./ui/button";
import "./style.css";
import { Dashboard, History } from "./Dashboard";
import { Labels, Scanner, Tools } from "./Tools";
import {
  Printer,
  House,
  Database,
  ScanLine,
  QrCode,
  ChartLine,
} from "lucide-react";
import { Printers, useLive, Position } from "./Printers";
import { Costs } from "./Costs";

const icons = {
  spools: Disc3,
  products: Layers3,
  brands: Tag,
  locations: Warehouse,
};
function Logo() {
  return (
    <div className="logo">
      <Disc3 size={34} strokeWidth={2.6} />
      Spulenheld
    </div>
  );
}
function Settings() {
  const { i18n } = useTranslation();
  const [theme, set] = useState(localStorage.theme || "system");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.theme = theme;
  }, [theme]);
  useEffect(() => {
    document.documentElement.lang = i18n.language;
  }, [i18n.language]);
  const Icon = theme === "system" ? Monitor : theme === "dark" ? Moon : Sun;
  return (
    <div className="flex items-center gap-1">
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
      <Button
        variant="ghost"
        aria-label={t("theme") + " · " + t(theme)}
        title={t(theme)}
        onClick={() =>
          set(
            theme === "system"
              ? "light"
              : theme === "light"
                ? "dark"
                : "system",
          )
        }
      >
        <Icon size={19} />
      </Button>
    </div>
  );
}
function Login({ setup }: { setup: boolean }) {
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
      <div className="login panel">
        <div className="art" aria-hidden="true">
          <div />
          <div />
          <div />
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
          <h1>{t(setup ? "welcome" : "login")}</h1>
          {setup && <p>{t("intro")}</p>}
          <label>
            {t("username")}
            <input name="username" required autoComplete="username" />
          </label>
          <label>
            {t("password")}
            <input
              type="password"
              name="password"
              required
              minLength={10}
              placeholder={t("hint")}
              autoComplete={setup ? "new-password" : "current-password"}
            />
          </label>
          {auth.error && <p role="alert">{auth.error.message}</p>}
          <Button disabled={auth.isPending}>
            {t(setup ? "setup" : "login")}
            <ChevronRight size={18} />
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
  const pct = Math.min(100, Number(r.percent ?? 100));
  const colors = p?.colors as string[] | undefined;
  return (
    <div className="summary">
      {colors ? (
        <div
          className="ring"
          style={{
            background:
              "conic-gradient(" +
              colors.join(",") +
              ", " +
              colors[0] +
              " " +
              pct +
              "%, var(--line) " +
              pct +
              "%)",
          }}
        >
          <span>
            {r.percent != null ? Math.round(Number(r.percent)) + "%" : ""}
          </span>
        </div>
      ) : (
        <Icon size={30} />
      )}
      <div className="grow min-w-0">
        <b>{title(data, k, r)}</b>
        <p>
          {r.number && r.number + " · "}
          {colors?.join(" / ")}
          {k === "locations"
            ? r.description
            : k === "brands"
              ? r.website
              : null}
        </p>
      </div>
      {k === "spools" && (
        <div>
          <b>{r.remaining} g</b>
          <p>
            {r.slot_id ? (
              <Position id={Number(r.slot_id)} />
            ) : (
              place(data, r.location_id)
            )}{" "}
            · {t(String(r.status))}
          </p>
        </div>
      )}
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
  const { id, action } = useParams(),
    nav = useNavigate(),
    client = useQueryClient();
  const [q, search] = useState(""),
    [grid, toggle] = useState(false);
  const row = lookup(data, k, id ?? null);
  const del = useMutation({
    mutationFn: () => api(k + "/" + id, "DELETE"),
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
            <Editor data={data} row={row} k={k} copy={action === "copy"} />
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
                    onClick={() => confirm(t("confirm")) && del.mutate()}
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
              {k === "spools" && <History id={Number(row.id)} />}
              {del.error && <p role="alert">{del.error.message}</p>}
              <dl className="pair">
                {fields[k]
                  .split(" ")
                  .filter((key) => {
                    const value = row[key];
                    if (Array.isArray(value)) return value.length > 0;
                    return value != null && value !== "";
                  })
                  .map((key) => (
                    <div key={key}>
                      <dt>{fieldLabel(key)}</dt>
                      <dd>
                        {key === "product_id"
                          ? title(data, k, row)
                          : key === "brand_id"
                            ? lookup(data, "brands", row[key])?.name
                            : ["location_id", "parent_id"].includes(key)
                              ? place(data, row[key])
                              : key === "status"
                                ? t(String(row[key]))
                                : typeof row[key] === "boolean"
                                  ? t(row[key] ? "yes" : "no")
                                  : Array.isArray(row[key])
                                    ? (row[key] as string[]).join(", ")
                                    : String(row[key])}
                      </dd>
                    </div>
                  ))}
                {k === "spools" && (
                  <div>
                    <dt>{t("length")}</dt>
                    <dd>{row.meters} m</dd>
                  </div>
                )}
              </dl>
            </div>
          )
        )}
      </>
    );
  }
  const rows = data[k].filter((r) =>
    [
      title(data, k, r),
      ...Object.values(r),
      place(data, r.location_id),
      t(String(r.status)),
    ]
      .join(" ")
      .toLowerCase()
      .includes(q.toLowerCase()),
  );
  const Icon = icons[k];
  return (
    <>
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1>
          {t(k)} <small>{data[k].length}</small>
        </h1>
        {write && add}
      </div>
      {k === "spools" && (
        <p>
          {t("total")} ·{" "}
          {(
            data.spools.reduce((n, r) => n + Number(r.remaining), 0) / 1000
          ).toLocaleString(document.documentElement.lang)}{" "}
          kg
        </p>
      )}
      <div className="toolbar">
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
        <Button
          variant="secondary"
          aria-label={t(grid ? "list" : "grid")}
          onClick={() => toggle(!grid)}
        >
          {grid ? <List /> : <LayoutGrid />}
        </Button>
      </div>
      {!rows.length ? (
        <div className="blank panel">
          <Icon size={50} />
          <h2>{t(q ? "none" : "start")}</h2>
          {!q && write && need && (
            <>
              <p>{t("first")}</p>
              <Button asChild>
                <Link to={"/" + need + "/new"}>{t("add" + need)}</Link>
              </Button>
            </>
          )}
        </div>
      ) : (
        <div className={grid ? "tiles" : "rows panel"}>
          {rows.map((r) => (
            <Link
              className={grid ? "panel" : ""}
              key={String(r.id)}
              to={"/" + k + "/" + r.id}
            >
              <Summary {...{ data, k, r }} />
            </Link>
          ))}
        </div>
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
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const off = () => setOnline(false);
    const on = () => window.location.reload();
    window.addEventListener("offline", off);
    window.addEventListener("online", on);
    return () => {
      window.removeEventListener("offline", off);
      window.removeEventListener("online", on);
    };
  }, []);
  useTranslation();
  const location = useLocation();
  const session = useQuery({
    queryKey: ["session"],
    queryFn: () => api("session"),
  });
  const user = session.data?.user;
  const offline = !online || session.data?.offline;
  const role = offline ? "reader" : user?.role;
  useLive(!!user && !offline);
  const inventory = useQuery<Inventory>({
    queryKey: ["inventory"],
    enabled: !!user,
    queryFn: async () =>
      Object.fromEntries(
        await Promise.all(sections.map(async (k) => [k, await api(k)])),
      ) as Inventory,
  });
  if (session.isError || inventory.isError) return <Retry />;
  if (session.isPending) return <p>{t("loading")}</p>;
  if (!user) return <Login setup={session.data.setup} />;
  return (
    <div className="shell">
      <aside>
        <Logo />
        <nav>
          <NavLink to="/dashboard" data-short={t("shortDash")}>
            <House size={21} />
            {t("dashboard")}
          </NavLink>
          {sections.map((k) => {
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
          <NavLink to="/printers" data-short={t("printers")}>
            <Printer size={21} />
            {t("printers")}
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
          <b>{user.username}</b>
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
              {t("offlineHint")}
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
                path="/costs"
                element={<Costs admin={role === "admin"} />}
              />
              <Route path="/tools" element={<Tools role={role} />} />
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
                      key={location.pathname}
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
        defaultOptions: { queries: { networkMode: "always", retry: 1 } },
      })
    }
  >
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);

if (import.meta.env.PROD && "serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js");
