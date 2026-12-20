import { comfortLabels } from "./comfortLabels";
import { cloudLabels } from "./cloudLabels";
import { catalogLabels } from "./catalogLabels";
import { printerCatalogLabels } from "./printerCatalogLabels";
import { costLabels } from "./costLabels";
import { checkLabels } from "./checkLabels";
import { externalLabels } from "./externalLabels";
import { prusaLabels } from "./prusaLabels";
import { dryingLabels } from "./dryingLabels";
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
export const sections = ["spools", "products", "brands", "locations"] as const;
export type Section = (typeof sections)[number];
export type Value = string | number | boolean | string[] | null;
export type Row = Record<string, Value>;
export type Inventory = Record<Section, Row[]>;
export const fields = {
  spools:
    "product_id location_id initial remaining tare status price purchased supplier batch opened dried nfc_id tray_uuid tag_uid notes",
  products:
    "brand_id name material variant color_name colors diameter density minimum shop price barcodes nozzle_min nozzle_max bed_min bed_max drying_temp drying_hours tray_info_idx image_url notes",
  brands: "name tare website",
  locations: "name parent_id description humidity_note dry",
};
export const numeric =
  "product_id location_id brand_id parent_id initial remaining tare minimum price diameter density nozzle_min nozzle_max bed_min bed_max drying_hours drying_temp".split(
    " ",
  );
