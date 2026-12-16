# Prusa printers (PrusaLink)

Status: design approved and implemented 2026-12-16. The PrusaLink user shows as `auth_error` (the existing label) instead of a new `auth_failed`. Spools are taken out with `POST /slots/{id}/unload`. Status and job are polled on the same cadence; a job lost while offline is closed after 30 minutes. After a refused login the worker retries every 5 minutes instead of waiting for new settings, because printers may refuse briefly while restarting. After a Codex review: changing the host or login or leaving PrusaLink closes running jobs for review, and the downgrade refuses while PrusaLink printers exist.

## Goal

Track print jobs and book filament consumption of Prusa printers on the local network, the same way Spulenheld does for Bambu printers: one job per print, consumption booked at the end, a filament check at print start, and corrections in the job list. The first version covers printers with one tool: MK4/MK4S, MK3.9, Core One, MINI and MK3S with PrusaLink.

## Decisions

- New printer connection `prusalink` next to `local`, `cloud`, `external` and `none`. Only printer catalog models of Prusa Research may use it; others get `catalog_not_connectable`.
- Local only. Prusa Connect (cloud) is out of scope: its API is undocumented and gives no reliable file access.
- One tool per printer. MMU3 and XL multi-tool support come later.
- Spulenheld polls PrusaLink, because PrusaLink cannot push. It only sends GET requests and never controls the printer.
- A dedicated poll worker writes jobs directly. PrusaLink data is not translated into Bambu reports, so `reports.apply_report` stays Bambu-only.
- Filament usage comes from the file metadata PrusaLink already parses. Downloading G-code and parsing `.bgcode` (Heatshrink) are left out of the first version.

## Protocol facts

From the PrusaLink OpenAPI spec (`prusa3d/Prusa-Link-Web`, `spec/openapi.yaml`, marked `1.0.0-draft`):

- Authentication: HTTP Digest is the declared scheme. X-Api-Key is used by older PrusaLink installations.
- `GET /api/version`: `api`, `version`, `printer`, `firmware`, `capabilities`.
- `GET /api/v1/info`: `name`, `serial`, `mmu`, `nozzle_diameter`, `hostname`.
- `GET /api/v1/status`: `printer.state` (IDLE, BUSY, PRINTING, PAUSED, FINISHED, STOPPED, ERROR, ATTENTION, READY), temperatures, and `job` (`id`, `progress`, `time_printing`, `time_remaining`).
- `GET /api/v1/job`: `id`, `state` (PRINTING, PAUSED, FINISHED, STOPPED, ERROR), `progress`, `file` (`name`, `display_name`, `path`, `meta`, `refs`). Returns 204 without a job.
- `GET /api/v1/files/{storage}/{path}` with `Accept: application/json`: `meta` includes `filament used [g]`, `filament used [mm]`, `filament_type` and per-tool variants.

Not confirmed yet, so the design must handle both cases: whether a given firmware uses Digest or X-Api-Key, and whether a finished or stopped job stays visible at `/api/v1/job`. Both are checked against a real printer first during implementation.

## Data model

- `printers.login` (string, nullable), added by an Alembic revision. If set, requests use HTTP Digest with this user name; the default in the form is `maker` (Buddy firmware). If empty, the secret is sent as `X-Api-Key`.
- The secret (password or API key) lives in `encrypted_code`, Fernet-encrypted like the Bambu access code. It is never returned or logged.
- `host` holds the address with an optional port. Serial is a hidden placeholder (`prusa-…`), as for `none` and `external`.
- Switching to `prusalink` creates one `Ams` row with `kind="prusa"`, `unit_index=0`, and one `Slot`. Spools are assigned to it like an AMS slot. `Slot.report` mirrors material and color of the loaded spool so `allocate` can match. The connection cannot be removed while a spool occupies the slot, as for AMS units today.

## Worker

