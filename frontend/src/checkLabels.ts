// German|English UI strings for the filament check at print start.
export const checkLabels: Record<string, string> = {
  checkOk: "Filament reicht|Enough filament",
  checkShort: "Filament reicht nicht|Not enough filament",
  checkBackup: "Knapp, Ersatzspule im AMS|Short, spare spool in the AMS",
  checkUnknown: "Nicht prüfbar|Cannot check",
  checkFile: "Druckdatei nicht lesbar|Print file not readable",
  checkSlot: "Filament keiner Spule zugeordnet|Filament not matched to a spool",
  checkError: "Prüfung fehlgeschlagen|Check failed",
  checkNeed:
    "{spool}: {remaining} g da, {needed} g gebraucht|{spool}: {remaining} g left, {needed} g needed",
  checkSpare: "Ersatz: {spools}|Spare: {spools}",
  reserve_pct: "Reserve beim Druckstart (%)|Reserve at print start (%)",
  reserve_grams:
    "Mindestreserve beim Druckstart (g)|Minimum reserve at print start (g)",
};
