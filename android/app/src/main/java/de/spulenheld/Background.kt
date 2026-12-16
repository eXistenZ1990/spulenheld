package de.spulenheld

import android.Manifest
import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.content.edit
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import dagger.hilt.android.HiltAndroidApp
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import kotlinx.coroutines.CancellationException

var english by mutableStateOf(false)
fun tr(de: String, en: String) = if (english) en else de

@HiltAndroidApp
class SpulenheldApp : Application() {
    @Inject lateinit var repo: Repository
    override fun onCreate() {
        super.onCreate()
        english = getSharedPreferences("settings", 0).getBoolean("english", false)
        getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("alerts", tr("Warnungen", "Alerts"), NotificationManager.IMPORTANCE_DEFAULT))
        val job = PeriodicWorkRequestBuilder<SyncWorker>(15, TimeUnit.MINUTES).setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
        WorkManager.getInstance(this).enqueueUniquePeriodicWork("stock", ExistingPeriodicWorkPolicy.KEEP, job)
    }
}

class SyncWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext as SpulenheldApp
        var retry = false
        for (p in app.repo.accounts()) {
            try {
                notifyStock(app, p, app.repo.refresh(p))
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                retry = true
            }
        }
        return if (retry && runAttemptCount < 3) Result.retry() else Result.success()
    }
}

fun notifyStock(ctx: Context, p: Profile, stock: Stock) {
    val manager = ctx.getSystemService(NotificationManager::class.java)
    val id = p.key.hashCode()
    if (Build.VERSION.SDK_INT >= 33 && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
    val prefs = ctx.getSharedPreferences("alerts", Context.MODE_PRIVATE)
    val count = stock.alerts()
    val signature = stock.overview.toString() + count
    if (count == 0) {
        manager.cancel(id)
        prefs.edit { remove(p.key) }
        return
    }
    if (signature == prefs.getString(p.key, null)) return
    val intent = Intent(ctx, MainActivity::class.java).putExtra("alerts", p.key)
    val launch = PendingIntent.getActivity(ctx, id, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    val notification = NotificationCompat.Builder(ctx, "alerts").setSmallIcon(R.drawable.icon).setContentTitle("Spulenheld · " + p.user).setContentText(tr("Offene Warnungen: ", "Active alerts: ") + count + " · " + p.url).setContentIntent(launch).setAutoCancel(true).build()
    manager.notify(id, notification)
    prefs.edit { putString(p.key, signature) }
}
