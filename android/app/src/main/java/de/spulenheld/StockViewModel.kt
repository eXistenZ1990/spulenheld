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
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.transform
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import retrofit2.HttpException

enum class Page { Connect, Inventory, Details, Form, Ams, Scan, Alerts, Profiles, Move, Nfc }

/** Minimum time between two refreshes triggered by server pushes. */
const val LIVE_REFRESH_MS = 3000L
private const val POLL_ONLINE_MS = 60000L
private const val POLL_OFFLINE_MS = 8000L
private const val RECONNECT_MS = 5000L

/**
 * Passes the first value at once and then at most one value per [periodMs]; values that
 * arrive meanwhile are merged into the latest one, so a burst ends in one more emission.
 */
fun <T> Flow<T>.throttled(periodMs: Long): Flow<T> = conflate().transform {
    emit(it)
    delay(periodMs)
}

/** What a scanned code means for the active inventory. */
sealed interface Lookup {
    data class Found(val page: Page) : Lookup

    /** A label of the active server whose spool or location is not in the cached inventory. */
    data object Missing : Lookup

    /** Not a label of the active server. */
    data object Foreign : Lookup
}

class ScanState {
    var selected by mutableStateOf<Int?>(null)
    var target by mutableStateOf<Int?>(null)

    /** Checks a scanned code against the server [base] and the inventory; a found label is selected. */
    fun check(raw: String, base: String?, stock: Stock): Lookup {
        val label = base?.let { parseLabel(raw, it) } ?: return Lookup.Foreign
        return accept(label, stock)?.let { Lookup.Found(it) } ?: Lookup.Missing
    }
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
    private var live: Job? = null
    private var syncJob: Job? = null
    private var lookup: Job? = null
    private var visible = false
    private var ready = false
    val selected get() = scan.selected?.let { id ->
        // A spool created offline keeps being found after its creation was synced.
        val key = profile?.key
        stock.spools.find { it.id == id } ?: key?.let { k -> stock.spools.find { it.id == repo.resolved(k, id) } }
    }
    val writable get() = profile?.role in listOf("user", "admin")
    init {
        viewModelScope.launch {
            val available = profiles.first()
            (available.find { it.key == showAlerts } ?: available.find { it.key == repo.active() } ?: available.firstOrNull())?.let { activate(it) }
            ready = true
        }
    }

    /** Opens the alerts of profile [key], switching to it if another profile is active. */
    fun openAlerts(key: String) {
        if (profile?.key == key) {
            scan = ScanState()
            message = ""
            page = Page.Alerts
            return
        }
        showAlerts = key
        // Until the start-up profile is chosen, the start-up picks it up from showAlerts.
        if (!ready) return
        viewModelScope.launch {
            val target = repo.accounts().find { it.key == key }
            if (target == null) showAlerts = null else activate(target)
        }
    }

    /**
     * Called by the activity when it becomes visible or hidden. The WebSocket and the
     * polling only run while the app is visible; the background worker covers the rest.
     */
    fun foreground(value: Boolean) {
        visible = value
        if (!value) {
            live?.cancel()
            live = null
        } else if (live?.isActive != true) {
            profile?.let { goLive(it) }
        }
    }
    fun activate(p: Profile) {
        watching?.cancel()
        live?.cancel()
        syncJob?.cancel()
        lookup?.cancel()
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
        // The local cache is watched for as long as the profile is active, also in the background.
        watching = viewModelScope.launch {
            combine(repo.observe(p.key), repo.count(p.key)) { data, n -> data to n }.collect { (data, n) ->
                stock = data
                pending = n
                if (data.alerts() > 0 || online) onStock?.invoke(p, data)
                val raw = launchLabel
                if (raw != null && (data.spools.isNotEmpty() || data.places.isNotEmpty())) {
                    launchLabel = null
                    scanned(raw)
                }
            }
        }
        live = null
        if (visible) goLive(p)
    }

