package de.spulenheld

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.graphics.toColorInt

val Orange = Color(0xFFFF702E)
val Graphite = Color(0xFF191A1D)
val PanelShape = RoundedCornerShape(20.dp)
val ControlShape = RoundedCornerShape(13.dp)

// Banner, AMS and navigation stay graphite in both themes; these tokens keep them consistent.
val PanelRaised = Color(0xFF36373A)
val SlotSurface = Color(0xFF2A2B2F)
val SlotChosen = Color(0xFF3B2A24)
val SlotEdge = Color(0xFF6E6F74)
val OnPanel = Color.White
val OnPanelMuted = Color(0xFFC6C6CA)
val AccentSoft = Color(0xFFFFB084)
private val ink = Color(0xFF202124)
private val paper = Color(0xFFF6F6F3)
private val lead = Color(0xFFB33D00)
private val body = FontFamily(Font(R.font.dm_regular), Font(R.font.dm_bold, FontWeight.SemiBold))
private val display = FontFamily(Font(R.font.manrope, FontWeight.ExtraBold))

@Composable
fun WorkshopTheme(content: @Composable () -> Unit) {
    val colors = darkColorScheme(
        primary = Color(0xFFFF955D), onPrimary = Graphite, background = Color(0xFF141416), surface = ink,
        onBackground = paper, onSurface = paper, surfaceVariant = Color(0xFF303135), onSurfaceVariant = Color(0xFFC9C9CB),
        outline = Color(0xFF818286), outlineVariant = Color(0xFF3B3C40), surfaceContainer = ink,
        primaryContainer = Color(0xFF4C2B1D), onPrimaryContainer = Color(0xFFFFBD97),
        secondary = Color(0xFFC9C9CB), onSecondary = Graphite, secondaryContainer = Color(0xFF3B3C40), onSecondaryContainer = paper,
        tertiary = Color(0xFF59CCB7), onTertiary = Graphite, tertiaryContainer = Color(0xFF173F38), onTertiaryContainer = Color(0xFFA6EFE0),
        inverseSurface = Color(0xFFECEBE7), inverseOnSurface = Graphite, inversePrimary = lead,
        surfaceTint = Color(0xFFFF955D), surfaceDim = Color(0xFF141416), surfaceBright = Color(0xFF393A3E),
        surfaceContainerLowest = Color(0xFF0F0F11), surfaceContainerLow = Color(0xFF1B1C1F),
        surfaceContainerHigh = Color(0xFF2A2B2F), surfaceContainerHighest = Color(0xFF34353A),
        error = Color(0xFFFFB4AB), onError = Color(0xFF690005), errorContainer = Color(0xFF93000A), onErrorContainer = Color(0xFFFFDAD6)
    )
    val base = Typography()
    MaterialTheme(
        colorScheme = colors,
        typography = base.copy(
            headlineSmall = base.headlineSmall.copy(fontFamily = display, fontSize = 26.sp, letterSpacing = (-0.8).sp),
            titleLarge = base.titleLarge.copy(fontFamily = display, letterSpacing = (-0.6).sp),
            titleMedium = base.titleMedium.copy(fontFamily = display, letterSpacing = (-0.3).sp),
            bodyLarge = base.bodyLarge.copy(fontFamily = body),
            bodyMedium = base.bodyMedium.copy(fontFamily = body),
            bodySmall = base.bodySmall.copy(fontFamily = body),
            labelMedium = base.labelMedium.copy(fontFamily = body),
            labelLarge = base.labelLarge.copy(fontFamily = body, fontWeight = FontWeight.SemiBold)
        ),
        content = content
    )
}

@Composable
fun Glyph(id: Int, size: Int = 20) {
    Icon(painterResource(id), null, Modifier.size(size.dp))
}

@Composable
fun Banner(title: String, subtitle: String, picture: Int = R.drawable.spool, cover: android.graphics.Bitmap? = null) {
    Box(Modifier.fillMaxWidth().clip(PanelShape).background(Brush.linearGradient(listOf(PanelRaised, Graphite)))) {
        Canvas(Modifier.matchParentSize()) {
            val step = 16.dp.toPx()
            for (x in 1..(size.width / step).toInt()) for (y in 1..(size.height / step).toInt()) drawCircle(Color.White.copy(alpha = .11f), .8.dp.toPx(), Offset(x * step, y * step))
        }
        Row(Modifier.fillMaxWidth().padding(start = 18.dp, end = 8.dp, top = 8.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(subtitle, color = AccentSoft, style = MaterialTheme.typography.labelLarge)
                Text(title, color = OnPanel, style = MaterialTheme.typography.titleLarge)
            }
            if (cover == null) {
                Image(painterResource(picture), null, Modifier.size(116.dp))
            } else {
                val image = remember(cover) { cover.asImageBitmap() }
                Image(
                    image,
                    null,
                    Modifier.testTag("catalog-cover").size(116.dp)
                        .background(Brush.radialGradient(listOf(Color.White.copy(alpha = 0.21f), Color.Transparent)))
                        .padding(6.dp)
                )
            }
        }
    }
}

