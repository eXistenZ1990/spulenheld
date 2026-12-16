package de.spulenheld

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.camera.core.ExperimentalGetImage
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import dagger.hilt.android.AndroidEntryPoint

@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    private val vm: StockViewModel by viewModels()
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        route(intent)
    }
    private fun route(intent: Intent) {
        val destination = intent.getStringExtra("alerts")
        val label = intent.data?.takeIf { it.isHierarchical }?.getQueryParameter("label")
        if (destination != null) {
            vm.showAlerts = destination
            if (vm.profile?.key == destination) vm.page = Page.Alerts
        }
        if (label != null) {
            if (vm.profile == null) vm.launchLabel = label else vm.scanned(label)
        }
    }

    @androidx.annotation.OptIn(ExperimentalGetImage::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val app = applicationContext
        vm.onStock = { p, data -> notifyStock(app, p, data) }
        if (savedInstanceState == null) route(intent)
        setContent {
            val dark = isSystemInDarkTheme()
            val colors = if (Build.VERSION.SDK_INT >= 31) {
                if (dark) dynamicDarkColorScheme(this) else dynamicLightColorScheme(this)
            } else if (dark) {
                darkColorScheme(primary = Color(0xFF81EAD5))
            } else {
                lightColorScheme(primary = Color(0xFF006E65))
            }
            MaterialTheme(colorScheme = colors) { AppScreen(this, vm) }
        }
    }
}

@Composable
fun Heading(text: String) {
    Text(text, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
}

@Composable
fun Action(text: String, enabled: Boolean = true, click: () -> Unit) {
    Button(onClick = click, enabled = enabled, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text(text) }
}

@Composable
fun Secondary(text: String, click: () -> Unit) {
    OutlinedButton(onClick = click, modifier = Modifier.fillMaxWidth().height(50.dp)) { Text(text) }
}

@Composable
fun Field(title: String, value: String, change: (String) -> Unit) {
    OutlinedTextField(value = value, onValueChange = change, label = { Text(title) }, singleLine = true, modifier = Modifier.fillMaxWidth())
}

@Composable
fun Section(content: @Composable () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) { content() }
    }
}

