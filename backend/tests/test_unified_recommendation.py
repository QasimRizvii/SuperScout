"""
SuperScout Backend — Unified Tactical Recommendation Engine Unit Tests

Tests orchestration of context, matchups, bowling strategy, batting strategy,
data confidence audit, Plan B contingencies, edge cases, and response integrity.
"""

import pytest
from app.models.enums import MatchType, PlayerRole
from app.models.player import Player
from app.models.matchup import PlayerMatchup
from app.models.bowling import BowlingPerformance
from app.decision_engine.schemas import (
    MatchContextInput,
    UnifiedTacticsRequest,
    BowlerOptionInput,
    BatterOptionInput,
)
from app.decision_engine.unified_recommendation import UnifiedRecommendationEngine
from app.decision_engine.exceptions import (
    UnsupportedMatchFormatError,
    InvalidMatchContextError,
)


def test_unified_recommendation_both_bowling_and_batting_available(db_session):
    """Test unified recommendation when both bowling and batting resources are available."""
    b1 = Player(name="Bowler One", role=PlayerRole.FAST_BOWLER, bowling_style="Right-arm fast")
    b2 = Player(name="Bowler Two", role=PlayerRole.SPINNER, bowling_style="Legbreak spin")
    bat1 = Player(name="Batter One", role=PlayerRole.BATTER, batting_style="Right-hand bat")
    bat2 = Player(name="Batter Two", role=PlayerRole.BATTER, batting_style="Left-hand bat")
    db_session.add_all([b1, b2, bat1, bat2])
    db_session.commit()

    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(
            match_type=MatchType.T20,
            innings_number=2,
            current_score=140,
            wickets_lost=3,
            overs_bowled=15.0,
            target_runs=180,
        ),
        available_bowlers=[
            BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=2.0),
            BowlerOptionInput(player_id=b2.id, overs_bowled_so_far=1.0),
        ],
        last_bowler_id=b2.id,
        current_batter_ids=[bat1.id],
        available_batters=[BatterOptionInput(player_id=bat2.id)],
        active_bowler_id=b1.id,
    )

    res = engine.generate_unified_recommendations(req)

    assert res.match_context.match_phase == "MIDDLE"
    assert res.match_context.required_run_rate == 8.0  # 40 runs in 30 balls
    assert res.bowling_strategy.primary_recommendation is not None
    assert res.bowling_strategy.primary_recommendation.bowler_id == b1.id
    assert res.batting_strategy.primary_recommendation is not None
    assert res.batting_strategy.primary_recommendation.batter_id == bat2.id
    assert 0.0 <= res.data_confidence_audit["overall_evidence_confidence_score"] <= 100.0
    assert len(res.plan_b_contingencies) >= 1


def test_unified_recommendation_only_bowling_available(db_session):
    """Test unified synthesis when no available batters are provided."""
    b1 = Player(name="Only Bowler", role=PlayerRole.FAST_BOWLER)
    db_session.add(b1)
    db_session.commit()

    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=5.0),
        available_bowlers=[BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=1.0)],
        available_batters=[],
    )

    res = engine.generate_unified_recommendations(req)

    assert res.bowling_strategy.primary_recommendation is not None
    assert res.batting_strategy.primary_recommendation is None
    assert any("Batting Strategy Limitation" in w for w in res.data_confidence_audit["warnings_and_limitations"])


def test_unified_recommendation_only_batting_available(db_session):
    """Test unified synthesis when all bowlers are disqualified."""
    b1 = Player(name="Quota Exhausted Bowler", role=PlayerRole.FAST_BOWLER)
    bat1 = Player(name="Batter Available", role=PlayerRole.BATTER)
    db_session.add_all([b1, bat1])
    db_session.commit()

    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=18.0),
        available_bowlers=[BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=4.0)],  # Max T20 quota
        available_batters=[BatterOptionInput(player_id=bat1.id)],
    )

    res = engine.generate_unified_recommendations(req)

    assert res.bowling_strategy.primary_recommendation is None
    assert res.batting_strategy.primary_recommendation is not None
    assert len(res.bowling_strategy.disqualified_bowlers) == 1
    assert any("Bowling Strategy Limitation" in w for w in res.data_confidence_audit["warnings_and_limitations"])


def test_unified_recommendation_neither_available(db_session):
    """Test unified recommendation gracefully handles empty bowler and batter candidate lists."""
    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=10.0),
        available_bowlers=[],
        available_batters=[],
    )

    res = engine.generate_unified_recommendations(req)

    assert res.bowling_strategy.primary_recommendation is None
    assert res.batting_strategy.primary_recommendation is None
    assert res.match_context.match_phase == "MIDDLE"
    assert len(res.data_confidence_audit["warnings_and_limitations"]) >= 2


def test_unified_recommendation_style_fallback_matchup(db_session):
    """Test data confidence audit tracks style fallback matchups accurately."""
    batter = Player(name="Test Batter", role=PlayerRole.BATTER)
    bowler = Player(name="Spinner Bowler", role=PlayerRole.SPINNER, bowling_style="Legbreak spin")
    db_session.add_all([batter, bowler])
    db_session.commit()

    # Small sample H2H (5 balls < 12)
    m = PlayerMatchup(batter_id=batter.id, bowler_id=bowler.id, matches=1, balls=5, runs=4, dismissals=0)
    db_session.add(m)
    db_session.commit()

    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=8.0),
        available_bowlers=[BowlerOptionInput(player_id=bowler.id, overs_bowled_so_far=1.0)],
        current_batter_ids=[batter.id],
        active_bowler_id=bowler.id,
    )

    res = engine.generate_unified_recommendations(req)

    assert len(res.key_matchups) >= 1
    breakdown = res.data_confidence_audit["evidence_source_breakdown"]
    assert "style_fallback_count" in breakdown


def test_unified_recommendation_unsupported_format(db_session):
    """Test unsupported match format raises UnsupportedMatchFormatError."""
    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(match_type=MatchType.OTHER, overs_bowled=5.0),
        available_bowlers=[],
    )

    with pytest.raises(UnsupportedMatchFormatError):
        engine.generate_unified_recommendations(req)


def test_unified_recommendation_disclaimer_and_score_bounds(db_session):
    """Test response contains explicit decision-support disclaimer and score bounds."""
    engine = UnifiedRecommendationEngine(db_session)

    req = UnifiedTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=10.0),
        available_bowlers=[],
    )

    res = engine.generate_unified_recommendations(req)

    assert "disclaimer" in res.data_confidence_audit
    assert "decision-support" in res.data_confidence_audit["disclaimer"].lower()
    assert 0.0 <= res.data_confidence_audit["overall_evidence_confidence_score"] <= 100.0
