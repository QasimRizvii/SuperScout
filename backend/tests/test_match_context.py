"""
SuperScout Backend — Match Context Engine Unit Tests

Tests T20/ODI phase boundaries, overs notation conversions, run rates (CRR/RRR),
wicket bounds, zero balls, missing targets, unsupported formats, and pressure index calculations.
"""

import pytest
from pydantic import ValidationError
from app.models.enums import MatchType
from app.decision_engine.context import MatchContextEngine
from app.decision_engine.schemas import MatchContextInput
from app.decision_engine.exceptions import (
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
)


def test_overs_to_balls_valid():
    """Test valid cricket overs float notation parsing."""
    assert MatchContextEngine.overs_to_balls(0.0) == 0
    assert MatchContextEngine.overs_to_balls(0.5) == 5
    assert MatchContextEngine.overs_to_balls(1.0) == 6
    assert MatchContextEngine.overs_to_balls(14.2) == 86
    assert MatchContextEngine.overs_to_balls(19.5) == 119
    assert MatchContextEngine.overs_to_balls(20.0) == 120
    assert MatchContextEngine.overs_to_balls(49.5) == 299
    assert MatchContextEngine.overs_to_balls(50.0) == 300


def test_overs_to_balls_invalid():
    """Test invalid overs notation raises InvalidMatchContextError."""
    with pytest.raises(InvalidMatchContextError):
        MatchContextEngine.overs_to_balls(14.6)

    with pytest.raises(InvalidMatchContextError):
        MatchContextEngine.overs_to_balls(0.8)

    with pytest.raises(InvalidMatchContextError):
        MatchContextEngine.overs_to_balls(-1.2)


def test_t20_phase_boundaries():
    """Test T20 phase classification boundaries."""
    # Powerplay: 0.0 to 6.0 overs (0 to 36 balls)
    assert MatchContextEngine.determine_phase(MatchType.T20, 0.0) == "POWERPLAY"
    assert MatchContextEngine.determine_phase(MatchType.T20, 5.5) == "POWERPLAY"
    assert MatchContextEngine.determine_phase(MatchType.T20, 6.0) == "POWERPLAY"

    # Middle: 6.1 to 15.0 overs (37 to 90 balls)
    assert MatchContextEngine.determine_phase(MatchType.T20, 6.1) == "MIDDLE"
    assert MatchContextEngine.determine_phase(MatchType.T20, 10.0) == "MIDDLE"
    assert MatchContextEngine.determine_phase(MatchType.T20, 15.0) == "MIDDLE"

    # Death: 15.1 to 20.0 overs (91 to 120 balls)
    assert MatchContextEngine.determine_phase(MatchType.T20, 15.1) == "DEATH"
    assert MatchContextEngine.determine_phase(MatchType.T20, 19.5) == "DEATH"
    assert MatchContextEngine.determine_phase(MatchType.T20, 20.0) == "DEATH"


def test_odi_phase_boundaries():
    """Test ODI phase classification boundaries."""
    # Powerplay: 0.0 to 10.0 overs (0 to 60 balls)
    assert MatchContextEngine.determine_phase(MatchType.ODI, 0.0) == "POWERPLAY"
    assert MatchContextEngine.determine_phase(MatchType.ODI, 10.0) == "POWERPLAY"

    # Middle: 10.1 to 40.0 overs (61 to 240 balls)
    assert MatchContextEngine.determine_phase(MatchType.ODI, 10.1) == "MIDDLE"
    assert MatchContextEngine.determine_phase(MatchType.ODI, 40.0) == "MIDDLE"

    # Death: 40.1 to 50.0 overs (241 to 300 balls)
    assert MatchContextEngine.determine_phase(MatchType.ODI, 40.1) == "DEATH"
    assert MatchContextEngine.determine_phase(MatchType.ODI, 50.0) == "DEATH"


