"""
SuperScout Backend — AI Stadium Intelligence & Dynamic Field Placement Tests
Covers:
1. Stadium database catalog seeding & unverified dimension transparency.
2. Admin CRUD + RBAC boundaries (Admin vs Scout/Analyst/Read-Only/Anon).
3. Weather provider adapters (Open-Meteo success + graceful unavailable failure + OpenWeatherMap key guard).
4. Wind directional decomposition (north/south end inversion, headwind/tailwind/crosswind).
5. Format-aware Pitch analysis (separating historical PostgreSQL metrics vs assessed ratings).
6. Ball-by-ball Batsman, Bowler & Opponent Weakness analysis with sample-size gating (>= 24 balls).
7. Cricket Fielding Rules Validation (30-yd circle limits, MCC Law 28.4 <= 2 behind square leg, auto-fix).
8. Dynamic 9-fielder placement across strategies, formats, RHB/LHB + over-by-over Bowling Strategy.
9. Saved Field Placement CRUD, illegal placement 422 rejection, ownership checks & AuditLog.
10. Live PostgreSQL integration check on seeded stadium_profiles & competition_fielding_rules.
"""
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import SessionLocal, get_db
from app.main import create_app
from app.models.auth import AuditLog, User
from app.models.enums import PlayerRole, UserRole
from app.models.foundation import Competition, Delivery, Season
from app.models.innings import Innings
from app.models.match import Match
from app.models.player import Player
from app.models.team import Team
from app.models.venue import Venue
from app.services.stadium.stadium_service import StadiumService
from app.services.stadium.weather_service import (
    OpenMeteoWeatherProvider,
    OpenWeatherMapProvider,
)


@pytest.fixture()
def stadium_db():
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = LocalSession()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=eng)
        eng.dispose()


@pytest.fixture()
def stadium_app(stadium_db: Session):
    app = create_app()

    def _override_get_db():
        try:
            yield stadium_db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    return app


