"""
SuperScout Backend — Stadium Catalog, Historical Venue Aggregation & Admin Service
"""
from typing import Dict, List, Optional, Tuple
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.bowling import BowlingPerformance
from app.models.enums import PlayerRole
from app.models.innings import Innings
from app.models.match import Match
from app.models.player import Player
from app.models.stadium import (
    CompetitionFieldingRule,
    PlatformConfig,
    StadiumProfile,
)
from app.models.venue import Venue
from app.schemas.stadium import (
    PitchConditionResponse,
    PlatformConfigResponse,
    PlatformConfigUpdateRequest,
    StadiumHistoricalSummary,
    StadiumProfileCreate,
    StadiumProfileResponse,
    StadiumProfileUpdate,
)
from app.services.stadium.stadium_catalog import (
    DEFAULT_COMPETITION_RULES,
    STADIUM_SEED_CATALOG,
)


def _match_venue_ids_for_stadium(db: Session, stadium: StadiumProfile) -> List[int]:
    """Resolve all historical Venue IDs matching this stadium's canonical/alias names."""
    ids: List[int] = []
    if stadium.venue_id:
        ids.append(stadium.venue_id)

    aliases: List[str] = [stadium.name]
    for entry in STADIUM_SEED_CATALOG:
        if entry["code"] == stadium.code:
            aliases.extend(entry.get("venue_aliases") or [])
            break

    lowered = {a.strip().lower() for a in aliases if a}
    if lowered:
        rows = db.scalars(
            select(Venue).where(
                or_(
                    func.lower(Venue.name).in_(lowered),
                    func.lower(Venue.canonical_name).in_(lowered),
                )
            )
        ).all()
        for v in rows:
            if v.id not in ids:
                ids.append(v.id)
    return ids


