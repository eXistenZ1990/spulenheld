# Drying log

Status: design approved and implemented 2026-12-16. Sampling runs in its own thread (DRYING_SECONDS, default 60) instead of the notification loop, so NOTIFY_SECONDS=0 does not stop it. PCTG got its own default so it does not match PC. `GET /dryers` serves the dryer suggestions. The spool form's newer `dried` date and a newly set `opened` both start with the hours since max(opened, dried). Backups move to version 3 and leave out `drying_clock`. After a review: imports apply the same start rule, `dried` never falls behind the newest drying, dates may be one day ahead for browsers east of the server, and the clock moves by compare-and-swap. After a Codex review (revision b5d8f3a2c614): `spools.exposed_from` keeps a reset from regaining downtime, the loop samples at start, drying dates are checked on every input path, a corrected opening date can only shorten the time in air, invalid humidity levels count as humid, `dry_due` comes from the server, drying ids are never reused and deletion goes through `/spools/{id}/dryings/{drying}`.

## Goal

Record every drying of a spool (date, duration, temperature, dryer) and replace the fixed "dry after N days" warning with one that counts only the time a spool spends in humid air and uses a deadline per material.

## Today

- `Spool.opened` and `Spool.dried` are plain dates.
- `overview.summarize` puts a spool on the "dry" list when the days since `max(opened, dried)` exceed `Limits.days` (default 30). The rule is the same for every material and ignores where the spool is stored.
- `Product.drying_temp` and `Product.drying_hours` exist in the filament catalog.
- AMS units report a humidity level 1–5 (`Ams.humidity`). It only feeds the separate "humid" notification (`level >= Limits.humidity`).
- `Location.humidity_note` is free text.

## Decisions

- Log and warning both, kept lean.
- Dry places: storage locations marked dry, and an AMS whose humidity level is below `Limits.humidity`. An AMS without a reported humidity, and printers without an AMS (external, Prusa), count as humid air.
- Deadlines per material in an editable table with shipped defaults. Unknown materials fall back to `Limits.days`.
- Time in air is sampled by the existing notification loop (approach B). Approach A (a clock per spool updated on every move) was rejected: moves happen in many code paths (web, app, AMS reports, Prusa unload, scanning) and a missed path would silently corrupt the counter. Reconstructing from events (approach C) was rejected because events miss many moves and all humidity values.
- No Android changes in this version. The existing "dried" date field keeps working and creates a drying entry.

## Data

- New table `dryings`: `id`, `spool_id` (FK, cascade), `user_id` (nullable), `date`, `hours` (nullable, 0 < h <= 72), `temp` (nullable, 30–120 °C), `dryer` (string, up to 64 chars, may be empty), `created`.
- `Spool.exposed_hours` (float, default 0): hours in humid air since opening or the last drying.
- `Spool.dried` stays and always holds the date of the newest drying, so the app, the API and backups keep working.
- `Location.dry` (bool, default false).
- New table `drying_limits`: `material` (unique, stored upper case), `days` (0–3650). Defaults: PLA 60, PETG 30, ABS 30, ASA 30, TPU 10, PA 5, PC 5, PVA 3. `days = 0` turns the warning off for that material.
- One-row table `drying_clock` with `tick` (UTC datetime): the time of the last sample.

## Material matching

A product's material matches the longest table entry that is a prefix of it, case-insensitively. "PETG-CF" uses PETG, "PA6-GF" uses PA, "PLA+" uses PLA. No match uses `Limits.days`.

## Counting

- Every pass of `notify.loop` (about once a minute and on nudges) adds the time since `drying_clock.tick` to every spool that is in humid air, then stores the new tick.
- Counted spools: `opened` is set, status is not archived or empty, `remaining > 0`.
- Dry means: the spool's location has `dry = true`, or its slot belongs to an AMS whose humidity is known and below `Limits.humidity`. Anything else is humid air.
- After downtime the whole gap counts, attributed to where the spool is at the next pass. A clock that moved backwards adds nothing.
- The addition is a single `UPDATE spools SET exposed_hours = exposed_hours + :h WHERE id IN (...)`. A drying recorded at the same moment can at most gain one sample interval.
- An error while sampling is logged as a warning and does not stop the loop. The next pass catches up because the tick did not move.
- The first pass after the migration only stores the tick.

## Warning

A spool is on the "dry" list when `exposed_hours / 24` exceeds the deadline of its material. Notifications and Home Assistant already read this list and need no change.

## API

- `POST /spools/{id}/dryings` (editor): `date` (default today, not in the future), optional `hours`, `temp`, `dryer`. Sets `exposed_hours = 0`, sets `dried` to the newest drying date and writes a `dried` event with the details. A drying dated before the newest one is stored in the history but changes neither `dried` nor `exposed_hours`.
- `GET /spools/{id}/dryings`: history, newest first.
- `DELETE /dryings/{id}` (editor): removes a wrong entry and recomputes `dried`. The time in air that was reset is not restored.
- Spool responses add `exposed_days` (rounded to one decimal) and `dry_limit_days` (the material deadline, `null` when the warning is off).
- `GET /drying-limits` (viewer) and `PUT /drying-limits` (admin, replaces the whole table; materials unique after trimming and upper-casing, at most 100 entries).
- Location create and update accept `dry`.
- The spool form: setting `dried` to a date newer than the current one creates a drying entry without details. Clearing or lowering it creates nothing.

## Web interface

- Spool: a "Dried…" button opens a dialog. Temperature and duration are prefilled from the catalog product. The dryer field suggests earlier entries. Below it the history and a bar such as "12 of 30 days in air".
- Dashboard: the "drying due" list shows days in air and the deadline instead of a date.
- Locations: a checkbox "Dry (dry box, bag with desiccant)".
- Settings: a table "Drying deadlines per material" where admins edit, add and remove rows. The old setting is relabeled "Deadline for other materials".
- All strings in German and English.

## Migration

One Alembic revision:

- creates `dryings`, `drying_limits` with the defaults and `drying_clock`;
- adds `spools.exposed_hours` and `locations.dry`;
- sets `exposed_hours` of every opened spool to the hours since `max(opened, dried)`, so the first new warning matches today's;
- creates one drying entry without details for every spool with `dried`.

Downgrade drops the new tables and columns. `dried` stays.

## Backups

New tables are included automatically, because backups export all model tables. The backup version increases. Restoring an older backup fills in what the migration fills in: default deadlines, start values from the dates and drying entries from `dried`.

## Tests

- Backend: material matching (variants, unknown, `days = 0`); dry detection (dry location, AMS below and above the limit, AMS without humidity, printer without AMS); sampling over downtime and with a clock moving backwards; drying via the API and via the date field; deleting; permissions and limits; the warning list; migration up and down on SQLite; restoring an old backup.
- Frontend: Vitest for the dialog, the history, the bar, the location checkbox and the deadline table.
- Playwright: a short flow on a fresh, disposable Compose project: dry a spool and the warning disappears. Never against the user's installation.

## Docs

New "Drying" sections in `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` and `docs/HANDBUCH.md`.

## Out of scope

- Android dialog and display of days in air.
- Dryer devices as their own entity, or reading dryers over the network.
- Humidity sensors in storage locations.
