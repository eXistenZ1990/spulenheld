# External printers (Klipper / OctoPrint)

Status: design approved and implemented 2026-12-14. The OctoPrint plugin only reads `/spool` and books `/use` with `use_length`, so it is supported; it reports larger blocks, so the limit per call is 5 kg instead of 1 kg. The spool history names the printer from the event, using the current printer name.

## Goal

Book filament consumption of printers that Spulenheld cannot reach itself, starting with Klipper (Moonraker, Fluidd, Mainsail). These tools already report usage to a spool manager over Spoolman's HTTP API v1. Spulenheld speaks that protocol, so a printer only needs a server address in its configuration. Spulenheld presents this as its own feature; the Spoolman compatibility is an internal protocol detail and the URL does not mention it.

## Decisions

- New printer connection `external` ("Klipper / OctoPrint") next to `local`, `cloud` and `none`.
- The interface is open, like Spoolman itself: no login, because Moonraker's `[spoolman]` section takes only a server address. It exists only for printers with the `external` connection, is read-only apart from booking usage, and is rate limited.
- Each external printer gets its own address `http://<spulenheld>/d/<code>`, so every booking is attributed to a printer.
- The 5-second usage reports are collected into one event per printer and spool ("consumption phase"), not one event per report and not a print job.
- Spool IDs are the normal Spulenheld IDs, the same numbers as on the labels (`/s/<id>`).

## Protocol facts (checked against the sources)

- Moonraker `components/spoolman.py`: server URL `<server>/api`, WebSocket `<server>/api/v1/spool`; it counts as connected only while the WebSocket is open. Calls `GET /v1/spool/{id}` (404 deselects the active spool) and `PUT /v1/spool/{id}/use` with `{"use_length": mm}` every `sync_rate` seconds (default 5). On any error except 404 it keeps the length and resends it later. A `deleted` spool event over the WebSocket deselects the active spool. Its proxy forwards any `/v1/...` request from the web clients.
- Fluidd: opens a WebSocket to `<server>/api/v1/` directly from the browser, probes `api/v1/info`, and through the proxy reads `/v1/info`, `/v1/spool` and `/v1/setting/currency`. Events have the form `{type: added|updated|deleted, resource, date, payload}`.
- The OctoPrint plugin is not checked yet. It is checked first during implementation. If it needs more than the endpoints below, the handbook lists it as unsupported.

## Architecture

- `printers.external_code` (string, unique, nullable): 10 random characters, created when a printer switches to `external`, and cleared when it switches away or is deleted. **Regenerate address** (admin, with confirmation) replaces it, and the old address returns 404 at once. An Alembic revision adds the column. Backups carry it with the `printers` table; older backups restore without a code.
- `app/external.py`: a router under `/d/{code}/api/v1`, outside `/api/v1`, without authentication, mounted before the SPA fallback.

| Path | Purpose |
|---|---|
| `GET /info` | Version string Fluidd accepts |
| `GET /spool`, `GET /spool/{id}` | Spools with nested filament and vendor |
| `GET /setting/currency` | Currency (EUR) |
| `PUT /spool/{id}/use` | Book usage |
| WebSocket `/` and `/spool` | Spool change events |

Every other method or path returns 405 or 404.

- Field mapping: Spulenheld brand → vendor, product → filament (name, material, `color_hex`/`multi_color_hexes`, density, diameter), spool → spool (`initial_weight`, `spool_weight` = tare, `remaining_weight`, `used_weight`, price, location name, purchase and opening dates, archived). Notes, supplier, batch, `tray_uuid`, `tag_uid` and `nfc_id` are never returned. Archived, removed and deleted spools are left out of lists and return 404.
- The printer card for `external` shows the address and a ready-to-copy `moonraker.conf` block. Labels in German and English.

## Booking

1. `PUT /use` takes exactly one of `use_length` (mm) or `use_weight` (g), finite, greater than 0 and at most 5 kg per call. Otherwise it returns 400 or 422.
2. Length becomes grams: `π · (d/2)² · L / 1000 · ρ` with the product's diameter (mm) and density (g/cm³). A value of 0 falls back to 1.75 mm or 1.24 g/cm³, logged once per product, because a non-404 error would make Moonraker resend forever.
3. Under the shared inventory lock, `spool.remaining` drops at once, but not below 0. Grams beyond 0 are not counted.
4. Consumption phase: the first call for a (printer, spool) pair creates an event `printed`, `source: "external"`, `data: {printer, grams, remaining, price}`, with the price per gram locked as the other event writers do. Calls within 120 s update that event. A pause of 120 s starts a new phase. (Implemented differently after review: tool changes keep a phase, it ends with the UTC hour; see docs/DECISIONS.md.) The phase lives in the event row, so a restart loses nothing.
5. The version counter for web clients is raised at most every 30 s per printer and at the end of a phase.

- Costs: the ledger already reads consumption from `remaining` differences. `costs.breakdown` falls back to `data.printer` when an event has no job, so external printers show up under consumption by printer. Energy costs are not computed because there is no job duration.
- Position: the spool stays at its location. Klipper printers have no AMS, and Spulenheld cannot see which spool is loaded. The spool's history shows the bookings with the printer name.
- Warnings, notifications, Home Assistant and the app follow automatically from `remaining`.

## WebSocket

Each connection remembers the state it last sent for each spool. On every inventory version change, whether from web, app, AMS or this interface, it sends `updated` for changed spools and `deleted` for archived, removed or deleted ones, with `resource: "spool"`. A ping every 30 s drops dead connections.

## Limits and error handling

- At most 10 bookings per second per code (429 above that; Moonraker resends), request bodies up to 4 KiB, at most 8 WebSocket connections per code and 32 overall.
- Errors use `{"message": ...}`: an unknown or old code, or a printer no longer `external`, returns 404. An unknown, archived or deleted spool returns 404, and Moonraker deselects it. Invalid values return 400 or 422.
- Reverse proxies must pass WebSockets on `/d/*`. README and handbook say so.

## Tests

- Backend: length conversion and fallbacks; clamping at 0; phases (update within 120 s, new phase after a pause or a spool change, two printers in parallel, restart); 404, 405, 429 and body limit; hidden fields and archived spools; WebSocket `updated`/`deleted` after changes through the normal API and AMS reports, plus connection limits; `breakdown` printer attribution; migration up and down; restore with and without `external_code`.
- Contract: a fixture lists the calls of Moonraker and Fluidd (source file and commit, paths, methods, bodies, WebSocket paths, fields read by Fluidd's types). The test replays them and checks the responses for those fields.
- Frontend (Vitest): the `external` connection shows the address and snippet, regenerating asks first, German and English labels.
- Playwright, on a separate fresh demo as described in `simulator/README.md`, never on the user's installation: create an external printer, read its address from the card, book like Moonraker in several `/use` calls, then check the remaining weight, one event with the printer name and the costs page.
- Optional, by hand: a real Klipper printer with the address in `moonraker.conf`, a spool selected in Fluidd and a short print.

## Documentation

- `ARCHITECTURE.md`: the module, the phases and the WebSocket.
- `DECISIONS.md`: why the protocol is compatible with Spoolman, why the interface is open, and why phases instead of jobs.
- `HANDBUCH.md`: a section "Klipper und OctoPrint" with the snippet:

```ini
[spoolman]
server: http://spulenheld:8080/d/<code>
sync_rate: 5
```

## Done when

A Klipper printer configured with its Spulenheld address lists the spools in Fluidd. Selecting a spool and printing lowers its remaining weight during the print. The spool history shows one booking per spool and phase with the printer name, and the costs page attributes the filament to that printer. All checks in AGENTS.md pass.
