# Filament check at print start ("Reicht die Spule?")

Status: design approved and implemented 2026-12-14. The unknown reason is shown as visible text instead of a tooltip, and the Android app lists short prints among its alerts. After review: active slots win ties, spares used by the same print do not count, jobs wait for a file or name, and a deleted spool no longer breaks notifications.

## Goal

Warn as soon as a print starts when a spool in use holds less filament than the sliced file needs, so the user can swap the spool before the print runs dry. Spulenheld only warns. It never pauses or controls a printer.

## Decisions

- The check runs automatically when the printer reports `RUNNING`. There is no manual 3MF upload.
- Only printers with the `local` connection and "read consumption from print files" enabled are checked. Cloud printers have no FTPS access.
- Identical spools (same `product_id`) in other AMS slots of the same printer count as a backup. Short with backup is a hint, not a warning, because Spulenheld cannot see whether AMS auto-refill is on.
- A spool is short when `remaining < max(planned × (1 + reserve_pct / 100), planned + reserve_grams)`. Defaults: 10 % and 10 g, editable under Warnschwellen.

## Flow

1. `reports.py` opens a `Job` on `RUNNING`. For eligible printers, `consumption.check_pending(pid)` starts one thread per job, guarded against duplicates like `book_pending`.
2. `consumption.check(job_id)` downloads the 3MF with `download()` and `candidates()` and reads planned grams per filament with `filaments()`.
3. A new matcher assigns each filament to a currently occupied AMS slot of the printer: same material, nearest color, and one filament with one slot maps directly. It follows `allocate()`, but candidates are all occupied slots instead of the slots seen so far.
4. Each filament gets a result. The job status is the worst of them: `short` > `backup` > `unknown` > `ok`.
5. If the job has ended meanwhile, the result is discarded. Otherwise it is stored, the version counter is bumped and the notification thread is woken.

The check books nothing and changes no stock. Booking after the print stays unchanged.

## Data

- `jobs.check` (JSON, nullable): `{status: ok|short|backup|unknown, reason?, items: [{slot_id, spool_id, planned, remaining, needed}]}`.
- `limits.reserve_pct` (int, default 10, 0–100) and `limits.reserve_grams` (int, default 10, 0–500). `PUT /limits` keeps stored values when a client omits them, as it does for `kwh_price`.
- One Alembic revision adds the three columns with server defaults, so restoring older backups keeps working.

## Display and notification

- `overview.summarize` adds `short`, the running jobs with status `short`. The dashboard shows them as warnings. The Android app reads its alerts from the overview. Verify that it shows them without changes.
- `notify.alerts` adds `short:<job>` with a German and English text, for example: "Druck ‚Halterung' auf P1S: S-0012 PLA Basic Schwarz hat 85 g, gebraucht 132 g (120 g + Reserve)." The key disappears when the job ends, and the existing cleanup removes the notice. `backup` sends no push.
- The notification thread waits on a `threading.Event` instead of a plain sleep, so a check result goes out during heat-up rather than up to one interval later.
- The printer card and the Jobs page show a badge on the running job: "Filament reicht" (ok, subtle), "Knapp: S-0012 hat 85 g, gebraucht 132 g" (short, warning), "Knapp, gleiche Spule in A3" (backup, hint), "Nicht prüfbar" (unknown, reason as tooltip).

## Error handling

- A failed download (FTPS error, timeout) is retried once after 30 s. If it fails again, the status is `unknown` with the reason.
- A missing file, a filament without a matching slot, or a slot without a known spool gives `unknown`. There is no push.
- A spool swapped mid-print does not trigger a new check (YAGNI). The warning stays until the job ends.
- Errors in the check never affect booking.

## Tests

Write the tests first.

- `test_consumption.py`: the matcher over all occupied slots; the reserve formula including the exact boundary (`ok`); `backup` only for the same product; each `unknown` cause; the retry with mocked time; discarding a result after the job ended; no check for cloud printers or printers with FTPS disabled; one thread for duplicate `RUNNING` reports.
- `test_notify.py`: `short:<job>` appears and clears with the job; `backup` sends nothing; the wake event triggers an immediate run.
- `test_api.py`: `PUT /limits` with and without the reserve fields, plus their bounds.
- `test_reports.py`: `RUNNING` starts the check.
- Restore test: a backup without the new columns restores with defaults.
- `Jobs.test.tsx`: one case per badge. Warnschwellen form: the two new fields in German and English.
- `e2e/printers.spec.ts`: on a fresh, separate simulator demo (see `simulator/README.md`), "Knapp" appears on the printer card. `simulator/demo.py` gets a scenario with an insufficient spool, served by the existing `ftps.py`.

## Documentation

- `ARCHITECTURE.md`: paragraph "Filament check at print start" under Milestone 5.
- `DECISIONS.md`: why Spulenheld only warns, why only local printers are checked, why `backup` sends no push.
- `HANDBUCH.md`: subsection "Reicht die Spule?" under "Verbrauch pro Druck", and the new Warnschwellen fields.

## Done when

ruff, ruff format, mypy and pytest pass. Lint, unit tests, build and Playwright pass in the frontend. `docker compose up -d --build --wait` succeeds at the root.
