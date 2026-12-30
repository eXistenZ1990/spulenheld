# Spulenheld auf Unraid einrichten

Diese Anleitung führt von der Installation bis zur eigenen Domain mit HTTPS. Unraid lädt das fertige Image, auf dem Server wird nichts gebaut. Ein GitHub-Konto oder Token ist nicht nötig.

**Inhalt**

1. [Voraussetzungen](#1-voraussetzungen)
2. [Datenordner anlegen](#2-datenordner-anlegen)
3. [Netzwerk wählen](#3-netzwerk-wählen)
4. [Stack anlegen](#4-stack-anlegen)
5. [Einstellungen eintragen](#5-einstellungen-eintragen)
6. [Starten](#6-starten)
7. [Admin-Konto erstellen](#7-admin-konto-erstellen)
8. [Reverse Proxy einrichten](#8-reverse-proxy-einrichten)
9. [Aktualisieren](#9-aktualisieren)
10. [Sichern](#10-sichern)
11. [Bestehende Daten umziehen](#11-bestehende-daten-umziehen)
12. [Zu einer älteren Version zurückkehren](#12-zu-einer-älteren-version-zurückkehren)
13. [Fehler beheben](#13-fehler-beheben)
14. [Ohne Git installieren](#14-ohne-git-installieren)

Die Beispiele verwenden diese Werte. Ersetze sie durch deine eigenen:

| Beispiel | Bedeutung |
|---|---|
| `192.168.1.10` | Adresse des Unraid-Servers |
| `192.168.1.50` | eigene Adresse für Spulenheld |
| `spulenheld.example.org` | deine Domain |

## 1. Voraussetzungen

- Unraid mit gestartetem Array und eingeschaltetem Docker (**Settings → Docker → Enable Docker: Yes**).
- Das Plugin **Compose Manager Plus** aus dem Reiter **Apps**. Es erscheint danach unten auf der Seite **Docker** im Bereich **Compose**. Fehlt der Bereich, die Seite neu laden.
- Für den Zugriff über eine Domain ein Reverse Proxy, zum Beispiel Nginx Proxy Manager.

Die Namen der Schaltflächen können je nach Version des Plugins leicht abweichen.

## 2. Datenordner anlegen

Das Terminal über das Symbol **>_** oben rechts öffnen und eingeben:

```sh
mkdir -p /mnt/user/appdata/spulenheld/data
chown -R 10001 /mnt/user/appdata/spulenheld/data
df -h /mnt/user/appdata
```

Spulenheld läuft als Benutzer 10001 und kann ohne den zweiten Befehl nicht in den Ordner schreiben.

> **Achtung:** Steht in der Ausgabe von `df` in der ersten Spalte `rootfs`, liegt der Ordner nur im Arbeitsspeicher und ist nach einem Neustart leer. Das passiert zum Beispiel mit `/mnt/cache`, wenn es keinen Pool mit diesem Namen gibt.

## 3. Netzwerk wählen

Schau auf der Seite **Docker** in der Spalte **Network** nach, in welchem Netz dein Reverse Proxy läuft.

| Reverse Proxy | Variante für Spulenheld | Adresse von Spulenheld |
|---|---|---|
| im Netz `br0` mit eigener IP | **B: eigene IP** | `192.168.1.50:8080` |
| in einem anderen Netz oder auf einem anderen Gerät | **A: Adresse des Servers** | `192.168.1.10:8081` |
| keiner, nur Heimnetz | **A: Adresse des Servers** | `192.168.1.10:8081` |

Unraid sperrt standardmäßig Verbindungen von Containern im Netz `br0` zur Adresse des Servers. Läuft nur der Reverse Proxy in `br0`, meldet er deshalb **502 Bad Gateway**.

Für Variante B eine freie Adresse wählen, die der Router nicht automatisch vergibt (außerhalb des DHCP-Bereichs). So lässt sich prüfen, ob sie belegt ist:

```sh
ping -c 2 192.168.1.50
```

Kommt keine Antwort, ist die Adresse wahrscheinlich frei. Manche Geräte antworten nicht auf ping, deshalb auch in der Geräteliste des Routers nachsehen.

## 4. Stack anlegen

Auf der Seite **Docker** im Bereich **Compose** auf **Add New Stack** klicken, als Quelle **Git repository** wählen und eintragen:

| Feld | Wert |
|---|---|
| Name | `spulenheld` |
| Adresse | `https://github.com/eXistenZ1990/spulenheld.git` |
| Branch | `master` |
| Compose-Datei | `deploy/unraid/docker-compose.yml` |

Nicht die `docker-compose.yml` im Hauptordner angeben. Sie baut das Image selbst.

Den Stack jetzt noch nicht starten.

## 5. Einstellungen eintragen

Im Bereich **Compose** auf das Symbol des Stacks klicken, **Edit Stack** und dann den Reiter **Env** öffnen.

**Variante A: Adresse des Servers**

```sh
PORT=8081
PUBLIC_URL=https://spulenheld.example.org
COOKIE_SECURE=1
DATA_PATH=/mnt/user/appdata/spulenheld/data
IMAGE_TAG=latest
SECRET_KEY=
```

**Variante B: eigene IP**

```sh
PORT=8081
PUBLIC_URL=https://spulenheld.example.org
COOKIE_SECURE=1
DATA_PATH=/mnt/user/appdata/spulenheld/data
IMAGE_TAG=latest
SECRET_KEY=
NETWORK=br0
NETWORK_EXTERNAL=true
IP_ADDRESS=192.168.1.50
```

Alle Zeilen müssen vorhanden sein, auch wenn der Wert leer ist. Sonst verweigert das Plugin den Start.

| Einstellung | Bedeutung |
|---|---|
| `PORT` | Port auf der Adresse des Servers. Bei Variante B ohne Wirkung, dort gilt immer 8080. |
| `PUBLIC_URL` | Adresse im Browser, ohne Pfad. Sie steht auch in den QR-Codes der Etiketten. |
| `COOKIE_SECURE` | `1` bei HTTPS. Die Anmeldung bleibt dann nur über HTTPS bestehen. |
| `DATA_PATH` | Datenordner aus Schritt 2. |
| `IMAGE_TAG` | `latest` oder eine feste Version wie `sha-` mit den ersten sieben Zeichen des Commits. |
| `SECRET_KEY` | Leer lassen. Spulenheld erzeugt den Schlüssel selbst und speichert ihn als `.secret` im Datenordner. |

**Nur im Heimnetz ohne HTTPS:** `COOKIE_SECURE=0` setzen und bei `PUBLIC_URL` die Adresse von Spulenheld eintragen, zum Beispiel `http://192.168.1.10:8081`.

E-Mail (`SMTP_…`), Home Assistant (`HA_…`) und weitere Einstellungen lassen sich hier ebenfalls eintragen. Die möglichen Namen stehen in der [Compose-Datei](../deploy/unraid/docker-compose.yml) unter `environment`.

## 6. Starten

1. Auf das Symbol des Stacks klicken und **Pull and Redeploy** wählen, nicht den normalen Start.
2. Warten, bis das Fenster mit der Ausgabe fertig ist. Das Image wird beim ersten Mal heruntergeladen.
3. Nach etwa einer Minute steht beim Container unter **Health** der Wert **healthy**.
4. **Autostart** einschalten, damit Spulenheld nach einem Neustart des Servers wieder läuft.

Die automatische Bereitstellung (**Automatic deploys**) auf **Off** lassen. Änderungen am Repository erscheinen früher als das passende Image.

## 7. Admin-Konto erstellen

> **Zuerst das Konto, dann die Domain.** Wer die Ersteinrichtung als Erster abschließt, erhält Admin-Rechte. Erstelle das Konto deshalb, bevor Spulenheld aus dem Internet erreichbar ist.

1. Im Heimnetz die Adresse aus Schritt 3 öffnen, zum Beispiel `http://192.168.1.50:8080`.
2. Benutzername und ein Passwort mit mindestens zehn Zeichen eingeben und auf **Admin-Konto erstellen** klicken.
3. Mit `COOKIE_SECURE=1` erscheint danach wieder die Anmeldung. Das ist richtig: Das Konto besteht, angemeldet bleibst du aber erst über HTTPS.

## 8. Reverse Proxy einrichten

### Nginx Proxy Manager

Unter **Hosts → Proxy Hosts → Add Proxy Host**:

| Feld | Variante A | Variante B |
|---|---|---|
| Domain Names | `spulenheld.example.org` | `spulenheld.example.org` |
| Scheme | `http` | `http` |
| Forward Hostname / IP | `192.168.1.10` | `192.168.1.50` |
| Forward Port | `8081` | `8080` |
| Websockets Support | an | an |

Im Reiter **SSL** ein Zertifikat wählen und **Force SSL** einschalten. Das Scheme bleibt trotzdem `http`, denn es beschreibt nur die Verbindung zwischen Proxy und Spulenheld.

### Nginx ohne Oberfläche

```nginx
location / {
    proxy_pass http://192.168.1.50:8080;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    client_max_body_size 200m;
}
```

`Host` und die beiden Zeilen für WebSockets sind nötig, damit der Druckerstatus live aktualisiert wird. Die letzte Zeile erlaubt das Hochladen größerer Sicherungen.

### Prüfen

`https://spulenheld.example.org` öffnen und anmelden. Danach unter **Daten & Sicherung → App verbinden** bei Bedarf die Android-App koppeln.

## 9. Aktualisieren

1. In Spulenheld unter **Daten & Sicherung** auf **Jetzt sichern** klicken und die Sicherung herunterladen.
2. Die laufende Version notieren, falls du später zurück möchtest:

   ```sh
   C=$(docker ps -q --filter name=spulenheld | head -1)
   docker inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' $C | cut -c1-7
   ```

   Aus der Ausgabe `1a2b3c4` wird `IMAGE_TAG=sha-1a2b3c4`.

3. Im Bereich **Compose** auf das Symbol des Stacks klicken und **Pull and Redeploy** wählen.
4. Warten, bis der Container wieder **healthy** ist.

Die Daten bleiben erhalten. Die Datenbank passt Spulenheld beim Start selbst an.

## 10. Sichern

Zwei Dinge gehören in dein Backup:

- **Die Sicherungen** (`.shb`) aus dem Ordner `/mnt/user/appdata/spulenheld/data/backups`. Spulenheld legt sie täglich selbst an.
- **Der Schlüssel**, getrennt von den Sicherungen aufbewahrt. Ohne den Schlüssel, der beim Erstellen galt, lässt sich eine `.shb`-Datei nicht wiederherstellen.

Den ganzen Datenordner nur bei angehaltenem Stack kopieren. Im laufenden Betrieb kann die Datenbank in der Kopie unvollständig sein, die `.shb`-Dateien sind davon nicht betroffen.

So wird der Schlüssel angezeigt:

```sh
cat /mnt/user/appdata/spulenheld/data/.secret
```

Steht im Reiter **Env** bei `SECRET_KEY` ein Wert, ist dieser Wert der Schlüssel, und `.secret` gilt nicht.

Bewahre den Schlüssel wie ein Passwort auf, zum Beispiel in einem Passwortmanager.

## 11. Bestehende Daten umziehen

Läuft Spulenheld schon auf einem anderen Rechner, lassen sich alle Daten samt Konten übernehmen. Der Inhalt des neuen Datenordners wird dabei ersetzt. Die Schritte gelten für SQLite, die Voreinstellung. Bei PostgreSQL liegt die Datenbank nicht im Datenordner. Dann zusätzlich `DATABASE_URL` übernehmen, die Datenbank muss von Unraid aus erreichbar sein.

1. Auf dem alten Rechner im Projektordner anhalten und exportieren:

   ```sh
   docker compose stop
   docker compose cp spulenheld:/data/. ./spulenheld-data
   ```

2. Den Stack auf Unraid anhalten.
3. Einen vorhandenen Datenordner beiseitelegen und einen leeren anlegen:

   ```sh
   cd /mnt/user/appdata/spulenheld
   mv data data-alt
   mkdir data
   chown nobody:users data
   ```

4. Den Inhalt von `spulenheld-data` einschließlich der versteckten Datei `.secret` nach `/mnt/user/appdata/spulenheld/data` kopieren, zum Beispiel über eine Netzwerkfreigabe.
5. Die Rechte setzen:

   ```sh
   chown -R 10001 /mnt/user/appdata/spulenheld/data
   ```

6. Eigene Werte aus der alten `.env` in den Reiter **Env** übernehmen, vor allem `SECRET_KEY`, `SMTP_…` und `HA_…`. `BIND_ADDRESS=127.0.0.1` nicht übernehmen.
7. **Pull and Redeploy** wählen und prüfen, ob alles da ist.
8. Danach `spulenheld-data` und `data-alt` löschen. Beide enthalten Daten und Schlüssel.

## 12. Zu einer älteren Version zurückkehren

Eine ältere Version startet nicht mit einer Datenbank, die eine neuere bereits angepasst hat. Nötig ist deshalb eine Sicherung von vor dem Update.

1. Den Zugang aus dem Internet sperren, zum Beispiel den Eintrag im Reverse Proxy ausschalten. Spulenheld ist gleich vorübergehend leer und nimmt ein neues Admin-Konto an.
2. Den Stack anhalten.
3. Den Datenordner beiseitelegen und nur den Schlüssel übernehmen:

   ```sh
   cd /mnt/user/appdata/spulenheld
   mv data data-neu
   mkdir data
   cp data-neu/.secret data/
   chown -R 10001 data
   ```

   Meldet `cp`, dass `.secret` fehlt, steht der Schlüssel im Reiter **Env** bei `SECRET_KEY`. Diesen Wert unverändert lassen.

4. Im Reiter **Env** `IMAGE_TAG` auf die alte Version setzen, zum Beispiel `IMAGE_TAG=sha-1a2b3c4`, und für die Wiederherstellung über die lokale Adresse `COOKIE_SECURE=0`. Die vorhandenen Versionen stehen auf der [Paketseite](https://github.com/eXistenZ1990/spulenheld/pkgs/container/spulenheld).
5. **Pull and Redeploy** wählen.
6. Über die lokale Adresse ein vorläufiges Admin-Konto erstellen und unter **Daten & Sicherung → Sicherung wiederherstellen** die `.shb`-Datei von vor dem Update einspielen. Automatische Sicherungen liegen in `data-neu/backups`. Danach gibt es das vorläufige Konto nicht mehr. Melde dich mit deinem Konto aus der Sicherung an.
7. `COOKIE_SECURE=1` wieder setzen, **Pull and Redeploy** wählen und den Zugang aus dem Internet wieder öffnen.

## 13. Fehler beheben

### „The stack was not deployed: … keys missing from the stack's .env“

Im Reiter **Env** fehlen Zeilen. Alle Zeilen aus [Schritt 5](#5-einstellungen-eintragen) eintragen, auch `SECRET_KEY=` ohne Wert. Danach erneut **Pull and Redeploy** wählen.

### Der Container ist „unhealthy“ oder startet ständig neu

Meist fehlen die Rechte am Datenordner. Zuerst das Protokoll ansehen:

```sh
C=$(docker ps -aq --filter name=spulenheld | head -1)
docker logs --tail 30 $C
```

Steht dort `unable to open database file`, `readonly database` oder `Permission denied`:

```sh
chown -R 10001 /mnt/user/appdata/spulenheld/data
docker restart $C
```

Meldet Docker `requires at least 1 argument` oder `requires exactly 1 argument`, gibt es noch keinen Container. Dann zuerst **Pull and Redeploy** wählen.

### 502 Bad Gateway

Der Reverse Proxy läuft, erreicht Spulenheld aber nicht.

1. Scheme, Adresse und Port mit [Schritt 8](#8-reverse-proxy-einrichten) vergleichen. Variante A nutzt Port 8081, Variante B Port 8080.
2. Die Verbindung aus dem Container des Proxys testen. Den Namen des Containers, die Adresse und den Port anpassen:

   ```sh
   docker exec Nginx-Proxy-Manager-Official curl -sS -m 5 -w ' %{http_code}\n' http://192.168.1.50:8080/api/health
   ```

   - Endet die Ausgabe mit `200`, liegt der Fehler im Eintrag des Proxys.
   - Bei `Failed to connect` läuft der Proxy vermutlich in `br0` und Spulenheld nicht. Auf Variante B wechseln.

### Die Anmeldung hält nicht

`COOKIE_SECURE=1` verlangt HTTPS. Entweder die Adresse mit `https://` verwenden oder ohne HTTPS `COOKIE_SECURE=0` setzen und erneut **Pull and Redeploy** wählen.

### 403 Forbidden

Meist weist der Reverse Proxy oder ein vorgeschalteter Dienst wie Cloudflare den Zugriff ab. Die Zugriffsliste des Proxys prüfen.

### Nach einem Neustart des Servers läuft Spulenheld nicht

Prüfen, ob **Autostart** eingeschaltet ist. Bei Variante B kann das Netz `br0` beim Start noch fehlen. Dann den Stack von Hand starten.

### Nach einem Neustart des Servers sind alle Daten weg

`DATA_PATH` zeigt auf einen Ordner im Arbeitsspeicher. Siehe den Hinweis in [Schritt 2](#2-datenordner-anlegen).

## 14. Ohne Git installieren

Wer auf die Verwaltung über das Repository verzichtet:

1. Den Datenordner wie in [Schritt 2](#2-datenordner-anlegen) anlegen.
2. Die [Compose-Datei](../deploy/unraid/docker-compose.yml) als `docker-compose.yml` nach `/mnt/user/appdata/spulenheld` legen.
3. Daneben eine Datei `.env` mit den Zeilen aus [Schritt 5](#5-einstellungen-eintragen) anlegen.
4. Im Terminal starten:

   ```sh
   cd /mnt/user/appdata/spulenheld
   docker compose up -d --wait
   ```

Aktualisieren, nach einer Sicherung wie in [Schritt 9](#9-aktualisieren):

```sh
cd /mnt/user/appdata/spulenheld
docker compose pull
docker compose up -d --wait
```
