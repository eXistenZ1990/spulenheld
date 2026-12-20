package de.spulenheld

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.SystemClock
import android.util.LruCache
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.ResponseBody

private const val MAX_PNG_BYTES = 2L * 1024 * 1024
private const val MAX_EDGE = 512

// Catalog covers are small; this bounds the decode work of a highly compressed image.
private const val MAX_SOURCE_PIXELS = 2048L * 2048
private const val RETRY_AFTER_MS = 60_000L

// Numeric catalog IDs may be reused after a catalog sync or a server switch.
private data class PictureKey(val profile: String, val id: Int, val ref: String)

class PrinterPictures(private val service: (Profile) -> Api) {
    // Tests replace the clock to pass the retry delay.
    internal var now: () -> Long = { SystemClock.elapsedRealtime() }

    private val cache = object : LruCache<PictureKey, Bitmap>(8 * 1024 * 1024) {
        override fun sizeOf(key: PictureKey, value: Bitmap) = value.allocationByteCount
    }
    private val failed = ConcurrentHashMap<PictureKey, Long>()

    // A load that started before a profile was forgotten must not refill its cache.
    private val generations = ConcurrentHashMap<String, Int>()

    fun clear(profile: String) {
        generations.merge(profile, 1, Int::plus)
        cache.snapshot().keys.filter { it.profile == profile }.forEach { cache.remove(it) }
        failed.keys.removeIf { it.profile == profile }
    }

    suspend fun load(profile: Profile, printer: Printer, online: Boolean): Bitmap? {
        val id = printer.catalog_id?.takeIf { it > 0 } ?: return null
        val ref = printer.catalog_model?.takeIf { it.isNotBlank() } ?: return null
        val key = PictureKey(profile.key, id, ref)
        cache.get(key)?.let { return it }
        if (!online) return null
        failed[key]?.let { if (now() - it < RETRY_AFTER_MS) return null }
        val generation = generations[profile.key] ?: 0
        val bitmap = try {
            withContext(Dispatchers.IO) {
                service(profile).printerPicture(id, ref).use { decode(it) }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            // Covers are optional. A failure must not change the printer's live status.
            null
        }
        if ((generations[profile.key] ?: 0) != generation) return null
        if (bitmap == null) {
            failed[key] = now()
        } else {
            failed.remove(key)
            cache.put(key, bitmap)
        }
        return bitmap
    }

    private fun decode(body: ResponseBody): Bitmap? {
        if (body.contentLength() > MAX_PNG_BYTES) return null
        val source = body.source()
        if (source.request(MAX_PNG_BYTES + 1)) return null
        val bytes = source.readByteArray()
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)
        val edge = maxOf(options.outWidth, options.outHeight)
        val pixels = options.outWidth.toLong() * options.outHeight
        if (options.outMimeType != "image/png" || edge < 1 || pixels > MAX_SOURCE_PIXELS) return null
        options.inJustDecodeBounds = false
        options.inSampleSize = 1
        while (edge > MAX_EDGE * options.inSampleSize) {
            options.inSampleSize *= 2
        }
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)
    }
}