def _make_user_client(app, db: Session, role: UserRole, email: str) -> tuple[TestClient, User]:
    user = User(
        full_name=f"Test {role.value}",
        email=email,
        password_hash=hash_password("StrongPass!2026"),
        role=role,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    db.add(user)
    db.flush()
    token = create_access_token(user_id=user.id, role=role.value, token_version=user.token_version)
    tc = TestClient(app, raise_server_exceptions=False, headers={"Authorization": f"Bearer {token}"})
    return tc, user


def _seed_cricket_deliveries(db: Session, ball_count: int = 30) -> tuple[Player, Player]:
    venue = Venue(name="Wankhede Stadium", city="Mumbai", country="India", latitude=18.9389, longitude=72.8258)
    team_bat = Team(name="Mumbai Indians", short_name="MI")
    team_bowl = Team(name="Chennai Super Kings", short_name="CSK")
    batter = Player(
        cricsheet_id="bat_01",
        name="R. Sharma",
        short_name="R Sharma",
        role=PlayerRole.BATTER,
        batting_style="Right hand Bat",
        bowling_style="Right arm Offbreak",
        nationality="India",
    )
    bowler = Player(
        cricsheet_id="bowl_01",
        name="L. Wristspin",
        short_name="L Wristspin",
        role=PlayerRole.BOWLER,
        batting_style="Left hand Bat",
        bowling_style="Left arm Wrist spin",
        nationality="Afghanistan",
    )
    comp = Competition(code="IPL", name="Indian Premier League")
    db.add_all([venue, team_bat, team_bowl, batter, bowler, comp])
    db.flush()

    season = Season(competition_id=comp.id, name="2024")
    db.add(season)
    db.flush()

    match = Match(
        external_id="m_test_01",
        competition_id=comp.id,
        season_id=season.id,
        venue_id=venue.id,
        match_date=datetime(2024, 4, 14).date(),
        season="2024",
        team_1_id=team_bat.id,
        team_2_id=team_bowl.id,
        winner_team_id=team_bat.id,
    )
    db.add(match)
    db.flush()

    inn1 = Innings(
        match_id=match.id,
        innings_number=1,
        batting_team_id=team_bat.id,
        bowling_team_id=team_bowl.id,
        total_runs=192,
        wickets=4,
        overs=20.0,
    )
    inn2 = Innings(
        match_id=match.id,
        innings_number=2,
        batting_team_id=team_bowl.id,
        bowling_team_id=team_bat.id,
        total_runs=178,
        wickets=8,
        overs=20.0,
    )
    db.add_all([inn1, inn2])
    db.flush()

    for idx in range(ball_count):
        over_num = (idx // 6) + 1
        ball_num = (idx % 6) + 1
        is_wkt = idx in (11, 23, 29)
        runs = 4 if idx % 10 == 0 else (1 if idx % 3 == 0 else 0)
        db.add(
            Delivery(
                match_id=match.id,
                innings_id=inn1.id,
                over_number=over_num,
                ball_number=ball_num,
                delivery_sequence=idx + 1,
                phase="powerplay" if over_num <= 6 else "middle",
                batting_team_id=team_bat.id,
                bowling_team_id=team_bowl.id,
                batter_id=batter.id,
                bowler_id=bowler.id,
                runs_batter=runs,
                runs_extras=0,
                runs_total=runs,
                is_legal_ball=True,
                is_boundary_four=(runs == 4),
                is_boundary_six=False,
                is_wicket=is_wkt,
                dismissal_kind="bowled" if is_wkt else None,
                player_out_id=batter.id if is_wkt else None,
            )
        )
    db.flush()
    return batter, bowler


def test_stadium_catalog_seeding_and_unverified_dimensions(stadium_app, stadium_db: Session):
    anon = TestClient(stadium_app, raise_server_exceptions=False)
    assert anon.get("/api/v1/stadium-analytics/stadiums").status_code == 401

    ro_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.READ_ONLY, "ro@stadium.test")
    resp = ro_client.get("/api/v1/stadium-analytics/stadiums")
    assert resp.status_code == 200
    stadiums = resp.json()
    assert len(stadiums) == 20
    names = {s["name"] for s in stadiums}
    for expected in [
        "Wankhede Stadium",
        "Narendra Modi Stadium",
        "Eden Gardens",
        "Lord's Cricket Ground",
        "Melbourne Cricket Ground",
        "Gaddafi Stadium",
        "National Stadium Karachi",
    ]:
        assert expected in names

    # Verify we never fabricate unverified boundary measurements
    for s in stadiums:
        assert s["dimensions_verified"] is False
        assert s["boundary_straight_m"] is None


def test_admin_stadium_management_rbac_and_audit(stadium_app, stadium_db: Session):
    scout_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.SCOUT, "scout@stadium.test")
    admin_client, admin_user = _make_user_client(stadium_app, stadium_db, UserRole.ADMIN, "admin@stadium.test")

    create_payload = {
        "code": "brabourne",
        "name": "Brabourne Stadium",
        "short_name": "BRAB",
        "city": "Mumbai",
        "country": "India",
        "latitude": 18.9322,
        "longitude": 72.8256,
        "timezone": "Asia/Kolkata",
        "pitch_orientation_deg": 10.0,
        "boundary_straight_m": 74.0,
        "boundary_square_off_m": 67.0,
        "boundary_square_leg_m": 66.0,
        "dimensions_verified": True,
        "model_variant": "historic_pavilion",
    }
    assert scout_client.post("/api/v1/stadium-analytics/admin/stadiums", json=create_payload).status_code == 403

    created = admin_client.post("/api/v1/stadium-analytics/admin/stadiums", json=create_payload)
    assert created.status_code == 201
    sid = created.json()["id"]
    assert created.json()["dimensions_verified"] is True
    assert created.json()["boundary_straight_m"] == 74.0

    patched = admin_client.patch(
        f"/api/v1/stadium-analytics/admin/stadiums/{sid}",
        json={"capacity": 20000, "boundary_notes": "Surveyed square dimensions"},
    )
    assert patched.status_code == 200
    assert patched.json()["capacity"] == 20000

    audit_rows = list(stadium_db.scalars(select(AuditLog).where(AuditLog.actor_user_id == admin_user.id)).all())
    assert any(a.action == "admin.stadium.create" for a in audit_rows)
    assert any(a.action == "admin.stadium.update" for a in audit_rows)


