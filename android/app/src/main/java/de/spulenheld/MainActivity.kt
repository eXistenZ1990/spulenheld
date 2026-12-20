package de.spulenheld

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.camera.core.ExperimentalGetImage
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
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
        // An alert notification may belong to another profile than the open one.
        if (destination != null) vm.openAlerts(destination)
        if (label != null) {
            if (vm.profile == null) vm.launchLabel = label else vm.scanned(label)
        }
    }

    @androidx.annotation.OptIn(ExperimentalGetImage::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bars = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
        val app = applicationContext
        vm.onStock = { p, data -> notifyStock(app, p, data) }
        if (savedInstanceState == null) route(intent)
        setContent {
            WorkshopTheme { AppScreen(this, vm) }
        }
    }

    // Live updates only while the app is visible; the background worker covers the rest.
    override fun onStart() {
        super.onStart()
        vm.foreground(true)
    }

    override fun onStop() {
        vm.foreground(false)
        super.onStop()
    }
}

@Composable
fun Heading(text: String) {
    Text(text, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
}

@Composable
fun Action(text: String, enabled: Boolean = true, icon: Int? = null, click: () -> Unit) {
    Button(onClick = click, enabled = enabled, shape = ControlShape, colors = ButtonDefaults.buttonColors(containerColor = Orange, contentColor = Graphite), modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
        if (icon != null) {
            Glyph(icon)
            Spacer(Modifier.width(8.dp))
        }
        Text(text)
    }
}

@Composable
fun Secondary(text: String, icon: Int? = null, click: () -> Unit) {
    OutlinedButton(onClick = click, shape = ControlShape, colors = ButtonDefaults.outlinedButtonColors(containerColor = MaterialTheme.colorScheme.surface, contentColor = MaterialTheme.colorScheme.onSurface), border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), modifier = Modifier.fillMaxWidth().heightIn(min = 50.dp)) {
        if (icon != null) {
            Glyph(icon)
            Spacer(Modifier.width(8.dp))
        }
        Text(text)
    }
}

@Composable
fun Field(title: String, value: String, change: (String) -> Unit) {
    OutlinedTextField(shape = ControlShape, value = value, onValueChange = change, label = { Text(title) }, singleLine = true, modifier = Modifier.fillMaxWidth())
}

