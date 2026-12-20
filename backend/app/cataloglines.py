"""Split catalog names into a product line and a color.

The catalog feeds carry one name per spool, such as "PLA Basic Jade White"
(Open Filament Database) or just "Jade White" (SpoolmanDB), but no separate
product line. The picker offers manufacturer, then line, then color, so the
line is derived from the names of one manufacturer:

- A name belongs to a line only from the word that names its material on
  ("PLA-CF", "Blend Silk PLA"); names without it use material and finish.
- A line is a prefix that other names of the same material also follow
  with a color word. A color word follows two prefixes where neither
  extends the other ("Black" after "PLA Basic" and "PLA Matte"). Among the
  lines that several names share, the color starts at the first color word,
  else after the longest such line, so a plain "PLA Black" does not pull
  "PLA Matte Black" into a line "PLA". Lines no other name shares come last.
- Without such evidence, the longest prefix that several names share is the
  line, else a prefix followed by a color word of another material.

The rule is a heuristic: it only reorganizes the picker, nothing is stored.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from typing import NamedTuple

SUFFIX = re.compile(r"\s*(\([^()]*\))\s*$")
PARTS = re.compile(r"[\s\-+/_]+")
# A prefix several names share is a line; one name alone is no evidence.
MIN_SHARED = 2
# Shorter material names ("PA", "PC") only count as whole words, not suffixes.
MIN_SUFFIX = 3

Words = tuple[str, ...]


class Item(NamedTuple):
    name: str
    material: str
    finish: str


class Split(NamedTuple):
    line: str
    color: str


class Parsed(NamedTuple):
    words: list[str]
    suffix: str  # a trailing note such as "(refill)", kept with the color
    anchor: int | None  # index of the word that names the material


def fold(words: Iterable[str]) -> Words:
    return tuple(w.casefold() for w in words)


def anchor(words: list[str], material: str) -> int | None:
    base = PARTS.split(material.strip().casefold())[0]
    if not base:
        return None
    for i, word in enumerate(words):
        if any(names(part, base) for part in PARTS.split(word.casefold())):
            return i
    return None


def names(part: str, base: str) -> bool:
    """Whether a word part names the material: "PLA", "rPLA", not "Copa" for PA."""
    return part == base or (len(base) >= MIN_SUFFIX and part.endswith(base))


def parse(item: Item) -> Parsed:
    match = SUFFIX.search(item.name)
    core = item.name[: match.start()] if match else item.name
    words = core.split()
    return Parsed(words, match.group(1) if match else "", anchor(words, item.material))


class Group:
    """Evidence from the names of one material."""

    def __init__(self, names: Iterable[Parsed]):
        self.after: defaultdict[str, set[Words]] = defaultdict(set)
        self.shared: Counter[Words] = Counter()
        cores = {tuple(p.words): p.anchor for p in names if p.anchor is not None}
        for words, at in cores.items():
            for k in range(at + 1, len(words)):
                head, word = fold(words[:k]), words[k].casefold()
                self.shared[head] += 1
                # "PLA Sparkle Onyx Black Sparkle": a repeated word is no color.
                if word not in head:
                    self.after[word].add(head)
        self.colors = {w for w, heads in self.after.items() if independent(heads)}
        self.lines = {head for w in self.colors for head in self.after[w]}


def independent(heads: set[Words]) -> bool:
    """Two prefixes where neither extends the other."""
    ordered = sorted(heads, key=len)
    return any(
        longer[: len(short)] != short
        for i, short in enumerate(ordered)
        for longer in ordered[i + 1 :]
    )


def cut(parsed: Parsed, at: int, group: Group, colors: set[str]) -> int:
    """Number of words that form the line."""
    words = parsed.words
    ks = range(at + 1, len(words))
    shared = [k for k in ks if group.shared[fold(words[:k])] >= MIN_SHARED]
    lined = [k for k in ks if fold(words[:k]) in group.lines]
    # A plain "PLA Black" makes "PLA" a line as well, so a line only ends
    # here if this name goes on with a color word ("PLA Basic | Dark Gray");
    # else the longest line that several names share wins ("PLA Matte |
    # Ivory White", not "PLA | Matte Ivory White").
    backed = [k for k in lined if k in shared]
    colored = [k for k in backed if words[k].casefold() in group.colors]
    if colored:
        return min(colored)
    if backed or lined:
        return max(backed) if backed else min(lined)
    if shared:
        return max(shared)
    return next((k for k in ks if words[k].casefold() in colors), at + 1)


def fallback(item: Item, parsed: Parsed) -> Split:
    finish = item.finish.strip().title()
    line = f"{item.material} {finish}" if finish else item.material
    color = " ".join([*parsed.words, parsed.suffix]).strip()
    return Split(line.strip(), color)


def split(items: Sequence[Item]) -> list[Split]:
    """Line and color for each item, in order; items share one manufacturer."""
    parsed = [parse(i) for i in items]
    by_material: defaultdict[str, list[Parsed]] = defaultdict(list)
    for item, p in zip(items, parsed, strict=True):
        by_material[item.material].append(p)
    groups = {material: Group(names) for material, names in by_material.items()}
    colors = set().union(*(g.colors for g in groups.values()))
    result = []
    for item, p in zip(items, parsed, strict=True):
        if p.anchor is None:
            result.append(fallback(item, p))
            continue
        k = cut(p, p.anchor, groups[item.material], colors)
        color = " ".join([*p.words[k:], p.suffix]).strip()
        result.append(Split(" ".join(p.words[:k]), color))
    return result
