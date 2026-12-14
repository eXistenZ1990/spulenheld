package de.spulenheld

private const val MIN_GTIN = 8
private const val MAX_GTIN = 14
private const val MIN_SCORE = 4
private const val FUZZY_LENGTH = 5

/** A product barcode as GTIN-14, so UPC-A and its EAN-13 form compare equal; null if invalid. */
fun gtin(code: String): String? {
    val digits = code.trim()
    if (digits.length !in MIN_GTIN..MAX_GTIN || !digits.all { it in '0'..'9' }) return null
    return digits.padStart(MAX_GTIN, '0')
}

fun productForBarcode(code: String, products: List<Product>): Product? {
    val wanted = gtin(code) ?: return null
    return products.find { p -> p.barcodes.orEmpty().any { gtin(it) == wanted } }
}

// Label and catalog may use German or English color names.
private val COLOR_WORDS =
    mapOf(
        "BLAU" to "BLUE",
        "ROT" to "RED",
        "SCHWARZ" to "BLACK",
        "WEISS" to "WHITE",
        "GRUEN" to "GREEN",
        "GELB" to "YELLOW",
        "GRAU" to "GRAY",
        "GREY" to "GRAY",
        "LILA" to "PURPLE",
        "VIOLETT" to "PURPLE",
        "VIOLET" to "PURPLE",
        "ROSA" to "PINK",
        "BRAUN" to "BROWN",
        "SILBER" to "SILVER",
        "KLAR" to "CLEAR",
        "TRANSPARENT" to "CLEAR",
        "NATUR" to "NATURAL"
    )

/** Uppercase words with umlauts spelled out and color names unified. */
fun words(text: String): List<String> = text.uppercase()
    .replace("Ä", "AE").replace("Ö", "OE").replace("Ü", "UE").replace("ß", "SS")
    .split(Regex("[^A-Z0-9]+"))
    .filter { it.isNotEmpty() }
    .map { COLOR_WORDS[it] ?: it }

private fun close(a: String, b: String): Boolean {
    if (a == b) return true
    if (minOf(a.length, b.length) < FUZZY_LENGTH || kotlin.math.abs(a.length - b.length) > 1) return false
    // One substitution, insertion or deletion covers typical OCR slips.
    var i = 0
    var j = 0
    var edits = 0
    while (i < a.length && j < b.length) {
        if (a[i] == b[j]) {
            i++
            j++
            continue
        }
        if (++edits > 1) return false
        when {
            a.length > b.length -> i++

            a.length < b.length -> j++

            else -> {
                i++
                j++
            }
        }
    }
    return edits + (a.length - i) + (b.length - j) <= 1
}

private fun found(part: String, seen: List<String>): Boolean {
    val need = words(part)
    return need.isNotEmpty() && need.all { w -> seen.any { close(w, it) } }
}

private fun score(p: Product, brand: String?, seen: List<String>): Int {
    val material = words(p.material).toSet()
    val name = words(p.name).filter { it !in material }.joinToString(" ")
    return listOf(
        if (brand != null && found(brand, seen)) 3 else 0,
        if (found(p.material, seen)) 3 else 0,
        if (name.isNotBlank() && found(name, seen)) 2 else 0,
        if (p.variant.isNotBlank() && found(p.variant, seen)) 2 else 0,
        words(p.color_name).count { w -> seen.any { close(w, it) } } * 2
    ).sum()
}

/** Catalog products that best match the text read from a spool label, best first. */
fun rankProducts(text: String, stock: Stock, limit: Int = 5): List<Product> {
    val seen = words(text)
    if (seen.isEmpty()) return emptyList()
    return stock.products
        .map { p -> p to score(p, stock.brands.find { it.id == p.brand_id }?.name, seen) }
        .filter { it.second >= MIN_SCORE }
        .sortedWith(compareByDescending<Pair<Product, Int>> { it.second }.thenBy { it.first.id })
        .take(limit)
        .map { it.first }
}
