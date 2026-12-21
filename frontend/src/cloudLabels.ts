// German|English labels for the connection modes and Bambu Cloud setup.
export const cloudLabels = {
  connection: "Verbindungsart|Connection",
  modeLocal:
    "Lokal (LAN-Only + Developer Mode)|Local (LAN Only + Developer Mode)",
  modeCloud: "Bambu Cloud (nur lesen)|Bambu Cloud (read-only)",
  localPros:
    "Schnell und ohne Internet. Verbrauch wird automatisch aus den Druckdateien gebucht. Keine Abhängigkeit von Bambu-Servern.|Fast and works without internet. Usage is booked automatically from the print files. No dependency on Bambu servers.",
  localCons:
    "Der Drucker muss in LAN-Only und, falls vorhanden, Developer Mode laufen. Bambu Handy und Fernzugriff entfallen dann. IP und Zugangscode nötig, nur im selben Netz.|The printer must run in LAN Only and, where available, Developer Mode. Bambu Handy and remote access stop working. Needs IP and access code, same network only.",
  cloudPros:
    "Der Drucker bleibt mit Bambu Cloud und Bambu Handy verbunden. Kein Developer Mode und keine IP nötig.|The printer stays connected to Bambu Cloud and Bambu Handy. No Developer Mode or IP needed.",
  cloudCons:
    "Daten laufen über Bambu-Server und Internet. Vollständiger Status höchstens alle 5 Minuten. Verbrauch muss manuell bestätigt werden. Inoffizielle Schnittstelle: Bambu kann den Zugang drosseln oder sperren. Spulenheld liest nur und sendet keine Steuerbefehle.|Data goes through Bambu servers and the internet. Full status at most every 5 minutes. Usage needs manual confirmation. Unofficial interface: Bambu may throttle or block access. Spulenheld only reads and never sends control commands.",
  pros: "Vorteile|Pros",
  cons: "Nachteile|Cons",
  cloudAccount: "Bambu-Konto|Bambu account",
  cloudNewAccount:
    "Bestehendes Bambu-Konto verbinden|Connect an existing Bambu account",
  cloudEmail: "E-Mail|Email",
  cloudPassword: "Passwort|Password",
  cloudRegion: "Region|Region",
  cloudRegionEu: "Europa|Europe",
  cloudRegionUs: "Nordamerika / weltweit|North America / global",
  cloudRegionCn: "China|China",
  cloudCode: "Bestätigungscode aus der E-Mail|Verification code from email",
  cloudCodeSent:
    "Bambu hat dir einen Bestätigungscode per E-Mail geschickt.|Bambu sent you a verification code by email.",
  cloudSignIn: "Anmelden|Sign in",
  cloudPasswordNote:
    "Das Passwort wird nur zur Anmeldung an Bambu weitergegeben und nicht gespeichert. Gespeichert wird ein verschlüsseltes Token.|Your password is only passed to Bambu to sign in and is never stored. An encrypted token is stored instead.",
  cloudImport: "Aus Bambu Cloud übernehmen|Import from Bambu Cloud",
  cloudImportHint:
    "Drucker aus deinem Konto wählen. Modell, Name und Seriennummer werden übernommen.|Choose a printer from your account to fill in its model, name and serial number.",
  cloudChoose:
    "Wähle dein Bambu-Konto und lade deine Drucker|Choose your Bambu account and load your printers",
  cloudDevices: "Drucker aus dem Konto laden|Load printers from account",
  cloudNoFiles:
    "Im Cloud-Modus werden keine Druckdateien vom Drucker geladen. Verbrauch nach dem Druck unter Druckaufträge bestätigen.|Cloud mode does not download print files. Confirm usage under print jobs after printing.",
  cloudSerialHint:
    "Seriennummer in Bambu Handy oder am Drucker unter Gerät → Informationen.|Serial number in Bambu Handy or on the printer under Device → About.",
  cloud_code: "Bestätigungscode eingeben|Enter verification code",
  cloud_credentials:
    "Bambu hat die Anmeldung abgelehnt. E-Mail, Passwort oder Code prüfen.|Bambu rejected the sign-in. Check email, password or code.",
  cloud_tfa:
    "Konten mit Zwei-Faktor-Authentifizierung per App werden noch nicht unterstützt.|Accounts with app-based two-factor authentication are not supported yet.",
  cloud_expired:
    "Bambu-Anmeldung abgelaufen. Bitte im Drucker-Assistenten neu anmelden.|Bambu sign-in expired. Please sign in again in the printer wizard.",
  cloud_blocked:
    "Bambu Cloud hat den Zugriff vorübergehend gesperrt oder gedrosselt. Spulenheld wartet automatisch.|Bambu Cloud temporarily blocked or throttled access. Spulenheld waits automatically.",
  cloud_wait:
    "Bitte kurz warten, bevor du es erneut versuchst.|Please wait a moment before trying again.",
  cloud_error:
    "Bambu Cloud nicht erreichbar. Neuer Versuch folgt automatisch.|Bambu Cloud unreachable. Retrying automatically.",
  cloud_offline: "Cloud getrennt|Cloud disconnected",
  cloudRetry: "Nächster Versuch|Next attempt",
  cloudVia: "über Bambu Cloud|via Bambu Cloud",
  cloudRemove: "Konto entfernen|Remove account",
  cloudRemoveConfirm:
    "Bambu-Konto entfernen? Die gespeicherten Zugangsdaten werden gelöscht.|Remove this Bambu account? Its stored tokens are deleted.",
  cloudRemoveInUse:
    "Drucker nutzen dieses Konto noch. Stelle sie zuerst auf eine andere Verbindung um.|Printers still use this account. Switch them to another connection first.",
};
