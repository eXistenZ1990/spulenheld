package de.spulenheld

import androidx.activity.compose.BackHandler
import androidx.camera.core.ExperimentalGetImage
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import java.text.NumberFormat
import java.time.LocalDate
import java.util.Locale
import kotlin.math.PI
import kotlin.math.roundToInt

fun String.decimal() = replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() && it >= 0 && it <= 10000000 }
fun Double.display() = toString().removeSuffix(".0")
fun net(gross: String, tare: String): Double? {
    val value = gross.decimal() ?: return null
    return (value - (tare.decimal() ?: return null)).takeIf { it >= 0 }
}

/** A new spool is full, so its remaining weight follows the initial one; an existing spool keeps its measured weight. */
fun remainingAfterInitial(isNew: Boolean, initial: String, remaining: String, next: String) = if (isNew && initial == remaining) next else remaining

enum class DateCheck { Ok, Invalid, Future }

/**
 * Checks an optional YYYY-MM-DD date. With [past] the date may lie at most one day after
 * [today], like on the server, which gives clocks east of the server a day of slack.
 */
fun checkDate(value: String, today: LocalDate, past: Boolean = false): DateCheck {
    if (value.isBlank()) return DateCheck.Ok
    val date = runCatching { LocalDate.parse(value) }.getOrNull() ?: return DateCheck.Invalid
    return if (past && date.isAfter(today.plusDays(1))) DateCheck.Future else DateCheck.Ok
}

fun stateName(value: String) = when (value) {
    "new" -> tr("Neu", "New")
    "active" -> tr("In Benutzung", "Active")
    "empty" -> tr("Leer", "Empty")
    else -> tr("Archiviert", "Archived")
}

@Composable
fun ReelCard(stock: Stock, s: Spool, click: (() -> Unit)? = null) {
    val product = stock.product(s.product_id)
    val ratio = if (s.initial > 0) (s.remaining / s.initial).toFloat() else 0f
    val colors = filamentColors(product?.colors.orEmpty())
    val palette = MaterialTheme.colorScheme
    val brand = stock.brands.find { it.id == product?.brand_id }?.name
    val title = listOfNotNull(product?.name, product?.variant, product?.color_name).filter { it.isNotBlank() }.joinToString(" · ")
    Column(Modifier.fillMaxWidth().clip(PanelShape).background(palette.surface).border(1.dp, palette.outlineVariant, PanelShape).then(if (click == null) Modifier else Modifier.clickable(onClick = click)).padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.clip(ControlShape).background(palette.surfaceVariant).padding(5.dp)) {
                Reel(colors, Modifier.size(94.dp, 80.dp), ratio)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(product?.material ?: "–", Modifier.background(Graphite, RoundedCornerShape(6.dp)).padding(horizontal = 8.dp, vertical = 3.dp), color = Color.White, style = MaterialTheme.typography.labelMedium)
                    Text(s.label(), color = palette.onSurfaceVariant, style = MaterialTheme.typography.labelMedium)
                }
                Text(title.ifBlank { "–" }, style = MaterialTheme.typography.titleMedium)
                Text(listOfNotNull(brand, stateName(s.status)).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = palette.onSurfaceVariant)
            }
            if (click != null) Glyph(R.drawable.ic_chevron_right, 16)
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            Text(grams(s.remaining) + " g", style = MaterialTheme.typography.titleMedium)
            Box(Modifier.weight(1f)) { Gauge(colors, ratio) }
            Text((ratio * 100).roundToInt().toString() + " %", style = MaterialTheme.typography.labelLarge)
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            Glyph(if (s.slot_id == null) R.drawable.ic_map_pin else R.drawable.ic_printer, 15)
            Text(stock.position(s), style = MaterialTheme.typography.bodySmall, color = palette.onSurfaceVariant)
        }
    }
}

