# Codex-Auftrag: „SpoolHub“ – Filamentspulen-Verwaltung mit Bambu-Lab-/AMS-Integration

## Rolle & Arbeitsweise
Du bist ein erfahrener Full-Stack- und Android-Entwickler. Baue das unten beschriebene Projekt als Monorepo von Grund auf.
- Arbeite in **Meilensteinen** (siehe unten). Nach jedem Meilenstein müssen Build, Lint und Tests grün sein und `docker compose up` muss funktionieren.
- Lege zuerst `AGENTS.md` (Konventionen, Befehle für Build/Test/Lint) und `docs/ARCHITECTURE.md` an und halte beide aktuell.
- Triff sinnvolle Annahmen selbst und dokumentiere sie in `docs/DECISIONS.md`, statt nachzufragen.
- Keine Platzhalter-/Fake-Implementierungen in fertigen Meilensteinen. Wo echte Hardware fehlt, nutze den **Bambu-Simulator** (siehe Tests).
- Code, Kommentare und Commit-Messages auf Englisch; die Benutzeroberfläche ist **zweisprachig (Deutsch als Standard, Englisch)**.

## Ziel
Ein selbst gehostetes Tool, um 3D-Druck-Filamentspulen zu verwalten: Bestand, Restgewicht, Lagerort und aktueller Einsatzort (welcher Drucker / welches AMS / welcher Slot). Bambu-Lab-Drucker im lokalen Netzwerk werden automatisch abgefragt, um zu erkennen, wo eine Spule eingelegt ist. Fremdspulen (ohne Bambu-RFID) lassen sich manuell einem Slot zuordnen.

## Tech-Stack (verbindlich, außer es gibt einen triftigen Grund – dann in DECISIONS.md begründen)
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, Pydantic v2, `paho-mqtt` (oder `aiomqtt`), Uvicorn.
- **Datenbank:** SQLite als Standard (Volume), PostgreSQL optional per `DATABASE_URL`.
- **Frontend:** React + TypeScript + Vite, Tailwind CSS, shadcn/ui, TanStack Query, React Router, Lucide-Icons, i18next. Installierbar als **PWA**.
- **Echtzeit:** WebSocket (oder SSE) vom Backend an Web und App für Live-Status von Druckern/AMS.
- **Android-App:** Kotlin, Jetpack Compose, Material 3 (Dynamic Color), Retrofit/OkHttp, Kotlin Coroutines/Flow, Hilt, ML Kit Barcode-Scanning (QR), Android-NFC. Min SDK 26.
- **Deployment:** Ein Docker-Image (Multi-Stage-Build, Backend liefert das gebaute Frontend aus), `docker-compose.yml`, Images für `linux/amd64` und `linux/arm64` (Raspberry Pi / NAS).
- **API:** REST unter `/api/v1`, automatisch generierte OpenAPI-Spec; den Android-API-Client aus der Spec generieren oder strikt danach typisieren.

## Repo-Struktur
```
/backend        FastAPI-App, Alembic, Tests
/frontend       React-App
/android        Android-Studio-Projekt
/simulator      Fake-Bambu-Drucker (MQTT-Broker + Report-Generator) für Tests/Demo
/docs           Architektur, Entscheidungen, Benutzerhandbuch
docker-compose.yml, .env.example, README.md, AGENTS.md
```

## Datenmodell (mindestens)
- **Hersteller/Marke** (Name, Website, Standard-Leergewicht der Spule).
- **Filament-Typ / Produkt** (Marke, Material z. B. PLA/PETG/ABS/ASA/TPU/PA/PC/PLA-CF …, Variante z. B. Matte/Silk/Basic, Farbname, Farbe als Hex – auch mehrfarbig, Durchmesser 1,75/2,85, Dichte g/cm³, Düsen- und Betttemperatur-Bereich, Trocknungstemperatur/-dauer, Bambu-`tray_info_idx`/Filament-ID optional, Preis pro Spule, Notizen, Produktbild optional).
- **Spule** (eindeutige ID + kurze lesbare Nummer, Filament-Typ, Nettogewicht neu, Leergewicht der Spule (Tara), aktuelles Restgewicht, Restlänge berechnet aus Gewicht/Dichte/Durchmesser, Kaufdatum, Preis, Lieferant, Chargennummer, geöffnet am, zuletzt getrocknet am, Status: `neu | in Benutzung | leer | archiviert`, Bambu-RFID `tray_uuid` und `tag_uid` falls vorhanden, eigene NFC-Tag-ID optional, Notizen).
- **Lagerort** hierarchisch (z. B. Raum → Regal → Fach / Trockenbox), mit Name, Beschreibung, optional Luftfeuchte-Notiz, eigener QR-Code.
- **Drucker** (Name, Modell, Seriennummer, IP/Hostname, Access-Code **verschlüsselt** gespeichert, Verbindungsstatus, Firmware, Anzahl Düsen/Extruder).
- **AMS-Einheit** (gehört zu Drucker, Typ: AMS / AMS lite / AMS 2 Pro / AMS HT / externe Spule, Index, Luftfeuchte, Temperatur).
- **Slot** (AMS-Einheit + Slot-Index, bzw. externer Halter/„vt_tray“).
- **Spulen-Platzierung / Zuordnung** mit Historie: Spule ist *entweder* an einem Lagerort *oder* in einem Slot. Quelle der Zuordnung: `auto_rfid | manual | auto_match`. Jede Änderung wird als Ereignis gespeichert.
- **Verbrauchs-/Ereignis-Log** (Gewicht gewogen, Druck verbraucht, verschoben, getrocknet, eingelegt, entnommen, Korrektur) mit Zeitstempel, Benutzer und Quelle.

