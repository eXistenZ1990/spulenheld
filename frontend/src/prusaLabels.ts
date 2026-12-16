// German|English labels for Prusa printers connected over PrusaLink.
export const prusaLabels = {
  modePrusa: "PrusaLink|PrusaLink",
  prusalinkPros:
    "Spulenheld fragt den Prusa-Drucker im LAN ab: Druckstatus, Aufträge, Prüfung beim Druckstart und Verbrauch aus den Dateidaten. Keine Cloud nötig.|Spulenheld polls the Prusa printer on your LAN: print status, jobs, the check at print start and usage from the file data. No cloud needed.",
  prusalinkCons:
    "Nur ein Werkzeug (kein MMU3 oder XL-Mehrwerkzeug). Welche Spule eingelegt ist, trägst du selbst ein.|One tool only (no MMU3 or XL multi-tool). You enter which spool is loaded yourself.",
  prusaGuide:
    "Am Drucker unter Einstellungen → Netzwerk → PrusaLink stehen Benutzer und Passwort. Ältere PrusaLink-Installationen nutzen einen API-Key: dann das Benutzerfeld leeren.|On the printer, Settings → Network → PrusaLink shows user and password. Older PrusaLink installations use an API key: leave the user field empty then.",
  prusaHost:
    "IP oder Hostname, optional mit Port|IP or hostname, optional port",
  prusaLogin: "Benutzer|User",
  prusaSecret: "Passwort oder API-Key|Password or API key",
  prusaPlain:
    "PrusaLink läuft meist über unverschlüsseltes HTTP. Mit Benutzer und Passwort (Digest) geht das Passwort nicht im Klartext über das Netz, ein API-Key dagegen schon.|PrusaLink usually runs over plain HTTP. With user and password (Digest) the password does not cross the network in clear text; an API key does.",
  prusaProbe: "Verbindung testen|Test connection",
  prusaProbeOk: "Verbunden|Connected",
  prusaProbeAuth:
    "Benutzer, Passwort oder API-Key abgelehnt.|User, password or API key refused.",
  prusaProbeUnreachable:
    "Drucker nicht erreichbar. Adresse prüfen und PrusaLink am Drucker einschalten.|Printer not reachable. Check the address and enable PrusaLink on the printer.",
  prusaProbeOther:
    "Der Drucker meldet ein anderes Modell als ausgewählt.|The printer reports a different model than selected.",
  prusaProbeMmu:
    "Ein MMU ist angeschlossen. Spulenheld bucht den ganzen Verbrauch auf die eingelegte Spule.|An MMU is attached. Spulenheld books all usage to the loaded spool.",
  prusaUnit: "Eingelegte Spule|Loaded spool",
  prusaPick:
    "Feld anklicken und die eingelegte Spule wählen.|Click the bay and pick the loaded spool.",
  prusaUnload: "Spule entnehmen|Take spool out",
  prusaNozzle: "Düse|Nozzle",
  prusaBed: "Bett|Bed",
  prusa_IDLE: "Bereit|Idle",
  prusa_READY: "Bereit|Ready",
  prusa_BUSY: "Beschäftigt|Busy",
  prusa_PRINTING: "Druckt|Printing",
  prusa_PAUSED: "Pausiert|Paused",
  prusa_FINISHED: "Fertig|Finished",
  prusa_STOPPED: "Abgebrochen|Stopped",
  prusa_ERROR: "Fehler|Error",
  prusa_ATTENTION: "Braucht Aufmerksamkeit|Needs attention",
};
