"""
SuperScout Backend — Step 10.2 Core Schemas & Exceptions Tests

Validates Pydantic schema constraints, cricket overs notation validators, wickets bounds,
and domain exception handling for Match Intelligence & Tactical Decision Engine.
"""

import pytest
from pydantic import ValidationError

from app.models.enums import MatchType
from app.decision_engine.exceptions import (
    DecisionEngineError,
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
    MatchupNotFoundError,
    InsufficientMatchupDataError,
    InsufficientBowlersError,
    InsufficientBattersError,
)
from app.decision_engine.schemas import (
    MatchContextInput,
    MatchContextSummary,
    MatchupQueryRequest,
    MatchupAnalysisResponse,
    BowlerOptionInput,
    BowlingTacticsRequest,
    BowlingOptionRecommendation,
    DisqualifiedBowlerInfo,
    BowlingTacticsResponse,
    BatterOptionInput,
    BattingTacticsRequest,
    BattingOptionRecommendation,
    BattingTacticsResponse,
    UnifiedTacticsRequest,
    UnifiedTacticsResponse,
)


def test_match_context_input_valid():
    """Test valid MatchContextInput instantiation."""
    ctx = MatchContextInput(
        match_type=MatchType.T20,
        innings_number=2,
        current_score=145,
        wickets_lost=3,
        overs_bowled=14.2,
        target_runs=180,
    )
    assert ctx.match_type == MatchType.T20
    assert ctx.innings_number == 2
    assert ctx.current_score == 145
    assert ctx.wickets_lost == 3
    assert ctx.overs_bowled == 14.2
    assert ctx.target_runs == 180


def test_cricket_overs_notation_validator():
    """Test cricket overs notation validation (fractional digit must be 0-5)."""
    # Valid overs notations
    valid_overs = [0.0, 0.5, 14.0, 14.2, 19.5, 49.5]
    for ov in valid_overs:
        ctx = MatchContextInput(overs_bowled=ov)
        assert ctx.overs_bowled == ov

    # Invalid overs notations (balls > 5)
    invalid_overs = [0.6, 14.6, 14.8, 19.99]
    for ov in invalid_overs:
        with pytest.raises(ValidationError) as exc_info:
            MatchContextInput(overs_bowled=ov)
        assert "Invalid cricket overs notation" in str(exc_info.value)


def test_wickets_lost_bounds():
    """Test wickets lost must be within 0..10."""
    ctx_min = MatchContextInput(wickets_lost=0)
    ctx_max = MatchContextInput(wickets_lost=10)
    assert ctx_min.wickets_lost == 0
    assert ctx_max.wickets_lost == 10

    with pytest.raises(ValidationError):
        MatchContextInput(wickets_lost=-1)

    with pytest.raises(ValidationError):
        MatchContextInput(wickets_lost=11)


def test_bowler_option_input_validator():
    """Test BowlerOptionInput validates overs_bowled_so_far."""
    b_opt = BowlerOptionInput(player_id=1, overs_bowled_so_far=3.4)
    assert b_opt.overs_bowled_so_far == 3.4

    with pytest.raises(ValidationError):
        BowlerOptionInput(player_id=1, overs_bowled_so_far=3.7)


def test_domain_exceptions_instantiation():
    """Test custom exception classes inherit from DecisionEngineError."""
    e1 = InvalidMatchContextError("Invalid overs")
    e2 = UnsupportedMatchFormatError("T5")
    e3 = MatchupNotFoundError(10, 20)
    e4 = InsufficientMatchupDataError("No balls recorded")
    e5 = InsufficientBowlersError("All bowers exhausted")
    e6 = InsufficientBattersError("All batters out")

    assert isinstance(e1, DecisionEngineError)
    assert isinstance(e2, DecisionEngineError)
    assert isinstance(e3, DecisionEngineError)
    assert isinstance(e4, DecisionEngineError)
    assert isinstance(e5, DecisionEngineError)
    assert isinstance(e6, DecisionEngineError)

    assert "T5" in e2.message
    assert "10" in e3.message and "20" in e3.message


def test_matchup_analysis_response_schema():
    """Test MatchupAnalysisResponse default fields and disclaimers."""
    resp = MatchupAnalysisResponse(
        batter_id=1,
        batter_name="Batter A",
        bowler_id=2,
        bowler_name="Bowler B",
        sample_size_description="No direct H2H data",
        confidence_level="NO_DATA",
    )
    assert resp.batter_id == 1
    assert resp.is_fallback_style_matchup is False
    assert resp.has_sufficient_data is True
    assert resp.confidence_level == "NO_DATA"