## Kernfunktionen
1. **Spulen anlegen/bearbeiten** inkl. Gewicht, Filament, Marke, Farbe, Lagerort. Schnelles Anlegen durch „Duplizieren“ und Vorlagen pro Filament-Typ. Mehrere identische Spulen auf einmal anlegen (Anzahl).
2. **Gewicht erfassen:** Bruttogewicht eingeben (Waage) → System zieht Tara ab und berechnet Rest in g, m und %. Historie als Diagramm.
3. **Lagerort wählen** per Dropdown/Baumauswahl oder durch Scannen des Lagerort-QR-Codes in der App.
4. **Bambu-Integration (siehe unten):** automatische Erkennung, welche Spule in welchem Slot liegt.
5. **Manuelle Slot-Zuordnung für Fremdspulen:** In der Drucker-/AMS-Ansicht auf einen Slot klicken → Spule auswählen (Suche, Filter nach Material/Farbe, Vorschläge nach passendem Material und ähnlicher Farbe aus dem Slot-Report). Beim Entnehmen wird gefragt, wohin die Spule zurückgelegt wird.
6. **Suche & Filter:** Volltext, Material, Marke, Farbe (inkl. Farbähnlichkeit), Lagerort, Status, „fast leer“. Listen- und Kachelansicht mit Farbfeldern.
7. **Dashboard:** Gesamtbestand (Anzahl, kg, Wert), Spulen pro Material, fast leere Spulen, aktuell belegte AMS-Slots aller Drucker live, letzte Aktivitäten.
8. **Etiketten:** QR-Code-Etiketten pro Spule und pro Lagerort als PDF (konfigurierbare Etikettengrößen, z. B. für Brother/Dymo/Niimbot und A4-Bögen). QR enthält eine URL `https://<host>/s/<spoolId>`, die Web und App öffnen.
9. **Warnungen/Benachrichtigungen:** Mindestbestand pro Filament-Typ, Spule unter X g, AMS-Luftfeuchte hoch, Spule länger als X Tage offen ohne Trocknung. Ausgabe im UI, optional per Webhook / ntfy / E-Mail.
10. **Einkaufsliste:** automatisch aus Mindestbeständen, mit Link-Feld zum Shop.
11. **Import/Export:** CSV und JSON; **Import aus Spoolman** (verbreitetes Open-Source-Tool) und optional eine Spoolman-kompatible API-Teilmenge, damit vorhandene Integrationen weiter funktionieren.
12. **Backup & Restore:** geplantes automatisches Backup (DB + Uploads) ins Volume, Download/Upload im UI.

