// German|English labels for printers that book usage over their own address.
export const externalLabels = {
  modeExternal: "Klipper / OctoPrint|Klipper / OctoPrint",
  externalPros:
    "Moonraker (Fluidd, Mainsail) oder OctoPrint melden den Verbrauch während des Drucks. Für jeden Hersteller, ohne Zugangsdaten.|Moonraker (Fluidd, Mainsail) or OctoPrint report usage while printing. Works for every manufacturer, without credentials.",
  externalCons:
    "Kein Druckstatus und keine AMS-Daten. Die Adresse braucht keine Anmeldung: Wer sie kennt, kann Spulen lesen und Verbrauch buchen. Nur im vertrauenswürdigen LAN verwenden.|No print status or AMS data. The address needs no login: anyone who knows it can read spools and book usage. Use only on a trusted LAN.",
  externalVia: "über Klipper / OctoPrint|via Klipper / OctoPrint",
  externalGuide:
    "Nach dem Speichern zeigt die Druckerkarte eine Adresse. Trage sie in Moonraker oder im OctoPrint-Plugin „Spoolman“ als Server ein. Danach wählst du die Spule in Fluidd, Mainsail oder OctoPrint aus.|After saving, the printer card shows an address. Enter it as the server in Moonraker or in the OctoPrint plugin “Spoolman”. Then pick the spool in Fluidd, Mainsail or OctoPrint.",
  externalAddress:
    "Adresse für Klipper / OctoPrint|Address for Klipper / OctoPrint",
  externalMoonraker:
    "In moonraker.conf eintragen und Moonraker neu starten:|Add to moonraker.conf and restart Moonraker:",
  externalOctoPrint:
    "OctoPrint: Plugin „Spoolman“ installieren und die Adresse als Server-URL eintragen.|OctoPrint: install the plugin “Spoolman” and enter the address as server URL.",
  externalCopy: "Adresse kopieren|Copy address",
  externalCopied: "Kopiert|Copied",
  externalRenew: "Adresse neu erzeugen|New address",
  externalRenewConfirm:
    "Die bisherige Adresse funktioniert danach nicht mehr. In Moonraker bzw. OctoPrint musst du die neue eintragen. Fortfahren?|The current address stops working. You need to enter the new one in Moonraker or OctoPrint. Continue?",
  externalAdminOnly:
    "Die Adresse sehen nur Admins.|Only admins can see the address.",
  externalBooking:
    "Verbrauch wird pro Spule gesammelt gebucht und erscheint im Verlauf der Spule mit diesem Drucker.|Usage is collected per spool and shows up in the spool's history with this printer.",
  externalConnected: "Moonraker ist verbunden|Moonraker is connected",
  externalWaiting:
    "Noch keine Verbindung von Moonraker (OctoPrint verbindet sich nur beim Buchen)|No Moonraker connection yet (OctoPrint only connects to book)",
  externalLast: "letzte Buchung|last booking",
  externalLocal:
    "Diese Adresse nutzt localhost, das erreicht der Drucker nicht. Öffne Spulenheld über seine Netzwerkadresse oder setze PUBLIC_URL.|This address uses localhost, which the printer cannot reach. Open Spulenheld by its network address or set PUBLIC_URL.",
};