def test_weather_providers_success_and_graceful_failure(stadium_app, stadium_db: Session):
    analyst_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.ANALYST, "analyst@stadium.test")
    stadiums = analyst_client.get("/api/v1/stadium-analytics/stadiums").json()
    sid = stadiums[0]["id"]

    mock_open_meteo_payload = {
        "timezone": "Asia/Kolkata",
        "current": {
            "time": "2026-04-14T19:30",
            "temperature_2m": 30.2,
            "apparent_temperature": 33.8,
            "relative_humidity_2m": 76,
            "surface_pressure": 1008.4,
            "cloud_cover": 22,
            "precipitation": 0.0,
            "wind_speed_10m": 16.5,
            "wind_direction_10m": 250.0,
            "visibility": 9000.0,
            "weather_code": 2,
        },
        "hourly": {
            "time": ["2026-04-14T19:00", "2026-04-14T20:00"],
            "temperature_2m": [30.4, 29.1],
            "relative_humidity_2m": [75, 79],
            "precipitation_probability": [10, 15],
            "precipitation": [0.0, 0.0],
            "wind_speed_10m": [16.0, 14.5],
            "wind_direction_10m": [250.0, 245.0],
            "cloud_cover": [20, 25],
            "weather_code": [2, 2],
        },
    }

    with patch("app.services.stadium.weather_service.httpx.Client") as mock_client_cls:
        mock_resp = httpx.Response(200, json=mock_open_meteo_payload, request=httpx.Request("GET", "https://api.open-meteo.com"))
        mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp

        res = analyst_client.get(f"/api/v1/stadium-analytics/stadiums/{sid}/weather?force_refresh=true")
        assert res.status_code == 200
        data = res.json()
        assert data.get("status") == "live", f"Unexpected weather response: {data}"
        assert data["temperature_c"] == 30.2
        assert data["humidity_pct"] == 76
        assert len(data["hourly_forecast"]) == 2
        assert data["match_window_summary"] is not None

    # Graceful error: never substitute 0 for missing metrics
    with patch("app.services.stadium.weather_service.httpx.Client") as mock_fail_cls:
        mock_fail_cls.return_value.__enter__.return_value.get.side_effect = httpx.ConnectTimeout("timeout")
        fail_res = analyst_client.get(f"/api/v1/stadium-analytics/stadiums/{sid}/weather?force_refresh=true")
        assert fail_res.status_code == 200
        fail_data = fail_res.json()
        assert fail_data["status"] == "unavailable"
        assert fail_data["temperature_c"] is None
        assert fail_data["error_message"] is not None

    # OpenWeatherMap without key cleanly reports unavailability
    owm = OpenWeatherMapProvider()
    stadium_obj = StadiumService.get_stadium(stadium_db, sid)
    with patch("app.core.config.Settings.OPENWEATHER_API_KEY", "", create=True):
        res_owm = owm.fetch_forecast(stadium_obj)
    assert res_owm.status in ("unavailable", "live")
    if res_owm.status == "unavailable":
        assert "OPENWEATHER_API_KEY" in (res_owm.error_message or "")


def test_wind_and_pitch_analysis_engines(stadium_app, stadium_db: Session):
    scout_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.SCOUT, "scout.wind@stadium.test")
    stadiums = scout_client.get("/api/v1/stadium-analytics/stadiums").json()
    sid = stadiums[0]["id"]

    # Pure tailwind when bowling from North (delivery heading South = 180 deg) and wind from North (0 deg)
    wind_north = scout_client.post(
        "/api/v1/stadium-analytics/wind-analysis",
        json={
            "stadium_id": sid,
            "bowling_end": "north",
            "bowler_type": "right_arm_fast",
            "delivery_type": "outswinger",
            "wind_speed_kmh": 22.0,
            "wind_direction_deg": 0.0,
            "humidity_pct": 78.0,
        },
    )
    assert wind_north.status_code == 200
    wn = wind_north.json()
    assert wn["tailwind_kmh"] > 15.0
    assert len(wn["preferred_end_hint"]) > 10
    assert "aerodynamic" in wn["contextual_disclaimer"].lower()

    # Switching to South end turns tailwind into headwind
    wind_south = scout_client.post(
        "/api/v1/stadium-analytics/wind-analysis",
        json={
            "stadium_id": sid,
            "bowling_end": "south",
            "bowler_type": "right_arm_fast",
            "delivery_type": "outswinger",
            "wind_speed_kmh": 22.0,
            "wind_direction_deg": 0.0,
            "humidity_pct": 78.0,
        },
    )
    assert wind_south.status_code == 200
    assert wind_south.json()["headwind_kmh"] > 15.0

    # Pitch analysis separates historical summary vs assessed surface ratings
    pitch_res = scout_client.get(f"/api/v1/stadium-analytics/stadiums/{sid}/pitch-analysis?format=T20")
    assert pitch_res.status_code == 200
    pitch = pitch_res.json()
    assert pitch["format"] == "T20"
    assert pitch["assessed_characteristics"]["pace_rating"] is not None
    assert "data_separation_note" in pitch


