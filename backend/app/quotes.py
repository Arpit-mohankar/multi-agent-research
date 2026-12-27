"""Checks done by code: is the quote on the page, and is the number in the evidence?"""

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal

SHORTEST_QUOTE = 20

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
    r"((?:\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d)|\d+)(?:\.\d+)?)(?![A-Za-z\d])"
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


def _numbers(text: str) -> list[tuple[str, Decimal, Decimal]]:
    """Each number as written, its value, and the size of its last digit."""
    found = []
    for digits, scale_word in _NUMBER.findall(unicodedata.normalize("NFKC", text)):
        scale = _SCALES.get(scale_word.lower(), 1)
        number = Decimal(digits.replace(",", ""))
        last_digit = Decimal(1).scaleb(number.as_tuple().exponent)
        written = f"{digits} {scale_word}".strip()
        found.append((written, number * scale, last_digit * scale))
    return found


def unknown_numbers(sentence: str, sources: Iterable[str]) -> list[str]:
    """Numbers in the sentence that no source contains.

    A rounded or cut-off number is fine: "14 million" matches 14,012,345 and 14,900,000.
    """
    known = [value for source in sources for _, value, _ in _numbers(source)]
    return [
        written
        for written, value, last_digit in _numbers(sentence)
        if not any(-last_digit / 2 <= other - value < last_digit for other in known)
    ]