@Composable
fun Inventory(vm: StockViewModel, modifier: Modifier = Modifier) {
    var query by rememberSaveable { mutableStateOf("") }
    var material by rememberSaveable { mutableStateOf("") }
    val data = vm.stock
    val materials = remember(data.products, data.spools) { data.spools.mapNotNull { data.product(it.product_id)?.material }.distinct().sorted() }
    val filter = material.takeIf { it in materials }.orEmpty()
    val rows = remember(data, query, filter, english) {
        data.spools.filter {
            (filter.isEmpty() || data.product(it.product_id)?.material == filter) && (query.isBlank() || listOf(it.label(), data.title(it.product_id), data.position(it), it.batch, it.notes).joinToString(" ").contains(query.trim(), true))
        }
    }
    val listState = rememberLazyListState()
    LazyColumn(modifier, state = listState, contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Banner(tr("Spulen", "Spools") + " · " + rows.size, tr("Restbestand", "Remaining stock") + "   " + NumberFormat.getNumberInstance(if (english) Locale.ENGLISH else Locale.GERMAN).format(rows.sumOf { it.remaining } / 1000) + " kg")
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Column(Modifier.weight(1f)) { Action(tr("QR scannen", "Scan QR"), icon = R.drawable.ic_scan_line) { vm.openScanner() } }
                Column(Modifier.weight(1f)) { Secondary(tr("NFC lesen", "Read NFC"), R.drawable.ic_nfc) { vm.openScanner(nfc = true) } }
            }
        }
        item {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(value = query, onValueChange = { query = it }, shape = ControlShape, placeholder = { Text(tr("Suche", "Search")) }, leadingIcon = { Glyph(R.drawable.ic_search) }, singleLine = true, modifier = Modifier.weight(1f))
                if (vm.writable) {
                    IconButton(onClick = {
                        vm.scan = ScanState()
                        vm.page = Page.Form
                    }, modifier = Modifier.size(54.dp).background(MaterialTheme.colorScheme.inverseSurface, ControlShape)) {
                        Icon(painterResource(R.drawable.ic_plus), tr("Spule anlegen", "Add spool"), tint = MaterialTheme.colorScheme.inverseOnSurface)
                    }
                }
            }
        }
        if (materials.size > 1) {
            item {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    (listOf("") + materials).forEach { m ->
                        FilterChip(selected = m == filter, onClick = { material = m }, label = { Text(m.ifBlank { tr("Alle", "All") }) }, shape = ControlShape, colors = FilterChipDefaults.filterChipColors(selectedContainerColor = MaterialTheme.colorScheme.inverseSurface, selectedLabelColor = MaterialTheme.colorScheme.inverseOnSurface))
                    }
                }
            }
        }
        if (rows.isEmpty()) item { Section { Text(tr("Keine Spulen gefunden", "No spools found")) } }
        items(rows, key = { it.id }) { s ->
            ReelCard(data, s) {
                vm.scan = ScanState().also { it.selected = s.id }
                vm.page = Page.Details
            }
        }
    }
}

@Composable
fun Details(vm: StockViewModel) {
    val s = vm.selected
    if (s == null) {
        Text(tr("Bitte Spule erneut auswählen.", "Select the spool again."))
        return
    }
    Heading(s.label())
    ReelCard(vm.stock, s)
    Section {
        vm.stock.product(s.product_id)?.let { p -> Text(tr("Restlänge", "Length") + " · " + (s.remaining / (PI * p.diameter * p.diameter / 4 * p.density)).roundToInt() + " m") }
        Text(tr("Leergewicht", "Tare") + " · " + s.tare.display() + " g")
        if (s.notes.isNotBlank()) Text(s.notes)
    }
    if (vm.writable) {
        Action(tr("Bearbeiten und wiegen", "Edit and weigh")) { vm.page = Page.Form }
        if (s.slot_id == null) Secondary(tr("Lagerort scannen", "Scan location"), R.drawable.ic_scan_line) { vm.openScanner() }
        if (s.id > 0 && s.tray_uuid == null) Secondary(tr("NFC-Tag beschreiben", "Write NFC tag"), R.drawable.ic_nfc) { vm.openScanner(nfc = true, write = true) }
    }
}