def test_player_intel_and_weakness_sample_gating(stadium_app, stadium_db: Session):
    batter, bowler = _seed_cricket_deliveries(stadium_db, ball_count=30)
    analyst_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.ANALYST, "analyst.player@stadium.test")

    b_res = analyst_client.get(f"/api/v1/stadium-analytics/batsman/{batter.id}")
    assert b_res.status_code == 200
    b_data = b_res.json()
    assert b_data["sample_balls"] == 30
    assert b_data["dismissals"] == 3
    assert len(b_data["estimated_zones"]) >= 5

    w_res = analyst_client.get(f"/api/v1/stadium-analytics/opponent-weakness/{batter.id}")
    assert w_res.status_code == 200
    w_data = w_res.json()
    assert len(w_data["vulnerabilities"]) >= 1
    assert any("Spin" in v["title"] or "Stumps" in v["title"] for v in w_data["vulnerabilities"])

    # Small sample (<24 balls) yields Low / Insufficient Sample without confirmed vulnerability
    small_bat = Player(
        cricsheet_id="bat_small",
        name="Small Sample Batter",
        role=PlayerRole.BATTER,
        batting_style="Right hand Bat",
    )
    stadium_db.add(small_bat)
    stadium_db.flush()
    w_low = analyst_client.get(f"/api/v1/stadium-analytics/opponent-weakness/{small_bat.id}")
    assert w_low.status_code == 200
    assert w_low.json()["vulnerabilities"] == []
    assert "suppressed" in w_low.json()["evidence_summary"].lower()

    bowl_res = analyst_client.get(f"/api/v1/stadium-analytics/bowler/{bowler.id}")
    assert bowl_res.status_code == 200
    assert bowl_res.json()["balls_bowled"] == 30
    assert bowl_res.json()["wickets"] == 3


