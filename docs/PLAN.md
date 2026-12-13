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
