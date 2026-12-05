"""
SuperScout Backend — Phase 1 Historical Cricket Data Query Service

Provides read-only, SQL-backed historical analytics across competitions, seasons,
franchises, teams, squads, player career/season logs, and full match scorecards.
"""
from collections import defaultdict
from typing import Dict, List, Optional, Tuple
from sqlalchemy import select, func, or_, desc, asc
from sqlalchemy.orm import Session

from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.foundation import (
    Competition,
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
from app.schemas.historical import (
    CompetitionResponse,
    FranchiseDetailResponse,
    FranchiseResponse,
    FranchiseTeamItem,
    MatchScorecardResponse,
    PlayerHistoryResponse,
    PlayerSeasonStatItem,
    ScorecardBatterItem,
    ScorecardBowlerItem,
    ScorecardInningsItem,
    SeasonResponse,
    SquadMemberItem,
    TeamHistoryResponse,
    TeamSeasonRecord,
)


class HistoricalService:
    @staticmethod
    def list_competitions(
        db: Session, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Tuple[List[CompetitionResponse], int]:
        stmt = select(Competition)
        if search:
            stmt = stmt.where(
                or_(Competition.name.ilike(f"%{search}%"), Competition.short_name.ilike(f"%{search}%"))
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(db.scalars(stmt.order_by(Competition.name.asc()).offset((page - 1) * page_size).limit(page_size)).all())

        season_counts = dict(
            db.execute(select(Season.competition_id, func.count(Season.id)).group_by(Season.competition_id)).all()
        )
        match_counts = dict(
            db.execute(select(Match.competition_id, func.count(Match.id)).where(Match.competition_id.is_not(None)).group_by(Match.competition_id)).all()
        )
        items = [
            CompetitionResponse(
                id=c.id,
                code=c.code,
                name=c.name,
                short_name=c.short_name,
                match_type=c.match_type,
                country=c.country,
                organizer=c.organizer,
                seasons_count=int(season_counts.get(c.id, 0)),
                matches_count=int(match_counts.get(c.id, 0)),
            )
            for c in rows
        ]
        return items, int(total)

    @staticmethod
    def list_seasons(
        db: Session,
        page: int = 1,
        page_size: int = 25,
        competition_id: Optional[int] = None,
        sort_dir: str = "desc",
    ) -> Tuple[List[SeasonResponse], int]:
        stmt = select(Season)
        if competition_id is not None:
            stmt = stmt.where(Season.competition_id == competition_id)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        order_col = desc(Season.name) if sort_dir.lower() == "desc" else asc(Season.name)
        rows = list(db.scalars(stmt.order_by(order_col).offset((page - 1) * page_size).limit(page_size)).all())

        comp_names = dict(db.execute(select(Competition.id, Competition.short_name)).all())
        inn_counts = dict(
            db.execute(
                select(Match.season_id, func.count(Innings.id))
                .join(Innings, Innings.match_id == Match.id)
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )
        deliv_counts = dict(
            db.execute(
                select(Match.season_id, func.count(Delivery.id))
                .join(Delivery, Delivery.match_id == Match.id)
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )
        match_counts = dict(
            db.execute(
                select(Match.season_id, func.count(Match.id))
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )

        items = [
            SeasonResponse(
                id=s.id,
                competition_id=s.competition_id,
                competition_name=comp_names.get(s.competition_id),
                name=s.name,
                start_date=s.start_date,
                end_date=s.end_date,
                match_count=int(match_counts.get(s.id, s.match_count or 0)),
                innings_count=int(inn_counts.get(s.id, 0)),
                deliveries_count=int(deliv_counts.get(s.id, 0)),
            )
            for s in rows
        ]
        return items, int(total)

    @staticmethod
    def list_franchises(
        db: Session,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
        sort_by: str = "name",
        sort_dir: str = "asc",
    ) -> Tuple[List[FranchiseResponse], int]:
        stmt = select(Franchise)
        if search:
            stmt = stmt.where(
                or_(Franchise.canonical_name.ilike(f"%{search}%"), Franchise.short_name.ilike(f"%{search}%"))
            )
        if is_active is not None:
            stmt = stmt.where(Franchise.is_active == is_active)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        all_franchises = list(db.scalars(stmt).all())

        teams = list(db.scalars(select(Team).where(Team.franchise_id.is_not(None))).all())
        teams_by_fr: Dict[int, List[int]] = defaultdict(list)
        for t in teams:
            if t.franchise_id is not None:
                teams_by_fr[t.franchise_id].append(t.id)

        # Count matches & wins per team cleanly
        t1_counts = dict(db.execute(select(Match.team_1_id, func.count(Match.id)).group_by(Match.team_1_id)).all())
        t2_counts = dict(db.execute(select(Match.team_2_id, func.count(Match.id)).group_by(Match.team_2_id)).all())
        win_counts = dict(
            db.execute(
                select(Match.winner_team_id, func.count(Match.id))
                .where(Match.winner_team_id.is_not(None))
                .group_by(Match.winner_team_id)
            ).all()
        )

        items: List[FranchiseResponse] = []
        for f in all_franchises:
            tids = teams_by_fr.get(f.id, [])
            m_total = sum(int(t1_counts.get(tid, 0)) + int(t2_counts.get(tid, 0)) for tid in tids)
            w_total = sum(int(win_counts.get(tid, 0)) for tid in tids)
            items.append(
                FranchiseResponse(
                    id=f.id,
                    canonical_name=f.canonical_name,
                    short_name=f.short_name,
                    city=f.city,
                    country=f.country,
                    founded_year=f.founded_year,
                    is_active=f.is_active,
                    teams_count=len(tids),
                    total_matches=m_total,
                    total_wins=w_total,
                )
            )

        reverse = sort_dir.lower() == "desc"
        if sort_by == "matches":
            items.sort(key=lambda x: (x.total_matches, x.canonical_name), reverse=reverse)
        elif sort_by == "wins":
            items.sort(key=lambda x: (x.total_wins, x.canonical_name), reverse=reverse)
        else:
            items.sort(key=lambda x: x.canonical_name, reverse=reverse)

        start = (page - 1) * page_size
        return items[start : start + page_size], int(total)

    @staticmethod
    def get_franchise_detail(db: Session, franchise_id: int) -> Optional[FranchiseDetailResponse]:
        f = db.scalar(select(Franchise).where(Franchise.id == franchise_id))
        if not f:
            return None
        teams = list(db.scalars(select(Team).where(Team.franchise_id == franchise_id).order_by(Team.name.asc())).all())
        tids = [t.id for t in teams]

        team_items: List[FranchiseTeamItem] = []
        total_matches = 0
        total_wins = 0
        seasons_active: set = set()

        for t in teams:
            t_matches = db.scalars(
                select(Match).where(or_(Match.team_1_id == t.id, Match.team_2_id == t.id))
            ).all()
            wins = sum(1 for m in t_matches if m.winner_team_id == t.id)
            total_matches += len(t_matches)
            total_wins += wins
            for m in t_matches:
                seasons_active.add(m.season)
            team_items.append(
                FranchiseTeamItem(
                    id=t.id,
                    name=t.name,
                    abbreviation=t.abbreviation,
                    is_active=t.is_active,
                    matches_played=len(t_matches),
                )
            )

        return FranchiseDetailResponse(
            id=f.id,
            canonical_name=f.canonical_name,
            short_name=f.short_name,
            city=f.city,
            country=f.country,
            founded_year=f.founded_year,
            is_active=f.is_active,
            teams_count=len(tids),
            total_matches=total_matches,
            total_wins=total_wins,
            teams=team_items,
            seasons_active=sorted(seasons_active),
        )

    @staticmethod
    def get_team_history(db: Session, team_id: int) -> Optional[TeamHistoryResponse]:
        team = db.scalar(select(Team).where(Team.id == team_id))
        if not team:
            return None
        fr_name = None
        if team.franchise_id:
            fr_name = db.scalar(select(Franchise.canonical_name).where(Franchise.id == team.franchise_id))

        matches = list(
            db.scalars(
                select(Match)
                .where(or_(Match.team_1_id == team_id, Match.team_2_id == team_id))
                .order_by(Match.season.asc(), Match.match_date.asc())
            ).all()
        )
        by_season: Dict[str, Dict[str, int]] = defaultdict(lambda: {"matches": 0, "wins": 0, "losses": 0, "nr": 0})
        for m in matches:
            bucket = by_season[m.season]
            bucket["matches"] += 1
            if m.winner_team_id == team_id:
                bucket["wins"] += 1
            elif m.winner_team_id is not None:
                bucket["losses"] += 1
            else:
                bucket["nr"] += 1

        season_records = [
            TeamSeasonRecord(
                season=sec,
                matches=vals["matches"],
                wins=vals["wins"],
                losses=vals["losses"],
                ties_or_nr=vals["nr"],
                win_pct=round((vals["wins"] / vals["matches"]) * 100.0, 2) if vals["matches"] else 0.0,
            )
            for sec, vals in sorted(by_season.items())
        ]
        total_m = len(matches)
        total_w = sum(s.wins for s in season_records)
        return TeamHistoryResponse(
            team_id=team.id,
            name=team.name,
            short_name=team.short_name,
            abbreviation=team.abbreviation,
            franchise_id=team.franchise_id,
            franchise_name=fr_name,
            is_active=team.is_active,
            total_matches=total_m,
            total_wins=total_w,
            win_pct=round((total_w / total_m) * 100.0, 2) if total_m else 0.0,
            seasons=season_records,
        )

    @staticmethod
    def list_squad_memberships(
        db: Session,
        page: int = 1,
        page_size: int = 25,
        team_id: Optional[int] = None,
        franchise_id: Optional[int] = None,
        season: Optional[str] = None,
        player_id: Optional[int] = None,
    ) -> Tuple[List[SquadMemberItem], int]:
        stmt = (
            select(
                SquadMembership,
                Player.name,
                Player.cricsheet_id,
                Season.name,
                Team.name,
                Franchise.canonical_name,
            )
            .join(Player, Player.id == SquadMembership.player_id)
            .join(Season, Season.id == SquadMembership.season_id)
            .join(Team, Team.id == SquadMembership.team_id)
            .outerjoin(Franchise, Franchise.id == SquadMembership.franchise_id)
        )
        if team_id is not None:
            stmt = stmt.where(SquadMembership.team_id == team_id)
        if franchise_id is not None:
            stmt = stmt.where(SquadMembership.franchise_id == franchise_id)
        if season:
            stmt = stmt.where(Season.name == season)
        if player_id is not None:
            stmt = stmt.where(SquadMembership.player_id == player_id)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.execute(
            stmt.order_by(desc(Season.name), desc(SquadMembership.matches_played), asc(Player.name))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        items = [
            SquadMemberItem(
                player_id=sm.player_id,
                player_name=p_name,
                cricsheet_id=p_csid,
                season=s_name,
                team_id=sm.team_id,
                team_name=t_name,
                franchise_name=f_name,
                role_in_season=sm.role_in_season.value if hasattr(sm.role_in_season, "value") else sm.role_in_season,
                matches_played=sm.matches_played,
                membership_source=sm.membership_source,
            )
            for sm, p_name, p_csid, s_name, t_name, f_name in rows
        ]
        return items, int(total)

    @staticmethod
    def get_player_history(db: Session, player_id: int) -> Optional[PlayerHistoryResponse]:
        player = db.scalar(select(Player).where(Player.id == player_id))
        if not player:
            return None

        bat_rows = db.execute(
            select(BattingPerformance, Match.season, Match.id, Team.name)
            .join(Match, Match.id == BattingPerformance.match_id)
            .outerjoin(Team, Team.id == BattingPerformance.team_id)
            .where(BattingPerformance.player_id == player_id)
        ).all()
        bowl_rows = db.execute(
            select(BowlingPerformance, Match.season, Match.id, Team.name)
            .join(Match, Match.id == BowlingPerformance.match_id)
            .outerjoin(Team, Team.id == BowlingPerformance.team_id)
            .where(BowlingPerformance.player_id == player_id)
        ).all()
        field_rows = db.execute(
            select(FieldingPerformance, Match.season, Match.id, Team.name)
            .join(Match, Match.id == FieldingPerformance.match_id)
            .outerjoin(Team, Team.id == FieldingPerformance.team_id)
            .where(FieldingPerformance.player_id == player_id)
        ).all()
        role_rows = db.execute(
            select(Season.name, PlayerRoleHistory.role)
            .join(Season, Season.id == PlayerRoleHistory.season_id)
            .where(PlayerRoleHistory.player_id == player_id)
        ).all()
        role_by_season = {
            s_name: (r.value if hasattr(r, "value") else str(r))
            for s_name, r in role_rows
            if r is not None
        }

        season_agg: Dict[str, Dict] = defaultdict(
            lambda: {
                "teams": set(),
                "matches": set(),
                "bat_inns": 0,
                "runs": 0,
                "balls": 0,
                "hs": 0,
                "fours": 0,
                "sixes": 0,
                "bowl_inns": 0,
                "bowl_balls": 0,
                "wickets": 0,
                "conc": 0,
                "catches": 0,
                "stumpings": 0,
                "run_outs": 0,
            }
        )
        teams_all: set = set()
        matches_all: set = set()

        for b, sec, mid, tname in bat_rows:
            s = season_agg[sec]
            s["matches"].add(mid)
            matches_all.add(mid)
            if tname:
                s["teams"].add(tname)
                teams_all.add(tname)
            s["bat_inns"] += 1
            s["runs"] += b.runs
            s["balls"] += b.balls_faced
            s["hs"] = max(s["hs"], b.runs)
            s["fours"] += b.fours
            s["sixes"] += b.sixes

        for bw, sec, mid, tname in bowl_rows:
            s = season_agg[sec]
            s["matches"].add(mid)
            matches_all.add(mid)
            if tname:
                s["teams"].add(tname)
                teams_all.add(tname)
            s["bowl_inns"] += 1
            balls_b = bw.balls_bowled if bw.balls_bowled is not None else (int(bw.overs) * 6 + round((bw.overs - int(bw.overs)) * 10))
            s["bowl_balls"] += balls_b
            s["wickets"] += bw.wickets
            s["conc"] += bw.runs_conceded

        for fp, sec, mid, tname in field_rows:
            s = season_agg[sec]
            s["matches"].add(mid)
            matches_all.add(mid)
            if tname:
                s["teams"].add(tname)
                teams_all.add(tname)
            s["catches"] += fp.catches
            s["stumpings"] += fp.stumpings
            s["run_outs"] += fp.run_outs_direct + fp.run_outs_assisted

        seasons_list: List[PlayerSeasonStatItem] = []
        tot_runs = tot_balls = tot_wkts = tot_conc = tot_bowl_balls = tot_catches = tot_stumpings = 0

        for sec in sorted(season_agg.keys()):
            d = season_agg[sec]
            overs_val = round((d["bowl_balls"] // 6) + (d["bowl_balls"] % 6) / 10.0, 1)
            sr = round((d["runs"] / d["balls"]) * 100.0, 2) if d["balls"] > 0 else 0.0
            econ = round((d["conc"] / (d["bowl_balls"] / 6.0)), 2) if d["bowl_balls"] > 0 else 0.0
            seasons_list.append(
                PlayerSeasonStatItem(
                    season=sec,
                    team_names=sorted(d["teams"]),
                    role_observed=role_by_season.get(sec),
                    matches=len(d["matches"]),
                    batting_innings=d["bat_inns"],
                    runs=d["runs"],
                    balls_faced=d["balls"],
                    highest_score=d["hs"],
                    fours=d["fours"],
                    sixes=d["sixes"],
                    strike_rate=sr,
                    bowling_innings=d["bowl_inns"],
                    overs_bowled=overs_val,
                    wickets=d["wickets"],
                    runs_conceded=d["conc"],
                    economy=econ,
                    catches=d["catches"],
                    stumpings=d["stumpings"],
                    run_outs=d["run_outs"],
                )
            )
            tot_runs += d["runs"]
            tot_balls += d["balls"]
            tot_wkts += d["wickets"]
            tot_conc += d["conc"]
            tot_bowl_balls += d["bowl_balls"]
            tot_catches += d["catches"]
            tot_stumpings += d["stumpings"]

        return PlayerHistoryResponse(
            player_id=player.id,
            name=player.name,
            cricsheet_id=player.cricsheet_id,
            role=player.role.value if hasattr(player.role, "value") else str(player.role),
            is_wicketkeeper=player.is_wicketkeeper,
            nationality=player.nationality,
            career_matches=len(matches_all),
            career_runs=tot_runs,
            career_balls_faced=tot_balls,
            career_strike_rate=round((tot_runs / tot_balls) * 100.0, 2) if tot_balls > 0 else 0.0,
            career_wickets=tot_wkts,
            career_runs_conceded=tot_conc,
            career_economy=round((tot_conc / (tot_bowl_balls / 6.0)), 2) if tot_bowl_balls > 0 else 0.0,
            career_catches=tot_catches,
            career_stumpings=tot_stumpings,
            teams_represented=sorted(teams_all),
            seasons=seasons_list,
        )

    @staticmethod
    def get_match_scorecard(db: Session, match_id: int) -> Optional[MatchScorecardResponse]:
        match = db.scalar(select(Match).where(Match.id == match_id))
        if not match:
            return None

        team_ids = {match.team_1_id, match.team_2_id}
        if match.winner_team_id:
            team_ids.add(match.winner_team_id)
        innings_list = list(
            db.scalars(
                select(Innings).where(Innings.match_id == match_id).order_by(Innings.innings_number.asc())
            ).all()
        )
        for inn in innings_list:
            team_ids.add(inn.batting_team_id)
            team_ids.add(inn.bowling_team_id)

        team_names = dict(db.execute(select(Team.id, Team.name).where(Team.id.in_(team_ids))).all())
        venue_name = (
            db.scalar(select(Venue.name).where(Venue.id == match.venue_id))
            if match.venue_id
            else None
        )

        innings_items: List[ScorecardInningsItem] = []
        for inn in innings_list:
            bat_rows = db.execute(
                select(BattingPerformance, Player.name)
                .join(Player, Player.id == BattingPerformance.player_id)
                .where(
                    (BattingPerformance.match_id == match_id)
                    & (BattingPerformance.innings_id == inn.id)
                )
                .order_by(asc(BattingPerformance.batting_position), asc(BattingPerformance.id))
            ).all()
            bowl_rows = db.execute(
                select(BowlingPerformance, Player.name)
                .join(Player, Player.id == BowlingPerformance.player_id)
                .where(
                    (BowlingPerformance.match_id == match_id)
                    & (BowlingPerformance.innings_id == inn.id)
                )
                .order_by(asc(BowlingPerformance.id))
            ).all()

            innings_items.append(
                ScorecardInningsItem(
                    innings_id=inn.id,
                    innings_number=inn.innings_number,
                    batting_team_id=inn.batting_team_id,
                    batting_team_name=team_names.get(inn.batting_team_id, f"Team #{inn.batting_team_id}"),
                    bowling_team_id=inn.bowling_team_id,
                    bowling_team_name=team_names.get(inn.bowling_team_id, f"Team #{inn.bowling_team_id}"),
                    total_runs=inn.total_runs,
                    wickets=inn.wickets,
                    overs=inn.overs,
                    run_rate=inn.run_rate,
                    extras=inn.extras,
                    is_super_over=inn.is_super_over,
                    batting=[
                        ScorecardBatterItem(
                            player_id=b.player_id,
                            player_name=pname,
                            batting_position=b.batting_position,
                            runs=b.runs,
                            balls_faced=b.balls_faced,
                            fours=b.fours,
                            sixes=b.sixes,
                            strike_rate=b.strike_rate,
                            dismissal_type=b.dismissal_type.value if hasattr(b.dismissal_type, "value") else b.dismissal_type,
                        )
                        for b, pname in bat_rows
                    ],
                    bowling=[
                        ScorecardBowlerItem(
                            player_id=bw.player_id,
                            player_name=pname,
                            overs=bw.overs,
                            maidens=bw.maidens,
                            runs_conceded=bw.runs_conceded,
                            wickets=bw.wickets,
                            wides=bw.wides,
                            no_balls=bw.no_balls,
                            economy=bw.economy,
                        )
                        for bw, pname in bowl_rows
                    ],
                )
            )

        return MatchScorecardResponse(
            match_id=match.id,
            external_id=match.external_id,
            season=match.season,
            competition=match.competition,
            match_date=match.match_date,
            venue_id=match.venue_id,
            venue_name=venue_name,
            team_1_id=match.team_1_id,
            team_1_name=team_names.get(match.team_1_id, f"Team #{match.team_1_id}"),
            team_2_id=match.team_2_id,
            team_2_name=team_names.get(match.team_2_id, f"Team #{match.team_2_id}"),
            winner_team_id=match.winner_team_id,
            winner_team_name=team_names.get(match.winner_team_id) if match.winner_team_id else None,
            outcome_result=match.outcome_result,
            result_description=match.result_description,
            innings=innings_items,
        )
