"""
Step 9 — Executive Intelligence Layer Tests for SuperScout.
"""

import pytest
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.player import Player
from app.models.team import Team
from app.models.match import Match
from app.models.innings import Innings
from app.models.batting import BattingPerformance
from app.models.enums import PlayerRole
from app.services.executive.executive_service import ExecutiveIntelligenceService
from app.services.executive.decision_priority import DecisionPriorityEngine
from app.services.executive.schemas import ExecutiveScenarioRequest


@pytest.fixture
def sample_executive_data(db_session: Session):
    """Creates sample franchise squad and performance fixture data."""
    t1 = Team(name="Mumbai Indians", abbreviation="MI", country="India")
    t2 = Team(name="Chennai Super Kings", abbreviation="CSK", country="India")
    db_session.add_all([t1, t2])
    db_session.commit()
    db_session.refresh(t1)
    db_session.refresh(t2)

    p1 = Player(
        name="Jasprit Bumrah",
        date_of_birth=date(1993, 12, 6),
        nationality="India",
        role=PlayerRole.BOWLER,
        batting_style="Right-hand bat",
        bowling_style="Right-arm fast"
    )
    p2 = Player(
        name="Suryakumar Yadav",
        date_of_birth=date(1990, 9, 14),
        nationality="India",
        role=PlayerRole.BATTER,
        batting_style="Right-hand bat",
        bowling_style="Right-arm medium"
    )
    p3 = Player(
        name="Hardik Pandya",
        date_of_birth=date(1993, 10, 11),
        nationality="India",
        role=PlayerRole.ALL_ROUNDER,
        batting_style="Right-hand bat",
        bowling_style="Right-arm fast-medium"
    )

    db_session.add_all([p1, p2, p3])
    db_session.commit()
    db_session.refresh(p1)
    db_session.refresh(p2)
    db_session.refresh(p3)

    m1 = Match(
        season="2025",
        match_date=date(2025, 4, 1),
        team_1_id=t1.id,
        team_2_id=t2.id,
        venue_id=1,
        match_type="T20",
        competition="IPL 2025"
    )
    db_session.add(m1)
    db_session.commit()
    db_session.refresh(m1)

    inn1 = Innings(
        match_id=m1.id,
        innings_number=1,
        batting_team_id=t1.id,
        bowling_team_id=t2.id
    )
    db_session.add(inn1)
    db_session.commit()
    db_session.refresh(inn1)

    perf1 = BattingPerformance(
        player_id=p2.id,
        match_id=m1.id,
        innings_id=inn1.id,
        team_id=t1.id,
        runs=68,
        balls_faced=35,
        fours=6,
        sixes=4,
        strike_rate=194.2
    )
    db_session.add(perf1)
    db_session.commit()

    return {
        "t1": t1,
        "t2": t2,
        "p1": p1,
        "p2": p2,
        "p3": p3,
        "m1": m1,
        "inn1": inn1
    }


def test_decision_scoring_methodology(db_session: Session):
    engine = DecisionPriorityEngine(db_session)
    breakdown = engine.calculate_decision_score(
        squad_need=90.0,
        player_quality=85.0,
        squad_fit=88.0,
        role_scarcity=80.0,
        valuation_opp=75.0,
        budget_compat=90.0,
        data_confidence=85.0
    )
    assert breakdown.overall_decision_score > 0.0
    assert "squad_need" in breakdown.weights_used
    assert breakdown.weights_used["squad_need"] == 0.20


