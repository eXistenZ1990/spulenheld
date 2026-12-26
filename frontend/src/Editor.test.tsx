import { it, expect, vi, afterEach } from "vitest";
import { render, fireEvent, screen, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { Editor } from "./Editor";
import type { Row } from "./data";
it("subtracts the selected brand tare and rejects a negative result", () => {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [{ id: 1, brand_id: 1, name: "PLA" }],
            empties: [],
            brands: [{ id: 1, tare: 200 }],
            locations: [],
            spools: [],
          }}
          copy={false}
          k="spools"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  fireEvent.change(screen.getByLabelText("Filament *"), {
    target: { value: "1" },
  });
  const gross = screen.getByLabelText(/Bruttogewicht/);
  fireEvent.change(gross, { target: { value: "350" } });
  expect((screen.getByLabelText(/Restgewicht/) as HTMLInputElement).value).toBe(
    "150",
  );
  fireEvent.change(gross, { target: { value: "150" } });
  expect((screen.getByText("Speichern") as HTMLButtonElement).disabled).toBe(
    true,
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("sends product barcodes as a list of codes", async () => {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)));
      return new Response(JSON.stringify({ id: 1 }), {
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [],
            empties: [],
            brands: [{ id: 1, name: "Brand", tare: 0 }],
            locations: [],
            spools: [],
          }}
          row={{
            id: 1,
            brand_id: 1,
            name: "Basic",
            material: "PLA",
            colors: ["#001122"],
            barcodes: ["4012345678901"],
          }}
          copy={false}
          k="products"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  fireEvent.change(screen.getByLabelText(/Barcodes/), {
    target: { value: "4012345678901, 12345670 " },
  });
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0].barcodes).toEqual(["4012345678901", "12345670"]);
});

it("does not copy barcodes to a duplicated product", () => {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [],
            empties: [],
            brands: [],
            locations: [],
            spools: [],
          }}
          row={{ id: 1, name: "Basic", barcodes: ["4012345678901"] }}
          copy
          k="products"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  expect((screen.getByLabelText(/Barcodes/) as HTMLInputElement).value).toBe(
    "",
  );
});

it("leaves unchanged barcodes out of a product edit", async () => {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)));
      return new Response(JSON.stringify({ id: 1 }), {
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [],
            empties: [],
            brands: [{ id: 1, name: "Brand", tare: 0 }],
            locations: [],
            spools: [],
          }}
          row={{
            id: 1,
            brand_id: 1,
            name: "Basic",
            material: "PLA",
            colors: ["#001122"],
            barcodes: ["4012345678901"],
          }}
          copy={false}
          k="products"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).not.toHaveProperty("barcodes");
  expect(sent[0].name).toBe("Basic");
});

it("tells the server which weight a spool edit was loaded with", async () => {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)));
      return new Response(JSON.stringify({ id: 1 }), {
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [{ id: 1, brand_id: 1, name: "PLA" }],
            empties: [],
            brands: [{ id: 1, tare: 200 }],
            locations: [],
            spools: [],
          }}
          row={{
            id: 1,
            product_id: 1,
            initial: 1000,
            remaining: 500,
            tare: 200,
            status: "active",
          }}
          copy={false}
          k="spools"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toMatchObject({ remaining: 500, loaded_remaining: 500 });
  fireEvent.change(screen.getByLabelText(/Restgewicht/), {
    target: { value: "420" },
  });
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(2));
  expect(sent[1].remaining).toBe(420);
  expect(sent[1]).not.toHaveProperty("loaded_remaining");
});

function spoolForm(row?: Row) {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [{ id: 1, brand_id: 1, name: "PLA" }],
            empties: [],
            brands: [{ id: 1, tare: 80 }],
            locations: [],
            spools: [],
          }}
          row={row}
          copy={false}
          k="spools"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return {
    initial: screen.getByLabelText(/Nettogewicht neu/) as HTMLInputElement,
    remaining: screen.getByLabelText(/Restgewicht/) as HTMLInputElement,
  };
}

it("keeps the remaining weight when a full spool's initial weight is edited", () => {
  const { initial, remaining } = spoolForm({
    id: 2,
    product_id: 1,
    initial: 1000,
    remaining: 1000,
    tare: 80,
    status: "new",
  });
  fireEvent.change(initial, { target: { value: "250" } });
  expect(initial.value).toBe("250");
  expect(remaining.value).toBe("1000");
});

it("fills a new spool up to its initial weight", () => {
  const { initial, remaining } = spoolForm();
  fireEvent.change(initial, { target: { value: "750" } });
  expect(remaining.value).toBe("750");
});

it("keeps the weight it was opened with when live data changes", async () => {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)));
      return new Response(JSON.stringify({ id: 1 }), {
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  const data = {
    products: [{ id: 1, brand_id: 1, name: "PLA" }],
    empties: [],
    brands: [{ id: 1, tare: 200 }],
    locations: [],
    spools: [],
  };
  const row: Row = {
    id: 1,
    product_id: 1,
    initial: 1000,
    remaining: 500,
    tare: 200,
    status: "active",
    barcodes: [],
  };
  const client = new QueryClient();
  const form = (current: Row) => (
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <Editor data={data} row={current} copy={false} k="spools" />
      </QueryClientProvider>
    </MemoryRouter>
  );
  const { rerender } = render(form(row));
  // A print books 20 g and the app learns a barcode while the form is open.
  // The printer also learns the RFID tag of the spool it was loaded into.
  rerender(
    form({
      ...row,
      remaining: 480,
      barcodes: ["4012345678901"],
      tray_uuid: "A".repeat(32),
      tag_uid: "04AABBCC",
    }),
  );
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toMatchObject({ remaining: 500, loaded_remaining: 500 });
  expect(sent[0]).not.toHaveProperty("barcodes");
  // Unchanged tags are left out, so the server keeps the learned ones.
  expect(sent[0]).not.toHaveProperty("tray_uuid");
  expect(sent[0]).not.toHaveProperty("tag_uid");
  expect(sent[0]).not.toHaveProperty("nfc_id");
});

it("changes only the first color of a multicolor filament", () => {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [],
            empties: [],
            brands: [{ id: 1, tare: 0 }],
            locations: [],
            spools: [],
          }}
          row={{
            id: 1,
            brand_id: 1,
            name: "Dual",
            colors: ["#111111", "#222222"],
          }}
          copy={false}
          k="products"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  fireEvent.change(screen.getByLabelText("Erste Farbe"), {
    target: { value: "#ff0000" },
  });
  expect(
    (document.querySelector("input[pattern]") as HTMLInputElement).value,
  ).toBe("#ff0000, #222222");
});

it("never offers a place inside the edited one as its parent", () => {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [],
            empties: [],
            brands: [],
            spools: [],
            locations: [
              { id: 1, name: "Keller", parent_id: null },
              { id: 2, name: "Regal", parent_id: 1 },
              { id: 3, name: "Fach", parent_id: 2 },
              { id: 4, name: "Werkstatt", parent_id: null },
            ],
          }}
          row={{ id: 1, name: "Keller", parent_id: null }}
          copy={false}
          k="locations"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  const options = [...document.querySelectorAll("option")].map(
    (o) => o.textContent,
  );
  expect(options.some((o) => o?.includes("Werkstatt"))).toBe(true);
  expect(options.some((o) => o?.includes("Regal") || o?.includes("Fach"))).toBe(
    false,
  );
});
