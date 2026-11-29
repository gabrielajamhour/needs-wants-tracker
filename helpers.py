# Helpers: euro and cent conversion, month and date labels, and emoji validation

import re
from datetime import datetime
from decimal import (  # Class used for working with decimal numbers with precision
    ROUND_HALF_UP,
    Decimal,
    InvalidOperation,
)

import regex

DEFAULT_EMOJI = "🏷️"

MONTH_NAMES = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]

# Match one user-perceived character, including multi-code-point Unicode characters
_GRAPHEME = regex.compile(r"\X")

# Match emoji pictographs, flag letters and keycap symbols
_EMOJI_CHAR = regex.compile(r"[\p{Extended_Pictographic}\p{Regional_Indicator}\u20e3]")


def emoji_error(text):
    """Return an error message if text is not exactly one emoji, otherwise None."""
    clusters = _GRAPHEME.findall(text)  # all characters
    emoji_clusters = [cluster for cluster in clusters if _EMOJI_CHAR.search(cluster)]  # only emojis
    if not emoji_clusters:
        return "That is not an emoji."
    if len(emoji_clusters) > 1:
        return "Choose only one emoji."
    if len(clusters) > 1:
        return "Use only the emoji, without other characters."
    return None


def shift_month(month, delta):
    """Move a 'YYYY-MM' month by delta months: shift_month('2026-12', 1) -> '2027-01'."""
    year, number = map(int, month.split("-"))
    index = year * 12 + (number - 1) + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def month_label(month):
    """'2026-11' -> 'November 2026'."""
    year, number = month.split("-")
    return f"{MONTH_NAMES[int(number) - 1].capitalize()} {year}"


def cents_to_eur(cents: int) -> str:  # Receives an integer and returns a string
    """Convert an integer amount in cents to a formatted euro string."""
    # 1234 -> '12,34 €'; 123456 -> '1.234,56 €'

    if not isinstance(cents, int) or isinstance(cents, bool):
        raise TypeError(f"cents must be int, got {type(cents).__name__}")

    euros, rest = divmod(abs(cents), 100)  # Returns (quotient, remainder)
    # e.g. divmod(1234, 100) returns (12, 34)
    sign = "-" if cents < 0 else ""

    return f"{sign}{euros:,}".replace(",", ".") + f",{rest:02d} €"  # European format 1.234,56 €


def cents_to_field(cents: int) -> str:
    """Format cents for an input field, without the euro sign: 123456 -> '1.234,56'."""
    return cents_to_eur(cents).removesuffix(" €")


def eur_to_cents(text: str) -> int | None:
    """Convert a European-formatted euro amount to integer cents."""
    # '12,34' -> 1234; '1.234,56' -> 123456

    if not isinstance(text, str):
        return None

    text = text.replace("€", "").replace(" ", "")

    # Validate European format to Decimal-compatible format
    pattern = r"-?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?"

    if not re.fullmatch(pattern, text):
        return None

    # Convert European format to Decimal-compatible format
    text = text.replace(".", "").replace(",", ".")  # Converts to the format expected by Decimal

    try:
        value = Decimal(text)
    except InvalidOperation:
        return None

    if not value.is_finite():
        return None

    return int(
        (value * 100).quantize(  # To ensure that values are stored with exactly
            Decimal("1"),
            rounding=ROUND_HALF_UP,  # 2 decimal places for cents
        )
    )


def format_date(iso_date, with_year=False):
    """'2026-11-27' -> '27 Nov'; with the year: '27 Nov 2026'."""
    year, month, day = iso_date.split("-")
    label = f"{day} {MONTH_NAMES[int(month) - 1][:3].capitalize()}"
    return f"{label} {year}" if with_year else label


def parse_month(text):
    """Return text as a normalized 'YYYY-MM' month, or None if it is not a valid month."""
    try:
        return datetime.strptime(text, "%Y-%m").strftime("%Y-%m")
    except (TypeError, ValueError):
        return None
