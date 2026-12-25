# Spulenheld
Use English for code, comments and commits. Localize UI strings in German (default) and English.
Keep docs/ARCHITECTURE.md and docs/DECISIONS.md current. Add Alembic revisions for schema changes.
Backend (backend/, Python 3.12): python -m pip install -r dev.txt, ruff check ., ruff format --check ., mypy app, python -m pytest.
Frontend (frontend/, Node 24): npm ci, npm run lint, npm test, npm run build, npx playwright test.
Run docker compose up -d --build --wait at the root after each milestone.

Use isolated Compose projects for browser tests. The inventory test uses a fresh deployment on 18081. Run the printer test on a separate fresh demo as described in simulator/README.md. Never seed the user's installation. Do not log codes or send printer control commands.

For e2e/comfort.spec.ts use a fresh, disposable Compose project on port 18083 with TEST_URL=http://127.0.0.1:18083 and COMFORT_TEST=1. Install pdftoppm (Poppler) on the test host. The test restores its own backup. Never run this test against user data.

For e2e/external.spec.ts use a fresh, disposable Compose project on port 18084 with TEST_URL=http://127.0.0.1:18084 and EXTERNAL_TEST=1. Set DATABASE_URL to SQLite and leave HA_MQTT_HOST and SMTP_HOST empty, so the test never touches user data or services.

For e2e/prusa.spec.ts use a fresh, disposable Compose project with the demo profile on port 18085, with TEST_URL=http://127.0.0.1:18085, PRUSA_TEST=1 and PRUSA_PROJECT set to that project name. Set DATABASE_URL to SQLite. The fake PrusaLink printer runs as service prusa; never point the test at a real printer or user data.

For e2e/shop.spec.ts use a fresh, disposable Compose project on port 18089 with TEST_URL=http://127.0.0.1:18089, SHOP_TEST=1 and BAMBU_SHOP=1. Set DATABASE_URL to SQLite and leave HA_MQTT_HOST and SMTP_HOST empty. The test reads the public Bambu EU shop, so it needs internet access and can fail when the shop is down or changes its range; check the shop before suspecting the code. Never run this test against user data.

For e2e/drying.spec.ts use a fresh, disposable Compose project on port 18087 with TEST_URL=http://127.0.0.1:18087 and DRYING_TEST=1. Set DATABASE_URL to SQLite and leave HA_MQTT_HOST and SMTP_HOST empty. Never run this test against user data.

For e2e/keep-input.spec.ts use a fresh, disposable Compose project on port 18088 with TEST_URL=http://127.0.0.1:18088 and KEEP_INPUT_TEST=1. Set DATABASE_URL to SQLite and leave HA_MQTT_HOST and SMTP_HOST empty. It covers connection drops and ended sessions under open forms, which jsdom cannot show. Never run this test against user data.