const labels: Record<string, string> = {
  ...comfortLabels,
  ...cloudLabels,
  ...catalogLabels,
  ...printerCatalogLabels,
  ...costLabels,
  ...checkLabels,
  ...externalLabels,
  ...prusaLabels,
  ...dryingLabels,
  spools: "Spulen|Spools",
  products: "Filamente|Filaments",
  brands: "Marken|Brands",
  locations: "Lagerorte|Locations",
  product_id: "Filament|Filament",
  location_id: "Lagerort|Location",
  brand_id: "Marke|Brand",
  parent_id: "Übergeordneter Ort|Parent location",
  initial: "Nettogewicht neu (g)|Initial weight (g)",
  remaining: "Restgewicht (g)|Remaining (g)",
  tare: "Leergewicht (g)|Tare (g)",
  status: "Status|Status",
  price: "Preis (€)|Price (€)",
  purchased: "Kaufdatum|Purchase date",
  supplier: "Lieferant|Supplier",
  batch: "Charge|Batch",
  opened: "Geöffnet am|Opened",
  dried: "Zuletzt getrocknet|Last dried",
  nfc_id: "NFC-ID|NFC ID",
  notes: "Notizen|Notes",
  name: "Name|Name",
  material: "Material|Material",
  variant: "Variante|Variant",
  color_name: "Farbname|Color name",
  colors: "Farben (Hex, kommagetrennt)|Colors (hex, comma-separated)",
  diameter: "Durchmesser (mm)|Diameter (mm)",
  density: "Dichte (g/cm³)|Density (g/cm³)",
  nozzle_min: "Düse min. (°C)|Nozzle min (°C)",
  nozzle_max: "Düse max. (°C)|Nozzle max (°C)",
  bed_min: "Bett min. (°C)|Bed min (°C)",
  bed_max: "Bett max. (°C)|Bed max (°C)",
  drying_temp: "Trocknung (°C)|Drying (°C)",
  drying_hours: "Trocknung (h)|Drying (h)",
  image_url: "Bild-URL|Image URL",
  barcodes:
    "Barcodes (EAN/UPC, kommagetrennt)|Barcodes (EAN/UPC, comma-separated)",
  description: "Beschreibung|Description",
  humidity_note: "Luftfeuchte|Humidity note",
  new: "Neu|New",
  active: "In Benutzung|In use",
  empty: "Leer|Empty",
  archived: "Archiviert|Archived",
  addspools: "Spule anlegen|Add spool",
  addbrands: "Marke anlegen|Add brand",
  addproducts: "Filament anlegen|Add filament",
  addlocations: "Lagerort anlegen|Add location",
  setup: "Admin-Konto erstellen|Create admin account",
  firstSetup: "Ersteinrichtung|Initial setup",
  access: "Anmeldung|Sign in",
  returning: "Willkommen zurück|Welcome back",
  signInHint:
    "Melde dich an, um deinen Filamentbestand zu verwalten.|Sign in to manage your filament inventory.",
  maskInput: "Zeichen verbergen|Hide characters",
  revealInput: "Zeichen anzeigen|Show characters",
  welcome: "Willkommen bei Spulenheld|Welcome to Spulenheld",
  intro:
    "Richte das erste Konto für deinen Filamentbestand ein.|Set up the first account for your filament inventory.",
  login: "Anmelden|Sign in",
  username: "Benutzername|Username",
  password: "Passwort|Password",
  hint: "Mindestens 10 Zeichen|At least 10 characters",
  logout: "Abmelden|Sign out",
  allMaterials: "Alle Materialien|All materials",
  search: "Suchen …|Search …",
  edit: "Bearbeiten|Edit",
  save: "Speichern|Save",
  cancel: "Abbrechen|Cancel",
  remove: "Löschen|Delete",
  confirm: "Endgültig löschen?|Delete permanently?",
  error:
    "Speichern fehlgeschlagen. Prüfe deine Eingaben.|Could not save. Check your input.",
  conflict:
    "Eintrag ist doppelt, wird verwendet oder erzeugt einen Kreislauf.|Duplicate, referenced entry or circular link.",
  failed: "Daten konnten nicht geladen werden.|Unable to load data.",
  retry: "Erneut versuchen|Retry",
  auth: "Anmeldung fehlgeschlagen.|Sign-in failed.",
  none: "Keine Treffer|No matches",
  start: "Noch keine Einträge|No entries yet",
  first:
    "Lege zuerst die benötigten Stammdaten an.|Create the required records first.",
  unassigned: "Nicht zugeordnet|Unassigned",
  gross: "Bruttogewicht (g)|Gross weight (g)",
  copy: "Duplizieren|Duplicate",
  back: "Zurück|Back",
  stock: "Bestand|Inventory",
  length: "Restlänge|Remaining length",
  invalid: "Gewicht unter Tara|Weight below tare",
  missing: "Eintrag nicht gefunden|Record not found",
  language: "Sprache|Language",
  more: "Weitere Angaben|More details",
  total: "Restbestand|Remaining stock",
  grid: "Kacheln|Grid",
  list: "Liste|List",
  loading: "Lädt …|Loading …",
  printers: "Drucker|Printers",
  addPrinter: "Drucker hinzufügen|Add printer",
  model: "Modell|Model",
  serial: "Seriennummer|Serial number",
  host: "IP oder Hostname|IP or hostname",
  code: "Zugangscode|Access code",
  extruders: "Extruder|Extruders",
  verify:
    "Zertifikat beim ersten Kontakt speichern und prüfen|Trust the first certificate and pin it",
  reset: "Gespeichertes Zertifikat zurücksetzen|Reset pinned certificate",
  use_remain:
    "RFID-Restgewicht aus Schätzwerten aktualisieren|Update RFID weight from estimates",
  scan: "Im LAN suchen|Search LAN",
  offline: "Offline|Offline",
  online: "Online|Online",
  auth_error: "Zugangscode abgelehnt|Authentication failed",
  cert_error: "Zertifikatsfehler|Certificate error",
  config_error: "Konfiguration prüfen|Check configuration",
  external: "Externe Spule|External spool",
  unknown: "Unbekannte Spule – bitte zuordnen|Unknown spool – assign now",
  detected: "Neue Bambu-Spule erkannt|New Bambu spool detected",
  recent: "Zuletzt entnommen|Recently removed",
  putBack: "Wohin zurücklegen?|Return to which location?",
  suggestions:
    "Vorschläge nach Material und Farbe|Suggestions by material and color",
  current: "Aktiv|Active",
  humidity: "Feuchtestufe|Humidity level",
  noUnit: "Noch keine AMS-Daten|No AMS data yet",
  manual: "Manuelle Einrichtung|Manual setup",
  guide:
    "Am Drucker unter Netzwerk den LAN-Only-Modus und, falls verfügbar, den Developer Mode aktivieren. Der Drucker trennt die Cloud-Verbindung und öffnet lokale Dienste. Nur im vertrauenswürdigen LAN verwenden.|Enable LAN Only and, where available, Developer Mode in the printer network settings. This disconnects cloud services and opens local services. Use only on a trusted LAN.",
  where:
    "IP und Zugangscode stehen unter Netzwerk oder LAN. Die Seriennummer findest du unter Gerät → Informationen. Menübezeichnungen variieren je nach Modell.|Find the IP and access code under Network or LAN. Find the serial number under Device → About. Menu labels vary by model.",
  noDiscovery:
    "LAN-Suche deaktiviert. Für Docker-Discovery den Host-Netzwerkmodus und DISCOVERY=1 verwenden.|LAN search disabled. Docker discovery requires host networking and DISCOVERY=1.",
  insecure:
    "Ohne Zertifikatsprüfung kann der Zugangscode abgefangen werden.|Without certificate checks the access code could be intercepted.",
  keep: "Leer lassen, um den Code zu behalten|Leave blank to keep the code",
  connect: "Verbindung wird hergestellt …|Connecting …",
  loaded: "Im Drucker|In printer",
  changeCode:
    "Bei Adresswechsel, Zurücksetzen oder Abschalten der Prüfung Code erneut eingeben.|Re-enter the code when changing the address, resetting or disabling verification.",
  slot: "Platz|Slot",
  color: "Farbe|Color",
};
const dictionary = (index: number) =>
  Object.fromEntries(
    Object.entries(labels).map(([k, v]) => [k, v.split("|")[index]]),
  );
