package de.spulenheld

import androidx.room.withTransaction
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

fun nextLocalId(stock: Stock) = minOf(0, stock.spools.minOfOrNull { it.id } ?: 0) - 1
fun Pending.edit(): Edit = Edit(operation, localId.takeIf { it > 0 }, Network.gson.fromJson(json, Spool::class.java).input())
fun Snapshot?.read(): Stock = if (this == null) Stock() else Network.gson.fromJson(json, Stock::class.java)

@Singleton
class Repository @Inject constructor(private val storage: Storage) {
    private val lock = Mutex()
    val pictures = PrinterPictures(::service)
    private val db = storage.db
    private val dao = db.store()
    private val gson = Network.gson
    val profiles = dao.profiles()
    fun active() = storage.preferences.getString("active", null)
    fun select(key: String) {
        storage.preferences.edit().putString("active", key).apply()
    }
    fun observe(key: String) = dao.observe(key).map { it.read() }
    fun count(key: String) = dao.count(key)
    fun service(p: Profile) = Network.service(p.url, storage.token(p))

    suspend fun connect(raw: String, username: String, password: String, ticket: String?): Profile {
        val base = origin(raw)
        val api = Network.service(base)
        val access = if (ticket == null) api.login(Login(username, password)) else api.exchange(Code(ticket))
        val key = base + "|" + access.username
        val profile = Profile(key, base, access.username, access.role, storage.encrypt(key, access.token))
        dao.put(profile)
        select(key)
        return profile
    }

    suspend fun forget(p: Profile) = lock.withLock {
        db.withTransaction {
            dao.discard(p.key)
            dao.clear(p.key)
            dao.remove(p.key)
        }
        pictures.clear(p.key)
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
                val local = if (value.id == 0) value.copy(id = nextLocalId(stock)) else value
                dao.append(Pending(profile = p.key, operation = UUID.randomUUID().toString(), localId = local.id, json = gson.toJson(local)))
                dao.cache(Snapshot(p.key, gson.toJson(stock.replace(local))))
            }
        }
    }
    suspend fun refresh(p: Profile): Stock = lock.withLock {
        val api = service(p)
        while (true) {
            val pending = dao.queue(p.key).firstOrNull() ?: break
            val reply = api.sync(pending.edit())
            db.withTransaction {
                dao.done(pending.seq)
                if (pending.localId < 0) {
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
        val request = Request.Builder().url(p.url + "/api/v1/live").header("Authorization", "Bearer " + storage.token(p)).build()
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
