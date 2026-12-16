# Spulenheld – Testdrucker

Im Projektordner in einer eigenen PowerShell starten. Ein eigener Compose-Projektname trennt Volumes und Netzwerk vom normalen Bestand. Bei externem PostgreSQL für die Demo ausdrücklich SQLite verwenden.

```powershell
$env:PORT=18082
$env:BIND_ADDRESS="127.0.0.1"
$env:DATABASE_URL="sqlite:////data/spulenheld.db"
docker compose -p spulenheld-demo --profile demo up -d --build
```

Warten, bis der Simulator läuft. Dann [Demo](http://127.0.0.1:18082) öffnen und ein Admin-Konto erstellen. Die Daten werden nur in einer frischen Datenbank ohne Benutzer, Marken und Drucker angelegt. Unter Drucker erscheint ein P1S mit vier Plätzen und einem externen Halter. Mosquitto läuft nur im Compose-Netz auf TLS-Port 8883. Der Testzugang ist öffentlich bekannt und ausschließlich für die Demo bestimmt.

- Platz 1 enthält eine bekannte RFID-Spule mit 62 Prozent Restmenge.
- Platz 2 enthält eine Fremdspule. Platz auswählen, dann S-0002 anklicken.
- Platz 3 und 4 sind frei.

```powershell
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py 2 empty
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py 3 rfid
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py 4 new
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py 2 foreign
docker compose -p spulenheld-demo --profile demo down
```

Einen Druck simulieren. Der Simulator legt eine Druckdatei mit dem angegebenen Gewicht auf seinem FTPS-Speicher an und meldet den Druck auf Platz 2:

```powershell
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py print 2 18.5
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py print progress 60
docker compose -p spulenheld-demo --profile demo exec simulator python /demo/demo.py print finish
```

Mit einem Gewicht über dem Rest der Spule, etwa `print 2 5000`, zeigt die Druckerkarte gleich nach dem Start „Filament reicht nicht“. Statt finish beendet fail den Druck als abgebrochen. Der Platz muss eine Spule enthalten. Der Simulator teilt sich das Netz mit dem Broker, daher antworten MQTT (8883) und FTPS (990) unter demselben Druckerhost.

Die Nummer reicht von 1 bis 4. Die Modi sind empty, foreign, rfid (bekannte Kennung) und new (zweite Kennung). Der Simulator sendet bei jeder Änderung sowie auf pushall. Wird der Simulatorcontainer neu erstellt, startet er wieder mit der ursprünglichen Belegung. Das Datenvolume bleibt erhalten. Für einen frischen Browser-Test ein neues Demo-Projekt verwenden.

Für den Playwright-Test vor der ersten Anmeldung im Ordner frontend TEST_URL auf http://127.0.0.1:18082 und DEMO_PROJECT auf den gleichen Compose-Projektnamen setzen. Anschließend `npx playwright test printers.spec.ts` ausführen. Der Test beansprucht das erste Konto mit einem zufälligen Passwort.

## Prusa-Drucker (PrusaLink)

Das Demo-Profil startet zusätzlich einen Prusa-Testdrucker unter `prusa:8080`. Im Assistenten **Modell selbst eingeben** wählen (oder ein Prusa-Modell aus dem Katalog), dann die Verbindungsart PrusaLink, Adresse `prusa:8080`, Benutzer `maker` und Passwort `demo-only`. Mit leerem Benutzer gilt der API-Key `demo-key`. Der Testzugang ist öffentlich bekannt und ausschließlich für die Demo bestimmt.

```powershell
docker compose -p spulenheld-demo --profile demo exec prusa python /demo/prusalink.py print 18.5
docker compose -p spulenheld-demo --profile demo exec prusa python /demo/prusalink.py progress 60
docker compose -p spulenheld-demo --profile demo exec prusa python /demo/prusalink.py finish
```

Statt finish beenden stop oder error den Druck als abgebrochen, vanish lässt ihn ohne Endmeldung verschwinden (Spulenheld legt ihn zur Prüfung vor) und idle setzt den Drucker zurück. Für den Playwright-Test ein frisches Demo-Projekt auf Port 18085 starten und im Ordner frontend TEST_URL auf http://127.0.0.1:18085, PRUSA_TEST auf 1 und PRUSA_PROJECT auf den Compose-Projektnamen setzen. Anschließend `npx playwright test prusa.spec.ts` ausführen.

