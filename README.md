# Spulenheld

Selbst gehostete Verwaltung für 3D-Druckfilament. Spulenheld verwaltet Marken, Filamente, Lagerorte und Spulen. Bambu-Lab-Drucker lassen sich optional im lokalen Netzwerk anbinden. Die Weboberfläche ist als PWA installierbar. Eine native [Android-App](android/README.md) scannt QR-Codes und NFC-Tags und arbeitet offline. Das [Benutzerhandbuch](docs/HANDBUCH.md) erklärt alle Funktionen mit Bildern.

## Installation

Docker mit Compose im Projektordner starten.

```sh
docker compose up -d --build --wait
```

[Weboberfläche](http://localhost:8080) öffnen und das erste Admin-Konto mit mindestens zehn Passwortzeichen erstellen. Wer zuerst die Einrichtung abschließt, erhält Admin-Rechte. Die Ersteinrichtung nur im vertrauenswürdigen Netz durchführen. Für rein lokalen Betrieb in .env BIND_ADDRESS=127.0.0.1 setzen. PORT bestimmt den Host-Port. Bei PORT=8081 gilt [localhost:8081](http://localhost:8081). Hinter einem HTTPS-Reverse-Proxy COOKIE_SECURE=1 verwenden.

1. Unter **Marken** eine Marke mit dem Leergewicht der Spule anlegen.
2. Unter **Filamente** Marke, Produktname, Material und Farbe auswählen. Mehrere Hex-Farben mit Komma trennen.
3. Unter **Lagerorte** optional Raum, Regal und Fach verschachteln.
4. Unter **Spulen** ein Filament und einen Lagerort wählen. Das Bruttogewicht enthält die leere Spule. Spulenheld zieht das Leergewicht ab. Restlänge und Füllstand erscheinen in der Detailansicht.

Deutsch ist voreingestellt. Die Sprachschaltfläche wechselt zu Englisch. Das Symbol daneben wechselt zwischen System, Hell und Dunkel.

### Unraid mit fertigem Image

GitHub Actions veröffentlicht nach bestandenen Tests auf master das Image `ghcr.io/existenz1990/spulenheld` für amd64 und arm64. Auf Unraid unter **Apps** das Plugin Compose Manager Plus installieren. Im Terminal den Datenordner anlegen. Er muss dem Benutzer 10001 gehören. Den Pfad als DATA_PATH in .env eintragen. Ein Pfad zu einem Pool, den es nicht gibt, liegt nur im Arbeitsspeicher und geht beim Neustart verloren.

```sh
mkdir -p /mnt/user/appdata/spulenheld/data
chown -R 10001 /mnt/user/appdata/spulenheld/data
```

**Mit Git als Quelle:** Unter **Docker → Compose → Add New Stack** die Quelle **Git repository** wählen, die Adresse des Repositorys, den Branch master und als Compose-Datei `deploy/unraid/docker-compose.yml` angeben. Im Editor des Stacks die Werte aus [.env.example](deploy/unraid/.env.example) als .env eintragen und PUBLIC_URL auf die Adresse des Servers setzen. Danach **Pull and Redeploy** wählen. Die automatische Bereitstellung ausgeschaltet lassen: Das Image erscheint erst nach den Tests, also später als der Commit.

**Eigene IP-Adresse:** Hat der Reverse Proxy eine eigene Adresse im Netz br0, erreicht er Container auf der Adresse des Servers in der Regel nicht und meldet 502. Dann Spulenheld ebenfalls eine freie Adresse außerhalb des DHCP-Bereichs geben. Es antwortet dort auf Port 8080, PORT gilt nicht.

```sh
NETWORK=br0
NETWORK_EXTERNAL=true
IP_ADDRESS=192.168.1.50
```

**Ohne Git:** [docker-compose.yml](deploy/unraid/docker-compose.yml) und [.env.example](deploy/unraid/.env.example) als `.env` nach `/mnt/user/appdata/spulenheld` legen, PUBLIC_URL setzen und dort starten:

```sh
docker compose up -d --wait
```

Ein privates Repository braucht in den Einstellungen des Plugins unter **Credentials** ein Token mit Leserecht für den Inhalt. Ist das Image privat, vorher einmalig mit `docker login ghcr.io` anmelden. Als Passwort dient ein GitHub-Token (classic) mit dem Recht read:packages. Unraid verwirft die Anmeldung beim Neustart. Sie wird nur zum Herunterladen gebraucht.

Für einen Umzug mit Daten den alten Container anhalten und seinen Datenordner im alten Projektordner exportieren:

```sh
docker compose stop
docker compose cp spulenheld:/data/. ./spulenheld-data
```

Vor dem ersten Start auf Unraid den Inhalt von spulenheld-data einschließlich der versteckten Datei .secret nach `data` kopieren und `chown` ausführen. Eigene Werte aus der alten .env übernehmen, vor allem SECRET_KEY, SMTP_ und HA_MQTT_, aber nicht BIND_ADDRESS=127.0.0.1. Den Ordner spulenheld-data danach löschen, denn er enthält alle Daten und den Schlüssel.

Vor einem Update in der Weboberfläche eine Sicherung anlegen und herunterladen, dann `docker compose pull` und `docker compose up -d --wait` ausführen oder mit Git als Quelle **Pull and Redeploy** wählen. IMAGE_TAG=sha- mit den ersten sieben Zeichen des Commits hält eine Version fest.

Eine ältere Version startet nicht mit einer Datenbank, die eine neuere bereits migriert hat. Für den Rückweg (mit Git als Quelle den Stack im Compose Manager stoppen und IMAGE_TAG in dessen .env setzen; `data` meint den Ordner aus DATA_PATH):

1. `docker compose down` ausführen und den Ordner `data` umbenennen.
2. Einen leeren Ordner `data` anlegen, die Datei .secret aus dem alten Ordner hineinkopieren und `chown -R 10001 data` ausführen.
3. IMAGE_TAG auf die alte Version setzen und starten.
4. Ein temporäres Admin-Konto anlegen und die vor dem Update erstellte .shb-Datei wiederherstellen.

## Übersicht und Nachkauf

Auf der Startseite zählen alle Spulen mit positivem Restgewicht außer leeren und archivierten Spulen. Für den Restwert wird der Preis je Spule anteilig zum Restgewicht gerechnet. Fehlt der Kaufpreis, gilt der Filamentpreis. Spulen ohne Preis tragen zum Gewicht bei und werden beim Wert gesondert ausgewiesen.

Unter **Übersicht → Druck planen** den Verbrauch für eine Spule in Gramm eingeben oder **G-Code / 3MF lokal lesen** wählen. Der Planer erscheint, sobald eine Spule auf Lager ist. Die Datei bleibt im Browser. Er erkennt einzelne Angaben wie `; filament used [g] = 125` am Anfang oder Ende einer Textdatei. Bei mehreren Werkzeugen den Bedarf pro Spule einzeln eingeben.

Material auswählen und Farbe, Durchmesser und Verfügbarkeit prüfen. Bei 125 g Verbrauch und den Standardwerten muss eine Spule mindestens 137,5 g enthalten. Die Liste zeigt zuerst Spulen ohne Trocknungshinweis und innerhalb jeder Gruppe die knappste ausreichende Spule. Reicht keine, siehst du, wie viel der vollsten fehlt. Der angezeigte Rest und die Materialkosten berücksichtigen nur den Verbrauch. Ein Klick öffnet die Spulendetails. Die Planung reserviert und verbucht nichts.

Unter **Filamente → Bearbeiten → Weitere Angaben** lassen sich Mindestbestand in Spulen und ein Shop-Link festlegen. Die Einkaufsliste zeigt pro Filament die Differenz zwischen Mindestbestand und verfügbarem Bestand. Null deaktiviert den Mindestbestand. Die Spulendetails enthalten den Gewichtsverlauf mit Datum, Ereignis und Gramm.

In **Übersicht → Warnschwellen** können Admins die Standardwerte ändern. Eine Warnung erscheint unter 100 g, bei einer Feuchtestufe ab 4 von 5 an verbundenen AMS-Einheiten oder wenn eine geöffnete Spule länger an der Luft lag, als ihr Material verträgt (Fristen je Material unter **Trocknungsfristen je Material**, sonst 30 Tage). Zeit an einem trockenen Lagerort oder in einem trockenen AMS zählt nicht. Die Feuchtestufe ist keine Prozentangabe. Null Tage schaltet den Trocknungshinweis ab. Beim Druckstart warnt Spulenheld, wenn eine Spule weniger hat als geplant plus Reserve (Standard 10 %, mindestens 10 g). Warnungen erscheinen in der Weboberfläche.

### Mehrfarbdruck mit Bambu Studio

Nach dem Slicen die geslicte Platte oder alle geslicten Platten als 3MF exportieren. Unter **Übersicht → Druck planen → G-Code / 3MF lokal lesen** die Datei öffnen, die gewünschte Druckplatte und bei mehreren Druckern den Drucker mit AMS auswählen. Eine reine Projektdatei ohne Verbrauchsdaten reicht nicht aus. Die Datei bleibt im Browser.

F1, F2 usw. bezeichnen die Filamente aus Bambu Studio. Für jedes Filament gilt eine eigene Reserve. Bei 40 g und 50 g sind mit den Standardwerten insgesamt 110 g erforderlich. Der Planer sucht pro Filament eine eigene 1,75-mm-Spule mit gleicher Materialbezeichnung und ausreichendem Restgewicht. Er bevorzugt gleiche Farbcodes und markiert ähnliche Farbtöne. Bitte auch Materialvariante, Spulenmaße und AMS-Eignung prüfen.

**Geladen lassen**, **Einlegen** und **Spule wechseln** beziehen sich auf die letzte bekannte Belegung. Die Zahl nach dem AMS-Namen bezeichnet den Platz. Aktive Plätze bleiben vor einem Wechsel geschützt. Spulen an anderen Druckern oder externen Haltern werden bei ausgewähltem AMS übersprungen. Ohne bekannte AMS-Plätze siehst du Bestandsvorschläge. Prüfe die Zuordnung vor dem Druck in Bambu Studio. Spulenheld sendet keine Befehle und ändert keine Zuordnungen.

## QR-Etiketten und Offline-Modus

- Unter **Daten & Sicherung → QR-Etiketten** oder in den Spulen- und Lagerortdetails die Einträge, Breite, Höhe und Anzahl auswählen. Bis zu 500 Etiketten pro PDF. Ohne A4 hat jede Seite Etikettengröße. A4 nutzt ein zentriertes Raster mit Schnittlinien. Beim Drucken 100 Prozent wählen.
- QR-Codes enthalten die Adresse des aufrufenden Browsers mit /s/ID oder /l/ID. Für mehrere Geräte in .env PUBLIC_URL auf die erreichbare HTTPS-Adresse ohne Pfad setzen. localhost verweist auf das jeweils scannende Gerät. Die lokale Installation mit BIND_ADDRESS=127.0.0.1 ist nur am eigenen Rechner erreichbar.
- Über das Scan-Symbol im Kopfbereich die Kamera freigeben oder ein Bild auswählen. Spulenheld öffnet erkannte IDs auf der eigenen Installation. Externe Links aus QR-Codes werden nicht aufgerufen.
- Für Kamera und Installation HTTPS oder localhost verwenden. Im Browser die Funktion zum Installieren der Web-App wählen. Unter **Daten & Sicherung → Offline lesen** die Speicherung auf einem persönlichen Gerät aktivieren. Dann die gewünschten Seiten einmal online laden. Offline sind zwischengespeicherte Bestandsdaten lesbar. Änderungen, PDF-Erzeugung, Import und Sicherungen benötigen den Server. Bricht die Verbindung bei geöffneter Seite ab, bleiben Eingaben in Formularen erhalten und lassen sich nach der Rückkehr speichern.
- Die Browserkopie enthält Bestandsangaben und ggf. Druckerdaten ohne Zugangscodes. Sie ist lokal ohne erneute Anmeldung lesbar. Abmelden oder Deaktivieren löscht die Kopie in diesem Browser. Serverseitiger Sitzungsablauf kann ein vom Netz getrenntes Gerät nicht erreichen.

## Datenaustausch

Unter **Daten & Sicherung** CSV oder JSON exportieren. Der Bestandsexport enthält Marken, Filamente, Lagerorte, Spulen und eigene Leerspulen. Konten, Drucker, Slot-Zuordnungen und Historie sind Teil der Sicherung. CSV verwendet UTF-8, Kommas und die Spalte kind für die Datensatzart. Eine exportierte Datei dient als Vorlage.

Für Spoolman die JSON-Liste aus GET /api/v1/spool inklusive der verschachtelten Filament- und Herstellerdaten speichern und **Spoolman JSON** auswählen. Siehe [Spoolman-API](https://github.com/Donkie/Spoolman/blob/master/spoolman/api/v1/spool.py). Fehlt ein Restgewicht, wird es aus Anfangsgewicht und Verbrauch berechnet. Fehlende Angaben wie Farbe und Dichte prüfen.

**Datei prüfen** testet den Import ohne Übernahme. **Import übernehmen** fügt die Daten in einer Transaktion hinzu. Der Import vergibt neue IDs und verwendet bestehende gleichnamige Marken und Leerspulen. Wiederholte Importe können weitere Spulen erzeugen. Doppelte RFID- oder NFC-Kennungen führen zum Abbruch. Maximale Dateigröße 10 MB. Vor einem größeren Import eine Sicherung anlegen.

## Verschlüsselte Sicherungen

Admins können unter **Daten & Sicherung** eine Sicherung erstellen, herunterladen und eine .shb-Datei zur Wiederherstellung auswählen. Automatische Sicherungen liegen im Volume unter /data/backups. Nach Einrichtung eines Kontos wird beim nächsten Prüflauf gesichert, danach standardmäßig alle 24 Stunden. Eine manuelle Sicherung startet das Intervall neu. Die Prüfung erfolgt etwa alle fünf Minuten. Bei automatischer Rotation bleiben die neuesten 14 Dateien erhalten. BACKUP_HOURS=0 schaltet den Zeitplan aus. BACKUP_KEEP legt die Anzahl fest, mindestens zwei.

Die Sicherung enthält die Anwendungsdaten der SQLite- oder PostgreSQL-Datenbank sowie lokale Dateien aus /data/uploads. Extern verlinkte Bilder werden nicht heruntergeladen. Die .shb-Datei und den ursprünglichen SECRET_KEY getrennt außerhalb des Servers aufbewahren. Bei automatisch erzeugtem Schlüssel die Datei /data/.secret separat sichern. Ohne den passenden Schlüssel können die Daten nicht entschlüsselt werden.

Für einen Umzug die gleiche Spulenheld-Version mit demselben Schlüssel starten und ein temporäres Admin-Konto einrichten. Die Datei hochladen und den Austausch bestätigen. Spulenheld prüft die Datei vorab und lehnt unvollständige Sicherungen ab, ohne etwas zu ändern. Vor dem Austausch legt es eine weitere Sicherung an. Nach der Wiederherstellung mit den Kontodaten aus der Sicherung erneut anmelden. Sitzungen und API-Tokens werden verworfen. Während der Wiederherstellung keine parallelen Änderungen vornehmen.

## Betrieb

SQLite liegt in /data/spulenheld.db im Docker-Volume. Vor einem Update den Dienst mit `docker compose stop` anhalten, die Datei mit `docker compose cp spulenheld:/data/spulenheld.db ./backup.db` unter einem freien Dateinamen sichern und außerhalb des Projekts aufbewahren. Anschließend den neuen Code bereitstellen und den Installationsbefehl wiederholen. Alembic migriert beim Start. Zum Wiederherstellen bei gestopptem Container die gesicherte Datei in Gegenrichtung kopieren. `docker compose down -v` löscht den Bestand.

Alternativ DATABASE_URL in .env auf eine erreichbare PostgreSQL-Datenbank setzen, etwa `postgresql+psycopg://user:password@db:5432/spulenheld`. Der Wechsel kopiert keine Daten. PostgreSQL separat sichern. Weitere Variablen stehen in .env.example.

## Filament-Katalog

Beim Anlegen einer Spule lässt sich Hersteller und Filament aus einem Katalog mit über 26.000 Spulen von mehr als 180 Herstellern wählen. Spulenheld legt dabei Marke und Filament im eigenen Bestand an oder verwendet sie wieder und übernimmt Nettogewicht, Leergewicht, Farbe, Dichte und Temperaturen. Filamente lassen sich weiterhin manuell anlegen.

Die Daten stammen aus der [Open Filament Database](https://openfilamentdatabase.org) (MIT, täglich neu gebaut) und ergänzend aus [SpoolmanDB](https://github.com/Donkie/SpoolmanDB) (MIT) für Hersteller, die dort fehlen. Spulenheld lädt beide im Spoolman-Format alle CATALOG_HOURS Stunden (Standard 24, 0 schaltet den Abgleich ab). Admins können im Spulenformular sofort aktualisieren. CATALOG_URLS ersetzt die Quellen durch eine kommagetrennte Liste von HTTPS-Adressen im selben Format. Ein leerer Wert blendet den Katalog aus, ohne den gespeicherten Stand zu löschen. Fällt eine Quelle aus, liefert sie keine gültigen Einträge oder schrumpft sie auf weniger als die Hälfte, bleiben ihre bisherigen Einträge erhalten. Einen gewollt starken Rückgang übernimmt ein Admin über `POST /api/v1/catalog/sync?force=true`. Der Katalog ist nicht Teil der Sicherungen, weil er jederzeit neu geladen wird. Ohne Internetzugang bleibt er leer.

## Drucker-Katalog

Beim Hinzufügen eines Druckers wählst du zuerst den Hersteller, dann die Serie (bei Bambu Lab A, P, X und H) und dann das Modell mit Bild. Die Suche findet Modelle über alle Hersteller. Der Katalog umfasst rund 450 FDM-Drucker von etwa 70 Herstellern aus den Druckerprofilen von [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) (AGPL-3.0). Neue Bambu-Lab-Modelle, die OrcaSlicer noch nicht kennt, ergänzt Spulenheld aus [Bambu Studio](https://github.com/bambulab/BambuStudio) (AGPL-3.0); PRINTER_CATALOG_BAMBU_REPO wählt dafür ein anderes Repository, ein leerer Wert schaltet die Ergänzung ab. Spulenheld lädt die Liste alle CATALOG_HOURS Stunden. Die Bilder holt es beim ersten Anzeigen und speichert sie. PRINTER_CATALOG_REPO wählt ein anderes Repository im Format `owner/name@branch`; ein leerer Wert schaltet den Katalog ab, dann wird der Drucker wie bisher von Hand eingegeben.

Verbinden lassen sich bisher nur Bambu-Lab-Drucker. Drucker anderer Hersteller werden **ohne Verbindung** angelegt: mit Name, Modell und Bild, aber ohne Status, AMS und Verbrauch. Auch ein Bambu-Drucker lässt sich zuerst ohne Verbindung erfassen und später lokal oder über die Cloud verbinden. Bestehende Bambu-Drucker bekommen ihr Bild automatisch über den gemeldeten Modellcode.

## API und Entwicklung

- OpenAPI unter /openapi.json, interaktive Dokumentation unter /docs, Healthcheck unter /api/health.
- Nach Anmeldung im selben Browser über POST /api/v1/users weitere Konten mit username, password und role (admin, user, reader) anlegen. Nur Admins dürfen Benutzer anlegen.
- POST /api/v1/tokens gibt einmalig einen persönlichen Token für ein Jahr aus. Als Authorization-Header mit dem Präfix Bearer verwenden. DELETE /api/v1/tokens widerruft alle eigenen Tokens. Websitzungen laufen nach 24 Stunden ab.
- Befehle in [AGENTS.md](AGENTS.md). Für lokale Entwicklung in backend mit aktivierter Python-Umgebung `alembic upgrade head` und `uvicorn app.main:app --reload` ausführen. In frontend `npm run dev` starten.
- Browser-Test nur auf einer frischen Wegwerfinstanz durchführen. Er richtet das erste Konto mit einem zufälligen Passwort ein. In PowerShell im Projektordner `$env:PORT=18081` und `docker compose -p spulenheld-e2e up -d --build --wait` ausführen. In frontend `npx playwright install chromium` und `npx playwright test` starten. Danach nur diese Testinstanz mit `docker compose -p spulenheld-e2e down -v` im Projektordner entfernen und PORT zurücksetzen.

## Bambu Lab und AMS

Unter **Drucker → Drucker hinzufügen** richtet ein Admin die Verbindung ein. Ohne Drucker bleibt der Bestand nutzbar.

1. Ab den 2025 eingeführten Firmwareänderungen empfiehlt sich für den direkten MQTT-Zugriff der LAN-Only-Modus mit aktiviertem Developer Mode, sofern das Modell ihn anbietet. Am Drucker unter Einstellungen → Netzwerk den LAN-Modus aktivieren und den Developer Mode einschalten. Die Bambu-Cloud ist im LAN-Modus getrennt. Der Developer Mode öffnet lokale Dienste. Nur im vertrauenswürdigen Netz einsetzen. Siehe [Bambu Lab zur Drittanbieterintegration](https://blog.bambulab.com/updates-and-third-party-integration-with-bambu-connect/).
2. Im Netzwerk- oder WLAN-Menü IP und LAN-Zugangscode ablesen. Die Seriennummer steht unter Gerät → Informationen oder auf dem Typenschild. Menünamen variieren nach Firmware. Modell, Extruderzahl und Daten eintragen. Der Server muss den Drucker auf TCP 8883 erreichen können.
3. Das erste TLS-Zertifikat wird beim Erstkontakt gespeichert. Adresse vorher kontrollieren. Bei einem Wechsel den neuen Abdruck unabhängig prüfen und erst dann im Bearbeitungsformular die Bindung mit erneuter Codeeingabe zurücksetzen. Das Abschalten der Prüfung ist unsicher. Der Server liest Berichte und sendet ausschließlich pushall beim Verbinden und alle fünf Minuten. Bei Verbindungsverlust versucht er es mit steigenden Abständen erneut.
4. Eine bekannte RFID-Spule wandert automatisch aus dem Lager in den Platz. Eine neue RFID-Spule lässt sich durch Klick auf den Platz anlegen. Gewichtsschätzungen aus remain sind optional. Material, Farbe und Gewicht prüfen. Fehlen Angaben, gelten 1.000 g, 1,75 mm, 1,24 g/cm³ und bei einer neuen Bambu-Marke 250 g Tara als Startwerte.
5. Für Fremdspulen den Platz und anschließend eine Spule auswählen. Vorschläge nutzen Material und Farbabstand. Entnommene Spulen unter **Zuletzt entnommen** wieder einem Lagerort zuordnen. Offline werden die letzten bekannten Werte angezeigt.

### Netz und Schlüssel

Die optionale SSDP-Suche auf UDP 2021 ist im Standard-Bridge-Netz deaktiviert. Für unterstützte Linux-Hosts in Compose beim Dienst spulenheld den Abschnitt ports entfernen, network_mode auf host setzen und DISCOVERY=1 in .env setzen. Im Host-Modus lauscht die Anwendung direkt auf 8080, PORT und BIND_ADDRESS gelten dann nicht. Firewall und Portbelegung vorher prüfen. Die manuelle IP-Eingabe benötigt keine Discovery.

Für den Betrieb SECRET_KEY in .env auf einen dauerhaft gespeicherten zufälligen Wert mit mindestens 32 Zeichen setzen. Ohne Vorgabe erzeugt das Image beim Start /data/.secret. Bei einer Sicherung den verwendeten Schlüssel separat und geschützt aufbewahren. Ohne ihn sind gespeicherte Zugangscodes nach der Wiederherstellung unlesbar. Der Reverse-Proxy muss WebSocket-Upgrades für /api/v1/live und /d/ (Klipper- und OctoPrint-Drucker) sowie den ursprünglichen Host weiterleiten.

### Demo

Auf einer frischen getrennten Installation startet `docker compose --profile demo up --build` die App, Mosquitto mit TLS und einen P1S-Simulator. Für eine vorhandene Installation die [Anleitung mit getrenntem Volume und CLI](simulator/README.md) verwenden.

## Druckaufträge und Verbrauch

Spulenheld erfasst jeden Druck verbundener Drucker. Nach dem Druckende liest es das vom Slicer berechnete Filamentgewicht aus der Druckdatei auf dem Drucker und zieht es von den genutzten Spulen ab. Abgebrochene Drucke werden anteilig nach Fortschritt gebucht. Der Zugriff erfolgt nur lesend per FTPS auf TCP 990 mit Zugangscode und dem beim ersten MQTT-Kontakt gespeicherten Zertifikat. Der Server muss den Drucker daher auch auf Port 990 erreichen. Ohne lesbare Daten markiert Spulenheld den Druck mit **Bitte prüfen**. Jede Buchung lässt sich unter **Drucker → Druckaufträge** korrigieren. Pro Drucker kann das Lesen der Druckdateien abgeschaltet werden.

## Benachrichtigungen

Admins legen unter **Daten & Sicherung → Benachrichtigungen** Kanäle für ntfy, Webhooks und E-Mail an. Neue Warnungen werden einmal gesendet, standardmäßig alle 60 Sekunden geprüft (NOTIFY_SECONDS, 0 schaltet ab). NOTIFY_LANGUAGE=en schreibt englische Nachrichten. Für E-Mail in .env SMTP_HOST, SMTP_FROM und bei Bedarf SMTP_USER und SMTP_PASSWORD setzen. SMTP_SECURITY ist starttls (Standard, Port 587), ssl (Port 465) oder none. Webhook- und ntfy-Adressen ruft der Server selbst auf. Nur vertrauenswürdige Ziele eintragen, Weiterleitungen werden nicht verfolgt. Tokens werden mit dem SECRET_KEY verschlüsselt gespeichert.

## Zeitzone

TZ (Standard Europe/Berlin) legt fest, welchem Kalendertag Druckkosten zugeordnet werden, etwa für die Home-Assistant-Sensoren. Die Kostenseite im Browser nutzt die Zeitzone des Browsers.

## Home Assistant

Mit HA_MQTT_HOST veröffentlicht Spulenheld Bestandswerte, die Druckkosten von heute und der letzten 30 Tage und je Spule das Restgewicht per MQTT mit Home-Assistant-Discovery. HA_MQTT_PORT (Standard 1883, mit HA_MQTT_TLS=1 8883), HA_MQTT_USER und HA_MQTT_PASSWORD passend zum Broker setzen, etwa dem Mosquitto-Add-on. HA_MQTT_TLS=1 prüft das Zertifikat gegen die System-CAs. HA_DISCOVERY_PREFIX ist standardmäßig homeassistant, HA_TOPIC spulenheld. Alle Nachrichten sind retained, der Status unter spulenheld/status zeigt online oder offline.

## Android-App

Im Web unter **Daten & Sicherung → App verbinden** einen Kopplungscode erstellen und in der App scannen. Der Code gilt 120 Sekunden und nur einmal. Die Serveradresse muss vom Telefon erreichbar sein, also nicht localhost und nicht mit BIND_ADDRESS=127.0.0.1. Für mehrere Geräte PUBLIC_URL auf die Adresse im LAN oder die HTTPS-Adresse setzen. Die App speichert den Bestand zum Offline-Lesen und überträgt Spulenänderungen bei der nächsten Verbindung. Abmelden im Web widerruft keine App-Tokens. Dafür DELETE /api/v1/tokens verwenden. Installation, Build und Tests stehen in [android/README.md](android/README.md). GitHub Actions baut die APK als Artefakt.
