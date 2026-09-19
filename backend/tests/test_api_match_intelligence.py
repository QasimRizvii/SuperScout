"""
SuperScout Backend — Match Intelligence API Endpoints Integration Tests

Tests REST API endpoints under /api/v1/match-intelligence:
- POST /context
- GET /matchups
- POST /tactics/bowling
- POST /tactics/batting
- POST /recommendations

Validates HTTP status codes (200, 400, 404, 422), error handling, and response schemas.
"""

import pytest
from app.models.enums import PlayerRole
from app.models.player import Player
from app.models.matchup import PlayerMatchup


def test_api_context_endpoint_success(client):
    """Test POST /api/v1/match-intelligence/context with valid payload."""
    payload = {
        "match_type": "T20",
        "innings_number": 2,
        "current_score": 140,
        "wickets_lost": 3,
        "overs_bowled": 15.0,
        "target_runs": 180,
    }
    resp = client.post("/api/v1/match-intelligence/context", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["match_type"] == "T20"
    assert data["match_phase"] == "MIDDLE"
    assert data["total_balls_bowled"] == 90
    assert data["balls_remaining"] == 30
    assert data["current_run_rate"] == 9.33
    assert data["required_run_rate"] == 8.0
    assert data["wickets_in_hand"] == 7
    assert "pressure_index" in data


def test_api_context_endpoint_invalid_overs(client):
    """Test POST /api/v1/match-intelligence/context with invalid overs notation (14.6)."""
    payload = {
        "match_type": "T20",
        "overs_bowled": 14.6,  # Invalid ball digit > 5
    }
    resp = client.post("/api/v1/match-intelligence/context", json=payload)
    assert resp.status_code == 422  # Pydantic validation error


def test_api_context_endpoint_unsupported_format(client):
    """Test POST /api/v1/match-intelligence/context with unsupported format 'Other'."""
    payload = {
        "match_type": "Other",
        "overs_bowled": 5.0,
    }
    resp = client.post("/api/v1/match-intelligence/context", json=payload)
    assert resp.status_code == 400
    assert "not supported" in resp.json()["detail"].lower()


def test_api_matchups_endpoint_success(client, db_session):
    """Test GET /api/v1/match-intelligence/matchups with valid player IDs."""
    batter = Player(name="API Batter", role=PlayerRole.BATTER, batting_style="Right-hand bat")
    bowler = Player(name="API Bowler", role=PlayerRole.FAST_BOWLER, bowling_style="Right-arm fast")
    db_session.add_all([batter, bowler])
    db_session.commit()

    matchup = PlayerMatchup(
        batter_id=batter.id,
        bowler_id=bowler.id,
        matches=2,
        balls=20,
        runs=30,
        dismissals=1,
        fours=4,
        sixes=1,
        dot_balls=8,
    )
    db_session.add(matchup)
    db_session.commit()

    resp = client.get(f"/api/v1/match-intelligence/matchups?batter_id={batter.id}&bowler_id={bowler.id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["batter_id"] == batter.id
    assert data["bowler_id"] == bowler.id
    assert data["balls"] == 20
    assert data["runs"] == 30
    assert data["confidence_level"] == "MEDIUM"


def test_api_matchups_endpoint_404_not_found(client):
    """Test GET /api/v1/match-intelligence/matchups with non-existent player ID."""
    resp = client.get("/api/v1/match-intelligence/matchups?batter_id=99999&bowler_id=99998")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_api_bowling_tactics_endpoint(client, db_session):
    """Test POST /api/v1/match-intelligence/tactics/bowling."""
    b1 = Player(name="Tactics Bowler", role=PlayerRole.FAST_BOWLER)
    db_session.add(b1)
    db_session.commit()

    payload = {
        "context": {
            "match_type": "T20",
            "overs_bowled": 10.0,
        },
        "available_bowlers": [
            {"player_id": b1.id, "overs_bowled_so_far": 2.0}
        ],
    }
    resp = client.post("/api/v1/match-intelligence/tactics/bowling", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["primary_recommendation"] is not None
    assert data["primary_recommendation"]["bowler_id"] == b1.id


def test_api_batting_tactics_endpoint(client, db_session):
    """Test POST /api/v1/match-intelligence/tactics/batting."""
    bat1 = Player(name="Tactics Batter", role=PlayerRole.BATTER)
    db_session.add(bat1)
    db_session.commit()

    payload = {
        "context": {
            "match_type": "T20",
            "overs_bowled": 17.0,
            "current_score": 140,
            "target_runs": 180,
            "innings_number": 2,
        },
        "available_batters": [
            {"player_id": bat1.id, "is_out": False}
        ],
    }
    resp = client.post("/api/v1/match-intelligence/tactics/batting", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["primary_recommendation"] is not None
    assert data["primary_recommendation"]["recommended_role"] == "Finisher"


def test_api_unified_recommendations_endpoint(client, db_session):
    """Test POST /api/v1/match-intelligence/recommendations."""
    b1 = Player(name="Unified Bowler", role=PlayerRole.FAST_BOWLER)
    bat1 = Player(name="Unified Batter", role=PlayerRole.BATTER)
    db_session.add_all([b1, bat1])
    db_session.commit()

    payload = {
        "context": {
            "match_type": "T20",
            "overs_bowled": 12.0,
        },
        "available_bowlers": [
            {"player_id": b1.id, "overs_bowled_so_far": 1.0}
        ],
        "available_batters": [
            {"player_id": bat1.id, "is_out": False}
        ],
    }
    resp = client.post("/api/v1/match-intelligence/recommendations", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "match_context" in data
    assert "bowling_strategy" in data
    assert "batting_strategy" in data
    assert "data_confidence_audit" in data
    assert "plan_b_contingencies" in data
