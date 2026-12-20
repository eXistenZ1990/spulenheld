# Spulenheld für Android

Native App (Kotlin, Jetpack Compose, Material 3 mit eigenem Hell- und Dunkeldesign) für Android 8.0 (API 26) und neuer.

## Funktionen

- Kopplung per QR-Code aus **Daten & Sicherung → App verbinden** im Web oder Anmeldung mit Benutzername und Passwort. Mehrere Serverprofile, das API-Token liegt mit einem Android-Keystore-Schlüssel verschlüsselt in Room.
- Spulenliste mit Suche, Materialfiltern, farbigen Spulenkarten, Details, Anlegen, Bearbeiten und Wiegen (Bruttogewicht minus Leergewicht).
- QR-Scan per Kamera: Lagerort und Spule scannen, dann **Hierhin verschieben**. Ein Spulen-QR allein öffnet die Details. Etiketten anderer Server werden abgelehnt. Kennt der Cache eine Spule oder einen Lagerort vom eigenen Server noch nicht, lädt die App den Bestand einmal neu und sucht erneut. Nach einem Hinweis bleibt die Kamera aktiv.
- NFC: eigene NTAG-Tags mit dem Spulenlink beschreiben und lesen. Bambu-RFID-Spulen werden nicht überschrieben, aber über die Chip-UID erkannt, sobald das AMS sie einmal gemeldet hat.
- Etikett scannen: beim Anlegen einer Spule das Filament über den Hersteller-Barcode (EAN/UPC) oder per Texterkennung auf dem Gerät vorschlagen lassen. Unbekannte Barcodes merkt sich der Server nach der Auswahl.
- Live-AMS-Ansicht mit Druckerbildern aus dem Serverkatalog, aktiven Plätzen, Füllständen und Klimadaten per WebSocket, Fremdspulen einem Platz zuordnen, neue RFID-Spulen anlegen. Bei Prusa-Druckern eine Spule einlegen oder entnehmen; von Hand zugeordnete Spulen lassen sich entnehmen.
- Offline-Cache. Änderungen an Spulen landen in einer Warteschlange und werden bei Verbindung in Reihenfolge übertragen. Jede Änderung trägt eine Operations-ID. Wiederholungen nach Abbrüchen legen daher keine Duplikate an. Konflikte: Die letzte Änderung gewinnt, das Ereignis-Log des Servers hält jede Änderung mit Quelle `mobile` fest.
- Warnungen als lokale Benachrichtigung, geprüft beim Öffnen und alle 15 Minuten per WorkManager. Kein Google-Push-Dienst nötig. Ein Tipp auf die Benachrichtigung wechselt in das passende Serverprofil.
- WebSocket und Abfrage laufen nur, solange die App sichtbar ist. Live-Meldungen lösen höchstens alle drei Sekunden einen Abgleich aus. Im Hintergrund übernimmt WorkManager.

Die App lädt die Modellbilder über das aktive Serverprofil. Bereits geladene Bilder bleiben im Arbeitsspeicher verfügbar, solange sie im Cache liegen. Bei fehlender Zuordnung oder nicht verfügbarem Bild erscheint die mitgelieferte Druckerillustration.

Slot-Zuordnungen brauchen eine Verbindung zum Server und werden nicht offline vorgemerkt.

## Verbinden

1. Im Web unter **Daten & Sicherung → App verbinden** die Adresse prüfen und **Kopplungscode erstellen** wählen. Der Code gilt 120 Sekunden und nur einmal.
2. In der App **QR-Code scannen** und **Verbinden** tippen.

Ab Android 17 benötigt die App für Server im Heimnetz die Berechtigung für das lokale Netzwerk. Bei einer Ablehnung lässt sich die Berechtigung später in den App-Einstellungen erteilen.

Die Adresse muss vom Telefon erreichbar sein. `localhost` verweist auf das Telefon selbst. HTTP ist unverschlüsselt und nur im vertrauenswürdigen Netz geeignet. Rollen: `reader` liest nur, `user` und `admin` dürfen ändern.

## Bauen

Für den Build empfehlen wir wie in der CI JDK 21. Das Android SDK mit Plattform 37 wird benötigt. `ANDROID_HOME` oder `local.properties` mit `sdk.dir` setzen.

```sh
./gradlew ktlintCheck lintDebug testDebugUnitTest assembleDebug assembleRelease
```

Die APKs liegen unter `app/build/outputs/apk/`. Ohne Signaturangaben entsteht `app-release-unsigned.apk`, die sich mit `apksigner` signieren lässt. Zum direkten Signieren vor dem Build setzen:

| Variable | Bedeutung |
| --- | --- |
| `SPULENHELD_KEYSTORE` | Pfad zur Keystore-Datei |
| `SPULENHELD_KEYSTORE_PASSWORD` | Keystore-Passwort |
| `SPULENHELD_KEY_ALIAS` | Schlüsselalias |
| `SPULENHELD_KEY_PASSWORD` | Schlüsselpasswort, sonst das Keystore-Passwort |

Keystores nie einchecken. In GitHub Actions dienen dafür die Secrets `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` und `ANDROID_KEY_PASSWORD`. Der Workflow lädt die APKs als Artefakt hoch und hängt sie bei Tags `v*` an das Release.

## Tests

- `./gradlew testDebugUnitTest`: Logik für Adressen, Etiketten, Gewichte, Datumsangaben, lokale IDs, Scan-Zustand, Slot-Aktionen und die Drosselung der Live-Meldungen.
- `./gradlew connectedDebugAndroidTest`: Repository (Warteschlange, Wiederholung, Token) und Compose-Tests für Kopplung und Scan-Flow gegen einen lokalen MockWebServer auf dem Gerät.

Instrumentierte Tests löschen alle Serverprofile der App auf dem Testgerät. Nur auf einem eigenen Emulator ausführen, z. B.:

```sh
emulator -avd Spulenheld_Test -no-window -no-audio -no-snapshot
```

Auf einem frischen Android-17-Emulator zuerst den Systemdialog für den lokalen Netzwerkzugriff prüfen. Der Test lehnt die Anfrage ab, wiederholt die Anmeldung und erlaubt den Zugriff. Ein MockWebServer auf dem Gerät beantwortet die Anfragen. Ist die Berechtigung schon erteilt, wird dieser Test übersprungen, da ein Entzug den Testprozess beenden würde.

```sh
./gradlew connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=de.spulenheld.NetworkPermissionTest
```

Für manuelle Tests gegen einen echten Server eine frische Compose-Instanz mit eigenem Projektnamen starten, etwa `docker compose -p spulenheld-m4-test up -d --build --wait` mit `PORT=18086`. Der Emulator erreicht den Host unter `http://10.0.2.2:18086`.
