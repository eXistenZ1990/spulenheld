package de.spulenheld

import androidx.room.withTransaction
import com.google.gson.JsonParser
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import retrofit2.HttpException

/** A new negative id below every local id in use and every one handed out before ([floor]). */
fun nextLocalId(stock: Stock, floor: Int) = minOf(0, floor, stock.spools.minOfOrNull { it.id } ?: 0) - 1

/** The queued spool, plus the remaining weight the edit started from. */
fun pendingJson(spool: Spool, loaded: Double?): String = Network.gson.toJsonTree(spool).asJsonObject.apply { if (loaded != null) addProperty(LOADED, loaded) }.toString()

fun Pending.edit(): Edit {
    val tree = JsonParser.parseString(json).asJsonObject
    val loaded = tree.get(LOADED)?.takeUnless { it.isJsonNull }?.asDouble
    return Edit(operation, localId.takeIf { it > 0 }, Network.gson.fromJson(tree, Spool::class.java).input(loaded))
}

/** Server answers after which a queued edit can never succeed; retrying would block the queue. */
fun rejects(code: Int) = code in listOf(400, 403, 404, 409, 410, 422)

private const val LOADED = "loaded_remaining"
private const val SIGN_OUT_MS = 5000L
fun Snapshot?.read(): Stock = if (this == null) Stock() else Network.gson.fromJson(json, Stock::class.java)

@Singleton
class Repository @Inject constructor(private val storage: Storage) {
    private val lock = Mutex()
    val pictures = PrinterPictures(::service)
    private val db = storage.db
    private val dao = db.store()
    private val gson = Network.gson

    /**
     * The decrypted token and API client of a profile. [encrypted] tells whether it still
     * belongs to the stored profile: a new connection stores a new encrypted token.
     */
    private class Session(val encrypted: String, val token: String, val api: Api)
    private val sessions = ConcurrentHashMap<String, Session>()

    /**
     * Labels of queued edits the server refused since the last call; they were discarded.
     * They are kept in the preferences, so a refusal met by the background worker or
     * before the app was closed is still reported.
     */
    fun takeRejected(key: String): List<String> = synchronized(this) {
        val labels = storage.preferences.getString("rejected:$key", null)?.split(",").orEmpty()
        storage.preferences.edit().remove("rejected:$key").apply()
        labels
    }
    private fun reject(key: String, label: String) = synchronized(this) {
        val labels = storage.preferences.getString("rejected:$key", null)?.split(",").orEmpty() + label
        storage.preferences.edit().putString("rejected:$key", labels.joinToString(",")).apply()
    }

    /** The server id a local spool received when its creation was synced, or the id itself. */
    fun resolved(key: String, id: Int): Int = if (id < 0) storage.preferences.getInt("resolved:$key:$id", id) else id
    val profiles = dao.profiles()
    fun active() = storage.preferences.getString("active", null)
    fun select(key: String) {
        storage.preferences.edit().putString("active", key).apply()
    }

    /** The cached inventory, parsed off the main thread and only when its JSON changed. */
    fun observe(key: String): Flow<Stock> = dao.observe(key)
        .distinctUntilChanged { old, new -> old?.json == new?.json }
        .map { it.read() }
        .flowOn(Dispatchers.Default)
    fun count(key: String) = dao.count(key)

    /** One client per profile; the token is decrypted only when the profile is first used or re-connected. */
    private fun session(p: Profile): Session {
        sessions[p.key]?.takeIf { it.encrypted == p.encrypted }?.let { return it }
        val token = storage.token(p)
        return Session(p.encrypted, token, Network.service(p.url, token)).also { sessions[p.key] = it }
    }
    fun service(p: Profile): Api = session(p).api

    suspend fun connect(raw: String, username: String, password: String, ticket: String?): Profile {
        val base = origin(raw)
        val api = Network.service(base)
        val access = if (ticket == null) api.login(Login(username, password)) else api.exchange(Code(ticket))
        val key = base + "|" + access.username
        val profile = Profile(key, base, access.username, access.role, storage.encrypt(key, access.token))
        sessions.remove(key)
        dao.put(profile)
        select(key)
        return profile
    }

