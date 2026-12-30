import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { BrandFirst, CatalogFilaments, CatalogMakers } from "./CatalogShelf";
import { catalogPath } from "./Catalog";
import { Editor } from "./Editor";

const info = {
  enabled: true,
  count: 6,
  manufacturers: [
    { name: "Bambu Lab", count: 3 },
    { name: "eSUN", count: 2 },
    { name: "Prusament & Co", count: 1 },
  ],
  sources: [],
};
const entry = {
  id: 9,
  ref: "ofd.example:ofd_9",
  manufacturer: "Bambu Lab",
  name: "PLA Matte Charcoal",
  material: "PLA",
  weight: 1000,
  spool_weight: 250,
  diameter: 1.75,
  colors: ["#000000"],
  finish: "",
};

const lines = [
  { material: "PETG", line: "PETG HF", count: 1 },
  { material: "PLA", line: "PLA Matte", count: 2 },
];

function stub(catalog: object = info, use?: Promise<void>) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      urls.push(url);
      if (use && url.endsWith("catalog/use")) await use;
      const reply = url.endsWith("catalog/info")
        ? catalog
        : url.endsWith("session")
          ? { user: { role: "user" } }
          : url.endsWith("catalog/use")
            ? { product_id: 4, initial: 1000, tare: 250, price: null }
            : url.includes("catalog/lines")
              ? lines
              : [entry];
      return new Response(JSON.stringify(reply), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return urls;
}

function Place() {
  const { pathname, search } = useLocation();
  return <output>{pathname + search}</output>;
}

function tree(ui: ReactNode, client: QueryClient, path = "/") {
  return (
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={client}>
        <Routes>
          <Route path="*" element={ui} />
        </Routes>
        <Place />
      </QueryClientProvider>
    </MemoryRouter>
  );
}

const details = () => document.querySelector("details")!;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists catalog manufacturers that are not own brands yet", async () => {
  stub();
  render(
    tree(
      <CatalogMakers brands={[{ id: 1, name: " bambu lab " }]} q="" />,
      new QueryClient(),
    ),
  );
  const list = await screen.findByRole("list", { hidden: true });
  const links = within(list).getAllByRole("link", { hidden: true });
  expect(links.map((a) => a.textContent)).toEqual([
    "eSUN2 Filamente",
    "Prusament & Co1 Filament",
  ]);
  expect(screen.getByText(/Weitere Hersteller aus dem Katalog/)).toBeTruthy();
  expect(details().open).toBe(false);
  // Names may hold characters with a meaning in URLs.
  fireEvent.click(links[1]);
  expect(screen.getByText("/spools/new?maker=Prusament+%26+Co")).toBeTruthy();
});

it("opens the manufacturers for a search and hides them without a match", async () => {
  stub();
  const client = new QueryClient();
  const own = [{ id: 1, name: "Bambu Lab" }];
  const { rerender } = render(
    tree(<CatalogMakers brands={own} q="" />, client),
  );
  await screen.findByRole("list", { hidden: true });
  rerender(tree(<CatalogMakers brands={own} q="esu" />, client));
  expect(details().open).toBe(true);
  expect(screen.getAllByRole("link")).toHaveLength(1);
  rerender(tree(<CatalogMakers brands={own} q="bambu" />, client));
  expect(details()).toBeNull();
});

it("shows the catalog opened while there are no own entries", async () => {
  stub();
  render(tree(<CatalogMakers brands={[]} q="" />, new QueryClient()));
  await screen.findByRole("list");
  expect(details().open).toBe(true);
});

it("stays away while the catalog is off or not loaded", async () => {
  for (const state of [
    { ...info, enabled: false },
    { ...info, count: 0, manufacturers: [] },
  ]) {
    const urls = stub(state);
    render(
      tree(
        <>
          <CatalogMakers brands={[]} q="" />
          <CatalogFilaments empty q="" material="" />
        </>,
        new QueryClient(),
      ),
    );
    await vi.waitFor(() => expect(urls.length).toBeGreaterThan(0));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(details()).toBeNull();
    cleanup();
  }
});

it("offers the catalog below the filaments without a search of its own", async () => {
  stub();
  render(
    tree(
      <CatalogFilaments empty={false} q="" material="" />,
      new QueryClient(),
    ),
  );
  expect(await screen.findByText(/Filamente aus dem Katalog/)).toBeTruthy();
  expect(details().open).toBe(false);
  expect(screen.getByLabelText("Hersteller")).toBeTruthy();
  // The search above the list already covers the catalog.
  expect(screen.queryByLabelText("Filament suchen")).toBeNull();
});

