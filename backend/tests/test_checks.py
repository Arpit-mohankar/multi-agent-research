"""Checks done by code: quotes, numbers, source scores, copies."""

from datetime import date

import pytest

from app.quotes import is_heading_of, is_on_page, unknown_numbers
from app.sources import score, without_copies
from app.types import Evidence

PAGE = """# Report
Fraud made up **65%** of all cases – the “largest” share, says [the bureau](https://x.org/a).
It   rose
in 2023."""  # noqa: RUF001


@pytest.mark.parametrize(
    "quote",
    [
        "Fraud made up 65% of all cases",
        'all cases - the "largest" share, says the bureau.',
        "the bureau. It rose in 2023",
        "FRAUD MADE UP 65% OF ALL",
    ],
)
def test_quote_on_the_page(quote):
    assert is_on_page(quote, PAGE)


@pytest.mark.parametrize(
    "quote",
    [
        "Fraud made up 56% of all cases",
        "Fraud made up most of all cases",
        "Fraud made up 65% ... It rose in 2023",
        "in 2023",  # too short to prove anything
        "",
    ],
)
def test_quote_not_on_the_page(quote):
    assert not is_on_page(quote, PAGE)


@pytest.mark.parametrize(
    ("sentence", "source"),
    [
        ("About 14 million cases", "14,012,345 cases"),
        ("22.7 lakh complaints", "2,268,346 complaints"),
        ("₹22,845 crore was lost", "a loss of Rs 22,845.73 crore"),
        ("It was 65% in 2023.", "65 percent in 2023"),
        ("COVID-19 and 5G and G20", "nothing"),
        ("No figures here", "nothing"),
        ("From 10,395 to 29,758", "Fraud (Total),10395,14007,17470,19466,29758"),
        ("It reached 101,928", "It reached 1,01,928."),
        ("Between 1.43 to 1.46 billion", "1.43 billion people, later 1.46 billion"),
        ("1.43\u20131.46 billion", "1.43 billion people, later 1.46 billion"),
        ("About 53,000 cases", "52,974 cases"),
    ],
)
def test_known_numbers(sentence, source):
    assert unknown_numbers(sentence, [source]) == []


@pytest.mark.parametrize(
    ("sentence", "source", "unknown"),
    [
        ("It was 66% in 2023", "65 percent in 2023", ["66"]),
        ("It rose in 2022", "It rose in 2023", ["2022"]),
        ("14 million cases", "14 thousand cases", ["14 million"]),
        ("15 million cases", "14,012,345 cases", ["15 million"]),
        ("1,200 cases", "", ["1,200"]),
        ("In all 395 cases", "10395,14007", ["395"]),
        ("About 50,000 cases", "45,900 cases", ["50,000"]),
        ("About 54,000 cases", "52,974 cases", ["54,000"]),
        ("In the year 2000", "In the year 2023", ["2000"]),
        ("100 percent", "96 percent", ["100"]),
        ("1.43 to 1.46 billion", "1.43 million and 1.46 billion", ["1.43 billion"]),
    ],
)
def test_unknown_numbers(sentence, source, unknown):
    assert unknown_numbers(sentence, [source]) == unknown


@pytest.mark.parametrize(
    ("url", "published", "points"),
    [
        ("https://www.ncrb.gov.in/report", "2026-01-05", 4),
        ("https://www.ncrb.gov.in/report", "2019-01-05", 3),
        ("https://timesofindia.indiatimes.com/a", None, 2),
        ("https://blog.example.com/a", "2026-01-05", 2),
        ("https://blog.example.com/a", "not a date", 1),
        ("https://sansad.in/a.pdf", None, 3),
        ("https://notgov.in/a", None, 1),
        ("https://fakereuters.com/a", None, 1),
    ],
)
def test_source_score(url, published, points):
    assert score(url, published, date(2026, 12, 27)) == points