@Composable
fun Choice(label: String, current: String, items: List<Pair<Int, String>>, open: (Boolean) -> Unit = {}, choose: (Int) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    fun show(value: Boolean) {
        expanded = value
        open(value)
    }
    Column {
        Text(label, style = MaterialTheme.typography.labelLarge)
        Secondary(current + "  ▾") { show(true) }
        DropdownMenu(expanded = expanded, onDismissRequest = { show(false) }) {
            items.forEach { (id, title) ->
                DropdownMenuItem(text = { Text(title) }, onClick = {
                    show(false)
                    choose(id)
                })
            }
        }
    }
}

@ExperimentalGetImage
@Composable
fun Form(vm: StockViewModel) {
    val stock = vm.stock
    val first = stock.products.firstOrNull()
    if (first == null) {
        Text(tr("Zuerst ein Filament im Web anlegen.", "Create a filament in the web app first."))
        return
    }
    val original = vm.selected
    var s by remember { mutableStateOf(original ?: Spool(product_id = first.id, price = first.price, tare = stock.brands.find { it.id == first.brand_id }?.tare ?: 0.0)) }
    var initial by remember { mutableStateOf(s.initial.display()) }
    var remaining by remember { mutableStateOf(s.remaining.display()) }
    var tare by remember { mutableStateOf(s.tare.display()) }
    var gross by remember { mutableStateOf("") }
    var price by remember { mutableStateOf(s.price?.display().orEmpty()) }
    var opened by remember { mutableStateOf(s.opened.orEmpty()) }
    var dried by remember { mutableStateOf(s.dried.orEmpty()) }
    var purchased by remember { mutableStateOf(s.purchased.orEmpty()) }
    val value = if (gross.isBlank()) remaining.decimal() else net(gross, tare)
    val today = LocalDate.now()
    val dates = listOf(checkDate(purchased, today), checkDate(opened, today, past = true), checkDate(dried, today, past = true))
    val future = DateCheck.Future in dates
    val valid = value != null && tare.decimal() != null && (initial.decimal() ?: 0.0) > 0 && (price.isBlank() || price.decimal() != null) && dates.all { it == DateCheck.Ok }
    fun choose(id: Int) {
        s = s.copy(product_id = id)
        val product = stock.product(id)
        if (original == null) {
            tare = (stock.brands.find { it.id == product?.brand_id }?.tare ?: 0.0).display()
            price = product?.price?.display().orEmpty()
        }
    }

    // The label scan stays inside the form so values entered before it are kept.
    var scanning by remember { mutableStateOf(false) }
    BackHandler(scanning) { scanning = false }
    Heading(original?.label() ?: tr("Spule anlegen", "Add spool"))
    if (scanning) {
        LabelScan(vm) { product ->
            choose(product.id)
            scanning = false
        }
        Secondary(tr("Abbrechen", "Cancel")) { scanning = false }
        return
    }
    if (original == null) Secondary(tr("Etikett scannen", "Scan label"), R.drawable.ic_scan_line) { scanning = true }
    if (s.slot_id == null) {
        Choice(tr("Filament", "Filament"), stock.title(s.product_id), stock.products.map { it.id to stock.title(it.id) }) { choose(it) }
        Choice(tr("Lagerort", "Location"), stock.place(s.location_id), listOf(0 to "–") + stock.places.map { it.id to stock.place(it.id) }) { s = s.copy(location_id = it.takeIf { v -> v > 0 }) }
    }
    Section {
        Text(tr("Gewicht", "Weight"), style = MaterialTheme.typography.titleMedium)
        Field(tr("Anfangsgewicht (g)", "Initial weight (g)"), initial) {
            remaining = remainingAfterInitial(original == null, initial, remaining, it)
            initial = it
        }
        Field(tr("Leergewicht (g)", "Tare (g)"), tare) { tare = it }
        Field(tr("Bruttogewicht (g)", "Gross weight (g)"), gross) { gross = it }
        Field(tr("Restgewicht (g)", "Remaining (g)"), if (gross.isBlank()) remaining else value?.display() ?: "–") {
            remaining = it
            gross = ""
        }
    }
    val states = listOf("new", "active", "empty", "archived")
    Choice("Status", stateName(s.status), states.mapIndexed { i, state -> i to stateName(state) }) { s = s.copy(status = states[it]) }
    Field(tr("Notizen", "Notes"), s.notes) { s = s.copy(notes = it) }
    // A stored date the server would refuse must be visible to be fixed.
    var more by remember { mutableStateOf(dates.any { it != DateCheck.Ok }) }
    TextButton(onClick = { more = !more }) { Text(tr("Weitere Angaben", "More details") + " ▾") }
    if (more) {
        Field(tr("Preis (€)", "Price (€)"), price) { price = it }
        Field(tr("Lieferant", "Supplier"), s.supplier) { s = s.copy(supplier = it) }
        Field(tr("Charge", "Batch"), s.batch) { s = s.copy(batch = it) }
        Field(tr("Gekauft", "Purchased") + " (YYYY-MM-DD)", purchased) { purchased = it }
        Field(tr("Geöffnet", "Opened") + " (YYYY-MM-DD)", opened) { opened = it }
        Field(tr("Getrocknet", "Dried") + " (YYYY-MM-DD)", dried) { dried = it }
    }
    if (future) {
        Text(tr("„Geöffnet“ und „Getrocknet“ dürfen nicht in der Zukunft liegen.", "Opened and dried dates cannot be in the future."), color = MaterialTheme.colorScheme.error)
    } else if (!valid) {
        Text(tr("Gewichte und Datumsangaben prüfen", "Check weights and dates"), color = MaterialTheme.colorScheme.error)
    }
    Action(tr("Speichern", "Save"), valid && !vm.busy) {
        vm.save(s.copy(initial = initial.decimal()!!, remaining = value!!, tare = tare.decimal()!!, price = price.decimal(), opened = opened.ifBlank { null }, purchased = purchased.ifBlank { null }, dried = dried.ifBlank { null }))
    }
}

