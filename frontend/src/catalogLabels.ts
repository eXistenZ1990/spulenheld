// German|English labels for the filament catalog picker.
export const catalogLabels = {
  catalogTitle:
    "Aus dem Filament-Katalog wählen|Choose from the filament catalog",
  catalogManual:
    "Nicht dabei? Filament manuell anlegen|Not listed? Add a filament manually",
  catalogMaker: "Hersteller|Manufacturer",
  catalogAllMakers: "Alle Hersteller|All manufacturers",
  catalogChooseMaker: "Hersteller wählen|Choose a manufacturer",
  catalogSteps:
    "Hersteller, Filamentart und Farbe wählen – oder direkt suchen.|Choose manufacturer, filament type and color – or search directly.",
  catalogLine: "Filamentart|Filament type",
  catalogChooseLine: "Filamentart wählen|Choose a filament type",
  catalogColors: "Farben|Colors",
  catalogSearch: "Filament suchen|Search filaments",
  catalogHint: "z. B. PLA Matte Schwarz|e.g. PLA Matte Black",
  catalogResults: "Treffer im Katalog|Catalog matches",
  catalogMore:
    "Weitere Treffer – Suche verfeinern|More matches – refine your search",
  catalogPicked: "Übernommen|Selected",
  catalogEmpty:
    "Der Katalog ist noch nicht geladen. Filament manuell anlegen oder später erneut versuchen.|The catalog has not been loaded yet. Add a filament manually or try again later.",
  catalogMoreMakers:
    "Weitere Hersteller aus dem Katalog|More manufacturers from the catalog",
  catalogMakersHint:
    "Diese Hersteller kennt Spulenheld schon. Ein Klick startet eine neue Spule, die Marke entsteht dabei automatisch. Von Hand legst du nur Marken an, die hier fehlen.|Spulenheld already knows these manufacturers. Choose one to start a new spool; its brand is added automatically. Only add brands by hand that are missing here.",
  catalogFilaments: "Filamente aus dem Katalog|Filaments from the catalog",
  catalogFilamentsHint:
    "Ein Klick auf eine Farbe übernimmt das Filament samt Marke in deine Liste. Die Suche oben findet auch Katalog-Filamente.|Choose a color to add the filament and its brand to your list. The search above also finds catalog filaments.",
  catalogEntries: "Filamente|filaments",
  catalogSource: "Daten|Data",
  catalogSynced: "Stand|Updated",
  catalogRefresh: "Jetzt aktualisieren|Update now",
  catalogFailed: "Letzte Aktualisierung fehlgeschlagen|Last update failed",
  catalogForce: "Trotzdem übernehmen|Accept anyway",
  catalog_stale:
    "Der Eintrag wurde inzwischen aktualisiert. Bitte erneut auswählen.|The entry has been updated in the meantime. Please choose again.",
  catalog_disabled:
    "Der Filament-Katalog ist abgeschaltet.|The filament catalog is turned off.",
  catalog_busy:
    "Der Katalog wird gerade aktualisiert.|The catalog is being updated.",
};

// The catalog feeds are English. Common German color words in a search are
// translated, so "PLA Matte Schwarz" finds "PLA Matte Black".
const COLOR_WORDS: Record<string, string> = {
  schwarz: "black",
  weiß: "white",
  weiss: "white",
  rot: "red",
  blau: "blue",
  grün: "green",
  gruen: "green",
  gelb: "yellow",
  grau: "gray",
  braun: "brown",
  lila: "purple",
  violett: "purple",
  rosa: "pink",
  silber: "silver",
  türkis: "turquoise",
  tuerkis: "turquoise",
};
const SHADES: Record<string, string> = { dunkel: "dark", hell: "light" };

function englishWord(word: string): string {
  const lower = word.toLocaleLowerCase("de");
  if (COLOR_WORDS[lower]) return COLOR_WORDS[lower];
  for (const [shade, english] of Object.entries(SHADES)) {
    const color = COLOR_WORDS[lower.slice(shade.length)];
    if (lower.startsWith(shade) && color) return `${english} ${color}`;
  }
  return word;
}

export function englishColors(query: string): string {
  return query.split(/\s+/).filter(Boolean).map(englishWord).join(" ");
}
