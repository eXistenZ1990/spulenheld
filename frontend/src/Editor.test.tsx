import { it, expect } from "vitest";
import { render, fireEvent, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { Editor } from "./Editor";
it("subtracts the selected brand tare and rejects a negative result", () => {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Editor
          data={{
            products: [{ id: 1, brand_id: 1, name: "PLA" }],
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
