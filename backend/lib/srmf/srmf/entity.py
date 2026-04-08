"""Country resolution helpers for SRMF pipeline."""
from __future__ import annotations

import pycountry


def country_iso3(iso2: str) -> str | None:
    """Convert an ISO-2 country code to ISO-3.

    Returns the ISO-3 alpha code if the ISO-2 code is valid, None otherwise.
    Case-insensitive.
    """
    c = pycountry.countries.get(alpha_2=iso2.upper())
    if c is None:
        return None
    return c.alpha_3


def country_name_to_iso2(name: str) -> str | None:
    """Resolve a country name (exact or fuzzy) to its ISO-2 code.

    Tries exact match first via pycountry.countries.get(name=...).
    Falls back to search_fuzzy() which handles common variants like
    "South Korea" -> "KR".

    Returns None if no match found (no crash on invalid input).
    """
    # Exact match
    c = pycountry.countries.get(name=name)
    if c is not None:
        return c.alpha_2

    # Fuzzy match — search_fuzzy raises LookupError on no match
    try:
        results = pycountry.countries.search_fuzzy(name)
        if results:
            return results[0].alpha_2
    except LookupError:
        pass

    return None