def test_crr_and_rrr_calculation():
    """Test Current Run Rate (CRR) and Required Run Rate (RRR) logic."""
    # 1st Innings: 120 runs in 15 overs -> CRR = 8.0, RRR = None
    ctx1 = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=1,
        current_score=120,
        wickets_lost=2,
        overs_bowled=15.0,
    )
    summary1 = MatchContextEngine.compute_context_summary(ctx1)
    assert summary1.total_balls_bowled == 90
    assert summary1.balls_remaining == 30
    assert summary1.current_run_rate == 8.0
    assert summary1.required_run_rate is None

    # 2nd Innings: chasing 180, current 120 in 15.0 overs -> 60 runs needed in 30 balls -> RRR = 12.0
    ctx2 = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=2,
        current_score=120,
        wickets_lost=3,
        overs_bowled=15.0,
        target_runs=180,
    )
    summary2 = MatchContextEngine.compute_context_summary(ctx2)
    assert summary2.current_run_rate == 8.0
    assert summary2.required_run_rate == 12.0


def test_zero_balls_bowled():
    """Test zero overs bowled edge case."""
    ctx = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=1,
        current_score=0,
        wickets_lost=0,
        overs_bowled=0.0,
    )
    summary = MatchContextEngine.compute_context_summary(ctx)
    assert summary.total_balls_bowled == 0
    assert summary.balls_remaining == 120
    assert summary.current_run_rate == 0.0
    assert summary.wickets_in_hand == 10
    assert summary.match_phase == "POWERPLAY"


def test_missing_target_in_chase():
    """Test 2nd innings without target runs sets completeness flag to False."""
    ctx = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=2,
        current_score=45,
        wickets_lost=1,
        overs_bowled=5.0,
        target_runs=None,
    )
    summary = MatchContextEngine.compute_context_summary(ctx)
    assert summary.required_run_rate is None
    assert summary.data_completeness_flag is False
    assert "target runs" in summary.missing_data_reason.lower()


def test_wicket_boundaries_and_invalid_wickets():
    """Test valid wicket boundaries (0 to 10) and invalid wicket loss values."""
    ctx0 = MatchContextInput(wickets_lost=0)
    summary0 = MatchContextEngine.compute_context_summary(ctx0)
    assert summary0.wickets_in_hand == 10

    ctx10 = MatchContextInput(wickets_lost=10)
    summary10 = MatchContextEngine.compute_context_summary(ctx10)
    assert summary10.wickets_in_hand == 0

    with pytest.raises((ValidationError, InvalidMatchContextError)):
        MatchContextInput(wickets_lost=11)


def test_overs_exceeding_format_maximum():
    """Test overs bowled exceeding format max raises InvalidMatchContextError."""
    ctx = MatchContextInput(match_type=MatchType.T20, overs_bowled=20.1)
    with pytest.raises(InvalidMatchContextError):
        MatchContextEngine.compute_context_summary(ctx)


def test_unsupported_match_format():
    """Test unsupported match format raises UnsupportedMatchFormatError."""
    ctx = MatchContextInput(match_type=MatchType.OTHER, overs_bowled=5.0)
    with pytest.raises(UnsupportedMatchFormatError):
        MatchContextEngine.compute_context_summary(ctx)


def test_pressure_index_bounds_and_status():
    """Test pressure index is strictly bounded between 0.0 and 100.0."""
    ctx_easy = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=2,
        current_score=150,
        wickets_lost=1,
        overs_bowled=15.0,
        target_runs=160,
    )
    sum_easy = MatchContextEngine.compute_context_summary(ctx_easy)
    assert 0.0 <= sum_easy.pressure_index <= 100.0
    assert sum_easy.situation_status in ("COMMANDING", "BALANCED", "PRESSURE", "CRITICAL")

    ctx_critical = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=2,
        current_score=100,
        wickets_lost=8,
        overs_bowled=18.0,
        target_runs=150,
    )
    sum_crit = MatchContextEngine.compute_context_summary(ctx_critical)
    assert 0.0 <= sum_crit.pressure_index <= 100.0
    assert sum_crit.situation_status == "CRITICAL"
