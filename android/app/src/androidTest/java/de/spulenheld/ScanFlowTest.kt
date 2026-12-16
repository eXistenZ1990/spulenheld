package de.spulenheld

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.compose.ui.test.junit4.v2.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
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

    private companion object {
        const val TIMEOUT = 15_000L
    }
}
