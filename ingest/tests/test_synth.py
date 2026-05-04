"""Unit tests for ingest/synth.py.

These cover Section 10 of CONTEXT.md: the synthetic-history generator
must produce 3 to 5 priors per establishment, evenly spaced in the 18 to
24 month window, and (in aggregate over many samples) hit the
documented 60 / 25 / 15 distribution of trajectory patterns.
"""

from __future__ import annotations

import random
from collections import Counter
from datetime import date, timedelta

import pytest

from ingest import synth as synth_module
from ingest.synth import (
    COMPONENT_BANDS,
    DAYS_PER_MONTH,
    MAX_PRIORS,
    MAX_SPAN_MONTHS,
    MIN_PRIORS,
    MIN_SPAN_MONTHS,
    NUMERIC_RATINGS,
    PATTERN_WEIGHTS,
    RATING_TOTAL_BAND,
    SYNTHETIC_MARKER_DATE,
    _pick_pattern,
    synthesise_priors,
)


CURRENT_DATE = date(2026, 5, 4)


# --------------------------------------------------------------------------
# Skip rules
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "rating", ["Exempt", "AwaitingInspection", "AwaitingPublication", None],
)
def test_synth_skips_non_numeric_rating(rating) -> None:
    rng = random.Random(42)
    assert synthesise_priors(rating, CURRENT_DATE, rng) == []


# --------------------------------------------------------------------------
# Count and date placement
# --------------------------------------------------------------------------

@pytest.mark.parametrize("rating", sorted(NUMERIC_RATINGS))
def test_synth_count_in_documented_range(rating: str) -> None:
    rng = random.Random(123)
    priors = synthesise_priors(rating, CURRENT_DATE, rng)
    assert MIN_PRIORS <= len(priors) <= MAX_PRIORS


def test_synth_dates_strictly_before_current() -> None:
    rng = random.Random(7)
    for _ in range(50):
        priors = synthesise_priors("3", CURRENT_DATE, rng)
        for p in priors:
            assert p.inspection_date < CURRENT_DATE


def test_synth_dates_evenly_spaced_in_window() -> None:
    """The N priors must span 18..24 months and be evenly spaced inside it."""
    rng = random.Random(0)
    priors = synthesise_priors("3", CURRENT_DATE, rng)
    # Most-recent first: dates are descending.
    days_offsets = [(CURRENT_DATE - p.inspection_date).days for p in priors]
    assert days_offsets == sorted(days_offsets)  # increasing offsets

    # Even spacing: differences between consecutive offsets are equal
    # (allowing 1 day of integer rounding tolerance).
    diffs = [days_offsets[i] - days_offsets[i - 1] for i in range(1, len(days_offsets))]
    if diffs:
        spread = max(diffs) - min(diffs)
        assert spread <= 1, f"non-even spacing, diffs={diffs}"

    # Total span sits inside [18 months, 24 months].
    total_days = days_offsets[-1]
    assert MIN_SPAN_MONTHS * DAYS_PER_MONTH * 0.95 <= total_days
    assert total_days <= MAX_SPAN_MONTHS * DAYS_PER_MONTH * 1.05


def test_synth_marker_date_is_1900_01_01() -> None:
    rng = random.Random(2)
    priors = synthesise_priors("4", CURRENT_DATE, rng)
    assert all(p.source_extract_date == SYNTHETIC_MARKER_DATE for p in priors)
    assert SYNTHETIC_MARKER_DATE == date(1900, 1, 1)


# --------------------------------------------------------------------------
# Trajectory distribution rules
# --------------------------------------------------------------------------
# The 60/25/15 split lives in _pick_pattern. We test it directly: tying
# the assertion to priors[0] is unreliable because the "stable" case can
# randomly land at current+1 or current+2 for low current ratings, which
# would be indistinguishable from a true one_drop / two_drop draw.

def test_pattern_weights_sum_to_one_and_match_spec() -> None:
    assert PATTERN_WEIGHTS == {"stable": 0.60, "one_drop": 0.25, "two_drop": 0.15}
    assert sum(PATTERN_WEIGHTS.values()) == pytest.approx(1.0)


