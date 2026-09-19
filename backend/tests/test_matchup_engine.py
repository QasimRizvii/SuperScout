"""
SuperScout Backend — Batter vs Bowler Matchup Engine Unit Tests

Tests direct H2H statistics, confidence levels (HIGH, MEDIUM, LOW, NO_DATA),
zero-ball/zero-dismissal edge cases, bowling style fallback (< 12 balls),
and missing data handling.
"""

import pytest
from app.models.enums import PlayerRole
from app.models.player import Player
from app.models.matchup import PlayerMatchup
from app.decision_engine.matchup import BatterBowlerMatchupEngine
from app.decision_engine.exceptions import MatchupNotFoundError


def test_direct_h2h_high_confidence(db_session):
    """Test direct H2H matchup with >= 30 balls (HIGH confidence)."""
    batter = Player(name="Star Batter", role=PlayerRole.BATTER, batting_style="Right-hand bat")
    bowler = Player(name="Star Bowler", role=PlayerRole.FAST_BOWLER, bowling_style="Right-arm fast")
    db_session.add_all([batter, bowler])
    db_session.commit()

    matchup = PlayerMatchup(
        batter_id=batter.id,
        bowler_id=bowler.id,
        matches=4,
        balls=45,
        runs=60,
        dismissals=2,
        fours=6,
        sixes=2,
        dot_balls=20,
    )
    db_session.add(matchup)
    db_session.commit()

    engine = BatterBowlerMatchupEngine(db_session)
    res = engine.evaluate_matchup(batter.id, bowler.id)

    assert res.batter_id == batter.id
    assert res.bowler_id == bowler.id
    assert res.balls == 45
    assert res.runs == 60
    assert res.dismissals == 2
    assert res.strike_rate == 133.33  # (60 / 45) * 100
    assert res.average == 30.0        # 60 / 2
    assert res.dot_ball_pct == 44.44  # (20 / 45) * 100
    assert res.boundary_pct == 60.0   # ((6*4 + 2*6) / 60) * 100 = (36 / 60) * 100
    assert res.confidence_level == "HIGH"
    assert res.is_fallback_style_matchup is False
    assert res.style_matchup_note is None
    assert res.has_sufficient_data is True


def test_direct_h2h_medium_confidence(db_session):
    """Test direct H2H matchup between 12 and 29 balls (MEDIUM confidence)."""
    batter = Player(name="Batter B", role=PlayerRole.BATTER)
    bowler = Player(name="Bowler B", role=PlayerRole.BOWLER, bowling_style="Left-arm fast")
    db_session.add_all([batter, bowler])
    db_session.commit()

    matchup = PlayerMatchup(
        batter_id=batter.id,
        bowler_id=bowler.id,
        matches=2,
        balls=18,
        runs=24,
        dismissals=1,
        fours=3,
        sixes=1,
        dot_balls=8,
    )
    db_session.add(matchup)
    db_session.commit()

    engine = BatterBowlerMatchupEngine(db_session)
    res = engine.evaluate_matchup(batter.id, bowler.id)

    assert res.balls == 18
    assert res.confidence_level == "MEDIUM"
    assert res.is_fallback_style_matchup is False


def test_zero_dismissals_average_is_none(db_session):
    """Test zero dismissals returns average = None."""
    batter = Player(name="Not Out Batter", role=PlayerRole.BATTER)
    bowler = Player(name="Goalless Bowler", role=PlayerRole.BOWLER, bowling_style="Offbreak spin")
    db_session.add_all([batter, bowler])
    db_session.commit()

    matchup = PlayerMatchup(
        batter_id=batter.id,
        bowler_id=bowler.id,
        matches=2,
        balls=20,
        runs=35,
        dismissals=0,
        fours=4,
        sixes=1,
        dot_balls=5,
    )
    db_session.add(matchup)
    db_session.commit()

    engine = BatterBowlerMatchupEngine(db_session)
    res = engine.evaluate_matchup(batter.id, bowler.id)

    assert res.dismissals == 0
    assert res.average is None
    assert res.strike_rate == 175.0


def test_bowling_style_fallback_when_sample_below_12_balls(db_session):
    """Test automatic bowling style fallback when direct sample < 12 balls."""
    batter = Player(name="Chaser Batter", role=PlayerRole.BATTER)
    target_bowler = Player(name="Target Spinner", role=PlayerRole.SPINNER, bowling_style="Legbreak spin")
    other_spinner = Player(name="Peer Spinner", role=PlayerRole.SPINNER, bowling_style="Legbreak spin")

    db_session.add_all([batter, target_bowler, other_spinner])
    db_session.commit()

    # Direct matchup against target_bowler has only 5 balls (< 12)
    m_direct = PlayerMatchup(batter_id=batter.id, bowler_id=target_bowler.id, matches=1, balls=5, runs=6, dismissals=0)
    # Aggregated matchup against other spinner of same style has 30 balls
    m_peer = PlayerMatchup(batter_id=batter.id, bowler_id=other_spinner.id, matches=3, balls=30, runs=40, dismissals=2, fours=4, sixes=1, dot_balls=10)

    db_session.add_all([m_direct, m_peer])
    db_session.commit()

    engine = BatterBowlerMatchupEngine(db_session)
    res = engine.evaluate_matchup(batter.id, target_bowler.id)

    assert res.is_fallback_style_matchup is True
    assert res.style_matchup_note is not None
    assert "Legbreak spin" in res.style_matchup_note
    assert res.balls == 35  # 5 + 30
    assert res.runs == 46   # 6 + 40
    assert res.dismissals == 2
    assert res.confidence_level == "MEDIUM"  # Aggregated style balls >= 30


def test_no_data_and_missing_fallback(db_session):
    """Test player pair with 0 balls and no style fallback data."""
    batter = Player(name="New Batter", role=PlayerRole.BATTER)
    bowler = Player(name="Unfaced Bowler", role=PlayerRole.BOWLER, bowling_style="Unusual Mystery Spin")

    db_session.add_all([batter, bowler])
    db_session.commit()

    engine = BatterBowlerMatchupEngine(db_session)
    res = engine.evaluate_matchup(batter.id, bowler.id)

    assert res.balls == 0
    assert res.confidence_level == "NO_DATA"
    assert res.has_sufficient_data is False
    assert res.data_availability_reason is not None
    assert "no style fallback data" in res.data_availability_reason.lower() or "insufficient" in res.data_availability_reason.lower()


def test_missing_player_id_raises_matchup_not_found_error(db_session):
    """Test non-existent player ID raises MatchupNotFoundError."""
    batter = Player(name="Exist Batter", role=PlayerRole.BATTER)
    db_session.add(batter)
    db_session.commit()

    engine = BatterBowlerMatchupEngine(db_session)

    with pytest.raises(MatchupNotFoundError):
        engine.evaluate_matchup(batter.id, 99999)

    with pytest.raises(MatchupNotFoundError):
        engine.evaluate_matchup(99999, batter.id)
