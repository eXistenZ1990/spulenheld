package de.spulenheld

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import android.nfc.NdefMessage
import android.nfc.NdefRecord
import android.nfc.NfcAdapter
import android.nfc.tech.Ndef
import android.nfc.tech.NdefFormatable
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ExperimentalGetImage
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage

@ExperimentalGetImage
@Composable
fun CameraScan(onScan: (String) -> Unit) {
    val ctx = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var granted by remember { mutableStateOf(ctx.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    if (!granted) {
        Button(onClick = { permission.launch(Manifest.permission.CAMERA) }) { Text(tr("Kamera freigeben", "Allow camera")) }
        return
    }
    val view = remember { PreviewView(ctx) }
    var error by remember { mutableStateOf(false) }
    AndroidView(factory = { view }, modifier = Modifier.fillMaxWidth().height(360.dp))
    if (error) Text(tr("Kamera nicht verfügbar", "Camera not available"))
    DisposableEffect(owner) {
        val scanner = BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build())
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
                        if (stopped || image == null) {
                            proxy.close()
                        } else {
                            scanner.process(InputImage.fromMediaImage(image, proxy.imageInfo.rotationDegrees)).addOnSuccessListener { codes ->
                                codes.firstOrNull()?.rawValue?.let {
                                    if (!stopped) {
                                        stopped = true
                                        onScan(it)
                                    }
                                }
                            }.addOnCompleteListener { proxy.close() }
                        }
                    }
                    cameras.bindToLifecycle(owner, if (cameras.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)) CameraSelector.DEFAULT_BACK_CAMERA else CameraSelector.DEFAULT_FRONT_CAMERA, preview, analysis)
                }.onFailure { error = true }
            }
        }, executor)
        onDispose {
            stopped = true
            camera?.unbindAll()
            scanner.close()
        }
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
    if (!armed) Button(onClick = { armed = true }) { Text(tr("Tag jetzt beschreiben", "Write tag now")) }
    if (armed) {
        DisposableEffect(adapter) {
            var active = true
            adapter.enableReaderMode(activity, { tag ->
                try {
                    val tech = Ndef.get(tag)
                    if (write) {
                        require(spool != null && spool.id > 0 && spool.tray_uuid == null)
                        val message = NdefMessage(arrayOf(NdefRecord.createUri(Uri.parse(url + "/s/" + spool.id))))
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
