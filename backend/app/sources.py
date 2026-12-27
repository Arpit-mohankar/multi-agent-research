"""A simple score for each source, and removal of texts that only repeat another one."""

from datetime import date, timedelta
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from app.quotes import plain
from app.types import Evidence

RECENT = timedelta(days=2 * 365)
ALMOST_IDENTICAL = 0.9

# Official and research sources. Endings also match their subdomains.
OFFICIAL = (
    *("gov", "mil", "edu", "int", "gov.in", "nic.in", "gov.uk", "gov.au", "ac.in", "ac.uk"),
    "sansad.in",
    *("europa.eu", "un.org", "worldbank.org", "imf.org", "oecd.org", "rbi.org.in"),
    *("nature.com", "science.org", "arxiv.org", "doi.org"),
)
# Sources with editors who check facts.
EDITED = (
    *("reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "theguardian.com", "nytimes.com"),
    *("ft.com", "economist.com", "wsj.com", "washingtonpost.com", "bloomberg.com"),
    *("thehindu.com", "indianexpress.com", "hindustantimes.com", "livemint.com"),
    *("business-standard.com", "indiatimes.com", "ptinews.com", "britannica.com"),
    *("deccanherald.com", "newindianexpress.com", "ndtv.com", "thequint.com", "theprint.in"),
    *("wikipedia.org", "pewresearch.org", "statista.com"),
)


def site(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def _repeats(quote: str, other: str) -> bool:
    if quote in other or other in quote:
        return True
    return SequenceMatcher(None, other, quote, autojunk=False).ratio() >= ALMOST_IDENTICAL


def _belongs_to(host: str, endings: tuple[str, ...]) -> bool:
    return any(host == ending or host.endswith("." + ending) for ending in endings)


def score(url: str, published: str | None, today: date) -> int:
    """1 to 4: up to 3 for who published it, plus 1 if it is from the last two years."""
    host = site(url)
    points = 3 if _belongs_to(host, OFFICIAL) else 2 if _belongs_to(host, EDITED) else 1
    try:
        is_recent = bool(published) and today - date.fromisoformat(published[:10]) <= RECENT
    except ValueError:
        is_recent = False
    return points + is_recent


def without_copies(evidence: list[Evidence]) -> list[Evidence]:
    """Keep the first of near-identical quotes about the same finding, so copies count once.

    The order never changes, so evidence keeps its number when more is added later.
    """
    kept: list[Evidence] = []
    for item in evidence:
        quote = plain(item.quote)
        if not any(
            other.finding == item.finding and _repeats(quote, plain(other.quote)) for other in kept
        ):
            kept.append(item)
    return kept
