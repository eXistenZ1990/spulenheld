from app import overview


class Canvas:
    """Measures one unit per character and counts the measurements."""

    def __init__(self):
        self.calls = 0

    def stringWidth(self, text, font, size):
        self.calls += 1
        return len(text)


def test_long_label_text_is_cut_in_few_measurements():
    canvas = Canvas()
    text = "x" * 5000
    assert overview.fit(canvas, text, 40, 8) == "x" * 40
    assert canvas.calls < 20
    assert overview.fit(Canvas(), "  kurz \n text ", 40, 8) == "kurz text"
    assert overview.fit(Canvas(), "abc", 0, 8) == ""
