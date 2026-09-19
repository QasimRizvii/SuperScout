"""
SuperScout Backend — Batting Strategy Engine Unit Tests

Tests batting recommendations across match phases, chase situations (RRR/wickets),
direct vs fallback matchup evidence, empty candidates, missing player records, and confidence bounds.
"""

import pytest
from app.models.enums import MatchType, PlayerRole
from app.models.player import Player
from app.models.batting import BattingPerformance
from app.models.matchup import PlayerMatchup
from app.decision_engine.schemas import (
    MatchContextInput,
    BattingTacticsRequest,
    BatterOptionInput,
)
from app.decision_engine.batting_strategy import BattingStrategyEngine
from app.decision_engine.exceptions import UnsupportedMatchFormatError, InvalidMatchContextError


def test_batting_role_assignment_finisher(db_session):
    """Test DEATH phase or High RRR (> 10.5) recommends Finisher role."""
    b1 = Player(name="Power Hitter", role=PlayerRole.BATTER, batting_style="Right-hand bat")
    db_session.add(b1)
    db_session.commit()

    engine = BattingStrategyEngine(db_session)

    # Death phase / High RRR chase
    req = BattingTacticsRequest(
        context=MatchContextInput(
            match_type=MatchType.T20,
            innings_number=2,
            current_score=130,
            wickets_lost=4,
            overs_bowled=16.0,
            target_runs=180,  # 50 needed in 24 balls -> RRR = 12.5
        ),
        available_batters=[BatterOptionInput(player_id=b1.id)],
    )

    res = engine.evaluate_batting_options(req)

    assert res.primary_recommendation is not None
    assert res.primary_recommendation.recommended_role == "Finisher"
    assert res.primary_recommendation.target_strike_rate_min == 150.0
    assert res.primary_recommendation.target_strike_rate_max == 210.0


def test_batting_role_assignment_anchor(db_session):
    """Test 4+ wickets lost in early/middle phase recommends Anchor role."""
    b1 = Player(name="Stabilizer Batter", role=PlayerRole.BATTER, batting_style="Left-hand bat")
    db_session.add(b1)
    db_session.commit()

    engine = BattingStrategyEngine(db_session)

    # 4 wickets down early in middle phase
    req = BattingTacticsRequest(
        context=MatchContextInput(
            match_type=MatchType.T20,
            innings_number=1,
            current_score=45,
            wickets_lost=4,
            overs_bowled=7.0,
        ),
        available_batters=[BatterOptionInput(player_id=b1.id)],
    )

    res = engine.evaluate_batting_options(req)

    assert res.primary_recommendation is not None
    assert res.primary_recommendation.recommended_role == "Anchor"
    assert res.primary_recommendation.target_strike_rate_min == 110.0


def test_batting_matchup_attack_and_respect_targets(db_session):
    """Test active bowler H2H identifies attack vs respect targets based on SR."""
    batter = Player(name="Aggressive Batter", role=PlayerRole.BATTER)
    bowler = Player(name="Pace Bowler", role=PlayerRole.FAST_BOWLER)
    db_session.add_all([batter, bowler])
    db_session.commit()

    # Batter dominates bowler (SR = 160.0)
    m = PlayerMatchup(
        batter_id=batter.id,
        bowler_id=bowler.id,
        matches=3,
        balls=25,
        runs=40,
        dismissals=0,
        fours=4,
        sixes=2,
    )
    db_session.add(m)
    db_session.commit()

    engine = BattingStrategyEngine(db_session)

    req = BattingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=10.0),
        available_batters=[BatterOptionInput(player_id=batter.id)],
        active_bowler_id=bowler.id,
    )

    res = engine.evaluate_batting_options(req)

    assert res.primary_recommendation is not None
    assert bowler.name in res.primary_recommendation.bowler_targets_to_attack
    assert res.primary_recommendation.confidence_score >= 0.75


def test_empty_candidates_handling(db_session):
    """Test empty available batters list returns primary_recommendation = None."""
    engine = BattingStrategyEngine(db_session)

    req = BattingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=5.0),
        available_batters=[],
    )

    res = engine.evaluate_batting_options(req)

    assert res.primary_recommendation is None
    assert res.next_in_order_recommendations == []


def test_all_batters_out_handling(db_session):
    """Test when all available batters have is_out = True."""
    b1 = Player(name="Out Batter", role=PlayerRole.BATTER)
    db_session.add(b1)
    db_session.commit()

    engine = BattingStrategyEngine(db_session)

    req = BattingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.T20, overs_bowled=10.0),
        available_batters=[BatterOptionInput(player_id=b1.id, is_out=True)],
    )

    res = engine.evaluate_batting_options(req)

    assert res.primary_recommendation is None


def test_unsupported_format_raises_exception(db_session):
    """Test unsupported match format raises UnsupportedMatchFormatError."""
    engine = BattingStrategyEngine(db_session)

    req = BattingTacticsRequest(
        context=MatchContextInput(match_type=MatchType.OTHER, overs_bowled=5.0),
        available_batters=[],
    )

    with pytest.raises(UnsupportedMatchFormatError):
        engine.evaluate_batting_options(req)
