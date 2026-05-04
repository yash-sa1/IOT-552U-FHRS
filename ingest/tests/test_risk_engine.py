"""Unit tests for ingest/risk_engine.py.

These cover every clause of Section 9 of CONTEXT.md (the canonical
risk-score specification). If any of them fail after a code change,
the formula has drifted and the code change is wrong, not the test.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from ingest.risk_engine import (
    RATING_COMPONENT,
    TYPE_RISK_WEIGHT,
    WEIGHTS,
    compute_composite,
    compute_risk_score,
    is_exempt_rating,
    rating_component,
    recency_component,
    target_window_days,
    trajectory_delta,
    type_risk_weight,
)


# --------------------------------------------------------------------------
# rating_component
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "rating,expected",
    [
        ("0", 1.00),
        ("1", 0.85),
        ("2", 0.65),
        ("3", 0.40),
        ("4", 0.15),
        ("5", 0.00),
    ],
)
def test_rating_component_each_numeric_value(rating: str, expected: float) -> None:
    assert rating_component(rating) == pytest.approx(expected)


@pytest.mark.parametrize(
    "rating",
    ["Exempt", "AwaitingInspection", "AwaitingPublication", None, "garbage"],
)
def test_rating_component_non_numeric_is_zero(rating) -> None:
    assert rating_component(rating) == 0.0


def test_is_exempt_rating_only_for_exempt_literal() -> None:
    assert is_exempt_rating("Exempt") is True
    for other in ["0", "5", "AwaitingInspection", "AwaitingPublication", None]:
        assert is_exempt_rating(other) is False


# --------------------------------------------------------------------------
# target_window_days and recency_component
# --------------------------------------------------------------------------

def test_target_window_days_per_risk_class() -> None:
    assert target_window_days(5) == 183
    assert target_window_days(4) == 183
    assert target_window_days(3) == 365
    assert target_window_days(2) == 548
    assert target_window_days(1) == 548


def test_recency_component_zero_at_zero_days() -> None:
    today = date(2026, 5, 4)
    assert recency_component(today, risk_class=3, today=today) == 0.0


def test_recency_component_one_at_window_boundary() -> None:
    today = date(2026, 5, 4)
    last = today - timedelta(days=365)
    assert recency_component(last, risk_class=3, today=today) == pytest.approx(1.0)


def test_recency_component_clamps_above_one() -> None:
    today = date(2026, 5, 4)
    last = today - timedelta(days=10_000)
    assert recency_component(last, risk_class=3, today=today) == 1.0


def test_recency_component_no_inspection_returns_zero() -> None:
    assert recency_component(None, risk_class=3, today=date(2026, 5, 4)) == 0.0


def test_recency_component_high_class_window_is_six_months() -> None:
    today = date(2026, 5, 4)
    last = today - timedelta(days=183)
    assert recency_component(last, risk_class=5, today=today) == pytest.approx(1.0)


# --------------------------------------------------------------------------
# trajectory_delta
# --------------------------------------------------------------------------

def test_trajectory_delta_4_to_2_is_positive() -> None:
    # rating_component(4) = 0.15, rating_component(2) = 0.65
    # Convention: worsening yields +0.50.
    assert trajectory_delta(current_rating="2", prior_rating="4") == pytest.approx(0.50)


def test_trajectory_delta_2_to_4_is_negative() -> None:
    # An improving venue yields a negative delta.
    assert trajectory_delta(current_rating="4", prior_rating="2") == pytest.approx(-0.50)


def test_trajectory_delta_no_prior_is_zero() -> None:
    assert trajectory_delta(current_rating="3", prior_rating=None) == 0.0


def test_trajectory_delta_clamped() -> None:
    # 0 to 5 means the rating improved from worst to best: -1.00 (clamped).
    assert trajectory_delta(current_rating="5", prior_rating="0") == pytest.approx(-1.0)
    # 5 to 0 means worst slide possible: +1.00.
    assert trajectory_delta(current_rating="0", prior_rating="5") == pytest.approx(1.0)


# --------------------------------------------------------------------------
# type_risk_weight
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "risk_class,expected",
    [(1, 0.20), (2, 0.40), (3, 0.60), (4, 0.80), (5, 1.00)],
)
def test_type_risk_weight_mapping(risk_class: int, expected: float) -> None:
    assert type_risk_weight(risk_class) == pytest.approx(expected)


def test_type_risk_weight_invalid_raises() -> None:
    with pytest.raises(ValueError):
        type_risk_weight(0)
    with pytest.raises(ValueError):
        type_risk_weight(6)


# --------------------------------------------------------------------------
# compute_composite (the weighted sum)
# --------------------------------------------------------------------------

def test_compute_composite_weighted_sum() -> None:
    # All components at 1.0 (and trajectory at +1.0): sum of weights = 1.00.
    assert compute_composite(1.0, 1.0, 1.0, 1.0) == pytest.approx(1.0)


def test_compute_composite_weights_match_spec() -> None:
    # rating_component carries the largest weight.
    assert WEIGHTS["rating"] == 0.40
    assert WEIGHTS["recency"] == 0.25
    assert WEIGHTS["trajectory"] == 0.15
    assert WEIGHTS["type_risk"] == 0.20
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_compute_composite_partial_components() -> None:
    # rating_component=1.0 alone contributes 0.40; everything else 0.
    assert compute_composite(1.0, 0.0, 0.0, 0.0) == pytest.approx(0.40)
    # type_risk_weight=1.0 alone contributes 0.20.
    assert compute_composite(0.0, 0.0, 0.0, 1.0) == pytest.approx(0.20)


def test_compute_composite_negative_trajectory_does_not_discount() -> None:
    # An improving trajectory should NOT pull priority below the baseline:
    # only MAX(traj_delta, 0) feeds into the composite.
    with_improvement = compute_composite(0.5, 0.5, -1.0, 0.5)
    without_trajectory = compute_composite(0.5, 0.5, 0.0, 0.5)
    assert with_improvement == pytest.approx(without_trajectory)


def test_compute_composite_clamps_to_unit_interval() -> None:
    # Inputs above 1 are tolerated upstream; the composite must clamp.
    assert compute_composite(2.0, 2.0, 2.0, 2.0) == 1.0
    assert compute_composite(-1.0, -1.0, -1.0, -1.0) == 0.0


# --------------------------------------------------------------------------
# compute_risk_score (top-level)
# --------------------------------------------------------------------------

def test_worked_example_west_london_restaurant_4_to_2() -> None:
    """Section 7 of CONTEXT.md cites the worked example: a restaurant
    whose rating drops from 4 to 2 should see its composite_score rise.
    """
    today = date(2026, 5, 4)
    last = today - timedelta(days=200)

    before = compute_risk_score(
        current_rating="4", prior_rating="4",
        last_inspection_date=last, risk_class=3, today=today,
    )
    after = compute_risk_score(
        current_rating="2", prior_rating="4",
        last_inspection_date=last, risk_class=3, today=today,
    )
    assert after.composite_score > before.composite_score
    # And the trajectory_delta must be positive on the worsening case.
    assert after.trajectory_delta > 0
    assert before.trajectory_delta == pytest.approx(0.0)


def test_compute_risk_score_zero_when_perfect_5_no_history() -> None:
    today = date(2026, 5, 4)
    rs = compute_risk_score(
        current_rating="5", prior_rating=None,
        last_inspection_date=today, risk_class=1, today=today,
    )
    # rating_component=0, recency=0, trajectory=0, type_risk=0.20*0.20=0.04.
    assert rs.composite_score == pytest.approx(0.04)


def test_compute_risk_score_high_for_zero_high_risk_overdue() -> None:
    today = date(2026, 5, 4)
    last = today - timedelta(days=400)  # well past 6-month window
    rs = compute_risk_score(
        current_rating="0", prior_rating="3",
        last_inspection_date=last, risk_class=5, today=today,
    )
    # Should land in the Critical Overdue band [0.75, 1.00].
    assert rs.composite_score >= 0.75


def test_rating_component_table_matches_spec_values() -> None:
    # Defensive: protect against accidental edits to the lookup table.
    assert RATING_COMPONENT == {
        "0": 1.00, "1": 0.85, "2": 0.65,
        "3": 0.40, "4": 0.15, "5": 0.00,
    }


def test_type_risk_weight_table_matches_spec_values() -> None:
    assert TYPE_RISK_WEIGHT == {1: 0.20, 2: 0.40, 3: 0.60, 4: 0.80, 5: 1.00}
