# Milestone 1
- Spulenheld replaces the working title in the original specification.
- A spool without placement is unassigned. Referenced master data cannot be deleted. Deleting a spool retains its event history.
- Prices are in EUR. Length assumes a solid cylinder. Remaining weight may exceed nominal weight.
- One shared inventory per installation. The first admin claims the fresh installation. Set it up on a trusted network before exposing it.

## Milestone 2
- An automatic event has a null actor. A removed spool retains its last placement in its event history until a user chooses storage. A loaded spool cannot be deleted.
- Default to pinned first-use TLS. The test environment uses a self-signed simulator certificate. A disabled check requires explicit configuration. Printer management and discovery are admin-only.
- Discovery is opt-in because host networking affects isolation and port mapping. Polling inventory is unnecessary while the socket works.
- RFID estimates are opt-in. The color tolerance for retaining manual matches is an RGB distance below 65. The material must remain unchanged.
- See [AMS type field reference](https://github.com/maziggy/bambuddy/blob/main/backend/app/utils/tray_ids.py) for the low four bits of the info field.

## Milestone 3

- One minimum means one usable physical spool. Empty, archived and zero-weight spools do not count. Estimate remaining value using net weight and purchase price, falling back to product price.
- The shopping list and filament editor share one minimum per product. A dedicated update from the list avoids resubmitting unrelated product fields. Recompute deficits from inventory so receiving stock clears automatic demand.
- Default thresholds are 100 g, AMS humidity level 4 and 30 days since opening or drying. External notification channels are scheduled for milestone 5.
- Spoolman import uses a downloaded API response. Inventory exports leave out device assignments, sessions and user accounts. For full recovery use an encrypted snapshot with the same application version and key.
- Offline data storage requires an explicit per-browser choice because inventory and device data remain available without contacting the server. No login password or access code is cached.

## Milestone 4

- Android 17 local network access is requested at runtime for self-hosted servers. Public servers can still be used if the user declines. Android backups and device transfers exclude app data because the token encryption key stays in the device Keystore.
- One Gradle module and few files instead of a layered multi-module setup; the app is small and shares one inventory model. Strings use an in-code German/English helper so the language toggle matches the web app without a restart.
- Offline writes cover spools only. Slot assignment depends on live printer state and stays online-only. Conflicts resolve as last write wins; the server event log keeps every mobile write with its operation ID.
- Pairing codes live in process memory. A server restart, logout or a newer code invalidates them. Pairing from an API token is refused so a stolen app token cannot mint new ones.
- Cleartext HTTP is allowed because many self-hosted installations run on a LAN without TLS. The connect screen warns about it.
- Release builds are not minified to avoid Gson reflection breakage. Signing is optional through environment variables; without them assembleRelease produces an unsigned APK.
- Web labels keep https URLs. External camera apps open them in the browser; the in-app scanner and NFC reader handle them in the app. Verified Android App Links are impossible for arbitrary self-hosted domains.
- Bambu RFID chips are identified by UID only. Their content is encrypted MIFARE Classic, which many phones cannot read, while the UID is readable on every NFC-A phone. The AMS may report a longer tag_uid than the chip's UID, so a UID of at least four bytes also matches the start or end of tag_uid in either byte order, only if exactly one spool matches. Matching runs against the local snapshot and works offline.
- Spool labels are matched by manufacturer barcode first, because a GTIN is exact, and by recognized text only as a fallback. Text matches are suggestions the user confirms; they never choose a filament on their own. A product may carry several barcodes (spool sizes, packaging), a barcode belongs to one product, and codes compare as GTIN-14 so UPC-A and EAN-13 forms are equal. The app learns a barcode when the user confirms a filament for it, which needs a connection and an editor role; text recognition runs on the device and sends no images.
- Instrumented tests use MockWebServer on the device instead of a real server, so they need no credentials and never touch user data.

## Milestone 5

- Consumption uses the slicer weight from the 3MF on the printer instead of estimating from AMS remain or extrusion length. It is the most accurate source available without control commands. FTPS stays read-only (RETR only) and is enabled per printer by default because it uses the same credentials and pinned certificate as MQTT.
- A failed print books the slicer weight scaled by the last progress. This is an estimate and shown like any booking, so users can correct it. Prints that ran while Spulenheld was offline are not reconstructed.
- Filaments are matched to slots used during the print by material and nearest color because reports do not reliably include the AMS mapping. Ambiguous or unmatched filaments leave the job for review instead of guessing.
- Corrections book the difference to the previous booking, keeping event history consistent. Remaining weight never goes below zero.
- Notifications are deduplicated by alert key across restarts in the database. One message per check and channel lists all new alerts to avoid bursts. Delivery is tracked per channel, so a channel that failed gets the alerts on the next check. Webhook targets are admin-controlled; there is no private-network blocklist because self-hosted targets such as ntfy or Home Assistant usually live in the LAN.
- SMTP and MQTT output settings come from the environment, not the UI, so their credentials never pass through the browser or backups.
- Home Assistant output is publish-only and opt-in. Sensors use retained messages so Home Assistant restarts keep values.
- Accessibility is checked with axe-core for WCAG 2.1 A/AA on nine pages with both system color preferences in a disposable demo; the language toggle name now includes its visible text. Manual screenshots come from the same test to stay current.

## Connection modes

- Every printer chooses local or read-only Bambu Cloud. Local stays the default because it is fastest, works offline and is the only mode that can download print files for automatic usage booking.
- Cloud mode keeps Bambu Handy and remote access working and needs no Developer Mode. It uses one MQTT connection per account instead of one per printer, a pushall at most every five minutes per printer and exponential backoff, to stay well below what the official apps cause and to reduce the risk of Bambu throttling the account.
- Cloud mode never sends control commands. The only published message is the pushall status request, enforced in one function and covered by a test.
- The Bambu Cloud API is not documented. Endpoints follow established open-source integrations. The China hosts and the token refresh endpoint could not be confirmed publicly; hosts are overridable by environment, and a failed renewal falls back to asking the user to sign in again.
- The client identifies itself honestly (User-Agent "Spulenheld") and does not imitate browsers or work around bot protection. If Bambu blocks it, the UI says so and Spulenheld waits.
- App-based two-factor login (`loginType=tfa`) is not supported yet; the UI says so instead of failing silently.
- The password is passed to Bambu once and never stored. Only encrypted tokens are kept, like the LAN access codes; backups contain them in that encrypted form, readable only with the same SECRET_KEY.
- Local and cloud share one report path (`ingest.receive` → `reports.apply_report`), so slots, jobs and alerts behave the same in both modes.
- The migration adds the printer columns with plain ADD COLUMN instead of a batch table rebuild, because SQLite cannot drop the referenced printers table while foreign keys are enforced.
- Restores of older backups fill columns that did not exist yet with their defaults, so pre-cloud backups restore as local printers.
- Only version 1 backups may lack the tables added after the first release. Version 2 backups list every table, so a missing one means a truncated or edited file; restoring it would empty that table, so the backup is refused before anything is deleted.
- Local mode keeps requesting pushall on every reconnect; the throttle applies to the cloud only, where Bambu's servers are shared.

## Filament catalog

- The Open Filament Database is the primary source: MIT licensed, rebuilt daily, about 180 brands and 25,000 spool sizes, stable UUID-based ids, and an official export in Spoolman's format. SpoolmanDB (MIT, about 90 brands) uses the same format and fills in manufacturers OFD lacks. Using the shared format keeps one parser and lets users point CATALOG_URLS at any compatible mirror.
- Spoolman's export is used instead of OFD's richer nested API because it is one file per source, already flattened to purchasable spools and documented for third-party consumers.
- The catalog is a local mirror, not a live lookup, so search is fast, works when the source is down and leaks no search terms to third parties.
- Picking an entry creates a normal brand and filament the user owns and can edit. Products remember the catalog reference to avoid duplicates; they are not updated when the catalog changes, so user edits are never overwritten.
- Duplicates across sources are avoided per manufacturer instead of per spool, because the sources spell names differently ("PLA Matte Azure" versus "Azure") and fuzzy matching would merge different products.
- Entries are picked by their source reference, not the database id, and the mirror is upserted instead of replaced. A refresh between search and click can then neither swap the picked spool nor silently pick another one.
- Identical spools listed under several ids become one entry with aliases. The smallest id wins so the choice is stable across feed reorderings, and products keep matching through the aliases.
- Empty, invalid or sharply shrunken feeds are treated as failures. An upstream rebuild must not wipe the catalog for a day; a deliberate shrink needs an admin and force.
- Redirects are followed manually: urllib would otherwise accept plain HTTP targets and read redirect bodies without a limit.
- The spool form is locked while a pick is applied instead of merging late results, because the window is short and a lock cannot leave a half-applied form.
- Readers do not see catalog URLs or error texts, since a private mirror URL may carry a token.
- The UI credits both sources, as OFD asks of users of its data.
- Spools no longer require an existing filament before the form opens, since the catalog can create one. Manual creation stays available from the picker.

## Printer catalog

- There is no open printer database comparable to the Open Filament Database. The OrcaSlicer profile library lists about 450 FDM printers of about 70 manufacturers, is maintained by vendors and community, carries a cover picture for each model and, for Bambu Lab, the device code discovery reports. PrusaSlicer and Cura profiles were considered: PrusaSlicer covers fewer vendors, Cura has no pictures.
- Bambu Studio supplements the Bambu Lab models: OrcaSlicer takes new Bambu models weeks after Bambu Studio (in December 2026 the P3C and H3C were missing). Bambu Studio only adds models OrcaSlicer lacks, so OrcaSlicer stays the one source for data both list, and a model moves to OrcaSlicer without a new reference. It is AGPL-3.0 like OrcaSlicer and uses the same profile layout. Fetching it for every vendor was rejected: it lists Bambu Lab only.
- Bambu Studio has its own source row. Its failures are retried at the regular interval, not after the shorter failure pause, which only watches the main library; until it recovers, Bambu models OrcaSlicer dropped stay listed, since they cannot be told apart from models only Bambu Studio lists.
- The library is AGPL-3.0. Spulenheld does not bundle its data or pictures; each installation downloads them from GitHub and the UI credits the source and license.
- Pictures are fetched on first view and kept in the database instead of loading every picture on refresh (about 15 MB) or letting browsers load them from GitHub, which would leak which models a user looks at and break offline use.
- The whole list is sent to the client at once: a few hundred rows, so grouping and search stay instant and need no further endpoints.
- Series are derived from model names because the library has no series field. The heuristic yields the Bambu A, P, X and H series and sensible families elsewhere; odd cases (Anycubic "i3 Mega S" → i) only affect grouping, search still finds them.
- All manufacturers can be added now, as printers without a connection, so the inventory is complete before protocols for Prusa, Klipper and others exist. A placeholder serial keeps the existing schema; making the column nullable would rebuild `printers` on SQLite, which fails while AMS units reference it.


## Costs

- History is reconstructed from the event log instead of a daily snapshot table. Every weight change already writes an event with the remaining weight, so the past is available from day one, there is no background job that can miss a day, and backups carry the history automatically.
- The price per gram is frozen into each event. Without it, raising a spool's price would retroactively make every past print more expensive. Old events fall back to the current price, which is the best available guess.
- Consumption is the net weight change between events, including rises. Counting only drops would add every wrong booking twice once it is corrected, and AMS estimates that wobble up and down would inflate usage.
- Job costs use the booked grams, not weight deltas, so the number matches the grams shown on the job. The daily chart also counts manual weighings, which belong to no job.
- Energy is an estimate from an average power draw per printer and the print duration. Reading a smart plug through Home Assistant would be exact but needs a read API and per-printer mapping; the estimate covers the common case without new integrations.
- Purchases fall into the month of the purchase date, else the spool's first event. Deleted spools drop out of purchases because their price is gone with the row.
- Charts are hand-written SVG instead of a chart library. Four simple forms do not justify roughly 100 kB of JavaScript, and own SVG follows the theme variables without adapters.
- The browser sends its time zone so a print at 00:30 lands on the right day; the server falls back to TZ and UTC.
- Energy costs follow the current electricity price and power draw. Both are rough estimates entered once; recalculating the past when a user corrects them is more useful than freezing a first guess.
- A job keeps the price of its first booking; corrections change grams, not the price. A weight drop is priced with the price before the event, so saving a new price together with a new weight does not reprice filament that was bought earlier.
- The ledger is cached per database, change version, newest event and price set. The page refreshes every minute and Home Assistant asks on each publish, while the full event scan only needs to run after a change.
- Net-negative days (a correction larger than that day's use) draw as empty bars but stay in the totals, so the totals match the real weight loss.
- The first AMS estimate of a spool is a calibration, not consumption: a newly detected RFID spool starts at its net weight and the next report sets the real fill level. Later estimates count, so installations that rely on AMS levels instead of print files still see their usage.


## Filament check at print start

- Spulenheld only warns. Pausing the print would need a printer control command, which the project rules out on purpose; the user decides whether to swap the spool.
- The check runs automatically when the print starts instead of a manual 3MF upload before printing. Nobody has to remember it, and the sliced file on the printer is the one that is actually printed. The cost is that the warning comes during heat-up, not before sending the job.
- Only local printers are checked, because only they offer read access to the sliced file. Cloud printers stay unchecked rather than guessing from the file name.
- Slots are matched by material and nearest color like the booking. Bambu does not report which slot each filament will use at start, and reusing the booking's matcher keeps both results consistent. Among identical filaments the slot the printer already reports as active wins.
- An identical product in another loaded slot turns short into a hint without a push message: Spulenheld cannot see whether AMS auto refill is on, and a push for a print that will likely continue would train users to ignore the alert.
- The reserve is the larger of a percentage and a minimum in grams (default 10 % and 10 g), because both the remaining weight and the slicer grams are estimates, and a fixed percentage is too small for small prints.
- A spool swapped mid-print does not trigger a second check. The warning stays until the job ends; re-checking on every slot change would mean downloading the file again for little gain.

## External printers (Klipper, OctoPrint)

- Spulenheld speaks the spool API that Moonraker, Fluidd, Mainsail and the OctoPrint plugin already use (Spoolman's HTTP API v1) instead of writing a driver per printer ecosystem. Only the calls those clients make are served; the address and the interface name Spulenheld, not Spoolman.
- The interface has no login, like the API it follows: Moonraker's `[spoolman]` section takes only a server address and cannot send headers. It only exists for printers with the `external` connection, only reads spools and books usage, is rate limited and hides notes, supplier, batch and tag identifiers. The user chose this over a token in the path.
- Each external printer gets its own random address (`/d/<code>`), so bookings name the printer. The code is not a secret, but only admins see it and it can be replaced.
- Usage is booked at once, but logged as one event per printer, spool and consumption phase (reports less than 120 s apart) instead of one event per five-second report. The phase lives in the event row, so restarts lose nothing. It only continues while it is the spool's newest event, so a weighing in between keeps its place in the history the cost ledger walks.
- No print jobs are derived from the reports: start, end and file name would only be guessed from pauses. Without jobs there are no energy costs for these printers; the cost breakdown takes the printer from the event instead.
- Any failure other than 404 makes Moonraker resend the usage forever, so missing density or diameter fall back to PLA at 1.75 mm instead of refusing the booking. 404 is answered for unknown, archived or deleted spools, which makes Moonraker drop the active spool.
- The version counter for web clients rises at once on the first booking and then at most every 30 s, so dashboards do not reload every five seconds but still show a print starting.
- A phase ends with the UTC hour, because the cost ledger books an event on the day it started and the costs page may ask for another time zone than the server's; hourly phases give the right day in every whole-hour zone at the cost of up to 24 events per day and spool.
- Tool changes do not end a phase: a phase continues as long as it is its spool's newest event, so multi-material printers produce one event per spool and phase instead of one per change.
- The protocol has no request ids, so a client that resends a booking after a lost answer books it twice; the real Spoolman behaves the same. Answers are kept fast (only the spool's own product, brand and location are loaded) so OctoPrint's one-second timeout rarely triggers.
- Spools taken out of the AMS (`removed`) stay bookable: they wait for a location and are often the spool put into a Klipper printer next. Only archived spools are hidden.
- Web form edits send the weight they were loaded with; an unchanged weight keeps the stored one, so a form opened before an external booking cannot undo it.
- Without a login the limits carry the weight: format check before counting, 5 kg and 120 new phases per hour and code, and no event for reports below 0.01 g. Usage beyond the budget is dropped with 200 rather than refused, since Moonraker would resend a growing amount forever. A leaked address can still book up to the hourly budget; the history keeps every booking, so weights can be corrected, and a new address stops it.

## Prusa printers (2026-12-16)

- Prusa printers connect locally over PrusaLink only. Prusa Connect is left out: its API is undocumented and gives no reliable file access.
- Spulenheld polls, because PrusaLink cannot push: every 5 s while printing, every 30 s otherwise. Only GET requests are sent; nothing controls the printer.
- A dedicated worker writes jobs directly instead of translating PrusaLink data into Bambu reports, so `reports.apply_report` stays Bambu-only and each protocol can be tested on its own.
- Usage comes from the file metadata PrusaLink already parses. Downloading G-code and decoding `.bgcode` (Heatshrink) are left out; without metadata a job goes to review.
- The first version covers one tool. MMU3 and XL report no active tool, so all usage of a print is booked on the single loaded spool; multi-tool support comes later.
- The loaded spool is entered by hand in one virtual slot, so assignment, booking, corrections and the check at print start reuse the AMS paths unchanged.
- A job whose end was not seen is never booked on a guess: it goes to review, and its job id stays closed at that address. The same printer record may point to a different device later, so another address can reuse the number. Login changes keep the same history.
- Digest with a user is the default; an empty user sends an API key for older PrusaLink installations. PrusaLink usually runs over plain HTTP, which the form explains.


## Drying log (2026-12-16)

- The warning counts time in humid air instead of days since opening or drying, with a deadline per material. Time in a dry location or an AMS below the humidity limit does not count.
- Time in air is sampled every minute by its own thread instead of hooks on every move: moves happen in many paths (web, app, AMS reports, Prusa unload, scanning), and a missed one would silently corrupt a per-spool clock. A move costs at most one sample interval of accuracy.
- The sampling runs in its own thread with DRYING_SECONDS rather than in the notification loop, so switching notifications off (NOTIFY_SECONDS=0) does not stop the counting.
- An AMS without a humidity value and printers without an AMS count as humid air: Spulenheld cannot see their state, and a warning too early is cheaper than a wet spool.
- Deadlines match materials by prefix (PETG covers PETG-CF). PCTG has its own entry so it does not fall under PC.
- `spools.dried` stays as a mirror of the newest drying, and the form's date field creates a drying, so the Android app needs no change.
- Existing spools start with the days since max(opened, dried), so the first new warning matches the old rule.
- The sampling clock is not backed up: after a restore the counting restarts instead of crediting the time since the backup.
- After a Codex review: a value set by hand remembers when (`exposed_from`), so a sample never adds time from before it. Without it a drying right after downtime regained the whole downtime. The loop also samples once at start.
- A corrected opening date can only shorten the time in air. Lengthening it would count time the spool may have spent in dry storage, which Spulenheld cannot tell apart.
- An AMS humidity outside 1–5 counts as unknown, so as humid. The deadline flag is computed on the server, so rounding cannot hide a due spool.
- Drying ids are never reused, and deleting a drying names its spool, so a stale page cannot delete the drying of another spool.

## Filament catalog picker (2026-12-20)

- Pick catalog filaments by manufacturer, then filament type ("PLA Basic", "PETG HF"), then a color tile; the free search stays as a shortcut and wins while it holds two or more characters.
- Neither feed has a product-line field, so the line is derived from the names with a heuristic (see ARCHITECTURE.md). It runs per request instead of being stored: it only reorganizes the picker, improvements take effect without a resync or migration, and a manufacturer has few enough entries. Odd upstream names can still yield odd lines ("PETG Translucent Translucent"); the free search covers them.
- Reading Open Filament Database's native filament/variant structure would give exact lines but only for one source and with a second download format; not worth it yet.

## First startup and demo readiness

- The catalog picker waits for the initial import so a query against an empty mirror cannot leave a cached empty result after the import.
- The demo simulator reports readiness through its MQTT connection and first report. The web application's HTTP health check only applies to the web container.

## Visual identity

Use orange on graphite for the spool mark and primary actions. Web and Android use a fixed dark palette from launch so transparent catalog photos always sit on graphite. System preferences and the former web theme switch no longer change the surface. Bundle fonts and artwork locally for offline use and ship illustrations as WebP at no more than twice their largest display size. The illustrative reel is decorative and independent of inventory, printer status and actual filament colors, so it carries no invented material or color labels. Colors come from theme tokens rather than literals in components.

## Inventory and printer display

Default spools and products to cards. Keep list mode for large collections and combine material filtering with text search. Show numeric weights and percentages alongside the color gauges. The spool drawing empties with the remaining weight: the winding radius follows the filament volume (square root of the ring area) down to the bare core, so half a spool still looks more than half wound, as a real one does. The flange windows show filament only while the winding reaches them. Products and AMS slots without a measured level are drawn full. Prefer printer-reported color and material, falling back to product data for manually assigned slots. Only unassigned slots without a report appear vacant.

Only a new or copied spool fills its remaining weight up to a changed initial weight. Editing an existing spool keeps the measured remaining weight even when both were equal; otherwise correcting the initial weight of a full spool silently logged a weighing and showed it as full (web and Android).

## Android design

Follow the system light or dark setting with a fixed graphite and orange palette so wallpaper colors do not change the visual identity. Use native Compose controls and Canvas for the inventory and AMS. Keep status and weight readable as text alongside color. Use the same authenticated catalog covers as the web UI. The bundled printer illustration is the fallback for absent, unavailable or invalid images. Prefer explicit catalog selection, device code and full model name over short names. Only accept a short name if it identifies one catalog entry.

## Printer picture transparency

Preserve the PNG alpha channel in the web and Android interfaces. Let the card show through and use a soft radial highlight on graphite. A thin light edge around the picture keeps dark printers that fill the frame visible. Keep white printer parts intact by leaving the source colors unchanged.

## Booking review fixes (2026-12-20)

- Color decides which slot a sliced filament came from; whether Spulenheld knows the spool only breaks ties. Booking a known spool of the wrong color silently corrupted two weights, while an unknown slot only asks for review.
- Auto refill and a spool swap at runout are booked in the order the spools ran, each up to its stored weight. The alternative, sending every multi-spool filament to review, would flag every refill although the order is physically clear.
- With the AMS estimate enabled the AMS percentage is the source of truth for RFID spools; the booking records grams for costs and history but does not subtract them a second time.
- Cancelling before any progress books nothing instead of asking for review, since there is nothing to correct.
- App edits are protected like web edits: an unchanged weight keeps the server's weight. A queued edit the server refuses for good is discarded and named instead of blocking every later edit and the alert worker.

## Review follow-ups, priority 2 (2026-12-20)

- Web sessions last seven days and slide while in use; an expired sign-in is renewed in a dialog over the page so unsaved form input survives. Seven days suit a workshop tool on a home network; API tokens keep their year.
- User management lives in the web UI because roles existed without any way to change them. The last admin and one's own account cannot be removed; an admin password reset ends that user's sessions.
- Spools become empty automatically when bookings reach 0 g, but only a returning correction undoes that, so a manual "empty" is never overridden by usage.
- A tagged tray asks before creating a spool and can take an existing one, which avoids duplicates after an import and half-used spools registered as full.
- SQLite keeps ids of brands, products and locations unique with a floor table and ORM events instead of rebuilding the tables, which their foreign keys prevent inside a migration transaction.
- A back-dated drying never increases the time in air; a same-day drying counts as just finished.
- German color words are mapped in the client rather than stored, since the feeds are English.

## Review follow-ups, priority 3 (2026-12-20)

- Wrong passwords are throttled per user name and per client address in memory. A stranger can lock a name for 15 minutes; on a home or workshop network that is preferable to unlimited guessing, and the higher client limit keeps users behind one reverse proxy apart from a single attacker. X-Forwarded-For is not trusted, since it can be forged.
- The FTPS data connection is pinned like the control connection, so a device on the LAN cannot feed a forged print file into the usage booking.

## Review follow-ups, priority 4 (2026-12-20)

- Changes are classified by what a commit wrote, in one ORM listener, instead of passing a flag at each of the forty call sites: new writers are covered automatically, and only core-statement writers must say so. Misclassifying towards "stock" costs a refresh; towards telemetry a stale page, so only well-known printer state counts as telemetry.
- The duplicated store/record upsert in the two catalog sync modules stays for now: they differ in keys and failure handling, and merging them would touch both syncs without changing behavior.

## Printer maintenance

- Allow per-printer service intervals, defaulting to 180 elapsed days or 500 recorded printing hours, whichever comes first. These are general reminders independent of manufacturer schedules. Until the first service use the purchase date if known, otherwise the earlier of registration and first recorded job. A meter reading replaces the lifetime total at entry to avoid counting historical jobs twice. After a confirmed service, correcting the lifetime reading leaves the service window unchanged. For existing printers without history, tracking starts at migration. Count ended jobs including failures, clipping intervals at the last service. Open jobs may be stale and only count once an end time exists.
- Order maintenance by local service date, then highest meter reading and newest entry ID. Use the exact UTC time for immediate confirmations and the difference between lifetime readings for backdated entries. A historical reading never replaces the current printer meter. Deleting an entry recalculates reminders from the remaining history. Preserve the exact confirmation timestamp for notes-only edits. A corrected service date or meter reading switches the entry to the same calculation as a backdated service.
- Keep a complete checklist snapshot with each service so that corrections remain possible after a task is renamed or removed. The operator confirms the service even if some tasks remain open. Marking individual tasks has no effect on the maintenance interval.

## Web navigation and animation

- Use a native modal dialog for quick search to keep keyboard focus inside the overlay and support Escape. Reuse the inventory query so offline search works without a second index or backend service.
- Use finite CSS animations and interactions with a system default and an explicit per-browser opt-in for reduced-motion environments. Keep stock values readable while gauges animate and avoid replaying entrance animations on telemetry updates.
- Name only the selected reel for a view transition. Other cards can show the same product. Keep modified clicks and unsupported browsers on normal router links. Animate the main content on other route changes so the shell stays in place.
- Detect return trips from the route change so the in-app back link and browser history use the same animation. Resolve the destination by record path, never by list position. When a record disappears from the filtered inventory, allow navigation without a matching reel.
- Use a modal for new printers and keep editing inline. Preserve draft values across steps, clear connection credentials when switching protocols and exclude secrets from the review. The catalog can be skipped for manual entry. Use a scrollable body with persistent navigation on small screens.
- Select a Bambu printer from its account without a prior catalog choice. Keep device loading explicit, verify details before saving and never guess a model from a partial name. A model picked from the catalog first stays when the selected device reports another one.

## Functional review follow-ups (2026-12-21)

- Concurrent edits of printers and maintenance entries are refused with 409 `conflict_changed` instead of last-write-wins. Printers reuse `printers.revision`, which only settings saves raise; maintenance entries compare the stored content with the form's copy, so no migration is needed. Spool tags are merged instead, like product barcodes, because printers learn them in the background and the user rarely edits them.
- An ended session never swaps the page for the sign-in page while it holds a user; it asks for the password over the page. Logging out reloads the page and so still reaches the sign-in page.
- An auto-refill chain that runs through an AMS-weighed spool before another spool goes to review. Its share cannot be derived from a stored weight, and guessing would book the wrong spool.
- Downgrading below `c4d81e2f9a10` stops with a clear message on SQLite. Rebuilding `printers` there would cascade-delete AMS units, jobs and services; restoring a backup of the older version is the supported way back.
- The printer wizard asks before discarding typed-in values. Saving and untouched drafts close without asking.

## Single-spool planning (2026-12-21)

- Prefer sufficient spools without drying warnings, then the smallest sufficient remainder to use up partial spools. When none qualify, show the smallest shortfall including reserve.
- Keep file parsing local and bounded. A weight cannot establish filament compatibility or availability during another job. Show status and location, leave material selection to the user and never reserve stock or trigger a print.

## Bambu Studio plate suggestions

- Use the same slice_info.config fields as the printer-side usage reader. Select one plate explicitly and treat filament IDs as slicer identifiers independent of physical AMS slots.
- Optimize across colors to avoid double allocation. RGB distance is a heuristic. Label substitutions and multicolour products, and leave physical compatibility checks and all loading decisions to the operator.
- Inventory material is free text. Compare by family and filler (CF, GF) only, so finishes such as Basic, Matte, Silk, HF or "+" match the slicer's type while carbon- or glass-filled filament never stands in for plain filament.
- Exclude spools assigned outside the selected printer's AMS. Use inventory alone if there are no AMS slots. Never send commands, reserve inventory or modify assignments from the planner.

## Shopping list estimates

Use the product price per spool for replenishment estimates. A missing price leaves that line out of the subtotal, while a zero price counts as known. Hide the subtotal when all prices are missing. Prioritize depleted products, then larger deficits. Copying the list leaves stock and targets unchanged.

Manual shopping quantities are shared, additive and persistent. Receiving a spool cannot reliably identify which purchase it fulfills, so only an explicit edit clears the extra quantity. Keeping this field outside the product edit schema preserves it across ordinary product edits and prevents accidental duplication.

## EU filament offers

Use fixed public German Bambu pages as a replaceable source. Keep SKUs as strings, euro prices as rounded integer cents and inventory values separate. Match only unambiguous variants, with an explicit opt-out and manual override. Group available rolls only when the shop supplies both a common campaign ID and variant-level tier prices. Show basket estimates and the net cost of reaching the next tier without buying anything. Discard stale prices from calculations and alerts. The restock alert window lasts 24 hours after an observed transition. Keep shared watches by shop SKU so changes to inventory or shopping quantities cannot move or cancel them. When combining older watches for a single SKU, retain the highest target and any restock request. Preserve local history independently of inventory backups. Load photos lazily by variant through the backend to avoid sending browser data to the shop. Prefer the product photo, then the variant color sample. Keep names and prices usable if neither loads.

A failed shop read must not erase what is known: a product page that fails keeps its variants, and a refresh that reads nothing keeps the previous data and retries after 30 minutes rather than at once, so an outage does not turn every offer stale or hammer the shop. Partial failures wait for the regular six-hour cycle for the same reason. Photo requests give up after eight seconds of waiting for a download slot instead of queueing, because each waiting request holds a server thread.

## Shopping-only variants

Adding an unfamiliar Bambu variant from a card must not create a product or stock. Keep an independent SKU entry if the product match is ambiguous or missing. Prioritize an existing independent entry if a matching inventory product appears later. Store its description so that a discontinued item remains recognizable and removable. When several inventory products match one variant, the card writes to the one that already has a manual quantity, otherwise to a shopping-only entry, so a click never silently splits or moves a quantity between products. The stepper preserves automatic deficits. Shopping-only entries do not trigger low-stock notifications.

## Web review follow-ups (2026-12-22)

- The filament catalog refresh commits per chunk instead of once and pauses 0.15 s after each chunk. SQLite writers that wait look again at most every 0.1 s, so without the pause a save could miss every gap and fail with "database is locked". SQLite connections also wait 30 s instead of 5 s for the lock. SQLite allows one writer, and the first import of about 27,000 rows blocked every save for its whole duration, longer than SQLite's five-second wait on slow disks. The mirror is only a cache that is upserted by reference, so an interrupted refresh only leaves entries missing until the next one. To make sure that one happens, the sources lose their sync time before the first chunk. The shrink check uses the size of the last complete refresh, so a half-filled mirror cannot let a truncated feed through.
- Text searches on lists, in quick search, the shop and the slot picker share one rule: every word must occur, in any order. Typing brand and color no longer depends on the order in which names are composed.
- Checks that span several fields report the field to correct, so forms can name it.

## Reliability follow-ups (2026-12-25)

- A connection drop keeps the open page writable instead of switching it to reader access. Unmounting the forms and reloading on reconnect lost typed-in values after every short Wi-Fi drop. Saves fail with a clear message meanwhile. Pages loaded offline stay read-only, and nothing is queued.
- The password prompt of an ended session is a native modal dialog. Only the browser's top layer covers other modals, so the printer wizard and the price alert keep their input instead of closing or blocking the prompt.
- A restore keeps `id_floors` and first raises them to the highest ids in use; PostgreSQL sequences never move back. Labels printed for places the backup does not know must not open new ones. The floors are still not part of the backup, so a move to a new server starts from the ids in the backup.
- Quick search limits hits per kind, not in total, so many spools stored in one place no longer hide the place itself.
- The label page lists spools in stock by default, like the spool list. Empty and archived ones need an explicit choice.
- Test databases skip disk syncs and tests hash passwords with minimal cost. Both made up most of the seven-minute backend run and are covered by no assertion.

## Own empty spools (2026-12-25)

- Self-printed spools for refills get their own list instead of a made-up brand, which would also change the filament's manufacturer and break catalog and shop matching.
- A spool copies the weight and the name and keeps no reference, as it does with the brand's tare. The name only tells which spool the weight belongs to, so typing another weight clears it. Reweighing a printed spool must not silently change what older spools were weighed with, and list entries stay deletable.
- The list has no entry of its own in the navigation. It holds a handful of rows that rarely change, and the mobile bar already carries nine items.
- An own empty spool picked in the form survives a later change of filament. The printed spool stays the same whatever filament is on it, and the order of input should not matter.

## Published image (2026-12-29)

- CI publishes the image to GHCR only from master and only after the tests pass, so a server that pulls `latest` never gets an untested build. Each build also gets a `sha-` tag. A newer push cancels a running build, so not every commit has one.
- Servers get their own Compose file in deploy/unraid instead of an override of the root file. It has no build section, needs no checkout and works as the source of a Git stack in Compose Manager Plus. The plugin keeps .env outside the clone, so the file lists every variable like the root file instead of using env_file; both lists must stay in step. Data is a bind mount, since Unraid keeps named volumes inside its Docker image file. Its default lies under /mnt/user, because /mnt/cache is only RAM on servers without a pool of that name. NETWORK, NETWORK_EXTERNAL and IP_ADDRESS put the container on br0, since Unraid blocks traffic from br0 containers to the host's own address.
- Android has its own workflow that runs only for changes in android/ and for release tags. The emulator run is slow and private repositories have limited minutes.

## Catalog in the brand and filament lists (2026-12-30)

- The lists show catalog manufacturers and filaments in a section of their own instead of importing them as records. About 190 brands and 27,000 filaments would bury the user's own rows and fill the brand choice of the filament form, every export and every backup. Without the section, users took the empty list as a sign that they had to add known manufacturers by hand.
- A manufacturer starts a new spool instead of creating a brand. The catalog knows empty weights per filament and spool size, not per manufacturer, so a brand on its own would have no useful tare.
- The search above a list also searches the catalog, so there is one search field per page.
