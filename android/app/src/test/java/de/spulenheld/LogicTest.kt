package de.spulenheld

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

class LogicTest {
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
    fun `net weight subtracts tare and rejects invalid input`() {
        assertEquals(750.5, net("1000,5", "250")!!, 0.0001)
        assertNull(net("200", "250"))
        assertNull(net("abc", "250"))
        assertNull(net("1000", ""))
        assertNull("-5".decimal())
    }

    @Test
    fun `local ids stay negative and unique`() {
        assertEquals(-1, nextLocalId(Stock()))
        assertEquals(-1, nextLocalId(stock))
        assertEquals(-3, nextLocalId(stock.replace(Spool(id = -2))))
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
    fun `pending edits map local ids to creations`() {
        val created = Pending(profile = "p", operation = "op", localId = -1, json = Network.gson.toJson(Spool(id = -1, product_id = 1)))
        assertNull(created.edit().spool_id)
        val updated = created.copy(localId = 5)
        assertEquals(5, updated.edit().spool_id)
        assertEquals(1, updated.edit().spool.product_id)
        assertEquals(Stock(), null.read())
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
}
