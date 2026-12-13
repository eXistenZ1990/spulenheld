# Spulenheld

Selbst gehostete Verwaltung für 3D-Druckfilament. Spulenheld verwaltet Marken, Filamente, Lagerorte und Spulen. Bambu-Lab-Drucker lassen sich optional im lokalen Netzwerk anbinden. Die Weboberfläche ist als PWA installierbar. Eine native [Android-App](android/README.md) scannt QR-Codes und NFC-Tags und arbeitet offline.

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

## Übersicht und Nachkauf

Auf der Startseite zählen alle Spulen mit positivem Restgewicht außer leeren und archivierten Spulen. Für den Restwert wird der Preis je Spule anteilig zum Restgewicht gerechnet. Fehlt der Kaufpreis, gilt der Filamentpreis. Spulen ohne Preis tragen zum Gewicht bei und werden beim Wert gesondert ausgewiesen.

Unter **Filamente → Bearbeiten → Weitere Angaben** lassen sich Mindestbestand in Spulen und ein Shop-Link festlegen. Die Einkaufsliste zeigt pro Filament die Differenz zwischen Mindestbestand und verfügbarem Bestand. Null deaktiviert den Mindestbestand. Die Spulendetails enthalten den Gewichtsverlauf mit Datum, Ereignis und Gramm.

In **Übersicht → Warnschwellen** können Admins die Standardwerte ändern. Eine Warnung erscheint unter 100 g, bei einer Feuchtestufe ab 4 von 5 an verbundenen AMS-Einheiten oder nach mehr als 30 Tagen seit Öffnung bzw. letzter Trocknung. Die Feuchtestufe ist keine Prozentangabe. Null Tage schaltet den Trocknungshinweis ab. Warnungen erscheinen in der Weboberfläche.

## QR-Etiketten und Offline-Modus

- Unter **Daten & Sicherung → QR-Etiketten** oder in den Spulen- und Lagerortdetails die Einträge, Breite, Höhe und Anzahl auswählen. Bis zu 500 Etiketten pro PDF. Ohne A4 hat jede Seite Etikettengröße. A4 nutzt ein zentriertes Raster mit Schnittlinien. Beim Drucken 100 Prozent wählen.
- QR-Codes enthalten die Adresse des aufrufenden Browsers mit /s/ID oder /l/ID. Für mehrere Geräte in .env PUBLIC_URL auf die erreichbare HTTPS-Adresse ohne Pfad setzen. localhost verweist auf das jeweils scannende Gerät. Die lokale Installation mit BIND_ADDRESS=127.0.0.1 ist nur am eigenen Rechner erreichbar.
- Über das Scan-Symbol im Kopfbereich die Kamera freigeben oder ein Bild auswählen. Spulenheld öffnet erkannte IDs auf der eigenen Installation. Externe Links aus QR-Codes werden nicht aufgerufen.
- Für Kamera und Installation HTTPS oder localhost verwenden. Im Browser die Funktion zum Installieren der Web-App wählen. Unter **Daten & Sicherung → Offline lesen** die Speicherung auf einem persönlichen Gerät aktivieren. Dann die gewünschten Seiten einmal online laden. Offline sind zwischengespeicherte Bestandsdaten lesbar. Änderungen, PDF-Erzeugung, Import und Sicherungen benötigen den Server.
- Die Browserkopie enthält Bestandsangaben und ggf. Druckerdaten ohne Zugangscodes. Sie ist lokal ohne erneute Anmeldung lesbar. Abmelden oder Deaktivieren löscht die Kopie in diesem Browser. Serverseitiger Sitzungsablauf kann ein vom Netz getrenntes Gerät nicht erreichen.

## Datenaustausch

Unter **Daten & Sicherung** CSV oder JSON exportieren. Der Bestandsexport enthält Marken, Filamente, Lagerorte und Spulen. Konten, Drucker, Slot-Zuordnungen und Historie sind Teil der Sicherung. CSV verwendet UTF-8, Kommas und die Spalte kind für die Datensatzart. Eine exportierte Datei dient als Vorlage.

