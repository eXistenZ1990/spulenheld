import { expect, it } from "vitest";
import { TextReader, Uint8ArrayWriter, ZipWriter } from "@zip.js/zip.js";
import { readPlates } from "./amsPlan";

const CONFIG = "Metadata/slice_info.config";
const xml =
  '<config><plate><metadata key="index" value="2"/>' +
  '<filament id="1" type="PLA" color="#FF0000" used_g="12.5"/></plate></config>';

async function archive(
  entries: Record<string, string>,
  options: { password?: string } = {},
) {
  const zip = new ZipWriter(new Uint8ArrayWriter(), { useWebWorkers: false });
  for (const [name, text] of Object.entries(entries))
    await zip.add(name, new TextReader(text), options);
  return new Uint8Array(await zip.close());
}
const file = (bytes: Uint8Array) =>
  new File([new Uint8Array(bytes)], "plate.3mf");

it("reads the sliced plates and ignores the other files", async () => {
  const bytes = await archive({
    "3D/3dmodel.model": "<model/>",
    [CONFIG]: xml,
  });
  expect(await readPlates(file(bytes))).toEqual([
    {
      index: 2,
      items: [{ id: 1, material: "PLA", color: "FF0000", used: 12.5 }],
    },
  ]);
});

it("refuses files without usable slicing data", async () => {
  const unsliced = await archive({ "3D/3dmodel.model": "<model/>" });
  const locked = await archive({ [CONFIG]: xml }, { password: "x" });
  const huge = await archive({ [CONFIG]: xml + " ".repeat(5 * 1024 * 1024) });
  for (const bytes of [unsliced, locked, huge, new Uint8Array([1, 2, 3])])
    await expect(readPlates(file(bytes))).rejects.toThrow();
});

it("refuses a damaged archive", async () => {
  const bytes = await archive({ [CONFIG]: xml });
  // The entry's data starts after the 30-byte header and the file name.
  const start = 30 + CONFIG.length + 40;
  const damaged = bytes.map((b, i) =>
    i >= start && i < start + 8 ? b ^ 0xff : b,
  );
  await expect(readPlates(file(damaged))).rejects.toThrow();
});