def test_pick_pattern_distribution_matches_60_25_15() -> None:
    rng = random.Random(2026)
    samples = 8000
    counter: Counter[str] = Counter(_pick_pattern(rng) for _ in range(samples))
    # Allow +/- 3 percentage points of slack on each band.
    assert 0.57 <= counter["stable"] / samples <= 0.63
    assert 0.22 <= counter["one_drop"] / samples <= 0.28
    assert 0.12 <= counter["two_drop"] / samples <= 0.18


@pytest.mark.parametrize("current_int", [0, 1, 2, 3, 4])
def test_one_drop_pattern_places_prior_one_band_higher(
    current_int: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(synth_module, "_pick_pattern", lambda rng: "one_drop")
    rng = random.Random(0)
    priors = synthesise_priors(str(current_int), CURRENT_DATE, rng)
    most_recent_prior = int(priors[0].rating_value)
    assert most_recent_prior == current_int + 1


@pytest.mark.parametrize("current_int", [0, 1, 2, 3])
def test_two_drop_pattern_places_prior_two_bands_higher(
    current_int: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(synth_module, "_pick_pattern", lambda rng: "two_drop")
    rng = random.Random(0)
    priors = synthesise_priors(str(current_int), CURRENT_DATE, rng)
    most_recent_prior = int(priors[0].rating_value)
    assert most_recent_prior == current_int + 2


def test_synth_distribution_at_top_rating_collapses_to_stable() -> None:
    """Current rating = 5: there is no rating > 5, so any drop pattern
    must fall back to stable (every prior is 5).
    """
    rng = random.Random(1)
    for _ in range(200):
        priors = synthesise_priors("5", CURRENT_DATE, rng)
        for p in priors:
            assert p.rating_value == "5"


def test_one_drop_at_top_rating_falls_back_to_stable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the one_drop pattern is forced for current=5, there is no
    rating 6 to land at, so the generator must fall back to stable
    (priors[0] = 5).
    """
    monkeypatch.setattr(synth_module, "_pick_pattern", lambda rng: "one_drop")
    rng = random.Random(0)
    priors = synthesise_priors("5", CURRENT_DATE, rng)
    assert int(priors[0].rating_value) == 5


# --------------------------------------------------------------------------
# Component scores consistent with rating band
# --------------------------------------------------------------------------

@pytest.mark.parametrize("rating", sorted(NUMERIC_RATINGS))
def test_synth_components_within_rating_band(rating: str) -> None:
    """For every prior generated, its component sum must sit in the
    documented band for THAT prior's rating, not for the establishment's
    current rating (priors at higher rating bands have lower totals).
    """
    rng = random.Random(55)
    for _ in range(100):
        priors = synthesise_priors(rating, CURRENT_DATE, rng)
        for p in priors:
            lo, hi = RATING_TOTAL_BAND[p.rating_value]
            total = p.hygiene_score + p.structural_score + p.confidence_in_management
            assert lo <= total <= hi, (
                f"Rating {p.rating_value}: components total {total} not in "
                f"documented band [{lo}, {hi}]"
            )


def test_synth_components_use_only_valid_fsa_values() -> None:
    """Hygiene/Structural in {0,5,10,15,20,25}; CIM in {0,5,10,20,30}."""
    rng = random.Random(0)
    valid_hyg_struct = {0, 5, 10, 15, 20, 25}
    valid_cim = {0, 5, 10, 20, 30}
    for rating in sorted(NUMERIC_RATINGS):
        for _ in range(50):
            priors = synthesise_priors(rating, CURRENT_DATE, rng)
            for p in priors:
                assert p.hygiene_score in valid_hyg_struct
                assert p.structural_score in valid_hyg_struct
                assert p.confidence_in_management in valid_cim


def test_component_band_table_covers_every_numeric_rating() -> None:
    """Defensive: every rating must have at least one tuple defined."""
    for rating in NUMERIC_RATINGS:
        assert COMPONENT_BANDS[rating], f"COMPONENT_BANDS missing rating {rating}"


# --------------------------------------------------------------------------
# Rating value type is string (matches schema CHECK on inspection.rating_value)
# --------------------------------------------------------------------------

def test_synth_rating_values_are_strings() -> None:
    rng = random.Random(1)
    priors = synthesise_priors("3", CURRENT_DATE, rng)
    for p in priors:
        assert isinstance(p.rating_value, str)
        assert p.rating_value in NUMERIC_RATINGS
