import { offerLabels } from "./offerLabels";
import { comfortLabels } from "./comfortLabels";
import { cloudLabels } from "./cloudLabels";
import { catalogLabels } from "./catalogLabels";
import { printerCatalogLabels } from "./printerCatalogLabels";
import { costLabels } from "./costLabels";
import { checkLabels } from "./checkLabels";
import { externalLabels } from "./externalLabels";
import { prusaLabels } from "./prusaLabels";
import { dryingLabels } from "./dryingLabels";
import { accountLabels } from "./accountLabels";
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
export const sections = [
  "spools",
  "products",
  "brands",
  "locations",
  "empties",
] as const;
export type Section = (typeof sections)[number];
export type Value = string | number | boolean | string[] | null;
export type Row = Record<string, Value>;
export type Inventory = Record<Section, Row[]>;
export const fields = {
  spools:
    "product_id location_id initial remaining tare empty_spool status price purchased supplier batch opened dried nfc_id tray_uuid tag_uid notes",
  products:
    "brand_id name material variant color_name colors diameter density minimum shop price barcodes nozzle_min nozzle_max bed_min bed_max drying_temp drying_hours tray_info_idx image_url notes",
  brands: "name tare website",
  locations: "name parent_id description humidity_note dry",
  empties: "name tare notes",
};
export const numeric =
  "product_id location_id brand_id parent_id initial remaining tare minimum price diameter density nozzle_min nozzle_max bed_min bed_max drying_hours drying_temp".split(
    " ",
  );