## Bambu-Lab-Integration (wichtigster technischer Teil)
- **Voraussetzung dokumentieren:** Seit den Firmware-Updates ab Januar 2025 ist der direkte lokale MQTT-Zugriff zuverlässig nur im **LAN-Only-Modus mit aktiviertem „Developer Mode“** möglich. Im README und im UI (Einrichtungsassistent) klar erklären, wie man IP, Seriennummer und Access-Code am Drucker findet und was der Developer Mode bedeutet (u. a. keine Cloud-Verbindung).
- **Verbindung:** MQTT über TLS, Port **8883**, Benutzer `bblp`, Passwort = Access-Code. Das Zertifikat des Druckers ist selbstsigniert → konfigurierbar (Bambu-CA pinnen oder Verifikation pro Drucker bewusst deaktivieren, Standard: Zertifikat beim ersten Verbinden merken und danach pinnen).
- **Topics:** abonnieren `device/{SERIAL}/report`; beim Verbinden und periodisch `{"pushing":{"sequence_id":"0","command":"pushall"}}` an `device/{SERIAL}/request` senden (Rate-Limit beachten, nicht öfter als nötig; P1/A1-Drucker senden nur Deltas → Zustand im Backend zusammenführen).
- **Auswertung:** `print.ams.ams[]` (pro AMS: `id`, `humidity`, `temp`, `tray[]`) und `print.vt_tray` (externe Spule). Pro Slot u. a. `tray_type`, `tray_color`, `tray_info_idx`, `tray_sub_brands`, `tray_uuid`, `tag_uid`, `remain`, `tray_weight`, `nozzle_temp_min/max`, `tray_diameter`. Aktiver Slot über `tray_now` (globaler Index = `ams_id * 4 + tray_id`). Neuere Modelle mit mehreren Düsen/AMS-Typen (z. B. H2D, AMS 2 Pro, AMS HT) robust behandeln: unbekannte Felder tolerieren, Parser defensiv schreiben, Beispiel-Payloads als Test-Fixtures ablegen.
- **Zuordnungslogik:**
  - `tray_uuid` ≠ 0 → Bambu-RFID-Spule: Spule mit dieser UUID suchen; nicht vorhanden → im UI „Neue Bambu-Spule erkannt“ mit vorausgefüllten Daten (Material, Farbe, Gewicht) zum Ein-Klick-Anlegen.
  - `tray_uuid` = 0 / leer, aber Slot belegt → Fremdspule: falls bereits manuell zugeordnet und Material/Farbe noch plausibel → Zuordnung behalten; sonst Slot als „unbekannte Spule – bitte zuordnen“ markieren, mit Vorschlägen.
  - Slot leer → Spule wird ausgebucht und landet in „Zuletzt entnommen“, bis ein Lagerort gewählt wird.
  - Bei Bambu-Spulen `remain` (%) zur Aktualisierung des Restgewichts nutzen (konfigurierbar, da ungenau); bei Fremdspulen ist `remain` meist -1/0 → ignorieren.
- **Verbrauch während des Drucks (optional, Meilenstein 4):** Verbrauch pro Druckauftrag aus Druckstatus/Slot-Wechseln schätzen oder die 3MF/G-Code-Metadaten (Filamentgewicht pro Slot) per FTPS (Port 990) auslesen und nach Druckende vom Restgewicht abziehen. Immer manuell korrigierbar.
- **Drucker-Erkennung:** Bambu-Drucker per SSDP-Broadcast im LAN finden (UDP 2021) und im Einrichtungsassistenten anzeigen; manuelles Hinzufügen per IP immer möglich. Hinweis im README: Für Discovery braucht der Container `network_mode: host` (oder Discovery deaktivieren und IP manuell eintragen).
- **Robustheit:** Pro Drucker ein eigener Verbindungs-Task mit Reconnect + exponentiellem Backoff, Status (online/offline/Auth-Fehler/Zertifikatsfehler) im UI. Die App funktioniert vollständig ohne Drucker.
- **Nur lesen:** Standardmäßig keine Steuerbefehle an Drucker senden (außer `pushall`). Optional später: Slot-Filament-Einstellungen (`ams_filament_setting`) aus der Datenbank an den Drucker schreiben – hinter einem Feature-Flag und mit Bestätigung.

## Webinterface – Design-Anforderungen
- Modern, klar, schnell: shadcn/ui-Komponenten, Light/Dark/System-Theme, responsive (Desktop, Tablet, Smartphone), Sidebar-Navigation auf Desktop, Bottom-Navigation auf Mobil.
- Farben der Filamente sind Teil des Designs: Spulen als farbige Kreise/Ringe mit Füllstandsanzeige; AMS-Ansicht als realistische Darstellung der 4 Slots pro AMS mit Live-Status, Luftfeuchte und aktivem Slot.
- Command-Palette (⌘K / Strg+K) für Suche und Schnellaktionen, Tastaturkürzel, Toasts, Undo bei Löschen/Verschieben, Skeleton-Loader, leere Zustände mit Hinweisen.
- Barrierefreiheit: WCAG AA-Kontraste, Tastaturbedienung, sinnvolle ARIA-Labels. Farben immer zusätzlich mit Namen/Hex beschriften.
- PWA: offline lesbar (zuletzt geladene Daten), installierbar, Kamera-QR-Scan auch im Browser.

## Android-App
- Server-URL beim ersten Start eingeben oder per QR-Code aus dem Web-UI (Einstellungen → „App verbinden“, QR enthält URL + Token) übernehmen. Mehrere Server-Profile möglich.
- Funktionen: Spulenliste/Suche/Details, Spule anlegen/bearbeiten, Gewicht erfassen, **QR-Code scannen** (Spule oder Lagerort → direkt zur Aktion „hierhin verschieben“), **NFC**: eigene NTAG-Tags auf Fremdspulen beschreiben/lesen; Live-AMS-Ansicht; manuelle Slot-Zuordnung; Push-/lokale Benachrichtigungen für Warnungen (ohne Google-Cloud-Zwang: Polling/WebSocket oder ntfy).
- Offline-Cache mit Room, Änderungen in einer Warteschlange und Synchronisierung bei Verbindung; Konflikte per „last write wins“ + Ereignis-Log.
- Design: Material 3, Dynamic Color, Dark Mode, große Touch-Ziele (Bedienung in der Werkstatt).
- Build: Gradle-Wrapper, `./gradlew assembleRelease` erzeugt eine signierbare APK; GitHub-Actions-Workflow baut die APK als Release-Artefakt.

