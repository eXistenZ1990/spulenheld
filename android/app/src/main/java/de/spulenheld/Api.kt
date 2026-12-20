package de.spulenheld

import com.google.gson.Gson
import java.util.concurrent.TimeUnit
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.ResponseBody
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query
import retrofit2.http.Streaming

data class Login(val username: String, val password: String)
data class Pairing(val version: Int, val url: String, val code: String)
data class Code(val code: String)
data class Access(val token: String, val username: String, val role: String)
data class Brand(val id: Int, val name: String, val tare: Double)

// barcodes is null in snapshots cached by older app versions.
data class Product(val id: Int, val name: String, val brand_id: Int, val material: String, val variant: String, val colors: List<String>, val color_name: String, val density: Double, val diameter: Double, val price: Double?, val barcodes: List<String>? = null)
data class BarcodeIn(val code: String)
data class Place(val id: Int, val name: String, val parent_id: Int?)
data class Spool(
    val id: Int = 0,
    val product_id: Int = 0,
    val location_id: Int? = null,
    val initial: Double = 1000.0,
    val tare: Double = 0.0,
    val remaining: Double = 1000.0,
    val price: Double? = null,
    val supplier: String = "",
    val batch: String = "",
    val status: String = "new",
    val purchased: String? = null,
    val opened: String? = null,
    val dried: String? = null,
    val tray_uuid: String? = null,
    val tag_uid: String? = null,
    val nfc_id: String? = null,
    val notes: String = "",
    val slot_id: Int? = null
) {
    fun label() = if (id < 0) "#" + (-id) else "S-" + id.toString().padStart(4, '0')
    fun input(loaded: Double? = null) = Input(product_id, location_id, initial, tare, remaining, price, supplier, batch, status, purchased, opened, dried, tray_uuid, tag_uid, nfc_id, notes, loaded)
}
data class Input(
    val product_id: Int,
    val location_id: Int?,
    val initial: Double,
    val tare: Double,
    val remaining: Double,
    val price: Double?,
    val supplier: String?,
    val batch: String?,
    val status: String,
    val purchased: String?,
    val opened: String?,
    val dried: String?,
    val tray_uuid: String?,
    val tag_uid: String?,
    val nfc_id: String?,
    val notes: String,
    // The remaining weight the edit started from. If it is unchanged the server keeps
    // its own weight, so usage booked while the edit waited offline stays booked.
    val loaded_remaining: Double? = null
)
data class Edit(val operation: String, val spool_id: Int?, val spool: Input)
data class Receipt(val id: Int)
data class Assignment(val spool_id: Int? = null, val uuid: String? = null)
data class Report(val material: String?, val color: String?, val uuid: String?, val profile: String?)
data class Bay(val id: Int, val index: Int, val active: Boolean, val report: Report, val spool: Int?) {
    fun occupied() = spool != null || !report.material.isNullOrEmpty() || !report.uuid.isNullOrEmpty() || !report.profile.isNullOrEmpty()
}
data class Ams(val id: Int, val kind: String, val index: Int, val humidity: Double?, val temp: Double?, val slots: List<Bay>)

/**
 * Whether the user may pick a spool for an empty slot: a Prusa slot always (the printer
 * reports no spool), an AMS slot only while its online printer reports a filament.
 */
fun canAssign(unit: Ams, bay: Bay, printerOnline: Boolean) = bay.spool == null && (unit.kind == "prusa" || (printerOnline && bay.occupied()))

/** Whether a loaded spool can be taken out by hand: it was assigned manually, not reported by RFID. */
fun canUnload(bay: Bay) = bay.spool != null && bay.report.uuid.isNullOrEmpty()

/** Spools that can be moved or loaded: neither used up nor archived. */
fun Spool.usable() = status != "empty" && status != "archived"

/** Humidity of an AMS, which reports a level from 1 (dry) to 5 (wet). */
fun humidityText(level: Double) = tr("Feuchtestufe ", "Humidity level ") + level.display() + tr(" von 5", " of 5")

