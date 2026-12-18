import re

SEASONS = {
    "spring": 0,
    "summer": 1,
    "fall": 2,
    "autumn": 2,
    "winter": -1,
    "intersession": -1,
}

_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def normalize_term(term):
    """
    Casefold and collapse all whitespace.
    """
    return " ".join((term or "").split()).lower()


def parse_term(term):
    """
    A sort key for a free-text term: (year, season_index, normalized).
    """
    normalized = normalize_term(term)
    match = _YEAR.search(normalized)
    year = int(match.group()) if match else -1
    season = next(
        (index for word, index in SEASONS.items() if word in normalized), -2
    )
    return (year, season, normalized)


def semester_order(semester):
    """Use real start dates when provided, otherwise infer the semester from its name."""
    year, season, name = parse_term(semester.name)
    if semester.start_date:
        return semester.start_date.year, semester.start_date.month, semester.start_date.day, name
    return year, {-2: 0, -1: 1, 0: 2, 1: 6, 2: 9}[season], 0, name