/** A page that scrolls lazily, for pages with lists of any length. */
@Composable
fun LazyPage(modifier: Modifier, content: LazyListScope.() -> Unit) {
    LazyColumn(modifier, contentPadding = PaddingValues(start = 18.dp, top = 18.dp, end = 18.dp, bottom = 34.dp), verticalArrangement = Arrangement.spacedBy(12.dp), content = content)
}

@Composable
fun Move(vm: StockViewModel, modifier: Modifier = Modifier) {
    val data = vm.stock
    val s = vm.selected
    val destination = vm.scan.target
    LazyPage(modifier) {
        item { Heading(data.place(destination)) }
        if (s == null) {
            item { Action(tr("Spule scannen", "Scan spool")) { vm.openScanner() } }
            items(data.spools.filter { it.slot_id == null && it.usable() }, key = { it.id }) { item -> ReelCard(data, item) { vm.scan.selected = item.id } }
        } else {
            item { ReelCard(data, s) }
            if (s.slot_id != null) {
                item {
                    val bay = data.bay(s.slot_id)
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text(tr("Zuerst aus dem Drucker entnehmen.", "Remove from the printer first."))
                        if (bay != null && canUnload(bay) && vm.writable && vm.online) {
                            Secondary(tr("Aus dem Drucker entnehmen", "Unload from printer"), R.drawable.ic_printer) { vm.unload(bay) }
                        }
                    }
                }
            }
            item { Action(tr("Hierhin verschieben", "Move here"), s.slot_id == null && vm.writable && !vm.busy && destination != null) { vm.save(s.copy(location_id = destination)) } }
        }
    }
}

