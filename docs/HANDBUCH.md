# Spulenheld – Benutzerhandbuch

Spulenheld verwaltet 3D-Druckfilament: Spulen, Restgewicht, Lagerort und den aktuellen Platz im Drucker. Bambu-Lab-Drucker im lokalen Netz melden selbst, welche Spule in welchem AMS-Platz liegt und wie viel ein Druck verbraucht hat. Installation, Update und Sicherheitshinweise stehen im [README](../README.md). Die Android-App ist in [android/README.md](../android/README.md) beschrieben.

Die Bilder zeigen die Demo-Instanz mit Simulator. Sie werden mit `e2e/quality.spec.ts` automatisch erzeugt (siehe [Bilder aktualisieren](#bilder-aktualisieren)).

## Erste Schritte

1. Weboberfläche öffnen. Beim ersten Aufruf ein Admin-Konto anlegen (Passwort mindestens zehn Zeichen).
2. Unter **Marken** den Hersteller mit dem Leergewicht seiner Spulen anlegen.
3. Unter **Filamente** Marke, Material, Variante, Farbname und Farbe als Hex-Wert erfassen. Bei Bedarf **Mindestbestand (Spulen)** eintragen. Unter **Weitere Angaben** lassen sich Preis, Shop-Link, Temperaturen und Trocknungswerte hinterlegen.
4. Unter **Lagerorte** Räume, Regale, Fächer oder Trockenboxen verschachteln.
5. Unter **Spulen** mit **Spule anlegen** die erste Spule erfassen.

Oben rechts wechselst du die Sprache (DE/EN). Web- und Android-App bleiben auch bei heller Systemeinstellung dunkel. Das Scan-Symbol öffnet die Kamera für QR-Etiketten.

Die **Schnellsuche** oben in der Kopfzeile (oder Strg+K, am Mac ⌘+K) findet Spulen, Filamente, Marken, Lagerorte und Seiten. Du kannst nach Spulennummer, Restgewicht oder Lagerort suchen. Mehrere Begriffe müssen alle passen, die Reihenfolge ist egal. Mit den Pfeiltasten wählst du einen Treffer, Enter öffnet ihn, Escape schließt die Suche.

Das Funkel-Symbol oben rechts schaltet die **Animationen** ein oder aus. Ohne eigene Wahl folgt die Weboberfläche der Systemeinstellung für reduzierte Bewegung. Deine Wahl gilt nur für diesen Browser.

## Übersicht

![Übersicht mit Bestand, Warnungen, Einkaufsliste und belegten Plätzen](handbuch/dashboard.png)

Unter **Übersicht → Druck planen** den Verbrauch für eine Spule in Gramm eingeben oder **G-Code / 3MF lokal lesen** wählen. Der Planer erscheint, sobald eine Spule auf Lager ist. Die Datei bleibt im Browser. Er erkennt einzelne Angaben wie `; filament used [g] = 125` am Anfang oder Ende einer Textdatei. Bei mehreren Werkzeugen den Bedarf pro Spule einzeln eingeben.

Material auswählen und Farbe, Durchmesser und Verfügbarkeit prüfen. Bei 125 g Verbrauch und den Standardwerten muss eine Spule mindestens 137,5 g enthalten. Die Liste zeigt zuerst Spulen ohne Trocknungshinweis und innerhalb jeder Gruppe die knappste ausreichende Spule. Reicht keine, siehst du, wie viel der vollsten fehlt. Der angezeigte Rest und die Materialkosten berücksichtigen nur den Verbrauch. Ein Klick öffnet die Spulendetails. Die Planung reserviert und verbucht nichts.

Die Übersicht zeigt Anzahl, Gewicht und Restwert des Bestands, Spulen nach Material, offene Warnungen, die Einkaufsliste, alle belegten AMS-Plätze und die letzten Aktivitäten. Admins ändern unter **Warnschwellen** die Grenzen für „fast leer", AMS-Feuchte, Trocknung und die Reserve beim Druckstart (siehe [Reicht die Spule?](#reicht-die-spule)).

### Mehrfarbdruck mit Bambu Studio

Nach dem Slicen die geslicte Platte oder alle geslicten Platten als 3MF exportieren. Unter **Übersicht → Druck planen → G-Code / 3MF lokal lesen** die Datei öffnen, die gewünschte Druckplatte und bei mehreren Druckern den Drucker mit AMS auswählen. Eine reine Projektdatei ohne Verbrauchsdaten reicht nicht aus. Die Datei bleibt im Browser.

F1, F2 usw. bezeichnen die Filamente aus Bambu Studio. Für jedes Filament gilt eine eigene Reserve. Bei 40 g und 50 g sind mit den Standardwerten insgesamt 110 g erforderlich. Der Planer sucht pro Filament eine eigene 1,75-mm-Spule mit gleicher Materialbezeichnung und ausreichendem Restgewicht. Er bevorzugt gleiche Farbcodes und markiert ähnliche Farbtöne. Bitte auch Materialvariante, Spulenmaße und AMS-Eignung prüfen.

**Geladen lassen**, **Einlegen** und **Spule wechseln** beziehen sich auf die letzte bekannte Belegung. Die Zahl nach dem AMS-Namen bezeichnet den Platz. Aktive Plätze bleiben vor einem Wechsel geschützt. Spulen an anderen Druckern oder externen Haltern werden bei ausgewähltem AMS übersprungen. Ohne bekannte AMS-Plätze siehst du Bestandsvorschläge. Prüfe die Zuordnung vor dem Druck in Bambu Studio. Spulenheld sendet keine Befehle und ändert keine Zuordnungen.

## Spulen

![Spulenliste](handbuch/spools.png)

Das Suchfeld filtert die Liste, das Symbol daneben wechselt zwischen Listen- und Kachelansicht. Der Statusfilter zeigt zunächst nur **Vorrätige** Spulen. Leere und archivierte bleiben über **Alle Status** erreichbar, und der Restbestand zählt wie die Übersicht nur vorrätige Spulen. Bucht ein Druck die letzten Gramm einer Spule ab, setzt Spulenheld sie automatisch auf **Leer**. Jede Spule zeigt Füllstand, Restgewicht, Position und Status. Farben stehen zusätzlich als Hex-Wert daneben.

![Spulendetails mit Gewichtsverlauf](handbuch/spool.png)

Die Detailseite zeigt Füllstand, Position, Restlänge und den Gewichtsverlauf mit allen Ereignissen. **Duplizieren** legt eine gleiche Spule an, **QR-Etiketten** erzeugt ein Etikett.

![Spule bearbeiten](handbuch/spool-edit.png)

Beim Anlegen einer Spule steht oben der **Filament-Katalog**. Erst den Hersteller wählen, dann die Filamentart (etwa „PLA Basic“ oder „PETG HF“) und zuletzt die Farbe anklicken. Wer den Namen schon kennt, kann stattdessen ein paar Wörter suchen, etwa „PLA Matte Schwarz“, und den Treffer anklicken. Gängige deutsche Farbnamen werden dabei ins Englische der Kataloge übersetzt. Das neue Filament heißt wie die Filamentart, die Farbe steht im Farbnamen. Spulenheld legt Marke und Filament an, falls sie noch fehlen, und füllt Filament, Nettogewicht und Leergewicht im Formular aus. Danach nur noch Lagerort und Kaufdaten ergänzen und speichern. Ist ein Filament nicht im Katalog, führt **Filament manuell anlegen** zum bisherigen Formular. Der Katalog wird täglich aus der Open Filament Database und SpoolmanDB aktualisiert.

### Eigene Leerspulen

Nachfüllsets auf selbst gedruckten Spulen haben ein anderes Leergewicht als die Spule des Herstellers. Unter **Marken → Leerspulen → Leerspule anlegen** hinterlegst du einmal Name und Gewicht, etwa „Gedruckt PETG“ mit 180 g. Bleibt vom Nachfüllset ein Kern auf der Spule, wiege ihn mit.

Im Spulenformular übernimmt die Auswahl **Eigene Leerspule** das Gewicht in das Feld **Leergewicht (g)**. Die Auswahl bleibt bestehen, wenn du danach ein anderes Filament wählst. Ein von Hand eingetragenes Leergewicht hebt sie auf. **Leerspulen verwalten** öffnet die Liste in einem neuen Tab, deine Eingaben im Formular bleiben erhalten.

Die Spule speichert Name und Gewicht der Leerspule. Beides steht in den Spulendetails unter **Leerspule** und **Leergewicht (g)**. Änderst oder löschst du später eine Leerspule in der Liste, bleiben vorhandene Spulen unverändert. Spulen, deren Leerspule du vor dieser Funktion ausgewählt hast, zeigen den Namen, sobald du sie einmal neu auswählst und speicherst. Bei einer schon gewogenen Spule ändert ein neues Leergewicht das Restgewicht nicht. Trage dazu im selben Formular auch das Bruttogewicht ein.

Legst du eine Bambu-Spule aus dem RFID-Tag an, gilt zunächst das Leergewicht der Marke. Öffne die Spule danach mit **Bearbeiten** und wähle deine Leerspule aus. In der Android-App trägst du das Leergewicht von Hand ein, dort fehlen Auswahl und Name. Änderst du dort das Leergewicht, entfällt der gespeicherte Name.

### Wiegen

Zum Wiegen die Spule mit Leerspule auf die Waage legen und das **Bruttogewicht** eintragen. Spulenheld zieht das Leergewicht ab und speichert das Restgewicht. Den Lagerort wählt man im Formular oder durch Scannen des Lagerort-Etiketts in der App.

## Filamente und Lagerorte

![Filamente](handbuch/products.png)

![Lagerorte](handbuch/locations.png)

Unter **Einkaufsliste → Mindestbestand festlegen** ein Filament auswählen, die gewünschte Anzahl Spulen eintragen und speichern. Das geht mit Schreibrechten auch direkt im Filamentformular. Mit 0 schaltest du die Automatik für dieses Filament aus.

Bei einem Mindestbestand von drei Spulen und einer nutzbaren Spule erscheinen automatisch zwei auf der Einkaufsliste. Sobald du neue Spulen einbuchst, sinkt die Fehlmenge. Bei drei Spulen verschwindet der automatische Eintrag. Angebrochene Spulen mit Restgewicht zählen mit, leere und archivierte Spulen bleiben unberücksichtigt.

Unter **Einkaufsliste → Filament hinzufügen** kannst du mit Schreibrechten ein bereits angelegtes Filament auswählen und die gewünschte Anzahl zusätzlicher Spulen speichern. Das geht auch bei Mindestbestand null oder vollem Lager. Die Liste gilt für alle Nutzer.

Fehlen zum Beispiel zwei Spulen bis zum Mindestbestand und du fügst eine manuell hinzu, stehen drei auf der Liste. Neue Spulen im Lager verringern nur den automatischen Bedarf. Unter **Manuell → Bearbeiten** kannst du die zusätzliche Menge ändern oder nach dem Einkauf mit **Manuelle Menge entfernen** löschen.

In der **Einkaufsliste** stehen Filamente ohne Vorrat zuerst. Innerhalb jeder Gruppe steht der größte Nachkaufbedarf oben. Die Liste zeigt die insgesamt fehlenden Spulen und schätzt die Kosten anhand der im Filament hinterlegten Preise. Fehlen Preise, umfasst die **Teilsumme** nur Positionen mit bekanntem Preis. Versandkosten sind nicht enthalten.

Mit **Liste kopieren** übernimmst du Mengen, Filamente, Kosten und vorhandene Shop-Links in die Zwischenablage. Falls der Browser das blockiert, kannst du den Text direkt im eingeblendeten Feld kopieren.

### Bambu-Angebote

Wähle links **Einkaufsliste** oder auf dem Handy unten **Einkauf**. Unter **Bambu-Filamente** kannst du mit Schreibrechten direkt auf der Kachel **Auf die Einkaufsliste** wählen. Mit **+** und **−** änderst du die manuelle Menge. Die Zahl auf der Kachel enthält auch den automatischen Bedarf. Auf dem Handy öffnest du die Liste mit **Liste anzeigen**.

Bei eindeutiger Zuordnung erhöht sich die manuelle Menge des Filaments. Auch ohne Zuordnung kannst du eine Variante vormerken. Sie erscheint nur auf der Einkaufsliste, ohne einen Filament- oder Spuleneintrag im Bestand anzulegen. Zum Entfernen reduzierst du die manuelle Menge auf null.

Die Seite zeigt die erfassten Einzelvarianten der deutschen Bambu-Filamentaktion. Auf den Kacheln siehst du das Produktfoto oder, falls verfügbar, ein Farbmuster. Ein Klick auf das Bild öffnet die Variante im Shop. Vergleiche zur Sicherheit auch die Farbnummer, da Bildschirmfarben vom gedruckten Material abweichen können. Suche nach Material, Farbname oder Farbnummer und filtere nach Produktreihe, Nachfüllung, Spule, Lieferbarkeit, Mengenrabatt oder Preisrückgang. „Im Spulenbestand erfasst“ berücksichtigt auch leere und archivierte Spulen. Der Filter „Auf der Einkaufsliste“ zeigt auch direkt vorgemerkte Shopvarianten.

Ein eindeutiger Bambu-Shop-Link mit Varianten-ID oder eine eindeutige Kombination aus Bambu-Marke, Produktreihe und Farbe bzw. Farbnummer verknüpft ein Filament automatisch. Falls du die Zuordnung ändern möchtest, öffne unter **Filamente** das gewünschte Filament und klappe **Bambu-Shop zuordnen** auf. Prüfe insbesondere Spulentyp, Farbe und Gewicht. Mit Schreibrechten kannst du die Variante festlegen, die automatische Zuordnung wiederherstellen oder „Keine Zuordnung“ wählen.

Klicke für einen Preisalarm auf die **Glocke** in der Bambu-Kachel. Gib deinen Wunschpreis pro Rolle ein oder aktiviere die Meldung bei erneuter Lieferbarkeit und speichere. Eine orange Glocke zeigt einen aktiven Alarm. Über dieselbe Glocke kannst du ihn ändern oder löschen. Mit dem Filter **Mit Preisalarm** findest du beobachtete Varianten. Die Alarme gelten für alle Nutzer und bleiben erhalten, wenn du eine Einkaufsposition entfernst oder die Zuordnung eines Filaments änderst. Die Meldungen gehen über die eingerichteten Benachrichtigungskanäle an deren Empfänger. Der Wunschpreis bezieht sich auf den lieferbaren Einzelartikel vor Mengenrabatt.

Die Einkaufsliste zählt verfügbare Varianten derselben Aktion zusammen. Sie zeigt den geschätzten Staffelpreis, die Ersparnis gegenüber Einzelrollen und ein Rechenbeispiel für die nächste Staffel mit der dort günstigsten bereits gelisteten Variante. Ein Plus bedeutet Mehrkosten, ein Minus eine günstigere Gesamtbestellung. Es werden keine Rollen automatisch hinzugefügt oder bestellt. Versand, Gutscheine, Geschenke und persönliche Rabatte sind nicht eingerechnet. Prüfe den Endpreis im Warenkorb.

Spulenheld aktualisiert die öffentlichen Shopdaten alle sechs Stunden. Der Preisverlauf über 30, 90 oder 365 Tage beginnt mit der ersten lokalen Erfassung. Bei fehlenden, veralteten oder ausverkauften Angeboten verwendet die Einkaufsliste den hinterlegten Filamentpreis. Der Shop überschreibt weder Einkaufspreise noch Bestandswerte. In der Compose-Konfiguration deaktiviert `BAMBU_SHOP=0` den Abruf und die Shopalarme. Die Zuordnungen und Alarme sind Teil der Sicherung. Der lokale Shop-Cache einschließlich Preisverlauf bleibt auf der jeweiligen Installation.


## Trocknung

Die Spulendetails zeigen unter **Trockengänge**, wie lange eine geöffnete Spule schon an der Luft liegt und wie lange ihr Material dort liegen darf, etwa „12 / 30 Tage an der Luft“. Verschlossene Spulen zählen erst ab dem Öffnen.

**Getrocknet …** erfasst einen Trockengang mit Datum, Dauer, Temperatur und Trockner. Dauer und Temperatur sind aus den Trocknungswerten des Filaments vorbelegt, beim Trockner schlägt Spulenheld frühere Einträge vor. Danach zählt die Zeit an der Luft ab dem Datum des Trockengangs, ein heute erfasster Trockengang beginnt also bei null. Ein nachgetragener Trockengang von vor drei Wochen zeigt drei Wochen, nie aber mehr als vorher gezählt war. Ein Trockengang mit älterem Datum als der letzte landet nur in der Liste. Wer im Spulenformular das Feld **Zuletzt getrocknet** auf ein neueres Datum setzt, erfasst ebenfalls einen Trockengang, nur ohne Details. Das gilt auch für die Android-App.

Zeit an einem Lagerort mit dem Häkchen **Trocken** (Trockenbox, Beutel mit Trockenmittel) zählt nicht, ebenso Zeit in einem AMS, dessen Feuchtestufe unter der Grenze aus den **Warnschwellen** liegt. Ein AMS ohne Feuchtewert und Drucker ohne AMS gelten als feucht. Spulenheld zählt einmal pro Minute nach (`DRYING_SECONDS`, 0 schaltet es ab). Wer eine Spule umlagert, verschiebt also höchstens eine Minute in die falsche Spalte.

Admins legen unter **Übersicht → Trocknungsfristen je Material** fest, wie viele Tage an der Luft ein Material verträgt. Voreingestellt sind PLA 60, PETG und PCTG 30, ABS und ASA 30, PVB 14, TPU, TPE und PEBA 10, PA, PPA, Nylon und PC 5 sowie PVA und BVOH 3 Tage. Ein Eintrag gilt für jedes Material, das so beginnt, PETG also auch für PETG-CF. 0 schaltet die Warnung für dieses Material ab. Für Materialien ohne Eintrag gilt die Frist aus den **Warnschwellen**. Überschreitet eine Spule ihre Frist, erscheint **Trocknung prüfen** in der Übersicht und als Benachrichtigung.

## Drucker, AMS und Druckaufträge

![Drucker mit AMS und Druckaufträgen](handbuch/printers.png)

Mit **Drucker hinzufügen** öffnest du den Assistenten über der Druckerübersicht. Wähle Modell und Verbindung, gib die Druckerdaten ein und prüfe zum Schluss die Angaben und Optionen. Mit **Zurück** kannst du Angaben korrigieren. Erst **Speichern** legt den Drucker an. **Abbrechen** oder die Escape-Taste schließt den Assistenten. Voraussetzungen (LAN-Modus, Developer Mode, Zugangscode) erklärt das README im Abschnitt „Bambu Lab und AMS".

Für Bambu Cloud kannst du im ersten Schritt **Aus Bambu Cloud übernehmen** wählen. Wähle dein gespeichertes Bambu-Konto oder melde dich mit **Bestehendes Bambu-Konto verbinden** an. Klicke auf **Drucker aus dem Konto laden** und wähle das Gerät. Unter **Weiter** prüfst du Name, Modell und Seriennummer. Fehlt das Modell, trage es von Hand ein.

Für die Modellauswahl im Katalog fragt der Assistent **Welchen Drucker hast du?**. Wähle den Hersteller, dann die Serie und dann dein Modell anhand der Bilder. Alternativ tippst du den Namen ins Suchfeld, zum Beispiel „P1S“ oder „Ender-3“. Ist dein Drucker nicht dabei, gibst du ihn über **Drucker manuell eingeben** von Hand ein. Mit **Zurück** gelangst du von der Verbindungswahl wieder zur Modellauswahl. Bei deaktiviertem Katalog beginnt der Assistent mit der Verbindungswahl. Den Modellnamen gibst du dann unter **Druckerdaten** ein.

Prusa-Drucker verbindet Spulenheld über PrusaLink (siehe [Prusa-Drucker](#prusa-drucker-prusalink)). Drucker anderer Hersteller verbindet Spulenheld nicht direkt. Läuft der Drucker mit Klipper oder OctoPrint, wähle **Klipper / OctoPrint** (siehe [Klipper und OctoPrint](#klipper-und-octoprint)). Sonst legt Spulenheld ihn **ohne Verbindung** an: Die Karte zeigt Bild und Modell, aber keinen Status, kein AMS und keinen Verbrauch. Für Bambu-Drucker gibt es diese Verbindungsart ebenfalls, wenn du den Drucker erst später einrichten willst.

Der Assistent fragt nach der **Verbindungsart** und nennt jeweils Vor- und Nachteile:

- **Lokal (LAN-Only + Developer Mode):** Spulenheld spricht direkt mit dem Drucker. Das ist schnell, funktioniert ohne Internet und bucht den Verbrauch automatisch aus den Druckdateien. Dafür muss der Drucker im LAN-Only-Modus laufen, Bambu Handy und Fernzugriff fallen weg. Nötig sind IP, Seriennummer und Zugangscode.
- **Bambu Cloud (nur lesen):** Du meldest dich mit deinem Bambu-Konto an (E-Mail und Passwort, danach meist ein Bestätigungscode per E-Mail). Der Drucker bleibt mit Cloud und Bambu Handy verbunden. Mit **Drucker aus dem Konto laden** wählst du ihn aus. Der Status kommt über die Bambu-Server, ein vollständiger Abgleich höchstens alle 5 Minuten. Verbrauch wird nicht automatisch gebucht, sondern unter Druckaufträge zur Prüfung vorgelegt. Spulenheld liest nur und sendet keine Steuerbefehle.

Das Passwort wird nicht gespeichert, nur ein verschlüsseltes Zugangstoken. Läuft es ab, zeigt die Druckerkarte „Bambu-Anmeldung abgelaufen". Melde dich dann im Assistenten unter **Bearbeiten** erneut an. Drosselt oder sperrt Bambu den Zugriff, steht das ebenfalls auf der Karte, zusammen mit dem nächsten Versuch. Spulenheld wartet dann von selbst. Mehrere Drucker eines Kontos teilen sich eine Verbindung. Konten mit Zwei-Faktor-Anmeldung per App werden noch nicht unterstützt.

- Eine Bambu-RFID-Spule erscheint automatisch im richtigen Platz. Ist sie neu, den Platz anklicken: **Neue Spule aus dem Tag anlegen** übernimmt Material, Farbe und den vom AMS gemessenen Füllstand. Ist die Spule schon erfasst (etwa aus einem Import), wähle sie stattdessen aus der Liste. Sie bekommt dann den Tag und wird künftig automatisch erkannt.
- Für Fremdspulen den Platz anklicken und eine der vorgeschlagenen Spulen wählen. Vorschläge berücksichtigen Material und Farbe. Eine falsch zugeordnete Spule nimmst du mit **Slot N entnehmen** wieder heraus.
- Entnommene Spulen stehen unter **Zuletzt entnommen**, bis ein Lagerort gewählt ist.

### Verbrauch pro Druck

Spulenheld erfasst jeden Druck mit Name, Start, Fortschritt und den genutzten Plätzen. Nach dem Druckende liest es aus der Druckdatei auf dem Drucker, wie viel Gramm der Slicer pro Filament berechnet hat, und zieht diese Menge von den genutzten Spulen ab. Bei einem abgebrochenen Druck wird der gedruckte Anteil abgezogen. Das ist eine Schätzung anhand des Fortschritts.

- **Gebucht** zeigt die abgezogene Menge. **Verbrauch korrigieren** ändert Spule oder Gramm. Spulenheld bucht nur den Unterschied nach und vermerkt die Korrektur im Verlauf.
- **Bitte prüfen** erscheint, wenn keine Slicer-Daten lesbar waren, ein Filament keiner Spule zugeordnet werden konnte oder die Datei mehrere Druckplatten hat und die gedruckte nicht erkennbar ist. Solche Drucke stehen auch in der Übersicht. Im Korrekturformular sind die Gramm aus der Druckdatei schon eingetragen, es fehlt nur die Spule. **Nichts verbraucht** schließt einen Druck ohne Buchung ab.
- Spulenheld ordnet nach Material und Farbe zu. Läuft eine Spule während des Drucks leer und das AMS wechselt auf eine gleiche Spule (automatisches Nachfüllen), wird der Verbrauch in dieser Reihenfolge auf beide verteilt. Ein Abbruch vor dem ersten Prozent bucht nichts.
- Mit „Restmenge vom AMS übernehmen“ zählt bei RFID-Spulen der Füllstand des AMS. Der Druck wird dann nicht noch einmal abgezogen.
- Der Zugriff auf die Druckdatei läuft lesend über FTPS (Port 990) mit dem gleichen Zugangscode und dem gespeicherten Zertifikat. Er lässt sich pro Drucker unter **Bearbeiten** mit „Verbrauch aus Druckdateien lesen" abschalten. Dann wird jeder Druck zur Prüfung vorgelegt.
- Drucke, die liefen, während Spulenheld nicht verbunden war, werden nicht erfasst.

### Reicht die Spule?

Sobald ein Druck startet, liest Spulenheld die Druckdatei und vergleicht die geplanten Gramm mit dem Restgewicht der Spulen im AMS. Das Ergebnis steht beim laufenden Druck auf der Druckerkarte:

- **Filament reicht:** Alles in Ordnung.
- **Filament reicht nicht:** Eine Spule hat weniger als geplant plus Reserve. Die Warnung erscheint in der Übersicht, in der App und als Benachrichtigung, meist noch während der Drucker aufheizt. Tausche die Spule rechtzeitig oder pausiere den Druck am Drucker. Spulenheld selbst steuert den Drucker nicht.
- **Knapp, Ersatzspule im AMS:** Die Spule allein reicht nicht, aber eine gleiche Spule in einem anderen Platz deckt den Rest. Das AMS wechselt nur, wenn die automatische Nachfüllung am Drucker eingeschaltet ist. Dafür gibt es keine Benachrichtigung.
- **Nicht prüfbar:** Die Druckdatei war nicht lesbar oder ein Filament passte zu keiner bekannten Spule.

Die Reserve stellen Admins in der Übersicht unter **Warnschwellen** ein: **Reserve beim Druckstart (%)** und **Mindestreserve beim Druckstart (g)**. Der größere Wert gilt, Standard sind 10 % und 10 g. Geprüft werden nur lokal verbundene Drucker mit eingeschaltetem „Verbrauch aus Druckdateien lesen“.

### Klipper und OctoPrint

Drucker mit Klipper (Moonraker mit Fluidd oder Mainsail) oder OctoPrint melden ihren Verbrauch selbst an Spulenheld. Lege den Drucker mit der Verbindungsart **Klipper / OctoPrint** an. Die Druckerkarte zeigt danach eine eigene Adresse wie `http://spulenheld:8080/d/k7m2x9p4qa`.

**Klipper:** Den Block von der Karte in `moonraker.conf` eintragen und Moonraker neu starten:

```ini
[spoolman]
server: http://spulenheld:8080/d/k7m2x9p4qa
sync_rate: 5
```

In Fluidd oder Mainsail erscheint dann die Spulenauswahl mit deinen Spulen. Die Nummern sind dieselben wie auf den Etiketten (S-0001 ist Spule 1). Wähle vor dem Druck in der Spulenauswahl die eingelegte Spule.

**OctoPrint:** Das Plugin „Spoolman“ installieren und die Adresse als Server-URL eintragen.

Während des Drucks sinkt das Restgewicht laufend. Im Verlauf der Spule steht pro Druckphase eine Buchung mit dem Druckernamen. Eine neue Buchung beginnt nach zwei Minuten ohne Verbrauch und zu jeder vollen Stunde. Bei Mehrfarbdrucken bekommt jede Spule ihre eigene Buchung. Unter **Kosten** erscheint der Verbrauch beim Drucker. Energiekosten werden für diese Drucker nicht berechnet, weil Spulenheld die Druckdauer nicht kennt. Status, AMS und Druckaufträge gibt es für diese Verbindungsart nicht.

Die Adresse braucht keine Anmeldung, denn Moonraker kann sich nicht anmelden. Wer sie kennt, kann Spulen lesen und Verbrauch buchen (höchstens 5 kg pro Stunde), aber nichts anlegen, ändern oder löschen. Sie geht ohne HTTPS unverschlüsselt durchs Netz. Verwende sie nur im vertrauenswürdigen LAN. Nur Admins sehen die Adresse. **Adresse neu erzeugen** macht die alte sofort ungültig. Ein Reverse-Proxy muss WebSockets unter `/d/` durchreichen.

### Prusa-Drucker (PrusaLink)

Prusa MK4, MK4S, MK3.9, Core One und MINI sowie der MK3S mit PrusaLink verbindet Spulenheld im LAN über PrusaLink. Wähle im Assistenten das Prusa-Modell und die Verbindungsart **PrusaLink**. Trage die Adresse des Druckers ein, bei Bedarf mit Port (`192.168.1.50` oder `mk4.local:8080`). Benutzer und Passwort stehen am Drucker unter **Einstellungen → Netzwerk → PrusaLink**, der Benutzer heißt meist `maker`. Ältere PrusaLink-Installationen nutzen einen API-Key: Dann das Benutzerfeld leeren und den Key als Passwort eintragen. **Verbindung testen** zeigt Modell, Firmware und Seriennummer und warnt, wenn ein anderes Modell antwortet.

PrusaLink läuft meist über unverschlüsseltes HTTP. Mit Benutzer und Passwort geht das Passwort nicht im Klartext durchs Netz, ein API-Key dagegen schon. Spulenheld fragt den Drucker nur ab und sendet keine Steuerbefehle.

- Die Karte zeigt Zustand, Datei, Fortschritt und Temperaturen. Spulenheld fragt alle 5 Sekunden während eines Drucks und sonst alle 30 Sekunden.
- Unter **Eingelegte Spule** gibt es genau einen Platz. Den Platz anklicken und die eingelegte Spule wählen. **Spule entnehmen** legt sie unter **Zuletzt entnommen** ab, bis ein Lagerort gewählt ist.
- Jeder Druck erscheint unter Druckaufträge. Beim Start prüft Spulenheld, ob die Spule reicht. Nach dem Druck bucht es die Gramm aus den Dateidaten von PrusaSlicer, bei einem Abbruch den gedruckten Anteil.
- **Bitte prüfen** erscheint, wenn die Datei keine Verbrauchsdaten hat oder Spulenheld das Druckende nicht gesehen hat, etwa weil der Drucker länger als 30 Minuten nicht erreichbar war.
- Änderst du während eines Drucks Adresse oder Benutzer oder trennst du den Drucker, legt Spulenheld den laufenden Druck zur Prüfung vor. Getrennt werden kann ein Prusa-Drucker erst, wenn keine Spule eingelegt ist.
- Mehrere Werkzeuge (MMU3, XL) werden noch nicht unterschieden. Der ganze Verbrauch eines Drucks geht auf die eingelegte Spule.
- Lehnt der Drucker die Anmeldung ab, zeigt die Karte „Zugangscode abgelehnt“. Spulenheld versucht es alle 5 Minuten erneut und sofort, wenn du die Zugangsdaten unter **Bearbeiten** änderst.

Auf dem Smartphone bleibt die AMS-Ansicht vollständig bedienbar:

![Druckeransicht auf dem Smartphone](handbuch/mobile-printers.png)

## Kosten

Die Seite **Kosten** zeigt, was dein Vorrat wert ist und was du verdruckst. Oben wählst du den Zeitraum (7 Tage, 30 Tage, 90 Tage, 1 Jahr).

- **Kennzahlen:** Lagerwert jetzt, verdruckter Betrag im Zeitraum (Filament und Strom), Durchschnitt pro Tag und der teuerste Druck.
- **Lagerwert im Verlauf:** Wert des Bestands am Ende jedes Tages. Fährst du mit der Maus über die Linie, siehst du den genauen Betrag.
- **Verdruckt:** Balken je Tag, Woche oder Monat, aufgeteilt in Filament und Strom. Darunter steht, wie viel davon auf Fehldrucke entfiel.
- **Verbrauch nach** Material, Filament oder Drucker. Gewichtsänderungen, die du von Hand einträgst, erscheinen als „Manuell gebucht“.
- **Reichweite:** Wie viele Tage der Vorrat je Filament bei deinem Verbrauch der letzten 30 Tage reicht.
- **Gekauft vs. verdruckt:** Ausgaben für neue Spulen (nach Kaufdatum) gegen den verdruckten Wert der letzten zwölf Monate.
- **Als Tabelle anzeigen** listet alle Tageswerte.

Gerechnet wird mit dem Preis der Spule, sonst mit dem Listenpreis des Filaments. Der Preis wird bei jeder Buchung festgehalten; änderst du ihn später, bleiben alte Kosten gleich. Spulen ohne Preis werden als Hinweis gezählt. Für Stromkosten trägt ein Admin unter **Strompreis (€/kWh)** den Preis ein und beim Drucker die **Leistung beim Drucken (W)**. Bei jedem Druckauftrag stehen dann die Kosten neben dem Gewicht.

## Etiketten und Scannen

![QR-Etiketten](handbuch/labels.png)

Unter **Daten & Sicherung → QR-Etiketten** oder in den Details Spulen und Lagerorte auswählen, Etikettengröße einstellen und das PDF drucken (100 Prozent Skalierung). Angeboten werden Spulen mit Bestand; **Auch leere und archivierte Spulen** zeigt alle. Die QR-Codes enthalten den Link `/s/<ID>` bzw. `/l/<ID>` der eigenen Installation. In der Android-App zuerst den Lagerort und dann die Spule scannen und **Hierhin verschieben** tippen.

Mit **NFC lesen** erkennt die App auch eigene NFC-Sticker und den Chip einer Bambu-Spule. Eine Bambu-Spule muss dafür einmal im AMS gelegen haben, damit Spulenheld ihre Chip-Nummer kennt.

Beim Anlegen einer Spule in der App öffnet **Etikett scannen** die Kamera. Ist der Barcode (EAN) des Herstellers bekannt, wählt die App das Filament sofort aus. Sonst liest sie den Etikettentext und schlägt passende Filamente nach Marke, Material und Farbe vor. Wählst du bei einem unbekannten Barcode ein Filament aus, merkt sich Spulenheld den Code für das nächste Mal. Barcodes lassen sich auch im Web beim Filament unter **Weitere Angaben** eintragen.

## Warnungen und Benachrichtigungen

![Daten & Sicherung mit App-Kopplung, Sicherungen und Benachrichtigungen](handbuch/tools.png)

Warnungen erscheinen in der Übersicht und in der App. Admins richten unter **Daten & Sicherung → Benachrichtigungen** zusätzliche Kanäle ein:

| Art | Ziel | Hinweis |
| --- | --- | --- |
| ntfy | Topic-URL, z. B. `https://ntfy.sh/mein-geheimes-topic` | Optional ein Bearer-Token für geschützte Server |
| Webhook | Beliebige HTTP(S)-Adresse | POST mit JSON `{title, message, alerts[{key, text}]}`, optional Bearer-Token |
| E-Mail | Empfängeradresse | SMTP-Zugang über `.env` (siehe README) |

Für E-Mail ist `SMTP_SECURITY` `starttls` (Standard), `ssl` oder `none`. Andere Werte lehnt Spulenheld ab, statt das Passwort unverschlüsselt zu senden. **Test senden** prüft einen Kanal sofort. Schlägt die Zustellung fehl, nennt der Kanal den Grund, etwa „Zugangsdaten abgelehnt“ oder „Ziel nicht erreichbar“. Neue Warnungen werden etwa einmal pro Minute gesammelt und je Warnung nur einmal gemeldet: fast leer, Trocknung fällig, Mindestbestand unterschritten, AMS-Feuchte hoch, Drucke zur Prüfung und Drucke, für die das Filament nicht reicht. Eine behobene Warnung wird erneut gemeldet, wenn sie wiederkommt. Ein Drucker, der nachts ausgeschaltet ist, meldet die AMS-Feuchte morgens nicht erneut. Schlägt die Zustellung an einem Kanal fehl, versucht Spulenheld es für diesen Kanal beim nächsten Durchlauf erneut. Der Status am Kanal zeigt das letzte Ergebnis.

## Home Assistant

Ist `HA_MQTT_HOST` gesetzt, veröffentlicht Spulenheld seinen Bestand per MQTT mit Home-Assistant-Discovery. Home Assistant legt das Gerät „Spulenheld" mit diesen Sensoren an (Namen in der Sprache von `NOTIFY_LANGUAGE`): Spulen, Filament gesamt (g), Bestandswert (EUR), heute verdruckt (EUR), verdruckt in 30 Tagen (EUR), fast leere Spulen, fällige Trocknungen und Nachkaufbedarf. Dazu kommt pro nicht archivierter Spule ein Sensor mit dem Restgewicht in Gramm und Attributen für Füllstand, Material, Farbe, Lagerort und Status. Gelöschte oder archivierte Spulen verschwinden automatisch. Spulenheld liest dabei nur den Bestand und steuert nichts in Home Assistant.

## Android-App

Unter **Daten & Sicherung → App verbinden** einen Kopplungscode erstellen und in der App scannen. Die App zeigt den Bestand auch offline, nimmt Änderungen an Spulen in eine Warteschlange und überträgt sie bei der nächsten Verbindung. Details: [android/README.md](../android/README.md).

## Daten und Sicherung

- **Import und Export**: CSV oder JSON, außerdem Import aus Spoolman. Tag-Kennungen, die schon vergeben sind, lässt der Import weg, so lässt sich ein eigener Export erneut einlesen.
- **Benutzer**: Admins legen unter **Daten & Sicherung → Benutzer** weitere Konten an, ändern Rollen (Leser, Benutzer, Admin), setzen Passwörter neu und löschen Konten. Der letzte Admin bleibt immer erhalten. Unter **Mein Passwort** ändert jeder sein eigenes Passwort, andere Geräte und Apps müssen sich danach neu anmelden. Eine Anmeldung gilt sieben Tage und verlängert sich bei Benutzung. Nach zehn falschen Passwörtern für einen Benutzernamen wartet Spulenheld 15 Minuten, bevor es weitere Versuche annimmt. Wer in der App ein Profil entfernt, meldet diese App auch am Server ab. Läuft sie ab, fragt Spulenheld über der aktuellen Seite nach dem Passwort, offene Eingaben bleiben erhalten.
- **Sicherungen**: verschlüsselt, automatisch alle 24 Stunden und auf Knopfdruck. Für die Wiederherstellung den ursprünglichen `SECRET_KEY` aufbewahren.
- **Offline lesen**: speichert den Bestand im Browser eines persönlichen Geräts.

## Bedienung ohne Maus

Alle Funktionen sind per Tastatur erreichbar: Tab und Umschalt+Tab wechseln zwischen Elementen, Enter und Leertaste lösen aus. Strg+K (⌘+K) öffnet die Schnellsuche. Farben sind immer zusätzlich als Name oder Hex-Wert beschriftet. Automatisierte Tests prüfen die dunkle Oberfläche auf Barrierefreiheit. Die Prüfung beschreibt [QUALITY.md](QUALITY.md).

## Bilder aktualisieren

Auf einer frischen, getrennten Demo-Instanz ausführen (nie auf dem eigenen Bestand):

```powershell
$env:PORT=18084; $env:BIND_ADDRESS="127.0.0.1"; $env:DATABASE_URL="sqlite:////data/spulenheld.db"
docker compose -p spulenheld-quality --profile demo up -d --build
cd frontend
$env:TEST_URL="http://127.0.0.1:18084"; $env:QUALITY_PROJECT="spulenheld-quality"; $env:MANUAL_SCREENSHOTS="1"
npx playwright test quality.spec.ts
cd ..
docker compose -p spulenheld-quality --profile demo down -v
```

## Druckerwartung

Unter „Drucker“ → „Bearbeiten“ oder beim Anlegen kannst du im Bereich „Druckerwartung“ das Kaufdatum, den aktuellen Gesamtstand und die Intervalle in Tagen und Druckstunden festlegen. Beide Intervalle müssen größer als null sein. Der zuerst erreichte Grenzwert löst die Meldung aus.

Trage den gesamten Zählerstand des Druckers ein, einschließlich der bereits in Spulenheld erfassten Stunden. Bei 800 Stunden am Gerät und 100 Stunden in Spulenheld gibst du 800 ein. Ab dem Speichern zählt Spulenheld weiter. Ein leeres Feld lässt den Stand unverändert.

Standardmäßig nach 180 Tagen oder 500 erfassten Druckstunden erscheint „Wartung fällig“ im Dashboard und unter „Drucker“. Eingerichtete Benachrichtigungskanäle melden die Fälligkeit ebenfalls. Die Werte sind Richtwerte. Beachte die Wartungsvorgaben deines Modells.

Bis zur ersten bestätigten Wartung zählt das Kaufdatum. Ohne Kaufdatum läuft die Zeit ab der Erfassung in Spulenheld oder dem ersten gespeicherten Druck, falls dieser früher war. Bei vorhandenen Geräten ohne Druckhistorie beginnt sie mit dem Update. Auch fehlgeschlagene Drucke zählen, sobald ihre Endzeit feststeht.

Nach der Wartung unter „Drucker“ beim passenden Gerät „Wartung erledigt“ wählen. Du kannst direkt Notizen zu den Arbeiten eingeben. Erst „Wartung speichern“ bestätigt die Wartung. Das setzt die beiden Wartungszähler zurück. Gesamtstunden, Kaufdatum und Druckverlauf bleiben erhalten. Dafür brauchst du Schreibrechte.

### Wartungshistorie und Nachträge

Öffne unter „Drucker“ am gewünschten Gerät die „Wartungshistorie“. Die neueste Wartung steht oben. „Wartung erledigt“ legt automatisch einen Eintrag mit dem heutigen Datum und dem aktuellen Gesamtstand an.

1. Wähle „Wartung nachtragen“ und gib das Datum der Wartung ein.
2. Trage die gesamten Druckstunden zum Zeitpunkt der Wartung ein. Falls der aktuelle Gesamtstand in Spulenheld zu niedrig ist, korrigiere ihn zuerst unter „Bearbeiten“.
3. Ergänze bei Bedarf Notizen zu den Arbeiten oder Ersatzteilen und wähle „Speichern“.

Nur die jüngste Wartung bestimmt die Erinnerung. Bei mehreren Einträgen am gleichen Tag zählt der höchste Stundenstand. Bei einem Nachtrag mit 720 Stunden und einem aktuellen Stand von 800 Stunden sind seit der Wartung 80 Druckstunden vergangen. Ältere Nachträge ändern den laufenden Wartungszyklus nicht.

Mit Schreibrechten kannst du über „Wartung bearbeiten“ Datum, Gesamtstunden und Notizen korrigieren. „Speichern“ aktualisiert denselben Eintrag. Änderungen an Datum oder Stundenstand berechnen die Erinnerung neu. Eine reine Notizänderung lässt die Zähler unverändert. Mit „Abbrechen“ verwirfst du die Eingabe. Einträge kannst du auch nach Bestätigung löschen.

Wenn du das Datum einer Wartung mit unbekanntem Stundenstand änderst, trage den damaligen Gesamtstand mit ein. Aus älteren Versionen wird die zuletzt bestätigte Wartung übernommen. Der damalige Stundenstand war nicht gespeichert und wird als unbekannt angezeigt.

### Wartungscheckliste pro Drucker

Öffne „Drucker“ → „Bearbeiten“ → „Druckerwartung“. Im Feld „Wartungscheckliste“ steht jede Aufgabe in einer eigenen Zeile. Du kannst bis zu 100 unterschiedliche Aufgaben mit jeweils bis zu 150 Zeichen eintragen. Leere Zeilen werden übersprungen. Speichere die Druckereinstellungen. Zum Entfernen der Checkliste leere das Feld und speichere erneut.

Bei „Wartung erledigt“ und „Wartung nachtragen“ kannst du die durchgeführten Arbeiten abhaken. Jede neue Wartung beginnt mit leeren Kästchen. Die Anzeige „2/3 erledigt“ bedeutet, dass zwei von drei Aufgaben abgehakt sind. Auch wenn einzelne Punkte offen bleiben, setzt „Wartung speichern“ die Wartungszähler zurück.

In der Wartungshistorie erscheinen die erledigten Aufgaben. Unter „Wartung bearbeiten“ kannst du die Häkchen in der damaligen Liste korrigieren. Änderungen der Druckereinstellungen gelten nur für neue Einträge. Frühere Wartungen ohne Checkliste bleiben unverändert.
