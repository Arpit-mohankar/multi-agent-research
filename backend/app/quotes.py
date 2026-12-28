"""Checks done by code: is the quote on the page, and is the number in the evidence?"""

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal

SHORTEST_QUOTE = 20
LONGEST_TABLE = 3000  # characters between a table's heading and a quoted row

_SAME_CHARACTER = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})  # noqa: RUF001
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_MARKUP = re.compile(r"[*_#`|>\\\u00ad\u200b]")

_SCALES = {
    "thousand": 10**3,
    "lakh": 10**5,
    "lakhs": 10**5,
    "million": 10**6,
    "crore": 10**7,
    "crores": 10**7,
    "billion": 10**9,
    "trillion": 10**12,
}
# 1,01,928 and 101,928 are one number, but the table row 10395,14007 is two. Digits in names such as
# G20, COVID-19 or 5G are not numbers.
_NUMBER = re.compile(
    r"(?<![A-Za-z\d.])(?<![A-Za-z]-)"
    r"((?:\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d)|\d+)(?:\.\d+)?)(?:(?:st|nd|rd|th)\b|(?![A-Za-z\d]))"
    rf"(?:[\s-]({'|'.join(_SCALES)})\b)?",
    re.IGNORECASE,
)


def plain(text: str) -> str:
    """The text without differences that don't change its meaning: layout, case, quote marks."""
    text = unicodedata.normalize("NFKC", text).translate(_SAME_CHARACTER)
    text = _MARKUP.sub("", _LINK.sub(r"\1", text))
    return " ".join(text.split()).casefold()


def is_on_page(quote: str, page_text: str) -> bool:
    wanted = plain(quote).strip(" .\"'")
    return len(wanted) >= SHORTEST_QUOTE and wanted in plain(page_text)


def is_heading_of(heading: str, quote: str, page_text: str) -> bool:
    """Is this line above the quoted table row, in the same table?"""
    head, row, text = (plain(part).replace(" ", "") for part in (heading, quote, page_text))
    at = text.find(row)
    above = text.rfind(head, 0, at) if head and row and at > 0 else -1
    if above < 0:
        return False
    between = text[above + len(head) : at]
    return len(between) <= LONGEST_TABLE and not re.search(r"table\d", between)


_CURRENCY = r"(?:₹|\bRs\.?|\bINR)\s*"

# In "1.43 to 1.46 billion" and "₹20-₹30 lakh" both numbers have the same unit.
_RANGE = re.compile(
    rf"(\d)(\s*(?:-|\u2013|to|and)\s*)(?:{_CURRENCY})?(\d[\d,.]*[\s-]({'|'.join(_SCALES)})\b)",
    re.IGNORECASE,
)

# Indian pay: "12 LPA" is 12 lakh a year, "₹8L" is 8 lakh. A bare "5 L" may be litres, so L and Cr
# only count after a currency.
_LPA = re.compile(r"(\d)[\s-]*LPA\b", re.IGNORECASE)
_SHORT_UNIT = re.compile(
    rf"({_CURRENCY}\d[\d,.]*(?:\s*(?:-|\u2013|to|and)\s*\d[\d,.]*)?)\s*(L|Cr)\b", re.IGNORECASE
)


def _with_full_units(text: str) -> str:
    text = _LPA.sub(r"\1 lakh", text)
    return _SHORT_UNIT.sub(lambda m: f"{m[1]} {'lakh' if m[2].lower() == 'l' else 'crore'}", text)


_WORDS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty"
).split()
_WORD = re.compile(rf"\b({'|'.join(_WORDS)})\b", re.IGNORECASE)


def _with_digits(text: str) -> str:
    """A source may write "twelve-metre bus" where the report writes "12-metre"."""
    return _WORD.sub(lambda word: str(_WORDS.index(word[0].lower()) + 1), text)


def _numbers(text: str) -> list[tuple[str, Decimal, Decimal]]:
    """Each number as written, its value, and the size of its last digit."""
    found = []
    text = _with_full_units(unicodedata.normalize("NFKC", text))
    text = _RANGE.sub(r"\1 \4 to \3", text)
    for digits, scale_word in _NUMBER.findall(text):
        scale = _SCALES.get(scale_word.lower(), 1)
        number = Decimal(digits.replace(",", ""))
        last_digit = Decimal(1).scaleb(number.as_tuple().exponent)
        if number >= 10_000 and number == number.to_integral_value():
            # 53,000 is a rounded number. At least two digits must be right, so 50,000 isn't 45,000.
            digits_only = str(int(number))
            zeros = len(digits_only) - len(digits_only.rstrip("0"))
            last_digit = Decimal(10) ** min(zeros, len(digits_only) - 2)
        written = f"{digits} {scale_word}".strip()
        found.append((written, number * scale, last_digit * scale))
    return found


_WELL_WRITTEN = re.compile(r"\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}")  # 101,928 or 1,01,928


def _joined_numbers(text: str) -> list[Decimal]:
    """A table saved with commas can hold "4,82,124,46,075": that is 4,82,124 and 46,075.

    Only ways to split the whole chain count, so 82,124 is not in it.
    """
    found = []
    for digits, _ in _NUMBER.findall(text):
        if "," not in digits or "." in digits or _WELL_WRITTEN.fullmatch(digits):
            continue
        groups = digits.split(",")
        end = len(groups)
        parts = {
            (i, j): ",".join(groups[i:j])
            for i in range(end)
            for j in range(i + 2, end + 1)
            if _WELL_WRITTEN.fullmatch(",".join(groups[i:j]))
        }
        from_start, to_end = {0}, {end}
        for i, j in sorted(parts):
            if i in from_start:
                from_start.add(j)
        for i, j in sorted(parts, reverse=True):
            if j in to_end:
                to_end.add(i)
        found += [
            Decimal(part.replace(",", ""))
            for (i, j), part in parts.items()
            if i in from_start and j in to_end
        ]
    return found


def unknown_numbers(sentence: str, sources: Iterable[str]) -> list[str]:
    """Numbers in the sentence that no source contains.

    A rounded or cut-off number is fine: "14 million" matches 14,012,345 and 14,900,000.
    """
    known = []
    for source in sources:
        known += [value for _, value, _ in _numbers(_with_digits(source))]
        known += _joined_numbers(source)
    return [
        written
        for written, value, last_digit in _numbers(sentence)
        if not any(-last_digit / 2 <= other - value < last_digit for other in known)
    ]
