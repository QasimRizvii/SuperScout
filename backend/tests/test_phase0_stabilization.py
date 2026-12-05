"""
SuperScout Backend — Phase 0 Foundation Stabilization Regression Tests

Covers:
  - T-21: TacticalSimulatorEngine finisher crash, phase key fixes, None guards, all roles
  - T-24: RoleGapAnalyzer real intelligence scores, actual team attribution, missing stats
  - T-27: Health check DI & graceful DB failure handling
"""
from datetime import date
from unittest.mock import MagicMock

import pytest

from app.db.health import check_database_health
from app.models.auction import Auction, AuctionTransaction
from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.enums import AuctionStatus, AuctionType, MatchType, PlayerRole
from app.models.match import Match
from app.models.player import Player
from app.models.team import Team
from app.models.venue import Venue
from app.services.scouting.scouting_service import ScoutingService
from app.services.squad.squad_service import SquadIntelligenceService


# ── T-21: Tactical Simulator Regression Tests ─────────────────────────────────


@pytest.mark.parametrize(
    "evaluated_role",
    [
        "opener",
        "middle",
        "finisher",
        "powerplay",
        "death",
        "batter",
        "wicketkeeper_batter",
        "all_rounder",
        "bowling_all_rounder",
        "fast_bowler",
        "medium_fast_bowler",
        "spinner",
        "wicketkeeper",
        "bowler",
    ],
)
def test_tactical_simulator_all_roles_with_zero_performances(db_session, evaluated_role):
    """Ensure TacticalSimulatorEngine handles every supported role safely when player has 0 performances."""
    player = Player(
        name="Zero Stats Player",
        role=PlayerRole.BATTER,
        nationality="India",
        is_wicketkeeper=False,
        is_active=True,
    )
    db_session.add(player)
    db_session.commit()
    db_session.refresh(player)

    svc = ScoutingService(db_session)
    res = svc.get_tactical_role_fit(player.id, evaluated_role=evaluated_role)

    assert res.player_id == player.id
    assert res.evaluated_role == evaluated_role
    assert 0.0 <= res.suitability_score <= 100.0
    assert len(res.advantages) > 0
    assert len(res.disadvantages) > 0


def test_tactical_simulator_finisher_and_death_with_phase_stats(client, db_session):
    """Reproduce and verify T-21: finisher and death roles use phase_impact_score and 'death' phase key."""
    t1 = Team(name="Mumbai Indians", short_name="MI", abbreviation="MI", country="India")
    t2 = Team(name="Chennai Super Kings", short_name="CSK", abbreviation="CSK", country="India")
    v = Venue(name="Wankhede Stadium", city="Mumbai", country="India")
    db_session.add_all([t1, t2, v])
    db_session.commit()

    match = Match(
        season="2025",
        match_date=date(2025, 4, 15),
        match_type=MatchType.T20,
        venue_id=v.id,
        team_1_id=t1.id,
        team_2_id=t2.id,
    )
    db_session.add(match)
    db_session.commit()

    finisher = Player(
        name="Hardik Pandya",
        role=PlayerRole.ALL_ROUNDER,
        batting_style="Right-hand bat",
        bowling_style="Right-arm medium-fast",
        nationality="India",
        is_active=True,
    )
    db_session.add(finisher)
    db_session.commit()

    db_session.add(
        BattingPerformance(
            match_id=match.id,
            innings_id=1,
            player_id=finisher.id,
            team_id=t1.id,
            runs=48,
            balls_faced=22,
            fours=4,
            sixes=4,
            dot_balls=4,
            runs_death=32,
            dismissal_type="not_out",
        )
    )
    db_session.add(
        BowlingPerformance(
            match_id=match.id,
            innings_id=2,
            player_id=finisher.id,
            team_id=t1.id,
            overs=2.0,
            balls_bowled=12,
            runs_conceded=0,
            wickets=1,
            dot_balls=12,
            overs_death=1.0,
        )
    )
    db_session.commit()

    res_finisher = client.get(f"/api/v1/scouting/role-fit/{finisher.id}?role=finisher")
    assert res_finisher.status_code == 200
    f_data = res_finisher.json()
    assert f_data["suitability_score"] > 0.0
    assert f_data["supporting_metrics"]["death_strike_rate"] is not None

    res_death_bowl = client.get(f"/api/v1/scouting/role-fit/{finisher.id}?role=death_bowler")
    assert res_death_bowl.status_code == 200
    d_data = res_death_bowl.json()
    # Economy 0.0 must be preserved (not coerced to 99.0 via `or 99.0`)
    assert d_data["supporting_metrics"]["death_economy"] == 0.0
    assert d_data["supporting_metrics"]["overall_economy"] == 0.0


# ── T-27: Health Check & DB Error Handling Tests ──────────────────────────────