i18n.use(initReactI18next).init({
  lng: localStorage.lang || "de",
  fallbackLng: "de",
  resources: {
    de: { translation: dictionary(0) },
    en: { translation: dictionary(1) },
  },
  interpolation: { escapeValue: false },
});
export const t = (key: string): string => i18n.t(key);
export function clearCache() {
  for (const key of Object.keys(localStorage))
    if (key.startsWith("sh:") || key === "offlineUser")
      localStorage.removeItem(key);
}
export async function api(
  path: string,
  method = "GET",
  body?: object,
  signal?: AbortSignal,
) {
  const cacheable =
    method === "GET" &&
    /^(session|brands|locations|products|spools|overview|printers|spools\/\d+\/events)$/.test(
      path,
    );
  let res: Response;
  try {
    res = await fetch("/api/v1/" + path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (cacheable && localStorage.offlineUser && localStorage["sh:" + path]) {
      const saved = JSON.parse(localStorage["sh:" + path]);
      if (path === "session")
        return {
          ...saved,
          offline: true,
          user: { ...saved.user, role: "reader" },
        };
      if (path === "printers")
        for (const printer of saved.printers) printer.status = "offline";
      return saved;
    }
    throw error;
  }
  if (res.status === 401 && path !== "login") {
    clearCache();
    location.reload();
  }
  if (!res.ok) {
    // Cloud and catalog errors carry a translatable detail such as "cloud_blocked".
    const detail = await res
      .json()
      .then((body) => body?.detail)
      .catch(() => null);
    throw new Error(
      t(
        typeof detail === "string" && /^(cloud|catalog)_/.test(detail)
          ? detail
          : res.status === 409
            ? "conflict"
            : res.status === 401
              ? "auth"
              : "error",
      ),
    );
  }
  const result = res.status === 204 ? null : await res.json();
  if (
    path === "logout" ||
    (path === "session" && result.user?.username !== localStorage.offlineUser)
  )
    clearCache();
  if (cacheable && localStorage.offlineUser) {
    try {
      localStorage["sh:" + path] = JSON.stringify(result);
    } catch {
      clearCache();
      window.alert(t("cacheFull"));
    }
  }
  return result;
}
export function lookup(data: Inventory, k: Section, id: Value) {
  return data[k].find((r) => r.id === Number(id));
}
export function place(data: Inventory, id: Value): string {
  const row = lookup(data, "locations", id);
  return row
    ? (row.parent_id ? place(data, row.parent_id) + " / " : "") + row.name
    : t("unassigned");
}
export function title(data: Inventory, k: Section, r: Row): string {
  if (k === "locations") return place(data, r.id);
  if (k === "brands") return String(r.name);
  const p = k === "products" ? r : lookup(data, "products", r.product_id);
  return [
    lookup(data, "brands", p?.brand_id ?? null)?.name,
    p?.name,
    p?.material,
    p?.variant,
    p?.color_name,
  ]
    .filter(Boolean)
    .join(" · ");
}
/** Server timestamps are naive UTC; format them in the UI language. */
export const date = (v: string) =>
  new Date(v + "Z").toLocaleString(document.documentElement.lang || undefined, {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