fun filamentColors(values: List<String>): List<Color> = values.mapNotNull { runCatching { Color(it.toColorInt()) }.getOrNull() }.ifEmpty { listOf(Color(0xFF919599)) }

// Winding radii in the 200 x 170 drawing space, shared with the web spool.
const val FULL_RADIUS = 59f
const val CORE_RADIUS = 30f
private const val PERSPECTIVE = 34f / 59f
private const val WINDOW_INNER = 45f
private const val WINDOW_OUTER = 54.5f

// The filament volume follows the ring area, so the radius follows its square root.
fun windingRadius(level: Float): Float {
    val fill = if (level.isNaN()) 1f else level.coerceIn(0f, 1f)
    return kotlin.math.sqrt(CORE_RADIUS * CORE_RADIUS + fill * (FULL_RADIUS * FULL_RADIUS - CORE_RADIUS * CORE_RADIUS))
}

private fun DrawScope.cylinder(brush: Brush, radius: Float) {
    val depth = radius * PERSPECTIVE
    drawRoundRect(brush, Offset(61f - depth, 85f - radius), Size(116f + depth, 2 * radius), CornerRadius(depth, radius))
}

private fun shade(radius: Float) = Brush.verticalGradient(
    listOf(Color.Black.copy(.35f), Color.Transparent, Color.White.copy(.46f), Color.Transparent, Color.Black.copy(.18f), Color.Black.copy(.65f)),
    85f - radius,
    85f + radius
)

// The winding and face share a 200 x 170 drawing space in compact and full cards.
// The level (0 to 1) shrinks the winding toward the core as the spool empties.
@Composable
fun Reel(colors: List<Color>, modifier: Modifier, level: Float = 1f) {
    Canvas(modifier) {
        val factor = minOf(size.width / 200, size.height / 170)
        val radius = windingRadius(level)
        scale(factor, factor, Offset.Zero) {
            rotate(22f, Offset(100f, 85f)) {
                val rim = Brush.verticalGradient(listOf(Color(0xFF75767B), Color(0xFF35363A), Graphite, Color(0xFF494A50)), 15f, 155f)
                drawOval(rim, Offset(18f, 15f), Size(78f, 140f))
                cylinder(SolidColor(Color(0xFF2E2F33)), CORE_RADIUS)
                cylinder(shade(CORE_RADIUS), CORE_RADIUS)
                if (radius - CORE_RADIUS > .25f) {
                    val depth = radius * PERSPECTIVE
                    val thread = Brush.horizontalGradient(if (colors.size == 1) colors + colors else colors, 61f - depth, 142f)
                    cylinder(thread, radius)
                    cylinder(shade(radius), radius)
                    var x = 61f - depth
                    while (x < 139f) {
                        val h = radius * kotlin.math.sqrt(1f - ((61f - x).coerceAtLeast(0f) / depth).let { it * it })
                        drawLine(Color.Black.copy(.19f), Offset(x, 85f - h), Offset(x, 85f + h), 1f)
                        x += 2.5f
                    }
                }
                drawOval(Graphite, Offset(96f, 14f), Size(81f, 142f))
                drawOval(rim, Offset(103f, 16f), Size(78f, 138f))
                drawOval(Color.Gray, Offset(103f, 16f), Size(78f, 138f), style = Stroke(1f))
                scale(.56f, 1f, Offset(142f, 85f)) {
                    // The flange windows show filament only where the winding still reaches.
                    val seen = minOf(radius, WINDOW_OUTER) - WINDOW_INNER
                    val band = WINDOW_INNER + seen / 2
                    for (i in 0..3) {
                        drawArc(Color.Black, 15f + i * 90, 55f, false, Offset(91f, 34f), Size(102f, 102f), style = Stroke(13f))
                        if (seen > .25f) {
                            drawArc(colors.first(), 17f + i * 90, 51f, false, Offset(142f - band, 85f - band), Size(2 * band, 2 * band), style = Stroke(seen))
                        }
                    }
                    drawCircle(Color(0xFF111215), 22f, Offset(142f, 85f))
                    drawCircle(Color.Gray, 22f, Offset(142f, 85f), style = Stroke(2f))
                    drawCircle(Color.DarkGray, 32f, Offset(142f, 85f), style = Stroke(2f))
                }
            }
        }
    }
}

// The edge keeps black or white filament visible against the track on any surface.
@Composable
fun Gauge(colors: List<Color>, ratio: Float, edge: Color = MaterialTheme.colorScheme.outline) {
    Box(Modifier.fillMaxWidth().height(7.dp).clip(ControlShape).background(Color.Gray.copy(.24f))) {
        Box(Modifier.fillMaxWidth(ratio.coerceIn(0f, 1f)).height(7.dp).clip(ControlShape).background(Brush.horizontalGradient(if (colors.size == 1) colors + colors else colors)).border(1.dp, edge, ControlShape))
    }
}
