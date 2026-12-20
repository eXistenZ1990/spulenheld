package de.spulenheld

import android.os.SystemClock
import androidx.camera.core.ExperimentalGetImage
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.text.font.FontWeight
import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong

// Text recognition is slower than barcode scanning; reading the label every frame only flickers.
private const val TEXT_INTERVAL_MS = 800L

/**
 * Identifies the filament of a new spool from its manufacturer barcode or the label text and
 * hands it to [pick]. A new barcode is remembered for the chosen filament.
 */
@ExperimentalGetImage
@Composable
fun LabelScan(vm: StockViewModel, pick: (Product) -> Unit) {
    val codes = remember {
        BarcodeScanning.getClient(
            BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_EAN_13, Barcode.FORMAT_EAN_8, Barcode.FORMAT_UPC_A, Barcode.FORMAT_UPC_E).build()
        )
    }
    val reader = remember { TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS) }
    // Results of a request started before the last reset, pause or dispose are dropped.
    val generation = remember { AtomicInteger(0) }
    DisposableEffect(codes, reader) {
        onDispose {
            generation.incrementAndGet()
            codes.close()
            reader.close()
        }
    }
    var barcode by remember { mutableStateOf<String?>(null) }
    var text by remember { mutableStateOf("") }
    var paused by remember { mutableStateOf(false) }
    var choosing by remember { mutableStateOf(false) }
    val lastText = remember { AtomicLong(0) }
    val stock = vm.stock
    val known = barcode?.let { productForBarcode(it, stock.products) }
    fun reset() {
        generation.incrementAndGet()
        barcode = null
        text = ""
    }
    fun choose(product: Product) {
        generation.incrementAndGet()
        barcode?.let { vm.learnBarcode(product, it) }
        pick(product)
    }
    LaunchedEffect(known) { known?.let { choose(it) } }
    CameraFrames { image ->
        if (paused || choosing) return@CameraFrames null
        val current = generation.get()
        val tasks = mutableListOf<Task<*>>()
        if (barcode == null) {
            submit { codes.process(image) }?.addOnSuccessListener { found ->
                val code = found.firstNotNullOfOrNull { it.rawValue?.takeIf { value -> gtin(value) != null } }
                if (code != null && generation.get() == current) {
                    // Text read before belongs to whatever was in view earlier, maybe another spool.
                    text = ""
                    barcode = code
                }
            }?.let { tasks += it }
        }
        val now = SystemClock.elapsedRealtime()
        if (now - lastText.get() >= TEXT_INTERVAL_MS) {
            lastText.set(now)
            submit { reader.process(image) }?.addOnSuccessListener { result ->
                // Keep the last useful reading while the label moves out of view.
                if (generation.get() == current && (text.isBlank() || rankProducts(result.text, vm.stock).isNotEmpty())) text = result.text
            }?.let { tasks += it }
        }
        if (tasks.isEmpty()) null else Tasks.whenAll(tasks)
    }
    LabelChoices(vm, barcode, known, text, paused, ::choose, {
        generation.incrementAndGet()
        choosing = it
    }) {
        generation.incrementAndGet()
        paused = !paused
    }
    // A misread or a neighbouring item's code must not be stored for the chosen filament.
    if (barcode != null) Secondary(tr("Barcode neu lesen", "Read barcode again")) { reset() }
}

/** Starts a recognition; a detector that fails to start only skips this frame. */
private fun <T> submit(start: () -> Task<T>): Task<T>? = runCatching(start).getOrNull()

@Composable
private fun LabelChoices(vm: StockViewModel, barcode: String?, known: Product?, text: String, paused: Boolean, choose: (Product) -> Unit, open: (Boolean) -> Unit, toggle: () -> Unit) {
    val stock = vm.stock
    if (barcode != null && known == null) {
        Text(tr("Barcode $barcode ist noch unbekannt. Wähle das Filament, dann merkt sich Spulenheld den Code.", "Barcode $barcode is not known yet. Pick the filament and Spulenheld remembers the code."))
    }
    val candidates = rankProducts(text, stock)
    if (candidates.isEmpty()) {
        Text(tr("Barcode oder Etikett mit Marke, Material und Farbe ins Bild halten.", "Hold the barcode or the label with brand, material and color in view."))
    } else {
        Text(tr("Passende Filamente", "Matching filaments"), fontWeight = FontWeight.Bold)
        candidates.forEach { p -> Secondary(stock.title(p.id)) { choose(p) } }
    }
    Choice(tr("Filament aus der Liste", "Filament from the list"), "–", stock.products.map { it.id to stock.title(it.id) }, open) { id ->
        stock.product(id)?.let(choose)
    }
    Secondary(if (paused) tr("Erkennung fortsetzen", "Resume recognition") else tr("Erkennung anhalten", "Pause recognition"), click = toggle)
}
