package de.spulenheld

import android.Manifest
import android.content.pm.PackageManager
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.junit4.v2.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.filters.SdkSuppress
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import java.util.regex.Pattern
import org.junit.After
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeFalse
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
@SdkSuppress(minSdkVersion = 37)
class NetworkPermissionTest {
    @get:Rule val compose = createEmptyComposeRule()

    @get:Rule val notifications: GrantPermissionRule = GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS)

    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val device = UiDevice.getInstance(instrumentation)

    private fun granted() = instrumentation.targetContext.checkSelfPermission(Manifest.permission.ACCESS_LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED

    private fun answer(button: String) {
        val selector = By.res(Pattern.compile(".*permissioncontroller:id/permission_${button}_button"))
        val action = checkNotNull(device.wait(Until.findObject(selector), TIMEOUT)) { "Missing permission button: $button" }
        action.click()
        assertTrue(device.wait(Until.gone(selector), TIMEOUT))
    }

    private fun waitFor(text: String) = compose.waitUntil(TIMEOUT) { compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }

    @After
    fun tearDown() = resetProfiles()

    @Test
    fun denyThenAllowOnRetry() {
        // Revoking an existing grant would kill the instrumentation process.
        assumeFalse("Run on a fresh install before ScanFlowTest", granted())
        resetProfiles()
        FakeServer().use { server ->
            ActivityScenario.launch(MainActivity::class.java).use {
                waitFor("Server verbinden")
                val fields = compose.onAllNodes(hasSetTextAction())
                fields[0].performTextInput(server.url)
                fields[1].performTextInput("tester")
                fields[2].performTextInput("pw")
                // Loopback stays reachable without LAN permission. Reject the
                // first login so the user can retry in the same form.
                server.rejectLogin = true
                compose.onNodeWithText("Verbinden").performClick()
                answer("deny")
                waitFor("Anmeldung abgelaufen oder ungültig ×")
                assertFalse(granted())
                server.rejectLogin = false
                compose.onNodeWithText("Verbinden").performClick()
                answer("allow")
                waitFor("Spulen · 1")
                assertTrue(granted())
            }
        }
    }

    private companion object {
        const val TIMEOUT = 30_000L
    }
}
