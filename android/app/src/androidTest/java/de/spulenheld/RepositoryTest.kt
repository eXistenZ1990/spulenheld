package de.spulenheld

import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RepositoryTest {
    private lateinit var server: FakeServer
    private val repo get() = appRepository()

    @Before
    fun setUp() {
        resetProfiles()
        server = FakeServer()
    }

    @After
    fun tearDown() {
        repo.pictures.now = { android.os.SystemClock.elapsedRealtime() }
        resetProfiles()
        server.close()
    }

    @Test
    fun catalogImageUsesProfileAndModelAndFallsBackOnFailure() = runBlocking {
        val profile = repo.connect(server.url, "tester", "pw", null)
        val printer = Printer(1, "Test", "online", emptyList(), catalog_id = 42, catalog_model = "BBL/A & B+1")
        val pictures = repo.pictures
        var clock = 0L
        pictures.now = { clock }
        assertNull(pictures.load(profile, printer.copy(catalog_model = null), true))
        assertTrue(server.calls.none { it.path.endsWith("/image") })
        assertNull(pictures.load(profile, printer, true))
        assertEquals(printer.catalog_model, server.pictureRef)
        assertTrue(server.calls.last().authorization == "Bearer secret-token")
        server.picture = testPicture()
        assertNull(pictures.load(profile, printer, true))
        assertEquals(1, server.calls.count { it.path.endsWith("/image") })
        clock += 60_000
        server.picture = "invalid png".toByteArray()
        assertNull(pictures.load(profile, printer, true))
        clock += 60_000
        server.picture = testPicture()
        val cover = requireNotNull(pictures.load(profile, printer, true))
        assertEquals(512, cover.width)
        server.picture = null
        assertTrue(cover === pictures.load(profile, printer, false))
        assertNull(pictures.load(profile.copy(key = "other"), printer, false))
        assertNull(pictures.load(profile, printer.copy(catalog_model = "Other"), true))
        repo.forget(profile)
        assertNull(pictures.load(profile, printer, false))
    }

    @Test
    fun catalogImageRejectsOversizedAndForeignImages() = runBlocking {
        val profile = repo.connect(server.url, "tester", "pw", null)
        val pictures = repo.pictures
        var clock = 0L
        pictures.now = { clock }
        var model = 0
        suspend fun load(bytes: ByteArray): android.graphics.Bitmap? {
            server.picture = bytes
            model += 1
            return pictures.load(profile, Printer(1, "Test", "online", emptyList(), catalog_id = 42, catalog_model = "Model $model"), true)
        }
        assertNull(load(ByteArray(2 * 1024 * 1024 + 1)))
        assertNull(load(encoded(256, 256, android.graphics.Bitmap.CompressFormat.JPEG)))
        assertNull(load(encoded(2100, 2100, android.graphics.Bitmap.CompressFormat.PNG)))
        assertEquals(256, load(encoded(256, 256, android.graphics.Bitmap.CompressFormat.PNG))?.width)
    }

    @Test
    fun forgettingAProfileDropsAPictureThatIsStillLoading() = runBlocking {
        val profile = repo.connect(server.url, "tester", "pw", null)
        val printer = Printer(1, "Test", "online", emptyList(), catalog_id = 42, catalog_model = "Slow")
        server.picture = testPicture()
        server.pictureDelayMs = 500
        val loading = async(Dispatchers.Default) { repo.pictures.load(profile, printer, true) }
        delay(150)
        repo.pictures.clear(profile.key)
        assertNull(loading.await())
        assertNull(repo.pictures.load(profile, printer, false))
    }

    private fun encoded(width: Int, height: Int, format: android.graphics.Bitmap.CompressFormat): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        android.graphics.Bitmap.createBitmap(width, height, android.graphics.Bitmap.Config.RGB_565).compress(format, 90, out)
        return out.toByteArray()
    }

    private fun field(json: String, name: String) = Regex("\"$name\":\"?([^,\"}]+)").find(json)?.groupValues?.get(1)

    @Test
    fun pairingStoresEncryptedTokenAndUsesItAsBearer() = runBlocking {
        val profile = repo.connect(server.url, "", "", "pair-code")
        assertEquals("""{"code":"pair-code"}""", server.calls.first().body)
        assertFalse(profile.encrypted.contains("secret-token"))
        repo.refresh(profile)
        assertEquals("Bearer secret-token", server.calls.last().authorization)
        assertEquals(1, repo.observe(profile.key).first().spools.size)
    }

    @Test
    fun offlineEditIsQueuedAndRetriedWithTheSameOperation() = runBlocking {
        val profile = repo.connect(server.url, "tester", "pw", null)
        repo.save(profile, Spool(product_id = 1, remaining = 500.0))
        assertEquals(1, repo.count(profile.key).first())
        assertTrue(repo.observe(profile.key).first().spools.single().id < 0)

        server.failSync = true
        assertTrue(runCatching { repo.refresh(profile) }.isFailure)
        assertEquals(1, repo.count(profile.key).first())

        server.failSync = false
        repo.refresh(profile)
        assertEquals(0, repo.count(profile.key).first())
        val writes = server.writes()
        assertEquals(2, writes.size)
        assertEquals(field(writes[0].body, "operation"), field(writes[1].body, "operation"))
        assertNull(field(writes[1].body, "spool_id"))
    }

    @Test
    fun laterEditsOfANewSpoolTargetTheSyncedId() = runBlocking {
        val profile = repo.connect(server.url, "tester", "pw", null)
        repo.save(profile, Spool(product_id = 1, remaining = 500.0))
        val local = repo.observe(profile.key).first().spools.single()
        repo.save(profile, local.copy(remaining = 300.0))
        assertEquals(2, repo.count(profile.key).first())

        repo.refresh(profile)
        val writes = server.writes()
        assertEquals(listOf(null, "41"), writes.map { field(it.body, "spool_id") })
        assertEquals("300.0", field(writes[1].body, "remaining"))
    }

    @Test
    fun forgettingAProfileDropsCacheAndQueue() = runBlocking {
        val profile = repo.connect(server.url, "tester", "pw", null)
        repo.save(profile, Spool(product_id = 1))
        repo.forget(profile)
        assertEquals(0, repo.count(profile.key).first())
        assertTrue(repo.accounts().isEmpty())
        assertTrue(repo.observe(profile.key).first().spools.isEmpty())
    }
}
