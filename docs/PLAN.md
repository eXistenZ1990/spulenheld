# Spulenheld – Meilenstein 1

1. Architektur, Konventionen und Entscheidungen festhalten.
2. Relationales Schema migrieren. Ersteinrichtung, Sitzungen, Tokens und Rollen umsetzen.
3. CRUD für Marken, Filamente, Lagerorte und Spulen mit Gewichtsberechnung und Historie anbieten.
4. Zweisprachige responsive Weboberfläche mit Themen, Suche, Detailseiten und Formularen bauen.
5. Docker-Image, Compose und CI einrichten. Lint, Typprüfung, Tests, Browserabläufe und Persistenz prüfen.

Druckeranbindung, Dashboard, PWA und Android folgen in späteren Meilensteinen.

## Meilenstein 2

1. Datenbank erweitern und Teilmeldungen pro AMS und Slot zusammenführen.
2. MQTT mit TLS, Discovery und wiederholtem Verbindungsaufbau integrieren.
3. Druckerverwaltung, Live-Ansicht und Zuordnung implementieren.
4. Simulator, Tests und Dokumentation ergänzen. Migrationen und Docker prüfen.

## Meilenstein 3

1. Mindestbestände, Warnschwellen, Übersicht und Gewichtsverlauf ergänzen.
2. PDF-Etiketten, QR-Links und Kamera-Scan implementieren.
3. CSV, JSON, Spoolman und verschlüsselte Sicherungen mit Wiederherstellung testen.
4. App installierbar und zuletzt geladenen Bestand offline lesbar machen.
5. Tests in isolierten Compose-Projekten, Sicherung und Update der lokalen Installation.

## Meilenstein 4

1. Android-Build und isolierten Emulator einrichten.
2. Kurzlebige QR-Kopplung, Token-Anmeldung und wiederholbare Synchronisation mit Ereignis-Log implementieren.
3. Kotlin-Client, Room, Profile, Hintergrundarbeit, Compose, Kamera und NFC verbinden.
4. Debug- und Release-Build, Lint, Tests, APK-Artefakte, Dokumentation und Serverupdate prüfen.

Stand: Meilenstein 4 abgeschlossen. Unit- und instrumentierte Tests laufen auf dem isolierten Emulator Spulenheld_Test, die CI baut Debug- und Release-APK.

## Meilenstein 5

1. Druckaufträge aus gcode_state, Dateiname, Fortschritt und aktivem Slot erfassen. Nach Druckende das Filamentgewicht aus den 3MF-Metadaten per FTPS (Port 990, gepinntes Zertifikat, nur lesen, pro Drucker abschaltbar) den genutzten Spulen zuordnen und abziehen. Abgebrochene Drucke anteilig schätzen. Ohne Metadaten den Auftrag zur Prüfung markieren. Jede Buchung ist korrigierbar. Simulator um Druckablauf und FTPS-Server erweitern.
2. Benachrichtigungskanäle Webhook, ntfy und E-Mail mit Testversand. Neue Warnungen (fast leer, Trocknung, Mindestbestand, AMS-Feuchte, Druck prüfen) einmalig senden.
3. Optionale MQTT-Ausgabe mit Home-Assistant-Discovery für Bestandswerte und Spulen.
4. Accessibility mit axe in Playwright prüfen und beheben. API und Oberfläche mit großem Testbestand messen.
5. Benutzerhandbuch mit automatisch erzeugten Screenshots einer frischen Demo-Instanz.
6. Lint, Tests, Migration, Docker und Dokumentation prüfen.

Stand: Meilenstein 5 umgesetzt. Verbrauch pro Druck, Benachrichtigungen, Home-Assistant-Ausgabe, Accessibility- und Performance-Prüfung (docs/QUALITY.md) und Benutzerhandbuch (docs/HANDBUCH.md).