Für Spoolman die JSON-Liste aus GET /api/v1/spool inklusive der verschachtelten Filament- und Herstellerdaten speichern und **Spoolman JSON** auswählen. Siehe [Spoolman-API](https://github.com/Donkie/Spoolman/blob/master/spoolman/api/v1/spool.py). Fehlt ein Restgewicht, wird es aus Anfangsgewicht und Verbrauch berechnet. Fehlende Angaben wie Farbe und Dichte prüfen.

**Datei prüfen** testet den Import ohne Übernahme. **Import übernehmen** fügt die Daten in einer Transaktion hinzu. Der Import vergibt neue IDs und verknüpft bestehende gleichnamige Marken. Wiederholte Importe können weitere Spulen erzeugen. Doppelte RFID- oder NFC-Kennungen führen zum Abbruch. Maximale Dateigröße 10 MB. Vor einem größeren Import eine Sicherung anlegen.

## Verschlüsselte Sicherungen

Admins können unter **Daten & Sicherung** eine Sicherung erstellen, herunterladen und eine .shb-Datei zur Wiederherstellung auswählen. Automatische Sicherungen liegen im Volume unter /data/backups. Nach Einrichtung eines Kontos wird beim nächsten Prüflauf gesichert, danach standardmäßig alle 24 Stunden. Eine manuelle Sicherung startet das Intervall neu. Die Prüfung erfolgt etwa alle fünf Minuten. Bei automatischer Rotation bleiben die neuesten 14 Dateien erhalten. BACKUP_HOURS=0 schaltet den Zeitplan aus. BACKUP_KEEP legt die Anzahl fest, mindestens zwei.

Die Sicherung enthält die Anwendungsdaten der SQLite- oder PostgreSQL-Datenbank sowie lokale Dateien aus /data/uploads. Extern verlinkte Bilder werden nicht heruntergeladen. Die .shb-Datei und den ursprünglichen SECRET_KEY getrennt außerhalb des Servers aufbewahren. Bei automatisch erzeugtem Schlüssel die Datei /data/.secret separat sichern. Ohne den passenden Schlüssel können die Daten nicht entschlüsselt werden.

Für einen Umzug die gleiche Spulenheld-Version mit demselben Schlüssel starten und ein temporäres Admin-Konto einrichten. Die Datei hochladen und den Austausch bestätigen. Spulenheld legt zuvor eine weitere Sicherung an. Nach der Wiederherstellung mit den Kontodaten aus der Sicherung erneut anmelden. Sitzungen und API-Tokens werden verworfen. Während der Wiederherstellung keine parallelen Änderungen vornehmen.

## Betrieb

SQLite liegt in /data/spulenheld.db im Docker-Volume. Vor einem Update den Dienst mit `docker compose stop` anhalten, die Datei mit `docker compose cp spulenheld:/data/spulenheld.db ./backup.db` unter einem freien Dateinamen sichern und außerhalb des Projekts aufbewahren. Anschließend den neuen Code bereitstellen und den Installationsbefehl wiederholen. Alembic migriert beim Start. Zum Wiederherstellen bei gestopptem Container die gesicherte Datei in Gegenrichtung kopieren. `docker compose down -v` löscht den Bestand.

Alternativ DATABASE_URL in .env auf eine erreichbare PostgreSQL-Datenbank setzen, etwa `postgresql+psycopg://user:password@db:5432/spulenheld`. Der Wechsel kopiert keine Daten. PostgreSQL separat sichern. Weitere Variablen stehen in .env.example.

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

Für den Betrieb SECRET_KEY in .env auf einen dauerhaft gespeicherten zufälligen Wert mit mindestens 32 Zeichen setzen. Ohne Vorgabe erzeugt das Image beim Start /data/.secret. Bei einer Sicherung den verwendeten Schlüssel separat und geschützt aufbewahren. Ohne ihn sind gespeicherte Zugangscodes nach der Wiederherstellung unlesbar. Der Reverse-Proxy muss WebSocket-Upgrades für /api/v1/live und den ursprünglichen Host weiterleiten.

### Demo

Auf einer frischen getrennten Installation startet `docker compose --profile demo up --build` die App, Mosquitto mit TLS und einen P1S-Simulator. Für eine vorhandene Installation die [Anleitung mit getrenntem Volume und CLI](simulator/README.md) verwenden.

## Android-App

Im Web unter **Daten & Sicherung → App verbinden** einen Kopplungscode erstellen und in der App scannen. Der Code gilt 120 Sekunden und nur einmal. Die Serveradresse muss vom Telefon erreichbar sein, also nicht localhost und nicht mit BIND_ADDRESS=127.0.0.1. Für mehrere Geräte PUBLIC_URL auf die Adresse im LAN oder die HTTPS-Adresse setzen. Die App speichert den Bestand zum Offline-Lesen und überträgt Spulenänderungen bei der nächsten Verbindung. Abmelden im Web widerruft keine App-Tokens. Dafür DELETE /api/v1/tokens verwenden. Installation, Build und Tests stehen in [android/README.md](android/README.md). GitHub Actions baut die APK als Artefakt.
