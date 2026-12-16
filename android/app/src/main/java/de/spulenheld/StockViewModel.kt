package de.spulenheld

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import retrofit2.HttpException

enum class Page { Connect, Inventory, Details, Form, Ams, Scan, Alerts, Profiles, Move, Nfc }

class ScanState {
    var selected by mutableStateOf<Int?>(null)
    var target by mutableStateOf<Int?>(null)
    fun accept(label: Label, stock: Stock): Page? {
        when (label) {
            is Label.Reel -> {
                if (stock.spools.none { it.id == label.id }) return null
                selected = label.id
                return if (target != null) Page.Move else Page.Details
            }

            is Label.Location -> {
                if (stock.places.none { it.id == label.id }) return null
                target = label.id
                return Page.Move
            }
        }
    }
    fun acceptTag(uid: String, stock: Stock): Page? {
        val spool = findTag(uid, stock.spools) ?: return null
        selected = spool.id
        return if (target != null) Page.Move else Page.Details
    }
}

@HiltViewModel
class StockViewModel @Inject constructor(val repo: Repository) : ViewModel() {
    val profiles = repo.profiles
    var profile by mutableStateOf<Profile?>(null)
    var stock by mutableStateOf(Stock())
    var pending by mutableIntStateOf(0)
    var networkPermissionRequested = false
    var page by mutableStateOf(Page.Connect)
    var previous = Page.Connect
    var scan by mutableStateOf(ScanState())
    var message by mutableStateOf("")
    var connection by mutableStateOf("")
    var ticket by mutableStateOf<Pairing?>(null)
    var online by mutableStateOf(false)
    var busy by mutableStateOf(false)
    var writing by mutableStateOf(false)
    var launchLabel: String? = null
    var showAlerts: String? = null
    private var watching: Job? = null
    private var syncJob: Job? = null
    val selected get() = stock.spools.find { it.id == scan.selected }
    val writable get() = profile?.role in listOf("user", "admin")
    init {
        viewModelScope.launch {
            val available = profiles.first()
            (available.find { it.key == showAlerts } ?: available.find { it.key == repo.active() } ?: available.firstOrNull())?.let { activate(it) }
        }
    }
    fun activate(p: Profile) {
        watching?.cancel()
        syncJob?.cancel()
        repo.select(p.key)
        profile = p
        online = false
        stock = Stock()
        scan = ScanState()
        message = ""
        ticket = null
        connection = ""
        page = if (showAlerts == p.key) Page.Alerts else Page.Inventory
        showAlerts = null
        watching = viewModelScope.launch {
            launch {
                combine(repo.observe(p.key), repo.count(p.key)) { data, n -> data to n }.collect { (data, n) ->
                    stock = data
                    pending = n
                    if (data.alerts() > 0 || online) onStock?.invoke(p, data)
                    if (launchLabel != null && (data.spools.isNotEmpty() || data.places.isNotEmpty())) {
                        val raw = launchLabel!!
                        launchLabel = null
                        scanned(raw)
                    }
                }
            }
            launch {
                while (isActive) {
                    try {
                        repo.updates(p).collectLatest { refresh() }
                    } catch (e: CancellationException) {
                        throw e
                    } catch (_: Exception) {
                        online = false
                    }
                    delay(5000)
                }
            }
            while (isActive) {
                refresh()
                delay(if (online) 60000 else 8000)
            }
        }
    }
    var onStock: ((Profile, Stock) -> Unit)? = null
    fun refresh() {
        val p = profile ?: return
        if (syncJob?.isActive == true) return
        syncJob = viewModelScope.launch {
            try {
                val fresh = repo.refresh(p)
                online = true
                connection = ""
                onStock?.invoke(p, fresh)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                online = false
                connection = reason(e)
            }
        }
    }
    private fun reason(e: Exception) = when ((e as? HttpException)?.code()) {
        401 -> tr("Anmeldung abgelaufen oder ungültig", "Login expired or invalid")
        403 -> tr("Keine Schreibrechte", "Permission denied")
        404, 409, 422 -> tr("Konflikt. Eintrag oder Platz prüfen.", "Conflict. Check the entry or slot.")
        else -> tr("Server nicht erreichbar. Adresse und Verbindung prüfen.", "Cannot reach server. Check address and connection.")
    }
    private fun runAction(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        message = ""
        viewModelScope.launch {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                message = reason(e)
            } finally {
                busy = false
            }
        }
    }
    fun connect(url: String, user: String, password: String) {
        runAction { activate(repo.connect(url, user, password, ticket?.code)) }
    }
    fun save(value: Spool) {
        val p = profile ?: return
        runAction {
            repo.save(p, value)
            page = Page.Inventory
            scan = ScanState()
            syncJob?.join()
            refresh()
        }
    }
    fun assign(b: Bay, spool: Int?) {
        val p = profile ?: return
        runAction {
            repo.service(p).assign(b.id, Assignment(spool, b.report.uuid?.ifBlank { null }))
            syncJob?.join()
            refresh()
        }
    }
    fun forget(p: Profile) {
        runAction {
            if (p == profile) {
                watching?.cancel()
                syncJob?.cancel()
                profile = null
                stock = Stock()
                page = Page.Connect
            }
            repo.forget(p)
            if (profile == null) repo.accounts().firstOrNull()?.let { activate(it) }
        }
    }
    fun discard() {
        val p = profile ?: return
        runAction {
            repo.discard(p)
            syncJob?.join()
            refresh()
        }
    }
    fun openScanner(nfc: Boolean = false, write: Boolean = false) {
        previous = page
        if (page != Page.Details && page != Page.Move) scan = ScanState()
        writing = write
        page = if (nfc) Page.Nfc else Page.Scan
    }
    fun scanned(raw: String) {
        if (previous == Page.Connect && page == Page.Scan) {
            val parsed = runCatching {
                Network.gson.fromJson(raw, Pairing::class.java).also {
                    require(it.version == 1 && it.code.isNotBlank())
                    origin(it.url)
                }
            }.getOrNull()
            ticket = parsed
            page = Page.Connect
            if (parsed == null) message = tr("Ungültiger Kopplungscode", "Invalid pairing code")
            return
        }
        val label = profile?.let { parseLabel(raw, it.url) }
        val dest = label?.let { scan.accept(it, stock) }
        if (dest == null) {
            message = tr("Etikett gehört nicht zu diesem Bestand", "Label does not match this inventory")
            page = if (profile == null) Page.Connect else Page.Inventory
        } else {
            page = dest
        }
    }

    /** Handles a read NFC chip: an own label URI wins, otherwise the chip UID is looked up. */
    fun scannedTag(raw: String?, uid: String) {
        val p = profile
        if (raw != null && p != null && parseLabel(raw, p.url) != null) return scanned(raw)
        val dest = scan.acceptTag(uid, stock)
        if (dest == null) {
            message = if (raw != null) {
                tr("Etikett gehört nicht zu diesem Bestand", "Label does not match this inventory")
            } else {
                tr("Unbekannter Chip. Bambu-Spulen einmal ins AMS legen, damit der Chip bekannt ist.", "Unknown tag. Load Bambu spools into the AMS once so the tag is known.")
            }
            page = if (p == null) Page.Connect else Page.Inventory
        } else {
            page = dest
        }
    }

    /** Remembers a scanned [barcode] for [product] on the server unless it is known already. */
    fun learnBarcode(product: Product, barcode: String) {
        val p = profile ?: return
        if (!writable || productForBarcode(barcode, stock.products) != null) return
        viewModelScope.launch {
            try {
                repo.service(p).addBarcode(product.id, BarcodeIn(barcode))
                syncJob?.join()
                refresh()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                message = tr("Barcode nicht gespeichert: ", "Barcode not saved: ") + reason(e)
            }
        }
    }
    fun back() {
        message = ""
        page = when (page) {
            Page.Scan, Page.Nfc -> previous
            Page.Form -> if (selected != null) Page.Details else Page.Inventory
            Page.Connect -> if (profile != null) Page.Profiles else Page.Connect
            else -> Page.Inventory
        }
        if (page == Page.Inventory) scan = ScanState()
    }
}
