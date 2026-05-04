"""Canonical risk-score implementation.

This module implements Section 9 of CONTEXT.md (the FHRS Inspection
Prioritisation Platform). All functions are pure (no I/O, no global state)
so they can be unit-tested in isolation and reused unchanged from the
nightly ingest job, ad-hoc backfills, and the test suite.

The four component weights live in WEIGHTS so they can be tuned in one
place without touching call sites elsewhere in the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

# Component weights for the composite score. Edit here only.
WEIGHTS = {
    "rating": 0.40,
    "recency": 0.25,
    "trajectory": 0.15,
    "type_risk": 0.20,
}

# Mapping from FSA rating value to its rating_component. Lower-rated venues
# (closer to 0) push priority up; high-rated venues sit near 0.0.
RATING_COMPONENT = {
    "0": 1.00,
    "1": 0.85,
    "2": 0.65,
    "3": 0.40,
    "4": 0.15,
    "5": 0.00,
}

# Mapping from business_type.risk_class (1 low, 5 high) to its weight.
TYPE_RISK_WEIGHT = {
    1: 0.20,
    2: 0.40,
    3: 0.60,
    4: 0.80,
    5: 1.00,
}

# Target re-inspection windows. Class >= 4 every 6 months, class 3 every 12,
# class <= 2 every 18. Months are converted to days using 365 days per year.
TARGET_WINDOW_DAYS = {
    "high": 183,    # 6 months  (365 / 2)
    "medium": 365,  # 12 months
    "low": 548,     # 18 months (365 * 1.5, rounded up)
}


def _clamp(value: float, lower: float, upper: float) -> float:
    """Clamp a numeric value into the closed interval [lower, upper]."""
    return max(lower, min(upper, value))


def rating_component(rating_value: Optional[str]) -> float:
    """Return the rating component for a single FSA rating value.

    Non-numeric ratings (Exempt, AwaitingInspection, AwaitingPublication,
    None) all return 0.0. Exempt establishments are flagged separately via
    is_exempt at insert time.
    """
    if rating_value is None:
        return 0.0
    return RATING_COMPONENT.get(str(rating_value), 0.0)


def is_exempt_rating(rating_value: Optional[str]) -> bool:
    """True only for the literal FSA value 'Exempt'."""
    return rating_value == "Exempt"


def target_window_days(risk_class: int) -> int:
    """Return the target re-inspection window in days for a risk_class."""
    if risk_class >= 4:
        return TARGET_WINDOW_DAYS["high"]
    if risk_class == 3:
        return TARGET_WINDOW_DAYS["medium"]
    return TARGET_WINDOW_DAYS["low"]


def recency_component(
    last_inspection_date: Optional[date],
    risk_class: int,
    today: date,
) -> float:
    """Fraction of the target re-inspection window already elapsed.

    Returns 0.0 when there is no inspection on file (the establishment
    contributes no recency pressure until it is first inspected). Clamped
    into [0, 1] so an establishment that is years overdue does not blow
    out the composite score.
    """
    if last_inspection_date is None:
        return 0.0
    days_since = (today - last_inspection_date).days
    window = target_window_days(risk_class)
    return _clamp(days_since / window, 0.0, 1.0)


def trajectory_delta(
    current_rating: Optional[str],
    prior_rating: Optional[str],
) -> float:
    """Signed change in the rating component between the two most recent
    inspections.

    Convention: a worsening rating yields a positive delta. A 4 to 2 drop
    (rating_component 0.15 to 0.65) gives +0.50. An improvement gives a
    negative value. With only one inspection on file (prior_rating is
    None), there is no trajectory and the delta is 0.0.
    """
    if prior_rating is None:
        return 0.0
    delta_raw = rating_component(current_rating) - rating_component(prior_rating)
    return _clamp(delta_raw, -1.0, 1.0)


def type_risk_weight(risk_class: int) -> float:
    """Return the type_risk_weight for a business type's risk_class (1 to 5)."""
    if risk_class not in TYPE_RISK_WEIGHT:
        raise ValueError(f"risk_class must be in 1..5, got {risk_class!r}")
    return TYPE_RISK_WEIGHT[risk_class]


@dataclass(frozen=True)
class RiskScore:
    """The four sub-components plus the composite, all in [0, 1] (or
    [-1, 1] for trajectory_delta). Stored verbatim into risk_score.
    """
    composite_score: float
    rating_component: float
    recency_component: float
    trajectory_delta: float
    type_risk_weight: float


def compute_composite(
    rating_comp: float,
    recency_comp: float,
    traj_delta: float,
    type_weight: float,
) -> float:
    """Apply the canonical weighted sum and clamp into [0, 1].

    Only the worsening half of trajectory_delta (positive values) pushes
    priority up. An improving establishment does not get a discount on
    its priority via a negative trajectory contribution.
    """
    raw = (
        WEIGHTS["rating"] * rating_comp
        + WEIGHTS["recency"] * recency_comp
        + WEIGHTS["trajectory"] * max(traj_delta, 0.0)
        + WEIGHTS["type_risk"] * type_weight
    )
    return _clamp(raw, 0.0, 1.0)


def compute_risk_score(
    current_rating: Optional[str],
    prior_rating: Optional[str],
    last_inspection_date: Optional[date],
    risk_class: int,
    today: date,
) -> RiskScore:
    """Top-level entry point. Combines the four components into a RiskScore."""
    rc = rating_component(current_rating)
    rec = recency_component(last_inspection_date, risk_class, today)
    td = trajectory_delta(current_rating, prior_rating)
    tw = type_risk_weight(risk_class)
    composite = compute_composite(rc, rec, td, tw)
    return RiskScore(
        composite_score=composite,
        rating_component=rc,
        recency_component=rec,
        trajectory_delta=td,
        type_risk_weight=tw,
    )