- `transport.wanted` adds one entry `(prusa, id, revision)` per `prusalink` printer. The supervisor starts `prusalink.worker` (new module `app/prusalink.py`) and stops it when the revision changes.
- urllib with Digest or X-Api-Key, no redirects, 10 s timeout, responses limited to 1 MiB, only `http`/`https` to the configured host.
- Poll every 5 s while printing or paused, every 30 s otherwise.
- Connection errors back off exponentially up to 5 min and set status `offline`. 401 sets `auth_failed`; the worker waits until the credentials change (new revision).
- State, progress, nozzle and bed temperature and the file name go into the printer snapshot and reach clients over the existing WebSocket.

## Jobs and booking

1. **Start:** PRINTING or PAUSED with an unknown job id → read `/api/v1/job` and create a `Job` with `task` = PrusaLink job id, `file` = storage and path, `name` = display name, `seen` = the slot and its spool. A spool assigned mid-print replaces the unknown occupant, as with the AMS. After a restart the worker finds the running job by `task` instead of creating a second one. Progress is written only when it changes by at least 1 %.
2. **End:**
   - FINISHED → state `finished`, booking `pending`.
   - STOPPED or ERROR → state `failed` with the last seen progress; the booking is scaled by progress.
   - Job gone without an observed end state (204, another job id, printer offline for too long) → closed and set to `review`. Nothing is booked on a guess.
3. **Usage:** `consumption.run` currently reads the 3MF over FTPS. This becomes one function per connection, `slicing(job, printer)`, returning `[{material, color, grams}]` or `None`. For `prusalink` it reads `filament used [g]` and `filament_type` from the file metadata. `allocate`, scaling, events, locked prices and corrections stay unchanged. Without metadata the job goes to `review`.
4. **Check at print start:** `check_pending` includes `prusalink` printers and takes the planned grams from the same metadata, with one retry after 30 s for a file still being uploaded. The `short:<job>` alert, notifications, energy costs and Home Assistant work unchanged.

## Interface

- Printer form: connection "PrusaLink" with address, user (prefilled `maker`) and password or API key. **Test connection** calls `/api/version` and `/api/v1/info` and shows model, firmware and serial, with a hint if the model differs from the chosen catalog model. The form notes that PrusaLink usually runs over plain HTTP: Digest does not send the password in clear text, an API key does.
- Printer card: state, progress, file, temperatures and the single slot with its spool. Errors (`auth_failed`, `offline`, missing metadata) are explained.
- Labels in German and English.
- Android app: the slot is shown like an AMS slot; only a label for `kind="prusa"` is added.

## Security

- Only admins set address and credentials.
- GET only, no redirects, size and time limits as above. No printer control commands.
- Secrets are encrypted at rest, never returned by the API and never logged.
- Backups carry `login` with the `printers` table; older backups without it restore unchanged.

## Tests

- Backend: a fake PrusaLink server (`http.server`, Digest and X-Api-Key) runs the job lifecycle: start, pause, FINISHED, STOPPED, ERROR, 204, a changed job id, 401, offline back-off and a Spulenheld restart during a print. Plus booking from metadata, missing metadata → review, check at print start, correction, the slot lifecycle, connection switching with an occupied slot, migration up and down, and restore with and without `login`.
- Simulator: the fake joins the simulator Compose profile.
- Frontend (Vitest): the `prusalink` form fields, test connection, German and English labels.
- Playwright: `e2e/prusa.spec.ts` on a fresh, disposable Compose project on port 18085 with `PRUSA_TEST=1`, never against the user's installation. AGENTS.md gets the rule.
- By hand: a real Prusa printer with a short print.

## Documentation

- `ARCHITECTURE.md`: section "Prusa printers" with the worker, the virtual slot and the booking source.
- `DECISIONS.md`: polling instead of push, metadata only, one tool first, no translation into Bambu reports.
- `HANDBUCH.md`: section "Prusa-Drucker (PrusaLink)" with where to find user name, password or API key on the printer.

## Done when

A Prusa printer added with its PrusaLink address and credentials shows its live state. A print with an assigned spool creates one job, warns at start if the spool is short, and books the grams from the file metadata when it finishes, scaled when stopped. The job list allows corrections, and the costs page attributes filament and energy to the printer. All checks in AGENTS.md pass.
