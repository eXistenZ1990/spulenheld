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
- Default thresholds are 100 g, AMS humidity level 4 and 30 days since opening or drying. External notification channels are scheduled for milestone 5.
- Spoolman import uses a downloaded API response. Inventory exports leave out device assignments, sessions and user accounts. For full recovery use an encrypted snapshot with the same application version and key.
- Offline data storage requires an explicit per-browser choice because inventory and device data remain available without contacting the server. No login password or access code is cached.

## Milestone 4

- One Gradle module and few files instead of a layered multi-module setup; the app is small and shares one inventory model. Strings use an in-code German/English helper so the language toggle matches the web app without a restart.
- Offline writes cover spools only. Slot assignment depends on live printer state and stays online-only. Conflicts resolve as last write wins; the server event log keeps every mobile write with its operation ID.
- Pairing codes live in process memory. A server restart, logout or a newer code invalidates them. Pairing from an API token is refused so a stolen app token cannot mint new ones.
- Cleartext HTTP is allowed because many self-hosted installations run on a LAN without TLS. The connect screen warns about it.
- Release builds are not minified to avoid Gson reflection breakage. Signing is optional through environment variables; without them assembleRelease produces an unsigned APK.
- Web labels keep https URLs. External camera apps open them in the browser; the in-app scanner and NFC reader handle them in the app. Verified Android App Links are impossible for arbitrary self-hosted domains.
- Instrumented tests use MockWebServer on the device instead of a real server, so they need no credentials and never touch user data.