def test_health_check_uses_injected_db_and_handles_failure():
    """Verify check_database_health supports injected session and catches DB errors safely."""
    broken_session = MagicMock()
    broken_session.execute.side_effect = RuntimeError("connection refused postgresql://secret:pw@host/db")

    result = check_database_health(db=broken_session)
    assert result["status"] == "unavailable"
    assert "secret" not in result["detail"]
    assert "pw" not in result["detail"]


# ── T-24: Gap Analyzer Real Data & Team Attribution Tests ─────────────────────


def test_gap_analyzer_uses_real_scores_and_team_attribution(client, db_session):
    """Ensure Gap Analyzer never hardcodes 65.0 or puts nationality into current_team_name."""
    squad_team = Team(name="Delhi Capitals", short_name="DC", abbreviation="DC", country="India")
    rival_team = Team(name="Rajasthan Royals", short_name="RR", abbreviation="RR", country="India")
    auction_team = Team(name="Kolkata Knight Riders", short_name="KKR", abbreviation="KKR", country="India")
    venue = Venue(name="Arun Jaitley Stadium", city="Delhi", country="India")
    db_session.add_all([squad_team, rival_team, auction_team, venue])
    db_session.commit()

    match = Match(
        season="2025",
        match_date=date(2025, 4, 20),
        match_type=MatchType.T20,
        venue_id=venue.id,
        team_1_id=squad_team.id,
        team_2_id=rival_team.id,
    )
    auction = Auction(season="2025", auction_name="IPL 2025 Mega Auction", auction_type=AuctionType.MEGA)
    db_session.add_all([match, auction])
    db_session.commit()

    # Squad player (batter only -> triggers Wicketkeeper, Death Bowling, All-Rounder gaps)
    dc_batter = Player(name="DC Opener", role=PlayerRole.BATTER, nationality="India", is_active=True)
    # Candidate 1: Wicketkeeper with real performance for RR
    rr_keeper = Player(
        name="Sanju Samson",
        role=PlayerRole.WICKETKEEPER_BATTER,
        is_wicketkeeper=True,
        nationality="India",
        is_active=True,
    )
    # Candidate 2: Wicketkeeper with 0 performances but sold to KKR in auction
    kkr_keeper = Player(
        name="Overseas Keeper",
        role=PlayerRole.WICKETKEEPER,
        is_wicketkeeper=True,
        nationality="Australia",
        is_active=True,
    )
    # Candidate 3: Death bowler with 0 performances and no team (must be Free Agent / None, NOT "England")
    free_pacer = Player(
        name="Uncapped Pacer",
        role=PlayerRole.FAST_BOWLER,
        nationality="England",
        is_active=True,
    )
    # Candidate 4: Inactive player must be excluded
    retired_keeper = Player(
        name="Retired Keeper",
        role=PlayerRole.WICKETKEEPER,
        is_wicketkeeper=True,
        nationality="South Africa",
        is_active=False,
    )
    db_session.add_all([dc_batter, rr_keeper, kkr_keeper, free_pacer, retired_keeper])
    db_session.commit()

    db_session.add_all([
        BattingPerformance(
            match_id=match.id,
            innings_id=1,
            player_id=dc_batter.id,
            team_id=squad_team.id,
            runs=40,
            balls_faced=30,
        ),
        BattingPerformance(
            match_id=match.id,
            innings_id=2,
            player_id=rr_keeper.id,
            team_id=rival_team.id,
            runs=85,
            balls_faced=45,
            fours=8,
            sixes=5,
            runs_death=25,
        ),
        AuctionTransaction(
            auction_id=auction.id,
            player_id=kkr_keeper.id,
            team_id=auction_team.id,
            base_price=50.0,
            final_price=200.0,
            status=AuctionStatus.SOLD,
        ),
    ])
    db_session.commit()

    res = client.get(f"/api/v1/squads/{squad_team.id}/gaps")
    assert res.status_code == 200
    gaps = res.json()

    wk_gap = next(g for g in gaps if "Wicketkeeping" in g["gap_title"])
    wk_cands = {c["player_name"]: c for c in wk_gap["candidate_players"]}

    assert "Retired Keeper" not in wk_cands
    assert wk_cands["Sanju Samson"]["current_team_name"] == "Rajasthan Royals"
    assert wk_cands["Sanju Samson"]["intelligence_score"] != 65.0
    assert wk_cands["Sanju Samson"]["intelligence_score"] > 0.0

    assert wk_cands["Overseas Keeper"]["current_team_name"] == "Kolkata Knight Riders"
    assert wk_cands["Overseas Keeper"]["intelligence_score"] == 0.0
    assert "insufficient historical match statistics" in wk_cands["Overseas Keeper"]["fit_reason"]

    death_gap = next(g for g in gaps if "Death Bowling" in g["gap_title"])
    death_cands = {c["player_name"]: c for c in death_gap["candidate_players"]}
    assert death_cands["Uncapped Pacer"]["current_team_name"] is None
    assert death_cands["Uncapped Pacer"]["current_team_name"] != "England"
    assert death_cands["Uncapped Pacer"]["intelligence_score"] == 0.0