def test_near_identical_quotes_count_once():
    def item(finding: int, quote: str) -> Evidence:
        return Evidence(
            finding=finding,
            supports=True,
            point="",
            quote=quote,
            url="https://a.org",
            title="",
            published=None,
            score=1,
        )

    first = item(0, "Fraud made up 65 percent of all reported cases in 2023, officials said.")
    copy = item(0, "Fraud made up 65 percent of all reported cases in 2023, officials say.")
    other_finding = item(1, first.quote)
    part = item(0, "made up 65 percent of all reported cases in 2023")
    different = item(0, "Complaints on the national portal doubled within a single year.")
    assert without_copies([first, copy, part, other_finding, different]) == [
        first,
        other_finding,
        different,
    ]


@pytest.mark.parametrize(
    ("sentence", "source"),
    [
        ("A 12-meter bus costs ₹1.8 crore.", "Electric bus twelve-meter model costs ₹1.8 crore."),
        ("Often around ₹20\u201330 lakh.", "around ₹20-30 lakh under PM E-DRIVE"),
        ("It ends on 31 March 2026.", "to run until 31st March 2026"),
        ("It costs 1.35 crore.", "reduces the cost to ₹1.25-1.35 crore"),
    ],
)
def test_the_same_figure_written_differently_is_known(sentence, source):
    assert unknown_numbers(sentence, [source]) == []


def test_every_number_of_a_range_is_checked():
    assert unknown_numbers("It costs 20-90 lakh.", ["It costs 20 lakh."]) == ["90 lakh"]
    assert unknown_numbers("A 13-meter bus.", ["A twelve-meter bus."]) == ["13"]


TABLES = """Table 1:
Category,2025,2026
Over-speeding,3,45,024,82,124,46,075
Table 2 :
|Year|Potholes|Distraction to Driver|Road condition|
|------|
|2025|294|2,03,897|46,898|
|2026|100|1,51,526|29,628|
"""


def test_a_heading_belongs_to_the_row_below_it():
    row = "|2026|100|1,51,526|29,628|"
    assert is_heading_of("Year | Potholes | Distraction to Driver | Road condition", row, TABLES)
    assert not is_heading_of("Category,2025,2026", row, TABLES)  # another table
    assert not is_heading_of("Year | Potholes | Drunken driving", row, TABLES)  # made up
    assert not is_heading_of(row, "|2025|294|2,03,897|46,898|", TABLES)  # below it
    far = TABLES.replace("|------|", "text " * 1000)
    assert not is_heading_of("|Year|Potholes|Distraction to Driver|Road condition|", row, far)


def test_numbers_joined_in_a_table_row():
    row = ["Over-speeding,3,45,024,82,124,46,075"]
    assert unknown_numbers("3,45,024, then 82,124 and 46,075", row) == []
    assert unknown_numbers("It was 45,024 or 24,82,124.", row) == ["45,024", "24,82,124"]


@pytest.mark.parametrize(
    ("sentence", "source"),
    [
        ("Between about ₹5 and ₹12 lakh.", "Fresher (0\u20132 yrs),₹5 \u2013 12 LPA"),
        ("Pay starts at ₹4 lakh.", "range from Rs 4-8 LPA"),
        ("A median of ₹5 lakh.", "₹3.5L \u2013 ₹8L (median ₹5L)"),
        ("Top pay is ₹14-28 lakh.", "product roles at ₹14\u201328L"),
        ("Pay of ₹8L.", "₹8 lakh"),
        ("A budget of Rs 2.5 crore.", "Rs. 2.5Cr"),
    ],
)
def test_short_indian_units(sentence, source):
    assert unknown_numbers(sentence, [source]) == []


def test_short_indian_units_are_still_checked():
    assert unknown_numbers("Pay reaches ₹99L.", ["₹8L"]) == ["99 lakh"]
    assert unknown_numbers("Pay reaches 15 LPA.", ["₹5 \u2013 12 LPA"]) == ["15 lakh"]
    assert unknown_numbers("It costs ₹5 lakh.", ["a 5 L tank"]) == ["5 lakh"]
