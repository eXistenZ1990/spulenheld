from app.cataloglines import Item, split


def lines(names, material="PLA", finish=""):
    return split([Item(n, material, finish) for n in names])


def test_product_lines_are_split_from_the_color():
    names = [
        "PLA Basic Black",
        "PLA Basic Jade White",
        "PLA Basic Jade White (refill)",
        "PLA Basic Dark Gray",
        "PLA Matte Black",
        "PLA Matte Marine Blue",
        "PLA Matte Dark Red",
        "PLA Glow Orange",
        "PLA Glow Green",
    ]
    assert lines(names) == [
        ("PLA Basic", "Black"),
        ("PLA Basic", "Jade White"),
        ("PLA Basic", "Jade White (refill)"),
        ("PLA Basic", "Dark Gray"),
        ("PLA Matte", "Black"),
        ("PLA Matte", "Marine Blue"),
        ("PLA Matte", "Dark Red"),
        ("PLA Glow", "Orange"),
        ("PLA Glow", "Green"),
    ]


def test_each_material_is_split_on_its_own():
    items = [
        Item("PETG HF Black", "PETG", ""),
        Item("PETG HF Blue", "PETG", ""),
        Item("PLA Basic Black", "PLA", ""),
        Item("PLA Basic Blue", "PLA", ""),
    ]
    assert split(items) == [
        ("PETG HF", "Black"),
        ("PETG HF", "Blue"),
        ("PLA Basic", "Black"),
        ("PLA Basic", "Blue"),
    ]


def test_material_variants_and_brand_words_belong_to_the_line():
    names = [
        "PLA-CF Black",
        "PLA-CF Lava Gray",
        "Blend Silk PLA Pearl White",
        "Blend Silk PLA Royal Blue",
        "rPLA Algae",
        "rPLA Corn",
    ]
    assert lines(names) == [
        ("PLA-CF", "Black"),
        ("PLA-CF", "Lava Gray"),
        ("Blend Silk PLA", "Pearl White"),
        ("Blend Silk PLA", "Royal Blue"),
        ("rPLA", "Algae"),
        ("rPLA", "Corn"),
    ]


def test_a_lone_name_borrows_colors_from_other_materials():
    items = [
        Item("PETG HF Black", "PETG", ""),
        Item("PLA Basic Black", "PLA", ""),
        Item("PLA Matte Black", "PLA", ""),
    ]
    assert split(items)[0] == ("PETG HF", "Black")


def test_a_repeated_trailing_word_is_no_color():
    names = [
        "PLA Sparkle Onyx Black Sparkle",
        "PLA Sparkle Classic Gold Sparkle",
        "PLA Wood Classic Birch",
        "PLA Basic Black",
        "PLA Matte Black",
    ]
    assert lines(names) == [
        ("PLA Sparkle", "Onyx Black Sparkle"),
        ("PLA Sparkle", "Classic Gold Sparkle"),
        ("PLA Wood", "Classic Birch"),
        ("PLA Basic", "Black"),
        ("PLA Matte", "Black"),
    ]


def test_a_repeated_line_word_stays_in_the_line():
    assert lines(["PLA Pure Pure White", "PLA Pure Apricot"]) == [
        ("PLA Pure", "Pure White"),
        ("PLA Pure", "Apricot"),
    ]


def test_names_without_the_material_use_material_and_finish():
    assert lines(["Lipstick Red", "Jet Black"], "PETG") == [
        ("PETG", "Lipstick Red"),
        ("PETG", "Jet Black"),
    ]
    assert lines(["Black"], "PLA", "matte") == [("PLA Matte", "Black")]


def test_a_name_without_color_is_its_own_line():
    assert lines(["Generic PLA"]) == [("Generic PLA", "")]
    assert lines([""], "") == [("", "")]
    assert lines(["(refill)"], "PETG") == [("PETG", "(refill)")]
    assert lines(["Black"], "+") == [("+", "Black")]


def test_short_materials_must_be_whole_words():
    assert lines(["Copa Black"], "PA") == [("PA", "Copa Black")]
    assert lines(["PA-CF Black"], "PA") == [("PA-CF", "Black")]


def test_a_plain_name_does_not_swallow_the_other_lines():
    names = [
        "PLA Matte Black",
        "PLA Matte Ivory White",
        "PLA Silk Gold",
        "PLA Silk Black",
        "PLA Basic Jade White",
        "PLA Basic Black",
    ]
    expected = [
        ("PLA Matte", "Black"),
        ("PLA Matte", "Ivory White"),
        ("PLA Silk", "Gold"),
        ("PLA Silk", "Black"),
        ("PLA Basic", "Jade White"),
        ("PLA Basic", "Black"),
    ]
    assert lines(names) == expected
    # "PLA Black" makes "PLA" a line too, but the longer shared lines win.
    assert lines(["PLA Black", *names]) == [("PLA", "Black"), *expected]


def test_a_shared_color_word_ends_the_line_before_longer_lines():
    names = [
        "PLA Black",
        "PLA Basic Dark Gray",
        "PLA Basic Dark Blue",
        "PLA Basic Gray",
        "PLA Matte Dark Gray",
        "PLA Matte Dark Blue",
        "PLA Matte Black",
    ]
    assert lines(names) == [
        ("PLA", "Black"),
        ("PLA Basic", "Dark Gray"),
        ("PLA Basic", "Dark Blue"),
        ("PLA Basic", "Gray"),
        ("PLA Matte", "Dark Gray"),
        ("PLA Matte", "Dark Blue"),
        ("PLA Matte", "Black"),
    ]
