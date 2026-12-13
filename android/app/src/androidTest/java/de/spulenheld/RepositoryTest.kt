package de.spulenheld

import androidx.test.ext.junit.runners.AndroidJUnit4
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
        resetProfiles()
        server.close()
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