## Sicherheit & Betrieb
- Login mit Benutzername/Passwort (Argon2), Sessions für Web, API-Tokens für App und Integrationen. Rollen: Admin, Benutzer, Nur-Lesen. Optional: Authentifizierung über Reverse-Proxy-Header (z. B. Authelia/Authentik) abschaltbar konfigurierbar.
- Drucker-Access-Codes verschlüsselt in der DB (Schlüssel aus `SECRET_KEY`-Env), niemals in Logs oder API-Antworten.
- Konfiguration komplett über Umgebungsvariablen, dokumentiert in `.env.example`. Healthcheck-Endpunkt `/api/health` und Docker-`HEALTHCHECK`. Strukturierte Logs (JSON optional). Läuft im Container als Nicht-Root-Benutzer.
- Datenbank-Migrationen laufen beim Start automatisch.
- Optional: Prometheus-Metriken unter `/metrics`; MQTT-Ausgabe/Home-Assistant-Discovery für Bestandswerte (Feature-Flag).

## Tests & Qualität
- Backend: pytest (Unit + API-Tests), Parser-Tests mit echten anonymisierten Bambu-Report-Payloads (X1C, P1S, A1 mit AMS lite, H2D, mit/ohne RFID, leere Slots, externe Spule).
- **Simulator** (`/simulator`): Mosquitto mit TLS + Skript, das einen oder mehrere Bambu-Drucker emuliert (Reports pushen, Spulen einlegen/entnehmen per CLI). `docker compose --profile demo up` startet App + Simulator + Demo-Daten.
- Frontend: Vitest + Testing Library, Playwright-E2E für Kernabläufe (Spule anlegen, Lagerort ändern, Fremdspule einem Slot zuordnen, RFID-Spule wird automatisch erkannt).
- Android: Unit-Tests für ViewModels/Repository, ein Compose-UI-Test für den Scan-Flow.
- Linting/Formatierung: ruff + mypy (Backend), ESLint + Prettier (Frontend), ktlint/detekt (Android). CI per GitHub Actions: Lint, Tests, Docker-Build (Multi-Arch), APK-Build.

## Meilensteine
1. **Grundgerüst:** Monorepo, Docker-Setup, Backend mit Datenmodell + Migrationen + Auth, CRUD-API für Marken, Filament-Typen, Spulen, Lagerorte; Web-UI mit Layout, Theme, Spulenliste, Detail- und Formularansichten.
2. **Bambu-Integration:** Drucker-Verwaltung, Einrichtungsassistent, Discovery, MQTT-Client, Report-Parser, Live-AMS-Ansicht per WebSocket, automatische RFID-Zuordnung, manuelle Zuordnung für Fremdspulen, Simulator + Tests.
3. **Komfort:** Dashboard, Gewichtsverlauf, QR-Etiketten-PDF, Warnungen, Einkaufsliste, Import/Export inkl. Spoolman-Import, Backup, PWA.
4. **Android-App:** alle oben genannten App-Funktionen inkl. QR, NFC, Offline-Sync.
5. **Feinschliff:** Verbrauchserfassung pro Druckauftrag, Benachrichtigungskanäle, Home-Assistant/MQTT-Ausgabe, Doku (Benutzerhandbuch mit Screenshots), Performance- und Accessibility-Prüfung.

## Abnahmekriterien
- `docker compose up -d` auf einem frischen System → UI unter `http://<host>:8080` erreichbar, Admin-Konto wird beim ersten Start im UI angelegt.
- Eine Spule lässt sich in unter 30 Sekunden anlegen und einem Lagerort zuordnen.
- Mit dem Simulator: Eine eingelegte Bambu-RFID-Spule erscheint innerhalb von 10 Sekunden im richtigen Slot; eine Fremdspule wird als „bitte zuordnen“ angezeigt und lässt sich mit zwei Klicks zuordnen; Entnahme wird erkannt.
- Daten bleiben nach Container-Neustart und Image-Update erhalten.
- Die APK verbindet sich per QR-Code mit dem Server, scannt Spulen-QR-Codes und verschiebt Spulen.
- Alle Tests und Lints grün; README erklärt Installation, Bambu-Developer-Mode, Backup und Update.

Beginne mit Meilenstein 1. Erstelle zuerst einen kurzen Umsetzungsplan in `docs/PLAN.md` und setze ihn danach um.