    /** Live updates over the WebSocket plus a slow poll as a safety net. */
    private fun goLive(p: Profile) {
        live = viewModelScope.launch {
            launch {
                while (isActive) {
                    try {
                        // The server pushes on every printer progress change; bursts end in one refresh.
                        repo.updates(p).throttled(LIVE_REFRESH_MS).collect {
                            // A refresh already running may have read the data before this change.
                            syncJob?.join()
                            refresh()
                        }
                    } catch (e: CancellationException) {
                        throw e
                    } catch (_: Exception) {
                        online = false
                    }
                    delay(RECONNECT_MS)
                }
            }
            while (isActive) {
                refresh()
                delay(if (online) POLL_ONLINE_MS else POLL_OFFLINE_MS)
            }
        }
    }
    var onStock: ((Profile, Stock) -> Unit)? = null
    fun refresh() {
        val p = profile ?: return
        if (syncJob?.isActive == true) return
        syncJob = viewModelScope.launch { pull(p) }
    }

    /** Syncs [p] with the server; the fresh inventory, or null when the server was not reached. */
    private suspend fun pull(p: Profile): Stock? {
        try {
            val fresh = repo.refresh(p)
            online = true
            connection = ""
            val refused = repo.takeRejected(p.key)
            if (refused.isNotEmpty()) {
                message = tr("Vom Server abgelehnt und verworfen: ", "Refused by the server and discarded: ") + refused.joinToString()
            }
            onStock?.invoke(p, fresh)
            return fresh
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            online = false
            connection = reason(e)
            return null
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
    fun unload(b: Bay) {
        val p = profile ?: return
        runAction {
            repo.service(p).unload(b.id)
            syncJob?.join()
            refresh()
        }
    }
    fun forget(p: Profile) {
        runAction {
            if (p == profile) {
                watching?.cancel()
                live?.cancel()
                syncJob?.cancel()
                lookup?.cancel()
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
        // The camera keeps reporting the code while it is looked up.
        if (lookup?.isActive == true) return
        val p = profile
        val from = page
        when (val result = scan.check(raw, p?.url, stock)) {
            is Lookup.Found -> open(result.page)

            Lookup.Foreign -> refuse(tr("Etikett gehört nicht zu diesem Bestand", "Label does not match this inventory"))

            Lookup.Missing -> lookup = viewModelScope.launch {
                // A spool or location created after the last sync, e.g. one just added in the web app.
                syncJob?.join()
                val fresh = p?.let { pull(it) }
                // The user may have switched profile or left the scanner meanwhile.
                if (profile != p || page != from) return@launch
                val again = fresh?.let { scan.check(raw, p?.url, it) }
                when {
                    again is Lookup.Found -> open(again.page)
                    fresh == null -> refuse(tr("Nicht im gespeicherten Bestand und Server nicht erreichbar", "Not in the saved inventory and server unreachable"))
                    else -> refuse(tr("Spule oder Lagerort nicht gefunden", "Spool or location not found"))
                }
            }
        }
    }
    private fun open(dest: Page) {
        message = ""
        page = dest
    }

    /** Shows why a code was not accepted. A running scanner stays open for the next attempt. */
    private fun refuse(reason: String) {
        message = reason
        if (page != Page.Scan && page != Page.Nfc) page = if (profile == null) Page.Connect else Page.Inventory
    }

    /** Handles a read NFC chip: an own label URI wins, otherwise the chip UID is looked up. */
    fun scannedTag(raw: String?, uid: String) {
        val p = profile
        if (raw != null && p != null && parseLabel(raw, p.url) != null) return scanned(raw)
        val dest = scan.acceptTag(uid, stock)
        if (dest == null) {
            refuse(
                if (raw != null) {
                    tr("Etikett gehört nicht zu diesem Bestand", "Label does not match this inventory")
                } else {
                    tr("Unbekannter Chip. Bambu-Spulen einmal ins AMS legen, damit der Chip bekannt ist.", "Unknown tag. Load Bambu spools into the AMS once so the tag is known.")
                }
            )
        } else {
            open(dest)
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