@Composable
fun AmsPage(vm: StockViewModel, modifier: Modifier = Modifier) {
    val data = vm.stock
    var choose by remember { mutableStateOf<Int?>(null) }
    var unloading by remember { mutableStateOf<Int?>(null) }
    LazyPage(modifier) {
        item { Heading(tr("Drucker & AMS", "Printers & AMS")) }
        if (data.devices.printers.isEmpty()) item { Banner(tr("Noch keine Drucker eingerichtet", "No printers configured"), tr("Drucker", "Printers"), R.drawable.printer) }
        for (p in data.devices.printers) {
            item(key = "printer:${p.id}") { PrinterBanner(vm, p) }
            for (u in p.units) {
                item(key = "unit:${u.id}") {
                    UnitCard(vm, p, u, choose, unloading, { choose = if (choose == it) null else it }) { b ->
                        if (unloading == b.id) {
                            unloading = null
                            vm.unload(b)
                        } else {
                            unloading = b.id
                        }
                    }
                }
                val bay = u.slots.find { it.id == choose && vm.writable && vm.online && it.report.uuid.isNullOrEmpty() && canAssign(u, it, p.status == "online") }
                if (bay != null) {
                    val candidates = data.spools.filter { it.id > 0 && it.slot_id == null && it.usable() }.sortedByDescending { bay.report.material != null && data.product(it.product_id)?.material == bay.report.material }
                    item(key = "choose:${bay.id}") {
                        Text(
                            if (candidates.isEmpty()) tr("Keine verfügbare Spule", "No available spool") else tr("Spule für Platz ", "Spool for slot ") + (bay.index + 1),
                            style = MaterialTheme.typography.titleMedium
                        )
                    }
                    items(candidates, key = { "assign:${it.id}" }) { s ->
                        ReelCard(data, s) {
                            choose = null
                            vm.assign(bay, s.id)
                        }
                    }
                }
            }
        }
        val removed = data.spools.filter { it.id in data.devices.removed }
        if (removed.isNotEmpty()) {
            item { Heading(tr("Zuletzt entnommen", "Recently removed")) }
            items(removed, key = { "removed:${it.id}" }) { s ->
                ReelCard(data, s) {
                    vm.scan.selected = s.id
                    vm.page = Page.Details
                }
            }
        }
    }
}

@Composable
private fun PrinterBanner(vm: StockViewModel, p: Printer) {
    val state = when {
        p.connection == "none" -> tr("Ohne Verbindung", "Not connected")
        vm.online -> printerStatus(p.status)
        else -> tr("Status unbekannt", "Status unknown")
    }
    val profile = vm.profile
    key(profile?.key, p.id, p.catalog_id, p.catalog_model) {
        val cover by produceState<android.graphics.Bitmap?>(null, vm.online) {
            value = profile?.let { vm.repo.pictures.load(it, p, vm.online) }
        }
        Banner(p.name, state, R.drawable.printer, cover)
    }
}

/** One AMS, external holder or Prusa unit with its slots; tapping a slot opens, assigns or chooses. */
@Composable
private fun UnitCard(vm: StockViewModel, p: Printer, u: Ams, choose: Int?, unloading: Int?, onChoose: (Int) -> Unit, onUnload: (Bay) -> Unit) {
    val data = vm.stock
    Section {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Glyph(R.drawable.ic_layers, 18)
            Text(unitName(u), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
            u.humidity?.let {
                Glyph(R.drawable.ic_droplets, 16)
                Text(humidityText(it), style = MaterialTheme.typography.bodySmall)
            }
            u.temp?.let {
                Glyph(R.drawable.ic_thermometer, 16)
                Text(it.display() + " °C", style = MaterialTheme.typography.bodySmall)
            }
        }
        u.slots.chunked(2).forEach { pair ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                pair.forEach { b ->
                    val current = data.spools.find { it.id == b.spool }
                    val product = current?.let { data.product(it.product_id) }
                    val colors = filamentColors(b.report.color?.takeIf { it.isNotBlank() }?.let { listOf(it) } ?: product?.colors.orEmpty())
                    val rfid = !b.report.uuid.isNullOrEmpty()
                    val assign = vm.writable && vm.online && canAssign(u, b, p.status == "online")
                    val unload = vm.writable && vm.online && canUnload(b)
                    val selected = b.active || choose == b.id
                    val card = Modifier.weight(1f).clip(ControlShape).background(if (selected) SlotChosen else SlotSurface).border(if (selected) 2.dp else 1.dp, if (selected) Orange else SlotEdge, ControlShape)
                    Column(
                        card.then(
                            if (current != null || assign) {
                                Modifier.clickable {
                                    when {
                                        current != null -> {
                                            vm.scan.selected = current.id
                                            vm.page = Page.Details
                                        }

                                        rfid -> vm.assign(b, null)

                                        else -> onChoose(b.id)
                                    }
                                }
                            } else {
                                Modifier
                            }
                        ).padding(10.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Text(tr("Platz ", "Slot ") + (b.index + 1) + if (b.active) tr(" · Aktiv", " · Active") else "", style = MaterialTheme.typography.labelLarge, color = if (b.active) AccentSoft else OnPanel)
                        if (b.occupied()) {
                            val level = current?.let { if (it.initial > 0) (it.remaining / it.initial).toFloat() else 0f } ?: 1f
                            Reel(colors, Modifier.size(100.dp, 85.dp), level)
                            Text(listOfNotNull(b.report.material ?: product?.material, b.report.color ?: product?.color_name).joinToString(" "), style = MaterialTheme.typography.bodySmall, color = OnPanel)
                            if (current != null) {
                                val ratio = if (current.initial > 0) (current.remaining / current.initial).toFloat() else 0f
                                Text(current.label() + " · " + grams(current.remaining) + " g · " + (ratio * 100).roundToInt() + " %", style = MaterialTheme.typography.labelMedium, color = OnPanel)
                                Gauge(colors, ratio, OnPanelMuted)
                            } else if (assign) {
                                Text(if (rfid) tr("RFID-Spule anlegen", "Add RFID spool") else tr("Spule zuordnen", "Assign spool"), color = AccentSoft, style = MaterialTheme.typography.labelLarge)
                            }
                        } else {
                            Box(Modifier.fillMaxWidth().heightIn(min = if (u.slots.size > 1) 124.dp else 36.dp).border(1.dp, SlotEdge, ControlShape).padding(6.dp), contentAlignment = Alignment.Center) { Text(tr("Leer", "Empty"), color = OnPanelMuted) }
                            if (assign) Text(tr("Spule einlegen", "Load spool"), color = AccentSoft, style = MaterialTheme.typography.labelLarge)
                        }
                        if (unload) {
                            TextButton(onClick = { onUnload(b) }, enabled = !vm.busy) {
                                Text(if (unloading == b.id) tr("Wirklich entnehmen?", "Unload now?") else tr("Entnehmen", "Unload"), color = AccentSoft)
                            }
                        }
                    }
                }
            }
        }
    }
}