class StadiumService:
    @staticmethod
    def ensure_seeded(db: Session) -> None:
        """Idempotently seed verified stadiums, competition fielding rules, and platform config."""
        changed = False

        # 1. Seed competition fielding rules if missing
        existing_rule_codes = set(db.scalars(select(CompetitionFieldingRule.code)).all())
        for rule in DEFAULT_COMPETITION_RULES:
            if rule["code"] not in existing_rule_codes:
                db.add(CompetitionFieldingRule(**rule))
                changed = True

        # 2. Seed default platform configuration
        if db.scalar(select(PlatformConfig).where(PlatformConfig.key == "default")) is None:
            db.add(PlatformConfig(key="default"))
            changed = True

        # 3. Seed stadium profiles and link canonical Venue records without overwriting existing edits
        existing_stadiums = {
            s.code: s for s in db.scalars(select(StadiumProfile)).all()
        }
        all_venues = list(db.scalars(select(Venue)).all())
        venue_by_lower: Dict[str, Venue] = {}
        for v in all_venues:
            venue_by_lower[v.name.strip().lower()] = v
            if v.canonical_name:
                venue_by_lower.setdefault(v.canonical_name.strip().lower(), v)

        used_venue_ids = {s.venue_id for s in existing_stadiums.values() if s.venue_id is not None}

        for entry in STADIUM_SEED_CATALOG:
            if entry["code"] in existing_stadiums:
                continue
            aliases = [entry["name"]] + list(entry.get("venue_aliases") or [])
            linked_venue: Optional[Venue] = None
            for alias in aliases:
                cand = venue_by_lower.get(alias.strip().lower())
                if cand and cand.id not in used_venue_ids:
                    linked_venue = cand
                    break

            if linked_venue:
                used_venue_ids.add(linked_venue.id)
                if linked_venue.latitude is None:
                    linked_venue.latitude = entry["latitude"]
                if linked_venue.longitude is None:
                    linked_venue.longitude = entry["longitude"]
                if linked_venue.timezone is None:
                    linked_venue.timezone = entry["timezone"]
                if linked_venue.country is None:
                    linked_venue.country = entry["country"]

            payload = {k: v for k, v in entry.items() if k != "venue_aliases"}
            payload["venue_id"] = linked_venue.id if linked_venue else None
            db.add(StadiumProfile(**payload))
            changed = True

        if changed:
            db.commit()

    @staticmethod
    def get_historical_summary(db: Session, stadium: StadiumProfile) -> StadiumHistoricalSummary:
        """Compute verified historical stadium averages directly from PostgreSQL matches & innings."""
        vids = _match_venue_ids_for_stadium(db, stadium)
        if not vids:
            return StadiumHistoricalSummary()

        match_rows = db.execute(
            select(Match.id, Match.toss_decision, Match.winner_team_id, Match.team_1_id, Match.team_2_id)
            .where(Match.venue_id.in_(vids))
        ).all()
        match_ids = [r[0] for r in match_rows]
        if not match_ids:
            return StadiumHistoricalSummary()

        innings_rows = db.execute(
            select(
                Innings.match_id,
                Innings.innings_number,
                Innings.total_runs,
                Innings.powerplay_runs,
                Innings.batting_team_id,
                Innings.is_super_over,
            )
            .where(Innings.match_id.in_(match_ids), Innings.is_super_over.is_(False))
        ).all()

        first_scores = [r[2] for r in innings_rows if r[1] == 1]
        second_scores = [r[2] for r in innings_rows if r[1] == 2]
        all_totals = [r[2] for r in innings_rows if r[2] > 0]
        pp_runs = [r[3] for r in innings_rows if r[3] is not None]

        second_bat_by_match = {r[0]: r[4] for r in innings_rows if r[1] == 2}
        decided_chases = 0
        chase_wins = 0
        for mid, _, winner_id, _, _ in match_rows:
            if winner_id and mid in second_bat_by_match:
                decided_chases += 1
                if winner_id == second_bat_by_match[mid]:
                    chase_wins += 1

        # Pace vs spin breakdown from BowlingPerformance + Player role/bowling_style
        bowl_rows = db.execute(
            select(
                BowlingPerformance.runs_conceded,
                BowlingPerformance.wickets,
                BowlingPerformance.balls_bowled,
                BowlingPerformance.overs,
                Player.role,
                Player.bowling_style,
            )
            .join(Player, Player.id == BowlingPerformance.player_id)
            .where(BowlingPerformance.match_id.in_(match_ids))
        ).all()

        pace_runs = pace_balls = pace_wkts = 0
        spin_runs = spin_balls = spin_wkts = 0
        for runs_c, wkts, balls_b, overs, role, style in bowl_rows:
            b = balls_b if balls_b is not None else (int(overs) * 6 + round((overs - int(overs)) * 10))
            role_s = (role.value if hasattr(role, "value") else str(role or "")).lower()
            style_s = (style or "").lower()
            is_spin = (
                "spin" in style_s
                or "orthodox" in style_s
                or "chinaman" in style_s
                or role_s == PlayerRole.SPINNER.value
            )
            is_pace = (
                "fast" in style_s
                or "medium" in style_s
                or "seam" in style_s
                or role_s in (PlayerRole.FAST_BOWLER.value, PlayerRole.MEDIUM_FAST_BOWLER.value)
            )
            if is_spin:
                spin_runs += runs_c
                spin_balls += b
                spin_wkts += wkts
            elif is_pace:
                pace_runs += runs_c
                pace_balls += b
                pace_wkts += wkts

        total_classified_wkts = pace_wkts + spin_wkts
        return StadiumHistoricalSummary(
            matches_recorded=len(match_ids),
            avg_first_innings_score=round(sum(first_scores) / len(first_scores), 1) if first_scores else None,
            avg_second_innings_score=round(sum(second_scores) / len(second_scores), 1) if second_scores else None,
            chase_win_pct=round((chase_wins / decided_chases) * 100.0, 1) if decided_chases else None,
            highest_team_total=max(all_totals) if all_totals else None,
            lowest_team_total=min(all_totals) if all_totals else None,
            powerplay_avg_runs=round(sum(pp_runs) / len(pp_runs), 1) if pp_runs else None,
            pace_economy=round(pace_runs / (pace_balls / 6.0), 2) if pace_balls > 0 else None,
            spin_economy=round(spin_runs / (spin_balls / 6.0), 2) if spin_balls > 0 else None,
            pace_wicket_share_pct=round((pace_wkts / total_classified_wkts) * 100.0, 1)
            if total_classified_wkts > 0
            else None,
            spin_wicket_share_pct=round((spin_wkts / total_classified_wkts) * 100.0, 1)
            if total_classified_wkts > 0
            else None,
        )

    @staticmethod
    def list_stadiums(
        db: Session,
        *,
        search: Optional[str] = None,
        country: Optional[str] = None,
        include_inactive: bool = False,
        include_history: bool = False,
    ) -> List[StadiumProfileResponse]:
        StadiumService.ensure_seeded(db)
        stmt = select(StadiumProfile)
        if not include_inactive:
            stmt = stmt.where(StadiumProfile.is_active.is_(True))
        if search:
            pat = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    StadiumProfile.name.ilike(pat),
                    StadiumProfile.city.ilike(pat),
                    StadiumProfile.country.ilike(pat),
                )
            )
        if country:
            stmt = stmt.where(StadiumProfile.country.ilike(f"%{country.strip()}%"))

        rows = list(db.scalars(stmt.order_by(StadiumProfile.name.asc())).all())
        out: List[StadiumProfileResponse] = []
        for s in rows:
            item = StadiumProfileResponse.model_validate(s)
            if include_history:
                item.historical_summary = StadiumService.get_historical_summary(db, s)
            out.append(item)
        return out

    @staticmethod
    def get_stadium(db: Session, stadium_id: int) -> Optional[StadiumProfile]:
        StadiumService.ensure_seeded(db)
        return db.scalar(select(StadiumProfile).where(StadiumProfile.id == stadium_id))

    @staticmethod
    def create_stadium(db: Session, payload: StadiumProfileCreate) -> StadiumProfile:
        StadiumService.ensure_seeded(db)
        obj = StadiumProfile(**payload.model_dump())
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    @staticmethod
    def update_stadium(
        db: Session, stadium: StadiumProfile, payload: StadiumProfileUpdate
    ) -> StadiumProfile:
        for k, v in payload.model_dump(exclude_unset=True).items():
            setattr(stadium, k, v)
        db.commit()
        db.refresh(stadium)
        return stadium

    @staticmethod
    def get_platform_config(db: Session) -> PlatformConfig:
        StadiumService.ensure_seeded(db)
        cfg = db.scalar(select(PlatformConfig).where(PlatformConfig.key == "default"))
        if cfg is None:
            cfg = PlatformConfig(key="default")
            db.add(cfg)
            db.commit()
            db.refresh(cfg)
        return cfg

    @staticmethod
    def update_platform_config(
        db: Session, payload: PlatformConfigUpdateRequest, user_id: int
    ) -> PlatformConfig:
        cfg = StadiumService.get_platform_config(db)
        for k, v in payload.model_dump(exclude_unset=True).items():
            setattr(cfg, k, v)
        cfg.updated_by_user_id = user_id
        db.commit()
        db.refresh(cfg)
        return cfg

