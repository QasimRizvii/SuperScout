"""
SuperScout Backend — Phase 1 Historical Cricket Data Foundation Tests

Covers:
- Cricsheet archive & people.csv parsing
- Team / Franchise / Venue canonical normalization
- Repeat import idempotency & duplicate match/player prevention
- Data quality validation without silent record mutation
- Database uniqueness constraints
- Historical APIs pagination, sorting, filtering, scorecards, and Data Centre endpoints
"""
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.auth import User
from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.enums import MatchType, PlayerRole, UserRole
from app.models.foundation import (
    Competition,
    DataImportRun,
    DataSource,
    Delivery,
    FieldingPerformance,
    Franchise,
    PlayerRoleHistory,
    Season,
    SquadMembership,
)
from app.models.innings import Innings
from app.models.match import Match
from app.models.player import Player
from app.models.team import Team
from app.models.venue import Venue
from app.services.data_quality.consistency import ConsistencyChecker
from app.services.data_quality.duplicate_detector import DuplicateDetector
from app.services.ingestion.cricsheet_ingestor import CricsheetIPLIngestor, balls_to_cricket_overs
from app.services.ingestion.cricsheet_normalizer import (
    classify_phase,
    normalize_franchise_and_team,
    normalize_venue,
)


@pytest.fixture()
def phase1_db():
    """Isolated per-test SQLite database so commit()/rollback() tests never leak across suite."""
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
def phase1_client(phase1_db: Session):
    """FastAPI TestClient backed by the isolated Phase 1 database with authenticated Admin JWT."""
    app = create_app()

    def _override_get_db():
        try:
            yield phase1_db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    admin_user = User(
        full_name="Phase1 Test Admin",
        email="phase1.admin@superscout.local",
        password_hash=hash_password("Phase1Admin!2026"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    phase1_db.add(admin_user)
    phase1_db.commit()
    phase1_db.refresh(admin_user)
    token = create_access_token(
        user_id=admin_user.id,
        role=UserRole.ADMIN.value,
        token_version=admin_user.token_version,
    )
    with TestClient(
        app,
        raise_server_exceptions=False,
        headers={"Authorization": f"Bearer {token}"},
    ) as tc:
        yield tc


def _build_synthetic_cricsheet_fixture(tmp_path: Path):
    """Create a minimal authorized-format Cricsheet zip + people.csv fixture."""
    people_csv = tmp_path / "people.csv"
    people_csv.write_text(
        "identifier,name,unique_name,key_bcci,key_cricinfo\n"
        "p_kohli,V Kohli,Virat Kohli,101,253802\n"
        "p_bumrah,JJ Bumrah,Jasprit Bumrah,102,625383\n"
        "p_rohit,RG Sharma,Rohit Sharma,103,34102\n"
        "p_siraj,Mohammed Siraj,Mohammed Siraj,104,940973\n",
        encoding="utf-8",
    )

    match_json = {
        "meta": {"data_version": "1.1.0"},
        "info": {
            "balls_per_over": 6,
            "city": "Bengaluru",
            "dates": ["2024-04-11"],
            "event": {"name": "Indian Premier League", "match_number": 25},
            "match_type": "T20",
            "outcome": {"winner": "Mumbai Indians", "by": {"wickets": 7}},
            "overs": 20,
            "player_of_match": ["JJ Bumrah"],
            "players": {
                "Royal Challengers Bengaluru": ["V Kohli", "Mohammed Siraj"],
                "Mumbai Indians": ["RG Sharma", "JJ Bumrah"],
            },
            "registry": {
                "people": {
                    "V Kohli": "p_kohli",
                    "Mohammed Siraj": "p_siraj",
                    "RG Sharma": "p_rohit",
                    "JJ Bumrah": "p_bumrah",
                }
            },
            "season": "2024",
            "teams": ["Royal Challengers Bengaluru", "Mumbai Indians"],
            "toss": {"decision": "field", "winner": "Mumbai Indians"},
            "venue": "M Chinnaswamy Stadium, Bengaluru",
        },
        "innings": [
            {
                "team": "Royal Challengers Bengaluru",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            {
                                "batter": "V Kohli",
                                "bowler": "JJ Bumrah",
                                "non_striker": "Mohammed Siraj",
                                "runs": {"batter": 4, "extras": 0, "total": 4},
                            },
                            {
                                "batter": "V Kohli",
                                "bowler": "JJ Bumrah",
                                "non_striker": "Mohammed Siraj",
                                "runs": {"batter": 0, "extras": 0, "total": 0},
                                "wickets": [
                                    {
                                        "kind": "caught",
                                        "player_out": "V Kohli",
                                        "fielders": [{"name": "RG Sharma"}],
                                    }
                                ],
                            },
                        ],
                    }
                ],
            },
            {
                "team": "Mumbai Indians",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            {
                                "batter": "RG Sharma",
                                "bowler": "Mohammed Siraj",
                                "non_striker": "JJ Bumrah",
                                "runs": {"batter": 6, "extras": 0, "total": 6},
                            }
                        ],
                    }
                ],
            },
        ],
    }

    zip_path = tmp_path / "mini_ipl.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("999001.json", json.dumps(match_json))
    return zip_path, people_csv


