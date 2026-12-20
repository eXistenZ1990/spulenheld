# Quality checks

Measured on 2026-12-13 with `frontend/e2e/quality.spec.ts` against a fresh demo project (Docker Desktop on Windows 11, Chromium, SQLite). Rerun it before releases; the commands are in [HANDBUCH.md](HANDBUCH.md#bilder-aktualisieren).

## Accessibility

- axe-core 4 with the tags wcag2a, wcag2aa, wcag21a and wcag21aa on nine pages (overview, spool list, spool details, spool form, filaments, locations, printers with AMS and print jobs, data and backup, labels), with both light and dark system preferences. The fixed dark palette was rechecked with a legacy light setting in browser storage. No violations were reported.
- Fixed: the language toggle showed "DE" but was named "Sprache" (WCAG 2.5.3 Label in Name). Its name is now "Sprache: DE".
- Keyboard: the first Tab reaches an interactive element; all controls are native buttons, links and form fields.
- Not automated: screen reader walkthroughs, 200 % zoom and reduced motion. Check these manually for larger UI changes.

## Performance

Inventory with 1,005 spools imported through the JSON import, single Uvicorn worker:

| Measurement | Result | Budget |
| --- | --- | --- |
| GET /api/v1/spools | 412 ms | < 2,000 ms |
| GET /api/v1/overview | 22 ms | < 2,000 ms |
| GET /api/v1/printers | 12 ms | < 2,000 ms |
| GET /api/v1/jobs | 11 ms | < 2,000 ms |
| Overview page until network idle | 1,058 ms | < 6,000 ms |
| Spool list until network idle | 1,271 ms | < 6,000 ms |

Production bundle (gzip): app 146 kB JS and 6 kB CSS, QR decoder 47 kB loaded only when scanning. This is within the 300 kB budget for an app page.

The spool list dominates: it serializes every spool through Pydantic and the browser renders all rows. Both stay fast enough for a household or workshop inventory. Pagination or list virtualization would be the next step beyond several thousand spools.

## Print usage

The same test runs two simulated prints through MQTT and the simulator's FTPS store: a finished print books 18.5 g, a print cancelled at 50 % books 5 g of 10 g. The booking appears in the spool history and the print job list.