    suspend fun forget(p: Profile) {
        // Best effort, outside the lock so sync waits for nobody: an unreachable
        // server keeps the token until it expires.
        try {
            withTimeoutOrNull(SIGN_OUT_MS) { service(p).signOut() }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            // Offline or refused: the profile is removed all the same.
        }
        lock.withLock { drop(p) }
    }

    private suspend fun drop(p: Profile) {
        db.withTransaction {
            dao.discard(p.key)
            dao.clear(p.key)
            dao.remove(p.key)
        }
        sessions.remove(p.key)
        pictures.clear(p.key)
        val ids = storage.preferences.all.keys.filter {
            it == "local:${p.key}" || it == "rejected:${p.key}" || it.startsWith("resolved:${p.key}:")
        }
        storage.preferences.edit().apply { ids.forEach(::remove) }.apply()
    }
    suspend fun discard(p: Profile) = lock.withLock {
        db.withTransaction {
            dao.discard(p.key)
            dao.clear(p.key)
        }
    }
    suspend fun save(p: Profile, value: Spool) {
        require(p.role != "reader")
        lock.withLock {
            db.withTransaction {
                val stock = dao.snapshot(p.key).read()
                // A form may still hold a local spool whose creation was synced meanwhile;
                // its edit must go to the server spool instead of creating another one.
                val local = when {
                    value.id == 0 -> value.copy(id = nextLocalId(stock, storage.preferences.getInt("local:${p.key}", 0)))
                    else -> value.copy(id = resolved(p.key, value.id))
                }
                if (local.id < 0) storage.preferences.edit().putInt("local:${p.key}", minOf(local.id, storage.preferences.getInt("local:${p.key}", 0))).apply()
                val loaded = stock.spools.firstOrNull { it.id == local.id }?.remaining
                dao.append(Pending(profile = p.key, operation = UUID.randomUUID().toString(), localId = local.id, json = pendingJson(local, loaded)))
                dao.cache(Snapshot(p.key, gson.toJson(stock.replace(local))))
            }
        }
    }
    suspend fun refresh(p: Profile): Stock = lock.withLock {
        val api = service(p)
        val dropped = mutableSetOf<Int>()
        while (true) {
            val pending = dao.queue(p.key).firstOrNull() ?: break
            // Edits of a spool whose creation was refused would create it after all.
            val reply = if (pending.localId in dropped) {
                null
            } else {
                try {
                    api.sync(pending.edit())
                } catch (e: HttpException) {
                    if (!rejects(e.code())) throw e
                    null
                }
            }
            if (reply == null) {
                dao.done(pending.seq)
                if (pending.localId < 0) dropped += pending.localId
                val label = Network.gson.fromJson(pending.json, Spool::class.java).label()
                reject(p.key, label)
                continue
            }
            db.withTransaction {
                dao.done(pending.seq)
                if (pending.localId < 0) {
                    storage.preferences.edit().putInt("resolved:${p.key}:${pending.localId}", reply.id).apply()
                    dao.resolve(p.key, pending.localId, reply.id)
                    val stock = dao.snapshot(p.key).read()
                    // The snapshot may lack the local spool after a discard; the server copy arrives below.
                    stock.spools.firstOrNull { it.id == pending.localId }?.let { old ->
                        dao.cache(Snapshot(p.key, gson.toJson(stock.replace(old.copy(id = reply.id), old.id))))
                    }
                }
            }
        }
        val stock = Stock(api.brands(), api.products(), api.places(), api.spools(), api.devices(), api.overview())
        dao.cache(Snapshot(p.key, gson.toJson(stock)))
        stock
    }
    fun updates(p: Profile) = callbackFlow {
        val request = Request.Builder().url(p.url + "/api/v1/live").header("Authorization", "Bearer " + session(p).token).build()
        val connection = Network.http.newWebSocket(
            request,
            object : WebSocketListener() {
                override fun onMessage(webSocket: WebSocket, text: String) {
                    trySend(Unit)
                }
                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    close()
                }
                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    close()
                }
                override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                    webSocket.close(1000, null)
                }
            }
        )
        awaitClose { connection.cancel() }
    }
    suspend fun accounts() = dao.accounts()
}