def test_cricsheet_normalizer_helpers():
    clean, franchise, abbr = normalize_franchise_and_team("Royal Challengers Bangalore")
    assert clean == "Royal Challengers Bangalore"
    assert franchise == "Royal Challengers Bengaluru"
    assert abbr == "RCB"

    _, fr_dd, _ = normalize_franchise_and_team("Delhi Daredevils")
    assert fr_dd == "Delhi Capitals"

    v_canon, v_city, v_country = normalize_venue("M Chinnaswamy Stadium, Bengaluru", None)
    assert v_canon == "M. Chinnaswamy Stadium"
    assert v_city == "Bengaluru"
    assert v_country == "India"

    assert classify_phase(0) == "powerplay"
    assert classify_phase(5) == "powerplay"
    assert classify_phase(6) == "middle"
    assert classify_phase(14) == "middle"
    assert classify_phase(15) == "death"
    assert balls_to_cricket_overs(20) == 3.2


def test_cricsheet_ingestor_and_idempotency(phase1_db: Session, tmp_path: Path):
    zip_path, people_csv = _build_synthetic_cricsheet_fixture(tmp_path)

    # Dry run first must rollback cleanly
    dry_ingestor = CricsheetIPLIngestor(phase1_db, triggered_by="pytest_dry")
    dry_run = dry_ingestor.ingest_archive(zip_path, people_csv_path=people_csv, dry_run=True)
    assert dry_run.status == "dry_run"
    assert dry_run.matches_inserted == 1
    assert phase1_db.scalar(select(func.count(Match.id))) == 0

    # Real commit pass
    ingestor = CricsheetIPLIngestor(phase1_db, triggered_by="pytest")
    run1 = ingestor.ingest_archive(zip_path, people_csv_path=people_csv, dry_run=False)
    assert run1.status == "completed"
    assert run1.matches_processed == 1
    assert run1.matches_inserted == 1
    assert run1.matches_skipped == 0
    assert run1.deliveries_inserted == 3
    assert run1.records_failed == 0

    assert phase1_db.scalar(select(func.count(Match.id))) == 1
    assert phase1_db.scalar(select(func.count(Player.id))) == 4
    assert phase1_db.scalar(select(func.count(Innings.id))) == 2
    assert phase1_db.scalar(select(func.count(Delivery.id))) == 3
    assert phase1_db.scalar(select(func.count(FieldingPerformance.id))) == 1
    assert phase1_db.scalar(select(func.count(SquadMembership.id))) == 4
    assert phase1_db.scalar(select(func.count(PlayerRoleHistory.id))) == 4

    kohli = phase1_db.scalar(select(Player).where(Player.cricsheet_id == "p_kohli"))
    assert kohli is not None
    assert kohli.name == "Virat Kohli"
    assert kohli.key_cricinfo == "253802"

    # Second run must skip duplicate match & add zero duplicates
    run2 = CricsheetIPLIngestor(phase1_db, triggered_by="pytest_repeat").ingest_archive(
        zip_path, people_csv_path=people_csv, dry_run=False
    )
    assert run2.status == "completed"
    assert run2.matches_inserted == 0
    assert run2.matches_skipped == 1
    assert run2.deliveries_inserted == 0
    assert phase1_db.scalar(select(func.count(Match.id))) == 1
    assert phase1_db.scalar(select(func.count(Delivery.id))) == 3


