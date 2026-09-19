"""
SuperScout Backend — Bowling Strategy Engine Unit Tests

Tests T20 (24 balls) and ODI (60 balls) quota enforcement, consecutive-over exclusion,
no eligible bowlers handling, heuristic suitability score bounds, and ranking alternatives.
"""

import pytest
from app.models.enums import MatchType, PlayerRole
from app.models.player import Player
from app.models.bowling import BowlingPerformance
from app.decision_engine.schemas import (
    MatchContextInput,
    BowlingTacticsRequest,
    BowlerOptionInput,
)
from app.decision_engine.bowling_strategy import BowlingStrategyEngine


def test_t20_bowler_quota_boundary(db_session):
    """Test T20 bowler quota limit of 4.0 overs (24 legal balls)."""
    b1 = Player(name="T20 Star Bowler", role=PlayerRole.FAST_BOWLER, bowling_style="Right-arm fast")
    b2 = Player(name="T20 Second Bowler", role=PlayerRole.SPINNER, bowling_style="Legbreak spin")
    db_session.add_all([b1, b2])
    db_session.commit()

    engine = BowlingStrategyEngine(db_session)

    # b1 has already bowled 4.0 overs (24 balls) -> Disqualified
    # b2 has bowled 3.5 overs (23 balls) -> 1 ball remaining
    req = BowlingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=15.0),
        available_bowlers=[
            BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=4.0),
            BowlerOptionInput(player_id=b2.id, overs_bowled_so_far=3.5),
        ],
        last_bowler_id=None,
    )

    res = engine.evaluate_bowling_options(req)

    assert res.primary_recommendation is not None
    assert res.primary_recommendation.bowler_id == b2.id
    assert res.primary_recommendation.remaining_quota_overs == 0.1  # 1 ball left = 0.1 overs

    disqualified_ids = [d.bowler_id for d in res.disqualified_bowlers]
    assert b1.id in disqualified_ids
    assert "Reached maximum quota limit" in res.disqualified_bowlers[0].reason


def test_odi_bowler_quota_boundary(db_session):
    """Test ODI bowler quota limit of 10.0 overs (60 legal balls)."""
    b1 = Player(name="ODI Main Bowler", role=PlayerRole.BOWLER, bowling_style="Right-arm medium")
    b2 = Player(name="ODI Backup Bowler", role=PlayerRole.BOWLER, bowling_style="Offbreak spin")
    db_session.add_all([b1, b2])
    db_session.commit()

    engine = BowlingStrategyEngine(db_session)

    req = BowlingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.ODI, overs_bowled=45.0),
        available_bowlers=[
            BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=10.0),
            BowlerOptionInput(player_id=b2.id, overs_bowled_so_far=9.0),
        ],
    )

    res = engine.evaluate_bowling_options(req)

    assert res.primary_recommendation is not None
    assert res.primary_recommendation.bowler_id == b2.id
    assert res.primary_recommendation.remaining_quota_overs == 1.0

    disqualified_ids = [d.bowler_id for d in res.disqualified_bowlers]
    assert b1.id in disqualified_ids


def test_consecutive_over_exclusion(db_session):
    """Test bowler who bowled the preceding over is excluded under consecutive over rule."""
    b1 = Player(name="Last Over Bowler", role=PlayerRole.FAST_BOWLER, bowling_style="Right-arm fast")
    b2 = Player(name="Fresh Bowler", role=PlayerRole.SPINNER, bowling_style="Left-arm spin")
    db_session.add_all([b1, b2])
    db_session.commit()

    engine = BowlingStrategyEngine(db_session)

    req = BowlingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=12.0),
        available_bowlers=[
            BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=2.0),
            BowlerOptionInput(player_id=b2.id, overs_bowled_so_far=1.0),
        ],
        last_bowler_id=b1.id,  # b1 bowled previous over
    )

    res = engine.evaluate_bowling_options(req)

    assert res.primary_recommendation is not None
    assert res.primary_recommendation.bowler_id == b2.id

    disqualified_reasons = {d.bowler_id: d.reason for d in res.disqualified_bowlers}
    assert b1.id in disqualified_reasons
    assert "consecutive overs" in disqualified_reasons[b1.id].lower()


def test_no_eligible_bowlers_handling(db_session):
    """Test case when all available bowlers are disqualified or unavailable."""
    b1 = Player(name="Exhausted Bowler", role=PlayerRole.FAST_BOWLER)
    db_session.add(b1)
    db_session.commit()

    engine = BowlingStrategyEngine(db_session)

    req = BowlingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=18.0),
        available_bowlers=[
            BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=4.0),
        ],
    )

    res = engine.evaluate_bowling_options(req)

    assert res.primary_recommendation is None
    assert res.alternative_options == []
    assert len(res.disqualified_bowlers) == 1


def test_heuristic_suitability_score_bounds_and_ranking(db_session):
    """Test heuristic suitability scores are bounded 0-100 and bowlers are ranked descending."""
    b1 = Player(name="Pace Bowler", role=PlayerRole.FAST_BOWLER, bowling_style="Right-arm fast")
    b2 = Player(name="Spin Bowler", role=PlayerRole.SPINNER, bowling_style="Legbreak spin")
    db_session.add_all([b1, b2])
    db_session.commit()

    # Add strong performance history for b1
    perf1 = BowlingPerformance(
        match_id=1,
        innings_id=1,
        player_id=b1.id,
        team_id=1,
        overs=4.0,
        balls_bowled=24,
        runs_conceded=20,  # Econ 5.0
        wickets=3,
    )
    db_session.add(perf1)
    db_session.commit()

    engine = BowlingStrategyEngine(db_session)

    req = BowlingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=2.0),
        available_bowlers=[
            BowlerOptionInput(player_id=b1.id, overs_bowled_so_far=1.0),
            BowlerOptionInput(player_id=b2.id, overs_bowled_so_far=0.0),
        ],
    )

    res = engine.evaluate_bowling_options(req)

    assert res.primary_recommendation is not None
    assert 0.0 <= res.primary_recommendation.heuristic_suitability_score <= 100.0
    if res.alternative_options:
        assert res.primary_recommendation.heuristic_suitability_score >= res.alternative_options[0].heuristic_suitability_score