it("searches the catalog along with the list and opens the taken filament", async () => {
  const urls = stub();
  render(
    tree(
      <CatalogFilaments empty={false} q="charcoal" material="PLA" />,
      new QueryClient(),
      "/products",
    ),
  );
  const hit = await screen.findByText("PLA Matte Charcoal");
  expect(details().open).toBe(true);
  expect(screen.queryByLabelText("Hersteller")).toBeNull();
  expect(
    urls.some((url) =>
      url.endsWith("catalog?limit=40&q=charcoal&material=PLA"),
    ),
  ).toBe(true);
  fireEvent.click(hit);
  expect(await screen.findByText("/products/4")).toBeTruthy();
});

it("returns to the state the user chose once a search ends", async () => {
  stub();
  const client = new QueryClient();
  const own = [{ id: 1, name: "Bambu Lab" }];
  const at = (q: string) => tree(<CatalogMakers brands={own} q={q} />, client);
  const { rerender } = render(at(""));
  fireEvent.click(await screen.findByText(/Weitere Hersteller/));
  expect(details().open).toBe(true);
  // Neither a search nor one without a match folds the section again.
  rerender(at("bambu"));
  expect(details()).toBeNull();
  rerender(at(""));
  expect(details().open).toBe(true);
  fireEvent.click(screen.getByText(/Weitere Hersteller/));
  expect(details().open).toBe(false);
  rerender(at("esun"));
  expect(details().open).toBe(true);
  fireEvent.click(screen.getByText(/Weitere Hersteller/));
  expect(details().open).toBe(false);
});

it("offers only filament types of the material the list is filtered by", async () => {
  stub();
  render(
    tree(<CatalogFilaments empty q="" material="PLA" />, new QueryClient()),
  );
  fireEvent.change(await screen.findByLabelText("Hersteller"), {
    target: { value: "Bambu Lab" },
  });
  expect(
    await screen.findByRole("option", { name: "PLA Matte (2)" }),
  ).toBeTruthy();
  expect(screen.queryByRole("option", { name: "PETG HF (1)" })).toBeNull();
});

it("does not pull the user back when a pick finishes late", async () => {
  let release = () => {};
  const urls = stub(info, new Promise<void>((resolve) => (release = resolve)));
  const client = new QueryClient();
  const { rerender } = render(
    tree(<CatalogFilaments empty q="charcoal" material="" />, client),
  );
  fireEvent.click(await screen.findByText("PLA Matte Charcoal"));
  await vi.waitFor(() =>
    expect(urls.some((url) => url.endsWith("catalog/use"))).toBe(true),
  );
  rerender(tree(<p>elsewhere</p>, client));
  release();
  await vi.waitFor(() => expect(client.isMutating()).toBe(0));
  expect(screen.getByText("/")).toBeTruthy();
});

it("cuts a pasted search to the length the server accepts", () => {
  const path = catalogPath("x".repeat(150), "");
  expect(new URLSearchParams(path.split("?")[1]).get("q")).toHaveLength(100);
});

it("asks for a brand first only without a usable catalog", async () => {
  stub({ ...info, enabled: false });
  render(tree(<BrandFirst>brand first</BrandFirst>, new QueryClient()));
  expect(await screen.findByText("brand first")).toBeTruthy();
  cleanup();
  stub();
  const client = new QueryClient();
  render(tree(<BrandFirst>brand first</BrandFirst>, client));
  await vi.waitFor(() =>
    expect(client.getQueryData(["catalog-info"])).toBeTruthy(),
  );
  expect(screen.queryByText("brand first")).toBeNull();
});

it("starts the spool form with the manufacturer from the link", async () => {
  const data = {
    products: [],
    brands: [],
    locations: [],
    spools: [],
    empties: [],
  };
  const form = <Editor data={data} copy={false} k="spools" />;
  stub();
  render(tree(form, new QueryClient(), "/spools/new?maker=eSUN"));
  const maker = await screen.findByLabelText("Hersteller");
  expect((maker as HTMLSelectElement).value).toBe("eSUN");
  expect(await screen.findByLabelText("Filamentart")).toBeTruthy();
  cleanup();
  // A manufacturer the catalog no longer lists must not limit the search.
  render(tree(form, new QueryClient(), "/spools/new?maker=Gone"));
  const none = await screen.findByLabelText("Hersteller");
  expect((none as HTMLSelectElement).value).toBe("");
  expect(screen.queryByLabelText("Filamentart")).toBeNull();
});