def test_database_uniqueness_constraints(phase1_db: Session):
    p1 = Player(name="Test Player", cricsheet_id="dup_csid_1", role=PlayerRole.BATTER)
    phase1_db.add(p1)
    phase1_db.commit()

    p2 = Player(name="Duplicate Player", cricsheet_id="dup_csid_1", role=PlayerRole.BATTER)
    phase1_db.add(p2)
    with pytest.raises(IntegrityError):
        phase1_db.commit()
    phase1_db.rollback()


def test_data_quality_flags_without_mutating_records(phase1_db: Session):
    t1 = Team(name="Mumbai Indians", abbreviation="MI", team_type="franchise", country="India")
    t2 = Team(name="Chennai Super Kings", abbreviation="CSK", team_type="franchise", country="India")
    v = Venue(name="Unknown Ground", city=None, country="India")
    phase1_db.add_all([t1, t2, v])
    phase1_db.flush()

    m = Match(
        season="2024",
        match_date=date(2005, 1, 1),  # Pre-IPL outlier date
        match_type=MatchType.T20,
        competition="IPL",
        venue_id=v.id,
        team_1_id=t1.id,
        team_2_id=t2.id,
        toss_winner_id=t1.id,
        winner_team_id=t1.id,
    )
    phase1_db.add(m)
    phase1_db.flush()

    inn = Innings(
        match_id=m.id,
        innings_number=1,
        batting_team_id=t1.id,
        bowling_team_id=t2.id,
        total_runs=150,
        wickets=2,
        overs=20.2,  # Exceeds 20 over limit
        extras=5,
    )
    p = Player(name="Sample Batter", role=PlayerRole.BATTER)
    phase1_db.add_all([inn, p])
    phase1_db.flush()

    bp = BowlingPerformance(
        player_id=p.id,
        match_id=m.id,
        innings_id=inn.id,
        team_id=t2.id,
        overs=3.7,  # Invalid overs notation (.7)
        runs_conceded=25,
        wickets=1,
    )
    phase1_db.add(bp)
    phase1_db.commit()

    checker = ConsistencyChecker(phase1_db)
    issues = checker.check_all_consistency()
    codes = {i.rule_broken for i in issues}
    assert "INVALID_MATCH_DATE_RANGE" in codes
    assert "EXCESS_INNINGS_OVERS" in codes
    assert "INVALID_OVERS_NOTATION" in codes
    assert "MISSING_VENUE_CITY" in codes

    # Verify questionable records were NOT silently mutated
    phase1_db.refresh(m)
    phase1_db.refresh(inn)
    phase1_db.refresh(bp)
    assert m.match_date == date(2005, 1, 1)
    assert inn.overs == 20.2
    assert bp.overs == 3.7