/** Printer status as the server reports it, in the UI language. */
fun printerStatus(value: String) = when (value) {
    "online" -> "Online"
    "offline" -> "Offline"
    "auth_error" -> tr("Zugangscode abgelehnt", "Authentication failed")
    "cert_error" -> tr("Zertifikatsfehler", "Certificate error")
    "config_error" -> tr("Konfiguration prüfen", "Check configuration")
    "cloud_offline" -> tr("Cloud getrennt", "Cloud disconnected")
    "cloud_blocked" -> tr("Bambu Cloud gesperrt", "Bambu Cloud blocked")
    else -> if (value.startsWith("cloud_")) tr("Cloud-Störung", "Cloud problem") else tr("Störung", "Problem")
}

/** Role of a server account in the UI language. */
fun roleName(value: String) = when (value) {
    "reader" -> tr("Nur lesen", "Read only")
    "user" -> tr("Benutzer", "User")
    "admin" -> tr("Administrator", "Administrator")
    else -> value
}

/** Display name of a unit: AMS with its number, the external holder or the single Prusa slot. */
fun unitName(u: Ams): String = when (u.kind) {
    "external" -> tr("Externe Spule", "External spool")
    "prusa" -> tr("Eingelegte Spule", "Loaded spool")
    else -> u.kind + " " + (u.index % 128 + 1)
}

// connection is null in snapshots cached by older app versions.
data class Printer(val id: Int, val name: String, val status: String, val units: List<Ams>, val connection: String? = null, val catalog_id: Int? = null, val catalog_model: String? = null)
data class Devices(val printers: List<Printer> = emptyList(), val removed: List<Int> = emptyList())
data class Need(val id: Int, val need: Int)
data class Limits(val humidity: Int = 4)
data class ShortItem(val spool_id: Int? = null, val remaining: Double? = null, val needed: Double = 0.0)
data class ShortJob(val id: Int = 0, val name: String = "", val printer: String = "", val items: List<ShortItem> = emptyList())
data class Overview(val low: List<Int> = emptyList(), val dry: List<Int> = emptyList(), val shopping: List<Need> = emptyList(), val short: List<ShortJob> = emptyList(), val limits: Limits = Limits())
data class Stock(
    val brands: List<Brand> = emptyList(),
    val products: List<Product> = emptyList(),
    val places: List<Place> = emptyList(),
    val spools: List<Spool> = emptyList(),
    val devices: Devices = Devices(),
    val overview: Overview = Overview()
) {
    fun product(id: Int) = products.find { it.id == id }
    fun title(id: Int): String {
        val p = product(id) ?: return "–"
        return listOfNotNull(brands.find { it.id == p.brand_id }?.name, p.name, p.material, p.variant, p.color_name, p.colors.joinToString()).filter { it.isNotBlank() }.joinToString(" · ")
    }
    fun place(id: Int?): String {
        val names = mutableListOf<String>()
        var next = id
        while (next != null && names.size < places.size) {
            val p = places.find { it.id == next } ?: break
            names.add(p.name)
            next = p.parent_id
        }
        return names.reversed().joinToString(" / ").ifEmpty { "–" }
    }
    fun position(s: Spool): String {
        if (s.slot_id != null) for (p in devices.printers)for (u in p.units)for (b in u.slots)if (b.id == s.slot_id) return p.name + " · " + (if (u.kind == "prusa") unitName(u) else u.kind) + " · " + (b.index + 1)
        return place(s.location_id)
    }
    fun bay(id: Int?): Bay? = if (id == null) null else devices.printers.firstNotNullOfOrNull { p -> p.units.firstNotNullOfOrNull { u -> u.slots.find { it.id == id } } }
    fun replace(spool: Spool, old: Int = spool.id) = copy(spools = listOf(spool) + spools.filter { it.id != old && it.id != spool.id })
    fun alerts(): Int = overview.low.size + overview.dry.size + overview.shopping.size + overview.short.size + devices.printers.filter { it.status == "online" }.sumOf { it.units.count { u -> (u.humidity ?: 0.0) >= overview.limits.humidity } }
}

interface Api {
    @POST("mobile/login")
    suspend fun login(@Body credentials: Login): Access

    @POST("mobile/exchange")
    suspend fun exchange(@Body ticket: Code): Access

    @GET("brands")
    suspend fun brands(): List<Brand>

    @GET("products")
    suspend fun products(): List<Product>

    @GET("locations")
    suspend fun places(): List<Place>

