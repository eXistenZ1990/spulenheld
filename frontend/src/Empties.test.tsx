import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Editor } from "./Editor";
import type { Row, Section } from "./data";

const printed = { id: 7, name: "Printed PETG", tare: 180, notes: "" };

function show(empties: Row[], k: Section = "spools", row?: Row) {
  const client = new QueryClient();
  const form = (list: Row[]) => (
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <Editor
          data={{
            products: [
              { id: 1, brand_id: 1, name: "PLA" },
              { id: 2, brand_id: 2, name: "PETG" },
            ],
            brands: [
              { id: 1, name: "A", tare: 200 },
              { id: 2, name: "B", tare: 250 },
            ],
            locations: [],
            spools: [],
            empties: list,
          }}
          row={row}
          copy={false}
          k={k}
        />
      </QueryClientProvider>
    </MemoryRouter>
  );
  const { rerender } = render(form(empties));
  return { refresh: (list: Row[]) => rerender(form(list)) };
}
const field = (name: RegExp) => screen.getByLabelText(name) as HTMLInputElement;
const tare = () => field(/^Leergewicht \(g\)/);
const own = () => field(/^Eigene Leerspule/);
const type = (input: HTMLElement, value: string) =>
  fireEvent.change(input, { target: { value } });

/** Collects what the form sends to the server. */
function record() {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)));
      return new Response(JSON.stringify(printed), {
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return sent;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("takes over the weight of an own empty spool and recalculates the rest", () => {
  show([printed]);
  type(field(/^Filament \*/), "1");
  type(field(/Bruttogewicht/), "1200");
  expect(field(/Restgewicht/).value).toBe("1000");
  type(own(), "7");
  expect(tare().value).toBe("180");
  expect(field(/Restgewicht/).value).toBe("1020");
});

it("keeps the own empty spool when the filament changes afterwards", () => {
  show([printed]);
  type(own(), "7");
  type(field(/^Filament \*/), "2");
  expect(tare().value).toBe("180");
  // Without it, the form suggests the weight of the brand chosen meanwhile.
  type(own(), "");
  expect(tare().value).toBe("250");
});

it("releases the own empty spool when the weight is typed in", () => {
  show([printed]);
  type(own(), "7");
  type(tare(), "190");
  expect(own().value).toBe("");
  expect(tare().value).toBe("190");
});

const chosen = () =>
  (own() as unknown as HTMLSelectElement).selectedOptions[0].text;

it("shows what the form saves when the list changes meanwhile", () => {
  const { refresh } = show([printed]);
  type(own(), "7");
  // Another tab corrects the entry while the form is open.
  refresh([{ ...printed, tare: 190 }]);
  expect(chosen()).toBe("Printed PETG (180 g)");
  expect(tare().value).toBe("180");
  type(own(), "7");
  expect(chosen()).toBe("Printed PETG (190 g)");
  expect(tare().value).toBe("190");
  refresh([]);
  expect(chosen()).toBe("Printed PETG (190 g)");
});

const stored = {
  id: 3,
  product_id: 1,
  initial: 1000,
  remaining: 640,
  tare: 180,
  empty_spool: "Printed PETG",
  status: "active",
};

it("opens a stored spool with its own empty spool chosen", () => {
  show([printed], "spools", stored);
  expect(own().value).toBe("7");
  // Without it, the brand's spool is the best guess.
  type(own(), "");
  expect(tare().value).toBe("200");
});

it("saves the name with the weight and drops it with a typed weight", async () => {
  const sent = record();
  show([printed], "spools", { ...stored, tare: 200, empty_spool: "" });
  type(own(), "7");
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toMatchObject({ tare: 180, empty_spool: "Printed PETG" });
  type(tare(), "185");
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(2));
  expect(sent[1]).toMatchObject({ tare: 185, empty_spool: "" });
});

it("keeps the remaining weight of a stored spool that is not weighed", () => {
  show([printed], "spools", {
    id: 3,
    product_id: 1,
    initial: 1000,
    remaining: 640,
    tare: 250,
    status: "active",
  });
  type(own(), "7");
  expect(tare().value).toBe("180");
  expect(field(/Restgewicht/).value).toBe("640");
});

it("links to the list without leaving the form when there is no entry", () => {
  show([]);
  expect(screen.queryByLabelText(/^Eigene Leerspule/)).toBeNull();
  const link = screen.getByRole("link", { name: /Eigene Leerspule/ });
  expect(link.getAttribute("href")).toBe("/empties");
  expect(link.getAttribute("target")).toBe("_blank");
});

it("asks for the weight of a new empty spool instead of assuming zero", async () => {
  const sent = record();
  show([], "empties");
  expect(tare().value).toBe("");
  expect(tare().required).toBe(true);
  type(field(/^Name/), "Printed PETG");
  type(tare(), "180");
  fireEvent.click(screen.getByText("Speichern"));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toEqual({ name: "Printed PETG", tare: 180, notes: "" });
});