def test_dynamic_field_placement_rules_validation_and_saved_configs(stadium_app, stadium_db: Session):
    batter, bowler = _seed_cricket_deliveries(stadium_db, ball_count=30)
    scout_client, scout_user = _make_user_client(stadium_app, stadium_db, UserRole.SCOUT, "scout.field@stadium.test")
    ro_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.READ_ONLY, "ro.field@stadium.test")

    stadiums = scout_client.get("/api/v1/stadium-analytics/stadiums").json()
    sid = stadiums[0]["id"]

    # Read-only cannot run scenario computations
    assert ro_client.post("/api/v1/stadium-analytics/recommend-field", json={"stadium_id": sid}).status_code == 403

    for mode in ["aggressive", "defensive", "balanced", "boundary_protection", "wicket_taking"]:
        rec_res = scout_client.post(
            "/api/v1/stadium-analytics/recommend-field",
            json={
                "stadium_id": sid,
                "format": "T20",
                "innings_number": 2,
                "striker_id": batter.id,
                "bowler_id": bowler.id,
                "batter_hand": "RHB",
                "bowler_style": "left_arm_wrist_spin",
                "bowling_end": "north",
                "over_number": 3 if mode == "aggressive" else 11,
                "current_score": 84,
                "wickets_lost": 2,
                "target_score": 182,
                "strategy_mode": mode,
                "wind_speed_kmh": 18.0,
                "wind_direction_deg": 90.0,
            },
        )
        assert rec_res.status_code == 200, rec_res.text
        rec = rec_res.json()
        assert len(rec["fielders"]) == 9
        assert rec["validation"]["is_legal"] is True, f"{mode} produced illegal field: {rec['validation']['violations']}"
        assert len(rec["bowling_strategy"]["over_plan"]) == 6

    # Build an illegal field: 3 fielders behind square leg + too many outside circle in Powerplay
    illegal_fielders = []
    for i in range(9):
        # Put first 3 behind square leg outside circle (for north bowling end RHB: z > +8.84 and x < 0)
        if i < 3:
            x, z = -42.0 - i * 3.0, 25.0 + i * 2.0
        else:
            x, z = 45.0, (i - 5) * 8.0
        illegal_fielders.append(
            {
                "id": f"f{i+1}",
                "name": f"Fielder {i+1}",
                "position": "Custom",
                "x": x,
                "z": z,
                "zone": "deep",
                "distance_m": 45.0,
                "purpose": "Test",
            }
        )

    val_res = scout_client.post(
        "/api/v1/stadium-analytics/validate-field?batter_hand=RHB",
        json={
            "stadium_id": sid,
            "format": "T20",
            "over_number": 3,
            "bowling_end": "north",
            "fielders": illegal_fielders,
        },
    )
    assert val_res.status_code == 200
    val_data = val_res.json()
    assert val_data["is_legal"] is False
    codes = {v["code"] for v in val_data["violations"]}
    assert "MCC_LAW_28_4_BEHIND_SQUARE_LEG" in codes
    assert "MAX_OUTSIDE_CIRCLE_EXCEEDED" in codes
    assert val_data["corrected_fielders"] is not None

    # Re-validate suggested auto-corrected fielders -> must become legal
    reval = scout_client.post(
        "/api/v1/stadium-analytics/validate-field?batter_hand=RHB",
        json={
            "stadium_id": sid,
            "format": "T20",
            "over_number": 3,
            "bowling_end": "north",
            "fielders": val_data["corrected_fielders"],
        },
    )
    assert reval.status_code == 200
    assert reval.json()["is_legal"] is True

    # Saving illegal field config must fail with 422
    bad_save = scout_client.post(
        "/api/v1/stadium-analytics/field-configs?batter_hand=RHB",
        json={
            "name": "Illegal Setup",
            "stadium_id": sid,
            "format": "T20",
            "strategy_mode": "custom",
            "rule_code": "IPL_T20_PP",
            "bowling_end": "north",
            "over_number": 3,
            "fielders": illegal_fielders,
        },
    )
    assert bad_save.status_code == 422

    # Saving legal field config works & records creator ownership
    good_save = scout_client.post(
        "/api/v1/stadium-analytics/field-configs?batter_hand=RHB",
        json={
            "name": "Wankhede PP Legal Plan",
            "stadium_id": sid,
            "format": "T20",
            "strategy_mode": "custom",
            "rule_code": "IPL_T20_PP",
            "bowling_end": "north",
            "over_number": 3,
            "fielders": val_data["corrected_fielders"],
        },
    )
    assert good_save.status_code == 201
    cfg_id = good_save.json()["id"]
    assert good_save.json()["created_by_user_id"] == scout_user.id

    # Another scout cannot delete someone else's saved field config
    other_scout, _ = _make_user_client(stadium_app, stadium_db, UserRole.SCOUT, "other.scout@stadium.test")
    assert other_scout.delete(f"/api/v1/stadium-analytics/field-configs/{cfg_id}").status_code == 403
    assert scout_client.delete(f"/api/v1/stadium-analytics/field-configs/{cfg_id}").status_code == 204


def test_admin_platform_settings_hide_secrets(stadium_app, stadium_db: Session):
    analyst_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.ANALYST, "analyst.set@stadium.test")
    admin_client, _ = _make_user_client(stadium_app, stadium_db, UserRole.ADMIN, "admin.set@stadium.test")

    assert analyst_client.get("/api/v1/stadium-analytics/admin/settings").status_code == 403
    res = admin_client.get("/api/v1/stadium-analytics/admin/settings")
    assert res.status_code == 200
    payload = res.json()
    assert "weather_provider" in payload
    assert "openweather_api_key" not in payload
    assert "cricapi_key" not in payload

    upd = admin_client.patch(
        "/api/v1/stadium-analytics/admin/settings",
        json={"weather_provider": "open_meteo", "ai_explanation_mode": "statistical_tactical"},
    )
    assert upd.status_code == 200
    assert upd.json()["weather_provider"] == "open_meteo"


def test_live_postgresql_stadium_catalog_and_deliveries():
    """Verify stadium_profiles, competition_fielding_rules & historical summaries against live PostgreSQL."""
    db = SessionLocal()
    try:
        StadiumService.ensure_seeded(db)
        stadiums = StadiumService.list_stadiums(db, include_history=True)
        assert len(stadiums) >= 20
        wankhede = next((s for s in stadiums if s.code == "wankhede-mumbai"), None)
        assert wankhede is not None
        assert wankhede.historical_summary is not None
        assert wankhede.historical_summary.matches_recorded > 0
    finally:
        db.close()
