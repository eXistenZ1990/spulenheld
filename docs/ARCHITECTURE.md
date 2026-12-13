# Spulenheld
React Router and TanStack Query use same-origin JSON under /api/v1. FastAPI serves the Vite build and OpenAPI. A single Uvicorn process starts after Alembic upgrades the database. SQLAlchemy sessions are request scoped. The volume /data holds SQLite. PostgreSQL uses psycopg.
Brands own product definitions. Spools reference one product and can occupy a location or an AMS slot. Movement and weight changes are recorded in the same transaction. Printer tables prepare milestone 2.
Opaque session and API tokens are stored as SHA-256 digests. Passwords use Argon2. Write access is enforced by backend dependencies.

## Printer integration

A supervisor starts one paho MQTT worker per printer revision. TLS checks the pinned leaf certificate before MQTT credentials leave the process. Subscriptions are scoped to one serial number. Reconnect backoff is capped at 120 seconds. No printer control API exists.
The parser merges allowlisted tray fields into persisted slot JSON. An explicit id-only tray means empty. Missing trays remain unchanged. A shared lock serializes slot assignment, inventory edits and worker writes in the single application process. WebSocket clients authenticate with a web session or a bearer token. A version counter triggers a fresh snapshot and inventory refresh after changes. Keep Uvicorn at one worker.
See [telemetry sources](../backend/tests/fixtures/README.md). The simulator uses a separate Compose profile, Mosquitto and a self-signed broker certificate.

## Milestone 3

GET /api/v1/overview aggregates nonempty inventory, shopping deficits, activity and weight and drying alerts. The dashboard combines these with the printer snapshot and updates on WebSocket messages. Per-product minimum and shop link live in products. The singleton limits row stores installation-wide thresholds. Event snapshots feed the weight chart.

Inventory transfer is additive. CSV and JSON share a typed import stage with source ID remapping. The Spoolman adapter normalizes a list of nested spool records. Preview rolls back the transaction. ReportLab renders vector QR labels and the browser reads them locally with jsQR.

The scheduler runs in the single application process. It saves logical table snapshots and uploads as a Fernet-encrypted archive under DATA_DIR/backups. Restore authenticates the archive, stages uploads and rebuilds the database in a transaction. No credential rows are replayed. Keep the key separately. Backups and restores are in-memory operations intended for small self-hosted inventories.

The service worker caches only the built app shell, icons and static assets. Versioning uses the hashed Vite asset names. The optional local storage cache allowlists read endpoints. The offline client uses reader access and never queues writes.

## Milestone 4

The Android app in android/ is a single-module Compose application. Hilt provides a singleton Repository over Room (profiles, one JSON inventory snapshot per profile and a pending edit queue). Retrofit with Gson types the REST calls strictly after the OpenAPI schemas in backend/app/schemas.py. One StockViewModel drives all screens through a page enum.

Pairing: POST /api/v1/mobile/pair needs a browser session and returns a single-use code valid for 120 seconds, held only in memory per account. The QR code carries {version, url, code}. POST /api/v1/mobile/exchange swaps the code for a one-year API token if the issuing session is still active. POST /api/v1/mobile/login is the password fallback. The app encrypts tokens with an AES-GCM key from the Android Keystore bound to the profile key.

Sync: spool edits are applied to the local snapshot and appended to the queue with a UUID operation. New spools get negative local IDs. Refresh drains the queue in order through POST /api/v1/mobile/sync, which records the operation in the event data and returns the earlier result on replay. The returned ID replaces the local one in the snapshot and in later queued edits. A refresh then reloads the inventory. Triggers are WebSocket messages on /api/v1/live, a 60 s poll (8 s while offline), the Sync button and a 15 min WorkManager job that also posts alert notifications. Slot assignment goes directly to the server.

Labels are parsed only when their origin equals the active profile. The camera uses CameraX with ML Kit, NFC uses reader mode with an NDEF URI record. spulenheld://open?label=<url> opens a label from other apps.