def test_executive_overview_service(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    t1_id = sample_executive_data["t1"].id
    overview = service.get_overview(t1_id)
    assert overview.team_id == t1_id
    assert overview.squad_strength_score >= 0.0
    assert overview.squad_balance_score >= 0.0
    assert len(overview.role_coverages) > 0


def test_executive_summary_service(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    t1_id = sample_executive_data["t1"].id
    summary = service.get_summary(t1_id)
    assert summary.team_id == t1_id
    assert summary.overview is not None
    assert isinstance(summary.key_strengths, list)
    assert isinstance(summary.key_weaknesses, list)


def test_decision_priorities_service(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    t1_id = sample_executive_data["t1"].id
    priorities = service.get_priorities(t1_id)
    assert priorities.total_priorities >= 0
    assert isinstance(priorities.priorities, list)


def test_recommendations_aggregation(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    recs = service.get_recommendations(limit=5)
    assert recs.total_recommendations >= 0
    assert isinstance(recs.recommendations, list)


def test_franchise_alerts(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    t1_id = sample_executive_data["t1"].id
    alerts = service.get_alerts(t1_id)
    assert alerts.total_alerts >= 0
    assert isinstance(alerts.alerts, list)


def test_data_confidence_overview(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    dc = service.get_data_confidence()
    assert dc.overall_data_trust_score >= 0.0
    assert dc.confidence_rating in ["HIGH", "MEDIUM", "LOW", "UNTRUSTY"]


def test_scenario_orchestration(db_session: Session, sample_executive_data):
    service = ExecutiveIntelligenceService(db_session)
    t1_id = sample_executive_data["t1"].id
    p1_id = sample_executive_data["p1"].id

    # Lose player scenario
    req_lose = ExecutiveScenarioRequest(
        scenario_type="LOSE_PLAYER",
        team_id=t1_id,
        player_id=p1_id
    )
    res_lose = service.run_scenario(req_lose)
    assert res_lose.scenario_type == "LOSE_PLAYER"
    assert res_lose.team_id == t1_id
    assert res_lose.player_id == p1_id

    # Acquire player scenario
    req_acq = ExecutiveScenarioRequest(
        scenario_type="ACQUIRE_PLAYER",
        team_id=t1_id,
        player_id=p1_id,
        acquisition_price=120.0
    )
    res_acq = service.run_scenario(req_acq)
    assert res_acq.scenario_type == "ACQUIRE_PLAYER"
    assert res_acq.score_delta >= 0.0


# ── API Endpoint Integration Tests ───────────────────────────────────────────────

def test_api_executive_overview(client: TestClient, sample_executive_data):
    t1_id = sample_executive_data["t1"].id
    response = client.get(f"/api/v1/executive/overview?team_id={t1_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["team_id"] == t1_id
    assert "squad_strength_score" in data


def test_api_executive_summary(client: TestClient, sample_executive_data):
    t1_id = sample_executive_data["t1"].id
    response = client.get(f"/api/v1/executive/summary?team_id={t1_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["team_id"] == t1_id
    assert "overview" in data


def test_api_executive_priorities(client: TestClient, sample_executive_data):
    t1_id = sample_executive_data["t1"].id
    response = client.get(f"/api/v1/executive/priorities?team_id={t1_id}")
    assert response.status_code == 200
    data = response.json()
    assert "total_priorities" in data


def test_api_executive_recommendations(client: TestClient, sample_executive_data):
    response = client.get("/api/v1/executive/recommendations?limit=5")
    assert response.status_code == 200
    data = response.json()
    assert "recommendations" in data


def test_api_executive_alerts(client: TestClient, sample_executive_data):
    t1_id = sample_executive_data["t1"].id
    response = client.get(f"/api/v1/executive/alerts?team_id={t1_id}")
    assert response.status_code == 200
    data = response.json()
    assert "total_alerts" in data


def test_api_executive_data_confidence(client: TestClient, sample_executive_data):
    response = client.get("/api/v1/executive/data-confidence")
    assert response.status_code == 200
    data = response.json()
    assert "overall_data_trust_score" in data


def test_api_executive_scenarios(client: TestClient, sample_executive_data):
    t1_id = sample_executive_data["t1"].id
    p1_id = sample_executive_data["p1"].id
    payload = {
        "scenario_type": "ACQUIRE_PLAYER",
        "team_id": t1_id,
        "player_id": p1_id,
        "acquisition_price": 80.0
    }
    response = client.post("/api/v1/executive/scenarios", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["scenario_type"] == "ACQUIRE_PLAYER"
    assert data["team_id"] == t1_id


def test_api_executive_404_handling(client: TestClient):
    response = client.get("/api/v1/executive/overview?team_id=999999")
    assert response.status_code == 404


def test_api_executive_422_handling(client: TestClient, sample_executive_data):
    t1_id = sample_executive_data["t1"].id
    payload = {
        "scenario_type": "INVALID_SCENARIO_TYPE",
        "team_id": t1_id
    }
    response = client.post("/api/v1/executive/scenarios", json=payload)
    assert response.status_code == 422