@Composable
fun Section(content: @Composable () -> Unit) {
    Card(Modifier.fillMaxWidth(), shape = PanelShape, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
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
    Scaffold(modifier = Modifier.imePadding(), topBar = {
        Column(Modifier.background(MaterialTheme.colorScheme.surface).statusBarsPadding().padding(horizontal = 16.dp)) {
            Row(Modifier.fillMaxWidth().heightIn(min = 62.dp), verticalAlignment = Alignment.CenterVertically) {
                if (vm.page != Page.Inventory && (p != null || vm.page != Page.Connect)) IconButton(onClick = { vm.back() }) { androidx.compose.material3.Icon(androidx.compose.ui.res.painterResource(R.drawable.ic_arrow_left), tr("Zurück", "Back")) }
                androidx.compose.material3.Icon(androidx.compose.ui.res.painterResource(R.drawable.mark), null, Modifier.size(34.dp), tint = Orange)
                Text(" Spulenheld", maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                TextButton(onClick = {
                    english = !english
                    activity.getSharedPreferences("settings", 0).edit { putBoolean("english", english) }
                }) { Text(tr("DE", "EN")) }
            }
            if (p != null && vm.page != Page.Connect) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    // The pending count gets its own line so a long address cannot cut it off.
                    Column(Modifier.weight(1f)) {
                        Text((if (vm.online) "● Online" else "○ Offline") + " · " + p.user + " · " + p.url, style = MaterialTheme.typography.labelMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        if (vm.pending > 0) Text(tr("Ausstehend: ", "Pending: ") + vm.pending, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                    }
                    IconButton(onClick = { vm.refresh() }) { androidx.compose.material3.Icon(androidx.compose.ui.res.painterResource(R.drawable.ic_refresh_cw), tr("Synchronisieren", "Sync"), Modifier.size(19.dp)) }
                }
                if (vm.connection.isNotBlank()) Text(vm.connection, color = MaterialTheme.colorScheme.error)
            }
            if (vm.message.isNotEmpty()) TextButton(onClick = { vm.message = "" }) { Text(vm.message + " ×", color = MaterialTheme.colorScheme.error) }
            HorizontalDivider()
        }
    }, bottomBar = {
        if (p != null && vm.page !in listOf(Page.Scan, Page.Nfc, Page.Form, Page.Connect)) {
            NavigationBar(containerColor = Graphite) {
                listOf(Triple(Page.Inventory, R.drawable.mark, tr("Spulen", "Spools")), Triple(Page.Ams, R.drawable.ic_printer, "AMS"), Triple(Page.Alerts, R.drawable.ic_bell, tr("Hinweise", "Alerts") + if (vm.stock.alerts() > 0) " " + vm.stock.alerts() else ""), Triple(Page.Profiles, R.drawable.ic_user_round, tr("Profile", "Profiles"))).forEach { (dest, icon, label) ->
                    NavigationBarItem(colors = NavigationBarItemDefaults.colors(selectedIconColor = Graphite, selectedTextColor = Orange, indicatorColor = Orange, unselectedIconColor = OnPanelMuted, unselectedTextColor = OnPanelMuted), selected = vm.page == dest || (dest == Page.Inventory && vm.page == Page.Details), onClick = {
                        vm.scan = ScanState()
                        vm.page = dest
                        vm.message = ""
                    }, icon = { Glyph(icon, 24) }, label = { Text(label) })
                }
            }
        }
    }) { padding ->
        val inventoryState = key(p?.key) { androidx.compose.runtime.saveable.rememberSaveableStateHolder() }
        key(vm.page, p?.key) {
            val lazy = Modifier.fillMaxSize().padding(padding)
            // Pages with long lists scroll lazily; the others share one scrolling column.
            when (vm.page) {
                Page.Inventory -> inventoryState.SaveableStateProvider("inventory") { Inventory(vm, lazy) }

                Page.Move -> Move(vm, lazy)

                Page.Ams -> AmsPage(vm, lazy)

                Page.Alerts -> Alerts(vm, lazy)

                else -> {
                    Column(Modifier.fillMaxSize().padding(padding).verticalScroll(rememberScrollState()).padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        when (vm.page) {
                            Page.Connect -> Connect(vm)

                            Page.Inventory, Page.Move, Page.Ams, Page.Alerts -> Unit

                            Page.Details -> Details(vm)

                            Page.Form -> Form(vm)

                            Page.Profiles -> Profiles(vm)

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
    }
}

@Composable
fun Connect(vm: StockViewModel) {
    var url by remember(vm.ticket) { mutableStateOf(vm.ticket?.url ?: "") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    val paired = vm.ticket != null
    Banner(tr("Server verbinden", "Connect server"), tr("FILAMENTVERWALTUNG", "FILAMENT INVENTORY"))
    if (!paired) {
        Text(tr("Am Computer unter „Daten & Sicherung“ den Kopplungscode erstellen.", "Create a pairing code under Data & backup on your computer."))
        Action(tr("QR-Code scannen", "Scan QR code"), icon = R.drawable.ic_scan_line) { vm.openScanner() }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            HorizontalDivider(Modifier.weight(1f))
            Text(tr("oder anmelden", "or sign in"), style = MaterialTheme.typography.bodySmall)
            HorizontalDivider(Modifier.weight(1f))
        }
        var visible by remember { mutableStateOf(false) }
        Field(tr("Server-Adresse", "Server URL"), url) { url = it }
        Field(tr("Benutzername", "Username"), username) { username = it }
        OutlinedTextField(shape = ControlShape, value = password, onValueChange = { password = it }, label = { Text(tr("Passwort", "Password")) }, singleLine = true, visualTransformation = if (visible) VisualTransformation.None else PasswordVisualTransformation(), trailingIcon = { IconButton(onClick = { visible = !visible }) { androidx.compose.material3.Icon(androidx.compose.ui.res.painterResource(if (visible) R.drawable.ic_eye_off else R.drawable.ic_eye), if (visible) tr("Verbergen", "Hide") else tr("Anzeigen", "Show")) } }, modifier = Modifier.fillMaxWidth())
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
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Glyph(R.drawable.ic_server)
                Text(p.user + " · " + p.url, fontWeight = FontWeight.Bold)
            }
            Text(roleName(p.role))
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