    @GET("spools")
    suspend fun spools(): List<Spool>

    @GET("printers")
    suspend fun devices(): Devices

    @Streaming
    @GET("printer-catalog/{id}/image")
    suspend fun printerPicture(@Path("id") id: Int, @Query("ref") ref: String): ResponseBody

    @GET("overview")
    suspend fun overview(): Overview

    @POST("mobile/sync")
    suspend fun sync(@Body edit: Edit): Receipt

    @POST("slots/{id}/assign")
    suspend fun assign(@Path("id") id: Int, @Body assignment: Assignment): Receipt

    @POST("slots/{id}/unload")
    suspend fun unload(@Path("id") id: Int): Receipt

    /** Ends the token this app uses; other apps and the web stay signed in. */
    @DELETE("tokens/current")
    suspend fun signOut(): retrofit2.Response<Unit>

    @POST("products/{id}/barcodes")
    suspend fun addBarcode(@Path("id") id: Int, @Body code: BarcodeIn): Product
}
fun origin(value: String): String {
    val url = value.trim().trimEnd('/').toHttpUrl()
    require(url.username.isEmpty() && url.password.isEmpty() && url.query == null && url.fragment == null && url.encodedPath == "/")
    return url.toString().trimEnd('/')
}
object Network {
    val gson = Gson()
    val http = OkHttpClient.Builder().followRedirects(false).followSslRedirects(false).connectTimeout(6, TimeUnit.SECONDS).readTimeout(15, TimeUnit.SECONDS).pingInterval(25, TimeUnit.SECONDS).build()
    fun service(base: String, token: String? = null): Api {
        val client = if (token == null) http else http.newBuilder().addInterceptor { chain -> chain.proceed(chain.request().newBuilder().header("Authorization", "Bearer " + token).build()) }.build()
        return Retrofit.Builder().baseUrl(origin(base) + "/api/v1/").client(client).addConverterFactory(GsonConverterFactory.create(gson)).build().create(Api::class.java)
    }
}
sealed interface Label {
    data class Reel(val id: Int) : Label
    data class Location(val id: Int) : Label
}
fun parseLabel(raw: String, base: String): Label? = runCatching {
    val url = raw.trim().toHttpUrl()
    if (url.scheme + "://" + url.toString().substringAfter("://").substringBefore("/") != origin(base)) return null
    val parts = url.pathSegments
    if (parts.size != 2) return null
    val id = parts.last().toIntOrNull()?.takeIf { it > 0 } ?: return null
    when (parts.first()) {
        "s" -> Label.Reel(id)
        "l" -> Label.Location(id)
        else -> null
    }
}.getOrNull()

private const val MIN_TAG_PREFIX = 8

fun ByteArray.hex(): String = joinToString("") { "%02X".format(it) }

private val HEX_ID = Regex("[0-9A-Fa-f:\\- ]*")

/** Uppercase hex digits of a chip id, or "" when it is not hex, empty or only zeros. */
fun hexId(value: String?): String {
    val text = value.orEmpty()
    if (!HEX_ID.matches(text)) return ""
    val digits = text.uppercase().filter { it in '0'..'9' || it in 'A'..'F' }
    return if (digits.trim('0').isEmpty()) "" else digits
}

/**
 * Finds the spool whose chip has the scanned UID. Exact matches on the printer-reported
 * tag_uid or a written nfc_id win. Printers may report a longer id than the chip's own UID
 * (Bambu sends eight bytes for four-byte chips), so a scanned UID of at least four bytes also
 * matches the start or end of tag_uid in either byte order, but only when exactly one spool matches.
 */
fun findTag(uid: String, spools: List<Spool>): Spool? {
    val id = hexId(uid)
    if (id.isEmpty()) return null
    spools.find { hexId(it.tag_uid) == id || hexId(it.nfc_id) == id }?.let { return it }
    if (id.length < MIN_TAG_PREFIX || id.length % 2 != 0) return null
    val forms = listOf(id, id.chunked(2).reversed().joinToString(""))
    val matches = spools.filter {
        val stored = hexId(it.tag_uid)
        stored.length > id.length && forms.any { form -> stored.startsWith(form) || stored.endsWith(form) }
    }
    return matches.singleOrNull()
}
