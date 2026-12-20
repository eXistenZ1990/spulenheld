package de.spulenheld

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.v2.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.GrantPermissionRule
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ScanFlowTest {
    @get:Rule val compose = createEmptyComposeRule()

    @get:Rule val permissions: GrantPermissionRule = if (Build.VERSION.SDK_INT >= 37) {
        GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS, Manifest.permission.ACCESS_LOCAL_NETWORK)
    } else {
        GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS)
    }

    private lateinit var server: FakeServer
    private var scenario: ActivityScenario<MainActivity>? = null

    @Before
    fun setUp() {
        resetProfiles()
        server = FakeServer()
    }

    @After
    fun tearDown() {
        scenario?.close()
        resetProfiles()
        server.close()
    }

    private fun waitFor(text: String) = compose.waitUntil(TIMEOUT) { compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }

    /** Delivers a QR result exactly like the camera callback does. */
    private fun scan(raw: String) = requireNotNull(scenario).onActivity { ViewModelProvider(it)[StockViewModel::class.java].scanned(raw) }

    private fun pairedProfile() = runBlocking { appRepository().refresh(appRepository().connect(server.url, "tester", "pw", null)) }

    @Test
    fun pairingQrCodeConnectsTheApp() {
        scenario = ActivityScenario.launch(MainActivity::class.java)
        waitFor("Server verbinden")
        preview("connect")
        compose.onNodeWithText("QR-Code scannen").performClick()
        scan("""{"version":1,"url":"${server.url}","code":"pair-code"}""")
        waitFor("Mit diesem Server verbinden?")
        compose.onNodeWithText("Verbinden").performClick()
        waitFor("Spulen · 1")
        val exchange = server.calls.single { it.path == "mobile/exchange" }
        assertEquals("""{"code":"pair-code"}""", exchange.body)
    }

    @Test
    fun scanningLocationThenSpoolMovesTheSpool() {
        pairedProfile()
        val link = Uri.parse("spulenheld://open").buildUpon().appendQueryParameter("label", server.url + "/l/1").build()
        val intent = Intent(Intent.ACTION_VIEW, link, ApplicationProvider.getApplicationContext(), MainActivity::class.java)
        scenario = ActivityScenario.launch(intent)

        waitFor("Spule scannen")
        compose.onNodeWithText("Werkstatt").assertExists()
        compose.onNodeWithText("Spule scannen").performClick()
        scan(server.url + "/s/3")
        waitFor("Hierhin verschieben")
        compose.onNodeWithText("Hierhin verschieben").performClick()

        compose.waitUntil(TIMEOUT) { server.writes().isNotEmpty() }
        val body = server.writes().single().body
        assertTrue(body, body.contains("\"spool_id\":3") && body.contains("\"location_id\":1"))
        waitFor("Spulen · 1")
    }

    @Test
    fun foreignLabelsAreRejected() {
        pairedProfile()
        scenario = ActivityScenario.launch(MainActivity::class.java)
        waitFor("Spulen · 1")
        compose.onNodeWithText("QR scannen").performClick()
        scan("https://elsewhere.example/s/3")
        waitFor("Etikett gehört nicht zu diesem Bestand ×")
        assertTrue(server.writes().isEmpty())
    }

    @Test
    fun materialFilterAndLoadedSlotOpenTheRightSpool() {
        val pla = Product(1, "Silk", 1, "PLA", "", listOf("#9566E4", "#65DAF7"), "Aurora", 1.24, 1.75, 20.0)
        val petg = pla.copy(id = 2, name = "Basic", material = "PETG", colors = listOf("#FF691B"), color_name = "Mandarine")
        val first = Spool(id = 1, product_id = 1, location_id = 1, remaining = 450.0, status = "active")
        val second = first.copy(id = 2, product_id = 2, location_id = null, slot_id = 1, remaining = 730.0)
        val slots = listOf(
            Bay(1, 0, true, Report("PETG", "#FF691B", null, null), 2),
            Bay(2, 1, false, Report("PLA", "#75AB97", null, null), null),
            Bay(3, 2, false, Report(null, null, null, null), null),
            Bay(4, 3, false, Report(null, null, null, null), null)
        )
        val unit = Ams(1, "AMS", 0, 3.0, 24.5, slots)
        server.workshop = Stock(products = listOf(pla, petg), spools = listOf(first, second), devices = Devices(listOf(Printer(1, "Werkstatt P1S", "online", listOf(unit)))))
        pairedProfile()
        scenario = ActivityScenario.launch(MainActivity::class.java)
        waitFor("Spulen · 2")
        preview("inventory")
        compose.onAllNodesWithText("PETG")[0].performClick()
        waitFor("Spulen · 1")
        compose.onNodeWithText("S-0002").assertExists()
        compose.onNodeWithText("AMS").performClick()
        waitFor("AMS 1")
        assertTrue(compose.onAllNodesWithTag("catalog-cover").fetchSemanticsNodes().isEmpty())
        preview("ams")
        compose.onNodeWithText("S-0002 · 730 g · 73 %").performClick()
        waitFor("Bearbeiten und wiegen")
        preview("detail")
        compose.onNodeWithText("Spulen").performClick()
        waitFor("Spulen · 1")
        compose.onNodeWithText("S-0002").assertExists()
        assertTrue(server.writes().isEmpty())
    }

    @Test
    fun printerCardLoadsCatalogCover() {
        val printer = Printer(1, "Workshop", "online", emptyList(), catalog_id = 42, catalog_model = "BBL/Bambu Lab P1S")
        server.workshop = Stock(devices = Devices(listOf(printer)))
        server.picture = testPicture()
        pairedProfile()
        scenario = ActivityScenario.launch(MainActivity::class.java)
        waitFor("AMS")
        compose.onNodeWithText("AMS").performClick()
        compose.waitUntil(TIMEOUT) { compose.onAllNodesWithTag("catalog-cover").fetchSemanticsNodes().isNotEmpty() }
        assertEquals(printer.catalog_model, server.pictureRef)
        // The transparent test PNG should show the graphite banner through its center.
        val pixels = compose.onNodeWithTag("catalog-cover").captureToImage().toPixelMap()
        assertTrue(pixels[pixels.width / 2, pixels.height / 2].red < 0.6f)
    }

    private fun preview(name: String) {
        val registry = androidx.test.platform.app.InstrumentationRegistry.getInstrumentation()
        if (androidx.test.platform.app.InstrumentationRegistry.getArguments().getString("preview") != "true") return
        compose.waitForIdle()
        // Let SurfaceFlinger present the newly composed destination before capturing it.
        registry.uiAutomation.waitForIdle(500, 5000)
        val file = java.io.File(registry.targetContext.externalCacheDir, name + ".png")
        androidx.test.uiautomator.UiDevice.getInstance(registry).takeScreenshot(file)
    }

    private companion object {
        const val TIMEOUT = 15_000L
    }
}
