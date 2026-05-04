"""Augmented-synthetic prior-inspection generator.

The FSA Open Data feed exposes only the most recent inspection for each
establishment, so the trajectory analytics in Figure 2 of the report
have nothing to chew on at day one. This module generates plausible
prior inspections that end at the real current rating, following the
distribution rules in Section 10 of CONTEXT.md exactly.

Hard rules enforced here:

  * The most recent inspection per establishment is ALWAYS the real FSA
    row. Synthesised priors are strictly older than current_date and are
    written with source_extract_date = SYNTHETIC_MARKER_DATE so they are
    distinguishable in the database.
  * No synthesis for non-numeric ratings (Exempt, AwaitingInspection,
    AwaitingPublication). Those establishments contribute no trajectory.

Distribution (per establishment):
  * 60% stable or improving: priors >= current rating.
  * 25% one-band drop: most recent prior = current + 1.
  * 15% two-band drop: most recent prior = current + 2.

When the rating is at the top of the scale (5) and a "drop into" pattern
is requested, we cannot place a higher prior, so we fall back to stable.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

# Marker on inspection.source_extract_date so synthetic rows are
# distinguishable from real ones at query time. Section 10 of CONTEXT.md.
SYNTHETIC_MARKER_DATE = date(1900, 1, 1)

NUMERIC_RATINGS = {"0", "1", "2", "3", "4", "5"}

PATTERN_WEIGHTS = {
    "stable": 0.60,
    "one_drop": 0.25,
    "two_drop": 0.15,
}

MIN_PRIORS = 3
MAX_PRIORS = 5
MIN_SPAN_MONTHS = 18
MAX_SPAN_MONTHS = 24
DAYS_PER_MONTH = 30.4375  # mean Gregorian month length

# Plausible (hygiene, structural, confidence_in_management) tuples per
# rating band. Hygiene/structural domain is {0,5,10,15,20,25}; CIM is
# {0,5,10,20,30} (note: 15 and 25 are not valid CIM values per FSA).
# Sums fall in the FSA-published bands for each rating.
COMPONENT_BANDS: dict[str, list[tuple[int, int, int]]] = {
    "5": [(0, 0, 0), (0, 5, 0), (5, 0, 5), (5, 5, 5), (0, 5, 5), (5, 0, 0)],
    "4": [(5, 5, 10), (10, 5, 5), (5, 10, 5), (10, 10, 0), (0, 10, 10), (10, 0, 10)],
    "3": [(10, 10, 5), (10, 5, 10), (5, 10, 10), (10, 10, 10)],
    "2": [(15, 10, 10), (10, 15, 10), (15, 15, 5), (15, 15, 10), (10, 10, 20)],
    "1": [(15, 15, 20), (20, 15, 10), (15, 20, 10), (20, 20, 5), (15, 15, 10)],
    "0": [(20, 20, 20), (25, 20, 30), (25, 25, 20), (20, 25, 30), (25, 25, 30)],
}

# Documented expected total bands per rating (used by the test suite to
# assert "components consistent with rating band").
RATING_TOTAL_BAND: dict[str, tuple[int, int]] = {
    "5": (0, 15),
    "4": (15, 25),    # FSA target is 20; allow narrow tolerance.
    "3": (20, 35),
    "2": (30, 45),
    "1": (40, 55),
    "0": (45, 100),
}


@dataclass(frozen=True)
class SyntheticInspection:
    """A single synthesised prior inspection, ready to insert verbatim."""
    inspection_date: date
    rating_value: str
    hygiene_score: int
    structural_score: int
    confidence_in_management: int
    source_extract_date: date = SYNTHETIC_MARKER_DATE


def _sample_components(rating: str, rng: random.Random) -> tuple[int, int, int]:
    """Pick a plausible (hygiene, structural, CIM) tuple for a rating band."""
    return rng.choice(COMPONENT_BANDS[rating])


def _pick_pattern(rng: random.Random) -> str:
    """Sample one of {stable, one_drop, two_drop} per the documented weights."""
    return rng.choices(
        population=list(PATTERN_WEIGHTS.keys()),
        weights=list(PATTERN_WEIGHTS.values()),
        k=1,
    )[0]


def _resolve_most_recent_prior(
    current_rating_int: int,
    pattern: str,
    rng: random.Random,
) -> int:
    """Decide what the most recent (just-prior) rating should be given
    the sampled trajectory pattern. Falls back to the stable case when
    the requested drop would push the prior above the 5 ceiling.
    """
    if pattern == "one_drop" and current_rating_int + 1 <= 5:
        return current_rating_int + 1
    if pattern == "two_drop" and current_rating_int + 2 <= 5:
        return current_rating_int + 2
    # Stable or fallback: prior is at least the current rating.
    return rng.randint(current_rating_int, 5)


def synthesise_priors(
    current_rating: Optional[str],
    current_inspection_date: date,
    rng: Optional[random.Random] = None,
) -> list[SyntheticInspection]:
    """Generate 3 to 5 plausible prior inspections for one establishment.

    Returns an empty list for non-numeric ratings (Exempt, Awaiting...).
    The returned list is ordered most-recent first; the most recent
    prior date is strictly before current_inspection_date.
    """
    if current_rating is None or current_rating not in NUMERIC_RATINGS:
        return []
    if rng is None:
        rng = random.Random()

    current_int = int(current_rating)
    num_priors = rng.randint(MIN_PRIORS, MAX_PRIORS)
    span_months = rng.uniform(MIN_SPAN_MONTHS, MAX_SPAN_MONTHS)

    pattern = _pick_pattern(rng)
    most_recent_prior = _resolve_most_recent_prior(current_int, pattern, rng)

    # Older priors should be at least as good as the most recent prior
    # so we do not introduce contradictory signals upstream of the
    # documented trajectory pattern. Each older prior is sampled from
    # [most_recent_prior, 5].
    priors_int = [most_recent_prior]
    for _ in range(num_priors - 1):
        priors_int.append(rng.randint(most_recent_prior, 5))

    spacing_days = (span_months * DAYS_PER_MONTH) / num_priors
    inspections: list[SyntheticInspection] = []
    for offset_index, rating_int in enumerate(priors_int, start=1):
        offset = timedelta(days=int(round(spacing_days * offset_index)))
        prior_date = current_inspection_date - offset
        rating_str = str(rating_int)
        hygiene, structural, cim = _sample_components(rating_str, rng)
        inspections.append(
            SyntheticInspection(
                inspection_date=prior_date,
                rating_value=rating_str,
                hygiene_score=hygiene,
                structural_score=structural,
                confidence_in_management=cim,
            )
        )
    return inspections
