package de.spulenheld

import android.Manifest
import android.content.pm.PackageManager
import android.nfc.NdefMessage
import android.nfc.NdefRecord
import android.nfc.NfcAdapter
import android.nfc.tech.Ndef
import android.nfc.tech.NdefFormatable
import android.os.SystemClock
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ExperimentalGetImage
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.core.net.toUri
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.android.gms.tasks.Task
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Shows the camera preview and hands each frame to [process]. The frame is released when the
 * returned task completes, or at once when [process] returns null.
 */
@ExperimentalGetImage
@Composable
fun CameraFrames(process: (InputImage) -> Task<*>?) {
    val current by rememberUpdatedState(process)
    val ctx = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var granted by remember { mutableStateOf(ctx.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    if (!granted) {
        Action(tr("Kamera freigeben", "Allow camera"), icon = R.drawable.ic_scan_line) { permission.launch(Manifest.permission.CAMERA) }
        return
    }
    val view = remember { PreviewView(ctx) }
    var error by remember { mutableStateOf(false) }
    Box(Modifier.fillMaxWidth().height(360.dp).clip(PanelShape)) {
        AndroidView(factory = { view }, modifier = Modifier.matchParentSize())
        Canvas(Modifier.matchParentSize()) {
            val side = size.minDimension * .36f
            for (x in listOf(-1, 1)) {
                for (y in listOf(-1, 1)) {
                    val corner = center + Offset(side * x, side * y)
                    drawLine(Orange, corner, corner - Offset(26.dp.toPx() * x, 0f), 4.dp.toPx())
                    drawLine(Orange, corner, corner - Offset(0f, 26.dp.toPx() * y), 4.dp.toPx())
                }
            }
        }
    }
    if (error) Text(tr("Kamera nicht verfügbar", "Camera not available"))
    DisposableEffect(owner) {
        val provider = ProcessCameraProvider.getInstance(ctx)
        val executor = ContextCompat.getMainExecutor(ctx)
        var stopped = false
        var camera: ProcessCameraProvider? = null
        provider.addListener({
            if (!stopped) {
                runCatching {
                    val cameras = provider.get()
                    camera = cameras
                    val preview = Preview.Builder().build()
                    preview.setSurfaceProvider(view.surfaceProvider)
                    val analysis = ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                    analysis.setAnalyzer(executor) { proxy ->
                        val image = proxy.image
                        // A frame that cannot be handed over is skipped; it must still be released.
                        val task = if (stopped || image == null) null else runCatching { current(InputImage.fromMediaImage(image, proxy.imageInfo.rotationDegrees)) }.getOrNull()
                        if (task == null) proxy.close() else task.addOnCompleteListener { proxy.close() }
                    }
                    cameras.bindToLifecycle(owner, if (cameras.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)) CameraSelector.DEFAULT_BACK_CAMERA else CameraSelector.DEFAULT_FRONT_CAMERA, preview, analysis)
                }.onFailure { error = true }
            }
        }, executor)
        onDispose {
            stopped = true
            camera?.unbindAll()
        }
    }
}

/**
 * Shows the camera and reports QR codes. It keeps scanning after a code was refused, so the
 * user can aim at another label; the same code is reported again only after [REPEAT_MS].
 * Accepting a code leaves the scan page, which closes the scanner.
 */
@ExperimentalGetImage
@Composable
fun CameraScan(onScan: (String) -> Unit) {
    val scanner = remember { BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()) }
    val done = remember { AtomicBoolean(false) }
    val last = remember { RepeatFilter(REPEAT_MS) }
    DisposableEffect(scanner) {
        onDispose {
            // A recognition still running when the scanner closes must not navigate anymore.
            done.set(true)
            scanner.close()
        }
    }
    CameraFrames { image ->
        if (done.get()) {
            null
        } else {
            // Success listeners run on the main thread, like the navigation they trigger.
            scanner.process(image).addOnSuccessListener { codes ->
                val raw = codes.firstOrNull()?.rawValue
                if (raw != null && !done.get() && last.pass(raw, SystemClock.elapsedRealtime())) onScan(raw)
            }
        }
    }
    Text(tr("QR-Code in den Rahmen halten. Die Kamera bleibt nach einem Hinweis aktiv.", "Hold the QR code inside the frame. The camera stays on after a notice."))
}

private const val REPEAT_MS = 3000L

/** Lets a value through unless it is the same as the last one within [periodMs]. */
class RepeatFilter(private val periodMs: Long) {
    private var value: String? = null
    private var at = 0L
    fun pass(next: String, now: Long): Boolean {
        if (next == value && now - at < periodMs) return false
        value = next
        at = now
        return true
    }
}

@Composable
fun TagScan(activity: MainActivity, vm: StockViewModel) {
    val adapter = NfcAdapter.getDefaultAdapter(activity)
    if (adapter == null || !adapter.isEnabled) {
        Text(tr("NFC ist nicht verfügbar oder deaktiviert.", "NFC is unavailable or turned off."))
        return
    }
    val write = vm.writing
    val spool = vm.selected
    val url = vm.profile!!.url
    Text(if (write) tr("Eigenen beschreibbaren NTAG anhalten. Der bisherige Inhalt wird ersetzt.", "Hold your writable NTAG near the phone. Its previous content will be replaced.") else tr("NFC-Tag oder Chip einer Bambu-Spule an das Gerät halten", "Hold the NFC tag or a Bambu spool's chip near the phone"))
    var armed by remember { mutableStateOf(!write) }
    if (!armed) Action(tr("Tag jetzt beschreiben", "Write tag now"), icon = R.drawable.ic_nfc) { armed = true }
    if (armed) {
        DisposableEffect(adapter) {
            var active = true
            adapter.enableReaderMode(activity, { tag ->
                try {
                    val tech = Ndef.get(tag)
                    if (write) {
                        require(spool != null && spool.id > 0 && spool.tray_uuid == null)
                        val message = NdefMessage(arrayOf(NdefRecord.createUri((url + "/s/" + spool.id).toUri())))
                        if (tech != null) {
                            tech.use {
                                it.connect()
                                require(it.isWritable && it.maxSize >= message.toByteArray().size)
                                it.writeNdefMessage(message)
                            }
                        } else {
                            requireNotNull(NdefFormatable.get(tag)).use {
                                it.connect()
                                it.format(message)
                            }
                        }
                        val uid = tag.id.hex()
                        activity.runOnUiThread {
                            if (active) {
                                active = false
                                vm.save(spool.copy(nfc_id = uid))
                            }
                        }
                    } else {
                        // Manufacturer chips such as Bambu RFID tags carry no NDEF data; their UID still identifies the spool.
                        val raw = tech?.let { ndef ->
                            runCatching {
                                ndef.use {
                                    it.connect()
                                    it.ndefMessage?.records?.firstOrNull()?.toUri()?.toString()
                                }
                            }.getOrNull()
                        }
                        val uid = tag.id.hex()
                        activity.runOnUiThread { if (active) vm.scannedTag(raw, uid) }
                    }
                } catch (_: Exception) {
                    activity.runOnUiThread { if (active) vm.message = tr("Tag konnte nicht verarbeitet werden", "Unable to process tag") }
                }
            }, NfcAdapter.FLAG_READER_NFC_A, null)
            onDispose {
                active = false
                adapter.disableReaderMode(activity)
            }
        }
    }
}
