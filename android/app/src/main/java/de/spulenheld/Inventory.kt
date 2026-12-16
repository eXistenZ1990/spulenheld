package de.spulenheld

import androidx.activity.compose.BackHandler
import androidx.camera.core.ExperimentalGetImage
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.graphics.toColorInt
import java.time.LocalDate
import kotlin.math.PI
import kotlin.math.roundToInt

fun String.decimal() = replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() && it >= 0 && it <= 10000000 }
fun Double.display() = toString().removeSuffix(".0")
fun net(gross: String, tare: String): Double? {
    val value = gross.decimal() ?: return null
    return (value - (tare.decimal() ?: return null)).takeIf { it >= 0 }
}
fun stateName(value: String) = when (value) {
    "new" -> tr("Neu", "New")
    "active" -> tr("In Benutzung", "Active")
    "empty" -> tr("Leer", "Empty")
    else -> tr("Archiviert", "Archived")
}

@Composable
fun ReelCard(stock: Stock, s: Spool, click: () -> Unit) {
    val product = stock.product(s.product_id)
    val ratio = (s.remaining / s.initial).toFloat()
    Card(onClick = click, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(s.label(), fontWeight = FontWeight.Bold)
                Text(s.remaining.display() + " g · " + (ratio * 100).roundToInt() + " %")
            }
            LinearProgressIndicator(progress = { ratio.coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth(), color = product?.colors?.firstOrNull()?.let { Color(it.toColorInt()) } ?: MaterialTheme.colorScheme.primary)
            Text(stock.title(s.product_id), fontWeight = FontWeight.Medium)
            Text(stock.position(s) + " · " + stateName(s.status), style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
fun Inventory(vm: StockViewModel) {
    var query by remember { mutableStateOf("") }
    val data = vm.stock
    val rows = data.spools.filter { (it.label() + " " + data.title(it.product_id) + " " + data.position(it) + " " + it.batch + " " + it.notes).contains(query, true) }
    Heading(tr("Spulen", "Spools") + " · " + rows.size)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Column(Modifier.weight(1f)) { Action(tr("QR scannen", "Scan QR")) { vm.openScanner() } }
        Column(Modifier.weight(1f)) { Secondary(tr("NFC lesen", "Read NFC")) { vm.openScanner(nfc = true) } }
    }
    Field(tr("Suche", "Search"), query) { query = it }
    if (vm.writable) {
        Secondary(tr("+ Spule anlegen", "+ Add spool")) {
            vm.scan = ScanState()
            vm.page = Page.Form
        }
    }
    if (rows.isEmpty()) Text(tr("Keine Spulen gefunden", "No spools found"))
    rows.forEach { s ->
        ReelCard(data, s) {
            vm.scan = ScanState().also { it.selected = s.id }
            vm.page = Page.Details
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
    ReelCard(vm.stock, s) {}
    vm.stock.product(s.product_id)?.let { p -> Text(tr("Restlänge", "Length") + " · " + (s.remaining / (PI * p.diameter * p.diameter / 4 * p.density)).roundToInt() + " m") }
    Text(tr("Leergewicht", "Tare") + " · " + s.tare.display() + " g")
    if (s.notes.isNotBlank()) Text(s.notes)
    if (vm.writable) {
        Action(tr("Bearbeiten und wiegen", "Edit and weigh")) { vm.page = Page.Form }
        if (s.slot_id == null) Secondary(tr("Lagerort scannen", "Scan location")) { vm.openScanner() }
        if (s.id > 0 && s.tray_uuid == null) Secondary(tr("NFC-Tag beschreiben", "Write NFC tag")) { vm.openScanner(nfc = true, write = true) }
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
        TextButton(onClick = { show(true) }, modifier = Modifier.fillMaxWidth()) { Text(current + "  ▾") }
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
    val valid = value != null && tare.decimal() != null && (initial.decimal() ?: 0.0) > 0 && (price.isBlank() || price.decimal() != null) && listOf(opened, dried, purchased).all { it.isBlank() || runCatching { LocalDate.parse(it) }.isSuccess }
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
    if (original == null) Secondary(tr("Etikett scannen", "Scan label")) { scanning = true }
    if (s.slot_id == null) {
        Choice(tr("Filament", "Filament"), stock.title(s.product_id), stock.products.map { it.id to stock.title(it.id) }) { choose(it) }
        Choice(tr("Lagerort", "Location"), stock.place(s.location_id), listOf(0 to "–") + stock.places.map { it.id to stock.place(it.id) }) { s = s.copy(location_id = it.takeIf { v -> v > 0 }) }
    }
    Section {
        Field(tr("Anfangsgewicht (g)", "Initial weight (g)"), initial) {
            if (initial == remaining) remaining = it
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
    var more by remember { mutableStateOf(false) }
    TextButton(onClick = { more = !more }) { Text(tr("Weitere Angaben", "More details") + " ▾") }
    if (more) {
        Field(tr("Preis (€)", "Price (€)"), price) { price = it }
        Field(tr("Lieferant", "Supplier"), s.supplier) { s = s.copy(supplier = it) }
        Field(tr("Charge", "Batch"), s.batch) { s = s.copy(batch = it) }
        Field(tr("Gekauft", "Purchased") + " (YYYY-MM-DD)", purchased) { purchased = it }
        Field(tr("Geöffnet", "Opened") + " (YYYY-MM-DD)", opened) { opened = it }
        Field(tr("Getrocknet", "Dried") + " (YYYY-MM-DD)", dried) { dried = it }
    }
    if (!valid) Text(tr("Gewichte und Datumsangaben prüfen", "Check weights and dates"), color = MaterialTheme.colorScheme.error)
    Action(tr("Speichern", "Save"), valid && !vm.busy) {
        vm.save(s.copy(initial = initial.decimal()!!, remaining = value!!, tare = tare.decimal()!!, price = price.decimal(), opened = opened.ifBlank { null }, purchased = purchased.ifBlank { null }, dried = dried.ifBlank { null }))
    }
}

@Composable
fun Move(vm: StockViewModel) {
    val s = vm.selected
    val destination = vm.scan.target
    Heading(vm.stock.place(destination))
    if (s == null) {
        Action(tr("Spule scannen", "Scan spool")) { vm.openScanner() }
        vm.stock.spools.filter { it.slot_id == null }.forEach { item -> ReelCard(vm.stock, item) { vm.scan.selected = item.id } }
    } else {
        ReelCard(vm.stock, s) {}
        if (s.slot_id != null) Text(tr("Zuerst aus dem Drucker entnehmen.", "Remove from the printer first."))
        Action(tr("Hierhin verschieben", "Move here"), s.slot_id == null && vm.writable && !vm.busy && destination != null) { vm.save(s.copy(location_id = destination)) }
    }
}

@Composable
fun AmsPage(vm: StockViewModel) {
    val data = vm.stock
    var choose by remember { mutableStateOf<Int?>(null) }
    Heading(tr("Drucker & AMS", "Printers & AMS"))
    if (data.devices.printers.isEmpty()) Text(tr("Noch keine Drucker eingerichtet", "No printers configured"))
    for (p in data.devices.printers) {
        val state = when {
            p.connection == "none" -> tr("Ohne Verbindung", "Not connected")
            vm.online -> p.status
            else -> "offline"
        }
        Text(p.name + " · " + state, fontWeight = FontWeight.Bold)
        for (u in p.units) {
            Section {
                // Prusa printers have one slot without climate sensors.
                Text(if (u.kind == "prusa") unitName(u) else unitName(u) + " · " + (u.temp?.display() ?: "–") + " °C · " + tr("Feuchte ", "Humidity ") + (u.humidity?.display() ?: "–"))
                for (b in u.slots) {
                    val current = data.spools.find { it.id == b.spool }
                    val slot = (if (b.active) "● " else "") + (b.index + 1).toString() + " · " + listOfNotNull(b.report.material, b.report.color, current?.label()).joinToString(" ")
                    Text(slot + if (!b.occupied()) tr("Leer", "Empty") else "", fontWeight = if (b.active) FontWeight.Bold else FontWeight.Normal)
                    if (current != null) {
                        TextButton(onClick = {
                            vm.scan.selected = current.id
                            vm.page = Page.Details
                        }) { Text(current.remaining.display() + " g →") }
                    } else if (b.occupied() && vm.writable && vm.online && p.status == "online") {
                        if (!b.report.uuid.isNullOrEmpty()) {
                            Secondary(tr("RFID-Spule anlegen", "Add RFID spool")) { vm.assign(b, null) }
                        } else {
                            Secondary(tr("Spule zuordnen", "Assign spool")) { choose = if (choose == b.id) null else b.id }
                            if (choose == b.id) {
                                val items = data.spools.filter { it.id > 0 && it.slot_id == null && it.status != "archived" && it.status != "empty" }.sortedByDescending { data.product(it.product_id)?.material == b.report.material }
                                if (items.isEmpty()) Text(tr("Keine verfügbare Spule", "No available spool"))
                                items.forEach { s ->
                                    ReelCard(data, s) {
                                        choose = null
                                        vm.assign(b, s.id)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (data.devices.removed.isNotEmpty()) {
        Heading(tr("Zuletzt entnommen", "Recently removed"))
        data.spools.filter { it.id in data.devices.removed }.forEach { s ->
            ReelCard(data, s) {
                vm.scan.selected = s.id
                vm.page = Page.Details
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
fun Alerts(vm: StockViewModel) {
    val data = vm.stock
    Heading(tr("Warnungen", "Alerts") + " · " + data.alerts())
    if (data.alerts() == 0) Text(tr("Keine Warnungen", "No alerts"))
    data.overview.short.forEach { job ->
        val spools = job.items.joinToString("; ") { item ->
            val spool = data.spools.find { it.id == item.spool_id }
            val name = spool?.let { it.label() + " " + data.title(it.product_id) } ?: "–"
            name + ": " + grams(item.remaining ?: 0.0) + tr(" g da, ", " g left, ") + grams(item.needed) + tr(" g gebraucht", " g needed")
        }
        Text(job.printer + " · " + job.name + " · " + tr("Filament reicht nicht", "Not enough filament") + " · " + spools)
    }
    for (s in data.spools) {
        val issues = mutableListOf<String>()
        if (s.id in data.overview.low) issues.add(tr("Fast leer", "Low weight"))
        if (s.id in data.overview.dry) issues.add(tr("Trocknung prüfen", "Check drying"))
        if (issues.isNotEmpty()) {
            Text(issues.joinToString(" · "))
            ReelCard(data, s) {
                vm.scan.selected = s.id
                vm.page = Page.Details
            }
        }
    }
    data.overview.shopping.forEach { Text(tr("Nachkaufen", "Restock") + " · " + it.need + " × " + data.title(it.id)) }
    data.devices.printers.filter { it.status == "online" }.forEach { p -> p.units.filter { (it.humidity ?: 0.0) >= data.overview.limits.humidity }.forEach { Text(p.name + " · " + it.kind + tr(" · Feuchte ", " · Humidity ") + it.humidity) } }
}
