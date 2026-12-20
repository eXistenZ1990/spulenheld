package de.spulenheld

import androidx.test.core.app.ApplicationProvider
import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.runBlocking
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest

/** Serves a small Spulenheld inventory and records every request the app sends. */
class FakeServer : AutoCloseable {
    data class Call(val path: String, val authorization: String?, val body: String)

    val calls = CopyOnWriteArrayList<Call>()

    @Volatile var failSync = false

    @Volatile var rejectLogin = false

    @Volatile var picture: ByteArray? = null

    @Volatile var pictureDelayMs = 0L
    var pictureRef: String? = null
    var workshop: Stock? = null

    private val createdId = 41
    private val server = MockWebServer()

    init {
        server.dispatcher =
            object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    val path = request.url.encodedPath.removePrefix("/api/v1/")
                    val body = request.body?.utf8().orEmpty()
                    calls.add(Call(path, request.headers["Authorization"], body))
                    if (path == "mobile/login" && rejectLogin) return MockResponse(code = 401)
                    if (path == "printer-catalog/42/image") {
                        pictureRef = request.url.queryParameter("ref")
                        val png = picture ?: return MockResponse(code = 404)
                        Thread.sleep(pictureDelayMs)
                        return MockResponse.Builder().addHeader("Content-Type", "image/png").body(okio.Buffer().write(png)).build()
                    }
                    val fixture = workshop
                    val json =
                        when (path) {
                            "mobile/exchange", "mobile/login" -> """{"token":"secret-token","username":"tester","role":"user"}"""
                            "mobile/sync" -> if (failSync) return MockResponse(code = 503) else sync(body)
                            "brands" -> """[{"id":1,"name":"Bambu","tare":250}]"""
                            "products" -> fixture?.let { com.google.gson.Gson().toJson(it.products) } ?: """[{"id":1,"name":"Basic","brand_id":1,"material":"PLA","variant":"","colors":["#3366AA"],"color_name":"Blau","density":1.24,"diameter":1.75,"price":20}]"""
                            "locations" -> """[{"id":1,"name":"Werkstatt","parent_id":null}]"""
                            "spools" -> fixture?.let { com.google.gson.Gson().toJson(it.spools) } ?: """[{"id":3,"product_id":1,"location_id":null,"initial":1000,"tare":250,"remaining":800,"status":"active","supplier":"","batch":"","notes":"","slot_id":null}]"""
                            "printers" -> fixture?.let { com.google.gson.Gson().toJson(it.devices) } ?: """{"printers":[],"removed":[]}"""
                            "overview" -> """{"low":[],"dry":[],"shopping":[],"limits":{"humidity":60}}"""
                            else -> return MockResponse(code = 404)
                        }
                    return MockResponse(code = 200, body = json)
                }
            }
        server.start()
    }

    private fun sync(body: String): String {
        val id = Regex("\"spool_id\":(\\d+)").find(body)?.groupValues?.get(1) ?: createdId.toString()
        return """{"id":$id}"""
    }

    val url: String get() = server.url("/").toString().trimEnd('/')

    fun writes() = calls.filter { it.path == "mobile/sync" }

    override fun close() = server.close()
}

/** The Hilt singleton, so tests share the app's lock and database. */
fun appRepository(): Repository = ApplicationProvider.getApplicationContext<SpulenheldApp>().repo

fun resetProfiles() = runBlocking {
    val repo = appRepository()
    repo.accounts().forEach { repo.forget(it) }
    ApplicationProvider
        .getApplicationContext<SpulenheldApp>()
        .getSharedPreferences("settings", 0)
        .edit()
        .clear()
        .commit()
    english = false
}

fun testPicture(): ByteArray {
    val png = java.io.ByteArrayOutputStream()
    android.graphics.Bitmap.createBitmap(1024, 256, android.graphics.Bitmap.Config.ARGB_8888).compress(android.graphics.Bitmap.CompressFormat.PNG, 100, png)
    return png.toByteArray()
}