@ExperimentalGetImage
@Composable
fun AppScreen(activity: MainActivity, vm: StockViewModel) {
    val p = vm.profile
    val permissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { grants ->
        if (Build.VERSION.SDK_INT >= 37 && grants[Manifest.permission.ACCESS_LOCAL_NETWORK] == true) vm.refresh()
    }
    LaunchedEffect(p?.key) {
        if (p != null && Build.VERSION.SDK_INT >= 33) {
            val requests = buildList {
                add(Manifest.permission.POST_NOTIFICATIONS)
                if (Build.VERSION.SDK_INT >= 37 && !vm.networkPermissionRequested) {
                    vm.networkPermissionRequested = true
                    add(Manifest.permission.ACCESS_LOCAL_NETWORK)
                }
            }
            permissions.launch(requests.toTypedArray())
        }
    }
    BackHandler(vm.page != Page.Inventory && (p != null || vm.page != Page.Connect)) { vm.back() }
    Scaffold(topBar = {
        Column(Modifier.padding(horizontal = 16.dp)) {
            Row(Modifier.fillMaxWidth().height(62.dp), verticalAlignment = Alignment.CenterVertically) {
                if (vm.page != Page.Inventory && (p != null || vm.page != Page.Connect)) TextButton(onClick = { vm.back() }) { Text("←", style = MaterialTheme.typography.titleLarge) }
                Box(Modifier.size(28.dp).background(MaterialTheme.colorScheme.primary, CircleShape), contentAlignment = Alignment.Center) { Box(Modifier.size(12.dp).background(MaterialTheme.colorScheme.surface, CircleShape)) }
                Text("  Spulenheld", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                TextButton(onClick = {
                    english = !english
                    activity.getSharedPreferences("settings", 0).edit { putBoolean("english", english) }
                }) { Text(tr("DE", "EN")) }
            }
            if (p != null && vm.page != Page.Connect) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text((if (vm.online) "● Online" else "○ Offline") + " · " + p.user + " · " + p.url + (if (vm.pending > 0) tr(" · Ausstehend: ", " · Pending: ") + vm.pending else ""), modifier = Modifier.weight(1f), style = MaterialTheme.typography.labelMedium, maxLines = 2)
                    TextButton(onClick = { vm.refresh() }) { Text("Sync") }
                }
                if (vm.connection.isNotBlank()) Text(vm.connection, color = MaterialTheme.colorScheme.error)
            }
            if (vm.message.isNotEmpty()) TextButton(onClick = { vm.message = "" }) { Text(vm.message + " ×", color = MaterialTheme.colorScheme.error) }
            HorizontalDivider()
        }
    }, bottomBar = {
        if (p != null && vm.page !in listOf(Page.Scan, Page.Nfc, Page.Form, Page.Connect)) {
            NavigationBar {
                listOf(Triple(Page.Inventory, "◉", tr("Spulen", "Spools")), Triple(Page.Ams, "▥", "AMS"), Triple(Page.Alerts, "! " + vm.stock.alerts(), tr("Hinweise", "Alerts")), Triple(Page.Profiles, "⚙", tr("Profile", "Profiles"))).forEach { (dest, icon, label) ->
                    NavigationBarItem(selected = vm.page == dest, onClick = {
                        vm.scan = ScanState()
                        vm.page = dest
                        vm.message = ""
                    }, icon = { Text(icon, fontWeight = FontWeight.Bold) }, label = { Text(label) })
                }
            }
        }
    }) { padding ->
        key(vm.page, p?.key) {
            Column(Modifier.fillMaxSize().padding(padding).verticalScroll(rememberScrollState()).padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                when (vm.page) {
                    Page.Connect -> Connect(vm)

                    Page.Inventory -> Inventory(vm)

                    Page.Details -> Details(vm)

                    Page.Form -> Form(vm)

                    Page.Profiles -> Profiles(vm)

                    Page.Alerts -> Alerts(vm)

                    Page.Move -> Move(vm)

                    Page.Ams -> AmsPage(vm)

                    Page.Scan -> {
                        Heading(tr("QR-Code scannen", "Scan QR code"))
                        CameraScan(vm::scanned)
                    }

                    Page.Nfc -> {
                        Heading("NFC")
                        TagScan(activity, vm)
                    }
                }
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}

@Composable
fun Connect(vm: StockViewModel) {
    var url by remember(vm.ticket) { mutableStateOf(vm.ticket?.url ?: "") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    val paired = vm.ticket != null
    Heading(tr("Server verbinden", "Connect server"))
    if (!paired) {
        Text(tr("Am Computer unter „Daten & Sicherung“ den Kopplungscode erstellen.", "Create a pairing code under Data & backup on your computer."))
        Action(tr("QR-Code scannen", "Scan QR code")) { vm.openScanner() }
        HorizontalDivider()
        Field(tr("Server-Adresse", "Server URL"), url) { url = it }
        Field(tr("Benutzername", "Username"), username) { username = it }
        OutlinedTextField(value = password, onValueChange = { password = it }, label = { Text(tr("Passwort", "Password")) }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
    } else {
        Text(tr("Mit diesem Server verbinden?", "Connect to this server?"))
        Text(url, fontWeight = FontWeight.Bold)
        Secondary(tr("Anderen Code scannen", "Scan another code")) { vm.ticket = null }
    }
    if (url.startsWith("http:", true)) Text(tr("HTTP ist unverschlüsselt. Nur in einem vertrauenswürdigen Testnetz verwenden.", "HTTP is unencrypted. Use only on a trusted test network."), color = MaterialTheme.colorScheme.error)
    val network = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        // Public servers remain reachable even if local access was declined.
        vm.connect(url, username, password)
    }
    Action(tr("Verbinden", "Connect"), !vm.busy && url.isNotBlank() && (paired || (username.isNotBlank() && password.isNotBlank()))) {
        if (Build.VERSION.SDK_INT >= 37) {
            vm.networkPermissionRequested = true
            network.launch(Manifest.permission.ACCESS_LOCAL_NETWORK)
        } else {
            vm.connect(url, username, password)
        }
    }
}

@Composable
fun Profiles(vm: StockViewModel) {
    val profiles by vm.profiles.collectAsState(initial = emptyList())
    var confirm by remember { mutableStateOf("") }
    Heading(tr("Serverprofile", "Server profiles"))
    profiles.forEach { p ->
        Section {
            Text(p.user + " · " + p.url, fontWeight = FontWeight.Bold)
            Text(p.role)
            Row {
                TextButton(onClick = { vm.activate(p) }) { Text(tr("Öffnen", "Open")) }
                TextButton(onClick = { if (confirm == p.key) vm.forget(p) else confirm = p.key }) { Text(if (confirm == p.key) tr("Lokale Daten löschen?", "Delete local data?") else tr("Entfernen", "Remove")) }
            }
        }
    }
    Action(tr("Server hinzufügen", "Add server")) {
        vm.ticket = null
        vm.page = Page.Connect
    }
    if (vm.pending > 0) Secondary(if (confirm == "discard") tr("Wirklich verwerfen?", "Confirm discard?") else tr("Lokale Änderungen verwerfen", "Discard local edits")) { if (confirm == "discard") vm.discard() else confirm = "discard" }
}