/** Whole grams without a decimal, others with one decimal. */
fun grams(value: Double): String {
    val rounded = Math.round(value * 10) / 10.0
    return if (rounded % 1.0 == 0.0) rounded.toLong().toString() else rounded.toString()
}

@Composable
fun Alerts(vm: StockViewModel, modifier: Modifier = Modifier) {
    val data = vm.stock
    val flagged = data.spools.filter { it.id in data.overview.low || it.id in data.overview.dry }
    val humid = data.devices.printers.filter { it.status == "online" }.flatMap { p -> p.units.filter { (it.humidity ?: 0.0) >= data.overview.limits.humidity }.map { p to it } }
    LazyPage(modifier) {
        item { Heading(tr("Warnungen", "Alerts") + " · " + data.alerts()) }
        if (data.alerts() == 0) item { Section { Text(tr("Keine Warnungen", "No alerts")) } }
        items(data.overview.short) { job ->
            val spools = job.items.joinToString("; ") { item ->
                val spool = data.spools.find { it.id == item.spool_id }
                val name = spool?.let { it.label() + " " + data.title(it.product_id) } ?: "–"
                name + ": " + grams(item.remaining ?: 0.0) + tr(" g da, ", " g left, ") + grams(item.needed) + tr(" g gebraucht", " g needed")
            }
            Text(job.printer + " · " + job.name + " · " + tr("Filament reicht nicht", "Not enough filament") + " · " + spools)
        }
        items(flagged, key = { "spool:${it.id}" }) { s ->
            val issues = listOfNotNull(
                tr("Fast leer", "Low weight").takeIf { s.id in data.overview.low },
                tr("Trocknung prüfen", "Check drying").takeIf { s.id in data.overview.dry }
            )
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(issues.joinToString(" · "), color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold)
                ReelCard(data, s) {
                    vm.scan.selected = s.id
                    vm.page = Page.Details
                }
            }
        }
        items(data.overview.shopping) { Text(tr("Nachkaufen", "Restock") + " · " + it.need + " × " + data.title(it.id)) }
        items(humid) { (p, u) -> Text(p.name + " · " + unitName(u) + " · " + humidityText(u.humidity ?: 0.0)) }
    }
}