const labels: Record<string, string> = {
  ...comfortLabels,
  ...offerLabels,
  ...cloudLabels,
  ...catalogLabels,
  ...printerCatalogLabels,
  ...costLabels,
  ...checkLabels,
  ...externalLabels,
  ...prusaLabels,
  ...dryingLabels,
  ...accountLabels,
  planTitle: "Druck planen|Plan a print",
  planHint:
    "Gramm eingeben oder geslicte Bambu-3MF für den AMS-Vorschlag öffnen. Bitte Material, Farbe und Durchmesser abgleichen. Der Bestand bleibt unverändert.|Enter grams or open a sliced Bambu 3MF for AMS suggestions. Verify material, colour and diameter. Stock stays unchanged.",
  planAmount: "Slicer-Verbrauch (g)|Slicer estimate (g)",
  planAll: "Alle Materialien|All materials",
  planFile: "G-Code / 3MF lokal lesen|Read local G-code / 3MF",
  planZipError:
    "Keine lesbaren Plattendaten. Bitte in Bambu Studio slicen und die geslicte Datei als 3MF exportieren.|No readable plate data. Slice in Bambu Studio and export the sliced 3MF file.",
  planManual: "Zurück zur Grammeingabe|Back to manual entry",
  planPlate: "Druckplatte|Build plate",
  planDevice: "Drucker mit AMS|Printer with AMS",
  planMatched: "Passende Spulen|Matching spools",
  planAdvice:
    "Vorschlag anhand der letzten Belegung. Plätze, Farbe und AMS-Eignung vor dem Laden prüfen. Es wird nichts umgebucht.|Based on the last known assignments. Check slots, colour and AMS compatibility before loading. No assignments are changed.",
  planOffline:
    "Kein AMS mit bekannten Plätzen. Die Vorschläge beziehen sich auf den Bestand. Bitte AMS-Eignung prüfen.|No known AMS slots. Suggestions use inventory only. Check AMS compatibility.",
  planKeep: "Geladen lassen|Keep loaded",
  planSwap: "Spule wechseln|Swap spool",
  planLoad: "Einlegen|Load",
  planNoSlot:
    "Kein weiterer verfügbarer AMS-Platz|No additional AMS slot available",
  planNear: "Ähnlicher Farbton, bitte prüfen|Similar shade, please verify",
  planExact: "Gleicher Farbcode|Same colour code",
  planMulti: "Mehrfarbige Spule prüfen|Check multicolour spool",
  planNone:
    "Keine weitere passende Spule mit 1,75 mm verfügbar.|No additional matching 1.75 mm spool available.",
  planReading: "Lese Gewichtsangabe …|Reading weight …",
  planRead:
    "Gewicht übernommen. Bitte Material auswählen.|Weight imported. Please select the material.",
  planError:
    "Keine eindeutige Grammangabe gefunden. Bitte den Verbrauch pro Spule eingeben.|No unambiguous weight in grams found. Enter usage per spool.",
  planInvalid:
    "Bitte mehr als 0 bis 1.000.000 g mit maximal zwei Nachkommastellen eingeben.|Enter more than 0 and up to 1,000,000 g with up to two decimal places.",
  planMore: "Weitere Spulen anzeigen|Show more spools",
  planFit: "Spule mit genug Filament|spool with enough filament",
  planFits: "Spulen mit genug Filament|spools with enough filament",
  planNeed: "Bedarf inkl. Reserve|Required incl. reserve",
  planReserve: "davon Reserve|reserve",
  planLeft: "Nach dem Druck|After printing",
  planNow: "vorhanden|available",
  planMissing: "Es fehlen|Short by",
  planDry: "Trocknung empfohlen|Drying recommended",
  spools: "Spulen|Spools",
  products: "Filamente|Filaments",
  brands: "Marken|Brands",
  locations: "Lagerorte|Locations",
  empties: "Leerspulen|Empty spools",
  emptiesHint:
    "Leergewichte eigener Spulen, etwa selbst gedruckter für Nachfüllsets. Beim Anlegen oder Bearbeiten einer Spule übernimmst du sie per Auswahl. Spätere Änderungen hier gelten nicht für bereits gespeicherte Spulen.|Weights of your own empty spools, such as printed ones for refills. Pick them when adding or editing a spool. Later changes here do not affect spools already saved.",
  ownEmpty: "Eigene Leerspule|Own empty spool",
  empty_spool: "Leerspule|Empty spool",
  pickEmpty: "Leergewicht übernehmen …|Take over its weight …",
  manageEmpties: "Leerspulen verwalten|Manage empty spools",
  firstEmpty:
    "Eigene Leerspule mit Gewicht hinterlegen|Save an own empty spool with its weight",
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
  website: "Webseite|Website",
  tray_uuid: "Bambu-Spulen-ID (RFID)|Bambu spool ID (RFID)",
  tag_uid: "Chip-UID|Tag UID",
  tray_info_idx: "Bambu-Filamentprofil|Bambu filament profile",
  firstColor: "Erste Farbe|First color",
  barcodes:
    "Barcodes (EAN/UPC, kommagetrennt)|Barcodes (EAN/UPC, comma-separated)",
  description: "Beschreibung|Description",
  humidity_note: "Luftfeuchte|Humidity note",
  new: "Neu|New",
  active: "In Benutzung|In use",
  empty: "Leer|Empty",
  archived: "Archiviert|Archived",
  addspools: "Spule anlegen|Add spool",
  tagChoice:
    "Spule mit Tag erkannt. Ordne eine vorhandene Spule zu oder lege eine neue an.|Tagged spool detected. Link an existing spool or create a new one.",
  createFromTag: "Neue Spule aus dem Tag anlegen|Create spool from the tag",
  unloadSlot: "Slot {} entnehmen|Take out of slot {}",
  addbrands: "Marke anlegen|Add brand",
  addproducts: "Filament anlegen|Add filament",
  addlocations: "Lagerort anlegen|Add location",
  addempties: "Leerspule anlegen|Add empty spool",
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
  inStockOnly: "Vorrätig|In stock",
  allStatuses: "Alle Status|All statuses",
  animations: "Animationen|Animations",
  enableMotion: "Animationen einschalten|Enable animations",
  disableMotion: "Animationen ausschalten|Disable animations",
  quickFind: "Schnellsuche|Quick search",
  findHint:
    "Spule, Filament, Ort oder Seite …|Spool, filament, location or page …",
  closeFinder: "Suche schließen|Close search",
  findCut:
    "Weitere Treffer vorhanden. Suche eingrenzen.|More results available. Narrow your search.",
  findEmpty:
    "Keine Treffer. Versuche einen kürzeren Suchbegriff.|No matches. Try a shorter search.",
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
  conflict_duplicate:
    "Ein Eintrag mit diesem Namen oder dieser Kennung existiert schon.|An entry with this name or identifier already exists.",
  conflict_in_use:
    "Der Eintrag wird noch verwendet, etwa von Filamenten oder Spulen.|The entry is still in use, for example by filaments or spools.",
  conflict_cycle:
    "Ein Lagerort kann nicht in sich selbst liegen.|A place cannot lie inside itself.",
  conflict_changed:
    "Jemand hat das inzwischen geändert. Schließe das Formular und öffne es neu.|Someone changed this in the meantime. Close the form and open it again.",
  conflict_slot:
    "Die Spule steckt im Drucker. Entnimm sie zuerst.|The spool is in a printer. Take it out first.",
  conflict_barcode:
    "Dieser Barcode gehört schon zu einem anderen Filament.|This barcode already belongs to another filament.",
  invalidFields: "Bitte prüfen:|Please check:",
  conflict_material:
    "Jedes Material darf nur einmal vorkommen (Groß-/Kleinschreibung zählt nicht).|Each material may appear only once (case does not matter).",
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
  maintenanceDue: "Wartung fällig|Maintenance due",
  service_checklist: "Wartungscheckliste|Maintenance checklist",
  checklistHelp:
    "Eine Aufgabe pro Zeile. Leer lassen, wenn keine Checkliste benötigt wird.|One task per line. Leave blank if no checklist is needed.",
  checklistExample:
    "Führungen reinigen\nRiemenspannung prüfen|Clean rails\nCheck belt tension",
  checklistLimit:
    "Maximal 100 unterschiedliche Aufgaben mit jeweils bis zu 150 Zeichen.|Enter up to 100 distinct tasks of up to 150 characters each.",
  checklistDone: "erledigt|completed",
  checklistPartial:
    "Auch bei offenen Punkten setzt das Speichern beide Wartungszähler zurück.|Saving resets both maintenance counters even if tasks remain open.",
  conflict_service_checklist:
    "Die Checkliste hat sich geändert. Öffne das Formular erneut und prüfe die Aufgaben.|The checklist changed. Reopen the form and review the tasks.",
  serviceHistory: "Wartungshistorie|Maintenance history",
  serviceAdd: "Wartung nachtragen|Add past maintenance",
  serviceEmpty: "Noch keine Wartung erfasst.|No maintenance recorded yet.",
  serviceGone:
    "Der bearbeitete Eintrag wurde inzwischen gelöscht.|The entry being edited was deleted in the meantime.",
  serviceDate: "Wartungsdatum|Service date",
  serviceMeter:
    "Druckstunden bei Wartung (gesamt)|Total print hours at service",
  serviceUnknown: "Stundenstand unbekannt|Hour reading unknown",
  serviceDelete:
    "Wartung löschen und Erinnerung neu berechnen?|Delete this entry and recalculate the reminder?",
  conflict_service_date:
    "Das Datum muss zwischen Kaufdatum und heute liegen.|Choose a date between purchase and today.",
  conflict_service_hours:
    "Der Stundenstand übersteigt den aktuellen Gesamtstand. Bitte prüfe die Druckereinstellungen.|Reading exceeds the current total. Check the printer settings.",
  serviceSettings: "Druckerwartung|Printer maintenance",
  service_days: "Wartungsintervall (Tage)|Maintenance interval (days)",
  service_hours:
    "Wartungsintervall (Druckstunden)|Maintenance interval (print hours)",
  meterHours: "Bisherige Druckstunden (gesamt)|Current print hours (total)",
  meterHelp:
    "Nur zum Korrigieren eintragen. Der Gesamtstand enthält bereits erfasste Drucke. Ab dem Speichern zählt Spulenheld weiter.|Enter a reading only to correct the total. Include previously recorded prints. Tracking resumes from this reading when saved.",
  totalHours: "Gesamt|Total",
  sincePurchase: "Seit Kauf|Since purchase",
  maintenanceStart: "Seit Erfassung|Since tracking began",
  maintenanceLast: "Seit letzter Wartung|Since last maintenance",
  maintenanceDays: "Tage|days",
  maintenanceHours: "Druckstunden|print hours",
  maintenanceDone: "Wartung erledigt|Maintenance completed",
  serviceEdit: "Wartung bearbeiten|Edit maintenance",
  serviceSave: "Wartung speichern|Save maintenance",
  serviceOptionalNotes: "Notizen (optional)|Notes (optional)",
  conflict_service_reading:
    "Bitte gib für das geänderte Datum auch den damaligen Stundenstand an.|Enter the meter reading for the revised date.",
  maintenanceConfirm:
    "Wartung jetzt eintragen und beide Zähler zurücksetzen?|Record maintenance now and reset both counters?",
  setupStart: "Start|Start",
  setupLink: "Verbindung|Connection",
  setupNext: "Weiter|Next",
  closeSetup: "Assistent schließen|Close wizard",
  discardSetup:
    "Eingaben verwerfen und den Assistenten schließen?|Discard your input and close the wizard?",
  printerDetails: "Druckerdaten|Printer details",
  printerReview: "Prüfen|Review",
  setup_model:
    "Welchen Drucker möchtest du hinzufügen?|Which printer would you like to add?",
  setup_connection:
    "Wie möchtest du den Drucker nutzen?|How would you like to use this printer?",
  setup_printerDetails: "Gib die Druckerdaten ein|Enter your printer details",
  setup_printerReview:
    "Prüfe deine Angaben und Optionen|Review your details and options",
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
/** Window event fired when the server no longer accepts the sign-in. */
export const EXPIRED = "spulenheld:expired";

/** A number in the page language, such as "1,75". */
export const number = (value: number, digits = 3) =>
  value.toLocaleString(document.documentElement.lang || undefined, {
    maximumFractionDigits: digits,
  });

/** A weight in grams in the page language, such as "12,5 g". */
export const grams = (value: number) => number(value, 2) + " g";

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
    /^(session|brands|locations|products|spools|empties|overview|printers|spools\/\d+\/events)$/.test(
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
    // fetch reports an unreachable server as a TypeError in the browser's words.
    throw error instanceof TypeError ? new Error(t("unreachable")) : error;
  }
  // An expired sign-in asks for the password again without leaving the page,
  // so open forms keep their input.
  if (
    res.status === 401 &&
    !["login", "setup", "account/password"].includes(path)
  ) {
    clearCache();
    window.dispatchEvent(new Event(EXPIRED));
  }
  if (!res.ok) {
    // Cloud, catalog and conflict errors carry a translatable detail such
    // as "cloud_blocked"; invalid input lists the fields.
    const body = await res.json().catch(() => null);
    const detail = body?.detail;
    const fields: unknown = body?.fields;
    if (res.status === 422 && Array.isArray(fields) && fields.length)
      throw new Error(
        t("invalidFields") +
          " " +
          fields.map((f) => t(String(f)).replace(/ \(.*\)$/, "")).join(", "),
      );
    throw new Error(
      t(
        typeof detail === "string" &&
          /^(cloud|catalog|conflict)_/.test(detail) &&
          detail in labels
          ? detail
          : res.status === 409
            ? "conflict"
            : res.status === 429
              ? "tooManyTries"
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
/** A place and every place inside it, at any depth. */
export function within(data: Inventory, id: Value): Set<number> {
  const ids = new Set<number>([Number(id)]);
  for (let grew = true; grew;) {
    grew = false;
    for (const l of data.locations)
      if (!ids.has(Number(l.id)) && ids.has(Number(l.parent_id))) {
        ids.add(Number(l.id));
        grew = true;
      }
  }
  return ids;
}

/** An image address the page may load: http(s) only, never script or data. */
export function safeImage(url: unknown): string | undefined {
  try {
    const parsed = new URL(String(url));
    return ["http:", "https:"].includes(parsed.protocol)
      ? parsed.href
      : undefined;
  } catch {
    return undefined;
  }
}

/** A link target the page may open: http(s) only, never script or data. */
export const safeLink = safeImage;

/** Whether a text contains every word of a search, in any order and case. */
export function matches(text: string, query: string) {
  const value = text.toLowerCase();
  return query
    .toLowerCase()
    .split(/\s+/)
    .every((word) => value.includes(word));
}

/** Spools that count as stock: usable and not empty, the dashboard's rule. */
export const inStock = (r: Row) =>
  !["archived", "empty"].includes(String(r.status)) && Number(r.remaining) > 0;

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
  if (k === "brands" || k === "empties") return String(r.name);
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