def test_historical_and_data_centre_apis(phase1_client: TestClient, phase1_db: Session, tmp_path: Path):
    zip_path, people_csv = _build_synthetic_cricsheet_fixture(tmp_path)
    CricsheetIPLIngestor(phase1_db, triggered_by="pytest_api").ingest_archive(
        zip_path, people_csv_path=people_csv, dry_run=False
    )

    # Competitions & seasons
    comp_resp = phase1_client.get("/api/v1/competitions")
    assert comp_resp.status_code == 200
    assert comp_resp.json()["total"] == 1
    assert comp_resp.json()["items"][0]["code"] == "IPL"

    seasons_resp = phase1_client.get("/api/v1/seasons?sort_dir=desc")
    assert seasons_resp.status_code == 200
    assert seasons_resp.json()["items"][0]["name"] == "2024"
    assert seasons_resp.json()["items"][0]["deliveries_count"] == 3

    # Franchises sorting & detail
    fr_resp = phase1_client.get("/api/v1/franchises?sort_by=wins&sort_dir=desc")
    assert fr_resp.status_code == 200
    assert fr_resp.json()["total"] >= 2
    mi_fr = next(f for f in fr_resp.json()["items"] if f["short_name"] == "MI")
    assert mi_fr["total_wins"] == 1

    fr_detail = phase1_client.get(f"/api/v1/franchises/{mi_fr['id']}")
    assert fr_detail.status_code == 200
    assert "2024" in fr_detail.json()["seasons_active"]

    # Players directory sorting & history
    players_resp = phase1_client.get("/api/v1/players?sort_by=name&sort_dir=asc&page_size=10")
    assert players_resp.status_code == 200
    assert players_resp.json()["total"] == 4
    kohli_id = next(p["id"] for p in players_resp.json()["items"] if p["name"] == "Virat Kohli")

    ph_resp = phase1_client.get(f"/api/v1/players/{kohli_id}/history")
    assert ph_resp.status_code == 200
    ph_data = ph_resp.json()
    assert ph_data["career_runs"] == 4
    assert ph_data["seasons"][0]["season"] == "2024"

    # Match scorecard
    match_id = phase1_db.scalar(select(Match.id))
    sc_resp = phase1_client.get(f"/api/v1/matches/{match_id}/scorecard")
    assert sc_resp.status_code == 200
    assert len(sc_resp.json()["innings"]) == 2

    # Team history & squad membership
    mi_team_id = phase1_db.scalar(select(Team.id).where(Team.name == "Mumbai Indians"))
    th_resp = phase1_client.get(f"/api/v1/teams/{mi_team_id}/history")
    assert th_resp.status_code == 200
    assert th_resp.json()["total_wins"] == 1

    sq_resp = phase1_client.get(f"/api/v1/teams/{mi_team_id}/squad?season=2024")
    assert sq_resp.status_code == 200
    assert sq_resp.json()["total"] == 2

    # Data Centre overview, sources, coverage, imports, validation-summary
    ov_resp = phase1_client.get("/api/v1/data-centre/overview")
    assert ov_resp.status_code == 200
    assert ov_resp.json()["counts"]["matches"] == 1
    assert ov_resp.json()["counts"]["deliveries"] == 3

    src_resp = phase1_client.get("/api/v1/data-centre/sources")
    assert src_resp.status_code == 200
    assert "ODC-By v1.0" in src_resp.json()[0]["license_name"]

    cov_resp = phase1_client.get("/api/v1/data-centre/coverage")
    assert cov_resp.status_code == 200
    assert cov_resp.json()[0]["season"] == "2024"

    imp_resp = phase1_client.get("/api/v1/data-centre/imports")
    assert imp_resp.status_code == 200
    assert imp_resp.json()["total"] == 1

    val_resp = phase1_client.get("/api/v1/data-centre/validation-summary")
    assert val_resp.status_code == 200
    assert val_resp.json()["integrity_issues_count"] == 0

    # Admin gate rejection when unconfirmed (now 400 after RBAC passes) and 401/403 when unauthenticated
    gate_resp = phase1_client.post(
        "/api/v1/data-centre/imports/cricsheet",
        json={"confirm_admin_action": False, "dry_run": True},
    )
    assert gate_resp.status_code == 400

    unauth_resp = phase1_client.post(
        "/api/v1/data-centre/imports/cricsheet",
        json={"confirm_admin_action": True, "dry_run": True},
        headers={"Authorization": ""},
    )
    assert unauth_resp.status_code == 401

    # DuplicateDetector on match dates works properly
    dups = DuplicateDetector(phase1_db).find_duplicate_matches()
    assert dups.duplicate_pairs_found == 0
