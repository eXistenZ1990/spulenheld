package de.spulenheld

import java.time.LocalDate
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.test.currentTime
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class LogicTest {
    @Test
    fun `spool winding shrinks with the filament volume down to the core`() {
        assertEquals(FULL_RADIUS, windingRadius(1f), 0.001f)
        assertEquals(CORE_RADIUS, windingRadius(0f), 0.001f)
        assertEquals(FULL_RADIUS, windingRadius(1.4f), 0.001f)
        assertEquals(CORE_RADIUS, windingRadius(-0.2f), 0.001f)
        assertEquals(FULL_RADIUS, windingRadius(Float.NaN), 0.001f)
        val half = windingRadius(0.5f)
        assert(half > (FULL_RADIUS + CORE_RADIUS) / 2 && half < FULL_RADIUS)
    }

    private val base = "https://spulen.example"
    private val stock =
        Stock(
            brands = listOf(Brand(1, "Bambu", 250.0)),
            products = listOf(Product(1, "Basic", 1, "PLA", "", listOf("#112233"), "Blau", 1.24, 1.75, 20.0)),
            places = listOf(Place(1, "Keller", null), Place(2, "Regal", 1)),
            spools =
                listOf(
                    Spool(id = 3, product_id = 1, location_id = 2, remaining = 50.0),
                    Spool(id = 4, product_id = 1, slot_id = 9)
                ),
            devices =
                Devices(
                    printers =
                        listOf(
                            Printer(
                                1,
                                "X1C",
                                "online",
                                listOf(Ams(1, "AMS", 0, 30.0, 25.0, listOf(Bay(9, 1, true, Report("PLA", "112233", null, null), 4))))
                            )
                        )
                ),
            overview = Overview(low = listOf(3), limits = Limits(humidity = 25))
        )

    @Test
    fun `origin normalizes server urls and rejects paths and credentials`() {
        assertEquals(base, origin(" $base/ "))
        assertEquals("http://192.168.1.5:8080", origin("http://192.168.1.5:8080"))
        assertThrows(IllegalArgumentException::class.java) { origin("$base/app") }
        assertThrows(IllegalArgumentException::class.java) { origin("https://user:pw@spulen.example") }
        assertThrows(IllegalArgumentException::class.java) { origin("$base?x=1") }
    }

    @Test
    fun `labels are accepted only from the active server`() {
        assertEquals(Label.Reel(12), parseLabel("$base/s/12", base))
        assertEquals(Label.Location(7), parseLabel("$base/l/7", base))
        assertNull(parseLabel("https://other.example/s/12", base))
        assertNull(parseLabel("$base/x/12", base))
        assertNull(parseLabel("$base/s/0", base))
        assertNull(parseLabel("$base/s/12/extra", base))
        assertNull(parseLabel("not a url", base))
    }

    @Test
    fun `only a new spool fills up to a changed initial weight`() {
        assertEquals("750", remainingAfterInitial(isNew = true, initial = "1000", remaining = "1000", next = "750"))
        assertEquals("400", remainingAfterInitial(isNew = true, initial = "1000", remaining = "400", next = "750"))
        assertEquals("1000", remainingAfterInitial(isNew = false, initial = "1000", remaining = "1000", next = "250"))
    }

    @Test
    fun `net weight subtracts tare and rejects invalid input`() {
        assertEquals(750.5, net("1000,5", "250")!!, 0.0001)
        assertNull(net("200", "250"))
        assertNull(net("abc", "250"))
        assertNull(net("1000", ""))
        assertNull("-5".decimal())
    }

    @Test
    fun `local ids stay negative and unique`() {
        assertEquals(-1, nextLocalId(Stock(), 0))
        assertEquals(-1, nextLocalId(stock, 0))
        assertEquals(-3, nextLocalId(stock.replace(Spool(id = -2)), 0))
        assertEquals("#2", Spool(id = -2).label())
        assertEquals("S-0003", Spool(id = 3).label())
    }

    @Test
    fun `replace swaps a local spool for the synced one`() {
        val local = stock.replace(Spool(id = -1, product_id = 1))
        val synced = local.replace(Spool(id = 8, product_id = 1), -1)
        assertEquals(listOf(8, 3, 4), synced.spools.map { it.id })
    }

    @Test
    fun `positions show location path or printer slot`() {
        assertEquals("Keller / Regal", stock.position(stock.spools[0]))
        assertEquals("X1C · AMS · 2", stock.position(stock.spools[1]))
        val prusa = Printer(2, "MK4S", "online", listOf(Ams(2, "prusa", 0, null, null, listOf(Bay(10, 0, true, Report("PLA", "112233", null, null), 5)))))
        val loaded = stock.copy(devices = stock.devices.copy(printers = stock.devices.printers + prusa))
        assertEquals("MK4S · Eingelegte Spule · 1", loaded.position(Spool(id = 5, product_id = 1, slot_id = 10)))
        assertEquals("AMS 1", unitName(stock.devices.printers[0].units[0]))
        assertEquals("–", stock.place(null))
        assertEquals("Bambu · Basic · PLA · Blau · #112233", stock.title(1))
    }

    @Test
    fun `alerts count low spools and humid units of online printers`() {
        assertEquals(2, stock.alerts())
        val offline = stock.copy(devices = Devices(stock.devices.printers.map { it.copy(status = "offline") }))
        assertEquals(1, offline.alerts())
    }

    @Test
    fun `alerts count prints without enough filament`() {
        val short = ShortJob(9, "Halterung", "P1S", listOf(ShortItem(3, 85.0, 132.0)))
        val withShort = stock.copy(overview = stock.overview.copy(short = listOf(short)))
        assertEquals(3, withShort.alerts())
    }

    @Test
    fun `grams drop needless decimals`() {
        assertEquals("85", grams(85.0))
        assertEquals("12.3", grams(12.300000000000001))
        assertEquals("132", grams(131.996))
    }

    @Test
    fun `pending edits map local ids to creations`() {
        val created = Pending(profile = "p", operation = "op", localId = -1, json = Network.gson.toJson(Spool(id = -1, product_id = 1)))
        assertNull(created.edit().spool_id)
        val updated = created.copy(localId = 5)
        assertEquals(5, updated.edit().spool_id)
        assertEquals(1, updated.edit().spool.product_id)
        assertEquals(Stock(), null.read())
    }

    @Test
    fun `pending edits tell the server which weight they started from`() {
        val edited = Spool(id = 5, product_id = 1, remaining = 500.0, notes = "neu")
        val pending = Pending(profile = "p", operation = "op", localId = 5, json = pendingJson(edited, 500.0))
        assertEquals(500.0, pending.edit().spool.loaded_remaining)
        assertEquals("neu", pending.edit().spool.notes)
        val created = Pending(profile = "p", operation = "op", localId = -1, json = pendingJson(Spool(id = -1), null))
        assertNull(created.edit().spool.loaded_remaining)
        assertEquals(false, Network.gson.toJson(created.edit()).contains("loaded_remaining"))
    }

    @Test
    fun `local ids never come back after a sync`() {
        assertEquals(-4, nextLocalId(Stock(), -3))
        assertEquals(-3, nextLocalId(stock.replace(Spool(id = -2)), 0))
    }

    @Test
    fun `only answers that can never succeed drop a queued edit`() {
        listOf(400, 403, 404, 409, 422).forEach { assertEquals(true, rejects(it)) }
        listOf(401, 408, 429, 500, 503).forEach { assertEquals(false, rejects(it)) }
    }

    @Test
    fun `scanning location then spool opens move`() {
        val scan = ScanState()
        assertEquals(Page.Move, scan.accept(Label.Location(2), stock))
        assertEquals(Page.Move, scan.accept(Label.Reel(3), stock))
        assertEquals(3, scan.selected)
        assertEquals(2, scan.target)
    }

    @Test
    fun `scanning a spool alone opens details and unknown labels are ignored`() {
        val scan = ScanState()
        assertEquals(Page.Details, scan.accept(Label.Reel(3), stock))
        assertNull(scan.accept(Label.Reel(99), stock))
        assertNull(scan.accept(Label.Location(99), stock))
        assertEquals(3, scan.selected)
    }

    private val chips =
        listOf(
            Spool(id = 10, tag_uid = "A1B2C3D400000100"),
            Spool(id = 11, tag_uid = "0000000000000000"),
            Spool(id = 12, nfc_id = "04AABBCCDD1180"),
            Spool(id = 13, tag_uid = "5566778899AABBCC")
        )

    @Test
    fun `hex ids are normalized and empty or zero ids ignored`() {
        assertEquals("A1B2C3D4", hexId(" a1:b2:c3:d4 "))
        assertEquals("", hexId("0000"))
        assertEquals("", hexId(null))
        assertEquals("", hexId("PLA rot"))
        assertEquals("", hexId(" - "))
        assertEquals("0A0B", byteArrayOf(10, 11).hex())
    }

    @Test
    fun `chip uids also match padded or fully reversed printer ids at the end`() {
        val padded = listOf(Spool(id = 20, tag_uid = "00000000A1B2C3D4"), Spool(id = 21, tag_uid = "00000000DDCCBBAA"))
        assertEquals(20, findTag("A1B2C3D4", padded)?.id)
        assertEquals(21, findTag("AABBCCDD", padded)?.id)
    }

    @Test
    fun `exact chip matches win and odd or longer uids never match by prefix`() {
        val twins = chips + Spool(id = 14, tag_uid = "A1B2C3D4FFFFFFFF") + Spool(id = 15, nfc_id = "A1B2C3D4")
        assertEquals(15, findTag("A1B2C3D4", twins)?.id)
        assertNull(findTag("A1B2C3D40", chips))
        assertNull(findTag("A1B2C3D400000100FF", chips))
        val reversedTwins = listOf(Spool(id = 16, tag_uid = "D4C3B2A100000000"), Spool(id = 17, tag_uid = "A1B2C3D400000000"))
        assertNull(findTag("A1B2C3D4", reversedTwins))
    }

    @Test
    fun `chip uids match exact ids first and padded printer ids by prefix`() {
        assertEquals(12, findTag("04aabbccdd1180", chips)?.id)
        assertEquals(13, findTag("5566778899AABBCC", chips)?.id)
        assertEquals(10, findTag("A1B2C3D4", chips)?.id)
        assertEquals(10, findTag("D4C3B2A1", chips)?.id)
    }

    @Test
    fun `chip uids never match zeros short or ambiguous prefixes`() {
        assertNull(findTag("00000000", chips))
        assertNull(findTag("A1B2", chips))
        assertNull(findTag("DEADBEEF", chips))
        val twins = chips + Spool(id = 14, tag_uid = "A1B2C3D4FFFFFFFF")
        assertNull(findTag("A1B2C3D4", twins))
    }

    private val catalog =
        Stock(
            brands = listOf(Brand(1, "Bambu Lab", 250.0), Brand(2, "Prusament", 200.0)),
            products =
                listOf(
                    Product(1, "PLA Basic", 1, "PLA", "", listOf("#0A2989"), "Blau", 1.24, 1.75, 20.0, listOf("6975337031234")),
                    Product(2, "PLA Basic", 1, "PLA", "", listOf("#000000"), "Schwarz", 1.24, 1.75, 20.0),
                    Product(3, "PETG HF", 1, "PETG", "HF", listOf("#0A2989"), "Blue", 1.27, 1.75, 22.0),
                    Product(4, "PLA", 2, "PLA", "", listOf("#FFFFFF"), "Weiß", 1.24, 1.75, 25.0, listOf("012345678905"))
                )
        )

    @Test
    fun `barcodes are valid gtins and match products in any length form`() {
        assertEquals("06975337031234", gtin(" 6975337031234 "))
        assertNull(gtin("1234567"))
        assertNull(gtin("12AB5678"))
        assertEquals(1, productForBarcode("06975337031234", catalog.products)?.id)
        assertEquals(4, productForBarcode("12345678905", catalog.products)?.id)
        assertNull(productForBarcode("4006381333931", catalog.products))
        assertNull(productForBarcode("4006381333931", listOf(Product(9, "x", 1, "PLA", "", emptyList(), "", 1.0, 1.75, null))))
    }

    @Test
    fun `label text ranks brand material and color across languages`() {
        val label = "Bambu Lab\nPLA Basic\nBLUE 10601\n1.75 mm  1 kg"
        assertEquals(1, rankProducts(label, catalog).first().id)
        assertEquals(listOf(3), rankProducts("BAMBU LAB PETG HF Blau", catalog).take(1).map { it.id })
        assertEquals(4, rankProducts("Prusament PLA Weiss", catalog).first().id)
    }

    @Test
    fun `label text tolerates one ocr slip but ignores unrelated text`() {
        assertEquals(4, rankProducts("Prusamant PLA Weiss", catalog).first().id)
        assertEquals(emptyList<Product>(), rankProducts("Made in China 1 kg", catalog))
        assertEquals(emptyList<Product>(), rankProducts("", catalog))
        assertEquals(emptyList<Product>(), rankProducts("PLA", catalog))
    }

    @Test
    fun `scanning a known chip opens the spool or the move target`() {
        val tagged = stock.copy(spools = stock.spools + chips)
        val scan = ScanState()
        assertEquals(Page.Details, scan.acceptTag("A1B2C3D4", tagged))
        assertEquals(10, scan.selected)
        scan.target = 2
        assertEquals(Page.Move, scan.acceptTag("04AABBCCDD1180", tagged))
        assertEquals(12, scan.selected)
        assertNull(ScanState().acceptTag("DEADBEEF", tagged))
    }

    @Test
    fun `scanned codes tell a foreign server from an id missing in the cache`() {
        val scan = ScanState()
        assertEquals(Lookup.Foreign, scan.check("https://other.example/s/3", base, stock))
        assertEquals(Lookup.Foreign, scan.check("just text", base, stock))
        assertEquals(Lookup.Foreign, scan.check("$base/s/3", null, stock))
        assertEquals(Lookup.Missing, scan.check("$base/s/99", base, stock))
        assertNull(scan.selected)
        assertEquals(Lookup.Found(Page.Details), scan.check("$base/s/3", base, stock))
        assertEquals(3, scan.selected)
        val created = stock.replace(Spool(id = 99, product_id = 1))
        assertEquals(Lookup.Found(Page.Details), ScanState().check("$base/s/99", base, created))
    }

    @Test
    fun `the camera reports the same code again only after a pause`() {
        val filter = RepeatFilter(3000)
        assertTrue(filter.pass("a", 0))
        assertFalse(filter.pass("a", 2999))
        assertTrue(filter.pass("b", 3000))
        assertTrue(filter.pass("a", 3100))
        assertTrue(filter.pass("a", 6100))
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    @Test
    fun `server pushes are throttled and bursts end in one refresh`() = runTest {
        val seen = mutableListOf<Pair<Long, Int>>()
        flow {
            emit(1)
            delay(100)
            emit(2)
            delay(100)
            emit(3)
            delay(5000)
            emit(4)
        }.throttled(3000).onEach { seen += currentTime to it }.collect()
        assertEquals(listOf(0L to 1, 3000L to 3, 6000L to 4), seen)
    }

    @Test
    fun `opened and dried dates may lie at most one day ahead`() {
        val today = LocalDate.of(2026, 12, 20)
        assertEquals(DateCheck.Ok, checkDate("", today, past = true))
        assertEquals(DateCheck.Ok, checkDate("2026-12-21", today, past = true))
        assertEquals(DateCheck.Future, checkDate("2026-12-22", today, past = true))
        assertEquals(DateCheck.Ok, checkDate("2027-01-05", today))
        assertEquals(DateCheck.Invalid, checkDate("20.12.2026", today, past = true))
        assertEquals(DateCheck.Invalid, checkDate("2026-02-30", today))
    }

    @Test
    fun `prusa slots take a spool when empty and manual spools can be unloaded`() {
        val empty = Bay(10, 0, false, Report(null, null, null, null), null)
        val prusa = Ams(2, "prusa", 0, null, null, listOf(empty))
        assertTrue(canAssign(prusa, empty, printerOnline = false))
        val ams = stock.devices.printers[0].units[0]
        assertFalse(canAssign(ams, empty, printerOnline = true))
        val reported = Bay(11, 1, false, Report("PLA", "112233", null, null), null)
        assertTrue(canAssign(ams, reported, printerOnline = true))
        assertFalse(canAssign(ams, reported, printerOnline = false))
        val loaded = empty.copy(spool = 5, report = Report("PLA", "112233", null, null))
        assertFalse(canAssign(prusa, loaded, printerOnline = true))
        assertTrue(canUnload(loaded))
        assertFalse(canUnload(loaded.copy(report = Report("PLA", "112233", "ABCD", null))))
        assertFalse(canUnload(empty))
        assertEquals(9, stock.bay(9)?.id)
        assertNull(stock.bay(null))
        assertNull(stock.bay(42))
    }

    @Test
    fun `move lists skip used up and archived spools`() {
        assertTrue(Spool(status = "active").usable())
        assertTrue(Spool(status = "new").usable())
        assertFalse(Spool(status = "empty").usable())
        assertFalse(Spool(status = "archived").usable())
    }

    @Test
    fun `statuses roles and humidity are shown in words`() {
        english = false
        assertEquals("Zugangscode abgelehnt", printerStatus("auth_error"))
        assertEquals("Cloud-Störung", printerStatus("cloud_expired"))
        assertEquals("Nur lesen", roleName("reader"))
        assertEquals("Feuchtestufe 4 von 5", humidityText(4.0))
        english = true
        assertEquals("Read only", roleName("reader"))
        assertEquals("Humidity level 2.5 of 5", humidityText(2.5))
        english = false
    }
}
