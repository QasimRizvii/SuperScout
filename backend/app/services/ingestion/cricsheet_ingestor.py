"""
SuperScout Backend — Cricsheet Historical IPL/T20 Ingestion Pipeline

Repeatable, idempotent ingestion pipeline for Cricsheet JSON archives (v1.3.0)
and the Cricsheet people.csv identity register (ODC-By v1.0).
"""
import csv
import hashlib
import json
import uuid
import zipfile
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.enums import MatchType, PlayerRole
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
from app.models.matchup import PlayerMatchup
from app.models.player import Player
from app.models.provenance import DataProvenanceLog
from app.models.team import Team
from app.models.venue import Venue
from app.services.ingestion.cricsheet_normalizer import (
    FRANCHISE_CATALOG,
    classify_phase,
    map_dismissal_kind,
    normalize_franchise_and_team,
    normalize_venue,
)

BOWLER_WICKET_KINDS = {
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket",
}


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def balls_to_cricket_overs(balls: int) -> float:
    if balls <= 0:
        return 0.0
    return float(f"{balls // 6}.{balls % 6}")


class CricsheetIPLIngestor:
    """Idempotent Cricsheet IPL JSON archive ingestor."""

    SOURCE_CODE = "cricsheet_ipl_json"
    SOURCE_NAME = "Cricsheet Indian Premier League (JSON)"
    SOURCE_URL = "https://cricsheet.org/downloads/ipl_json.zip"
    LICENSE_NAME = "ODC Attribution License (ODC-By v1.0)"
    LICENSE_URL = "https://opendatacommons.org/licenses/by/1-0/"
    ATTRIBUTION = "Data sourced from Cricsheet (https://cricsheet.org) under ODC-By v1.0."

    def __init__(self, db: Session, triggered_by: str = "cli"):
        self.db = db
        self.triggered_by = triggered_by

    @staticmethod
    def load_people_register(people_csv_path: Optional[Path]) -> Dict[str, Dict[str, str]]:
        register: Dict[str, Dict[str, str]] = {}
        if not people_csv_path or not people_csv_path.exists():
            return register
        with open(people_csv_path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                cid = (row.get("identifier") or "").strip()
                if cid:
                    register[cid] = {
                        "name": (row.get("name") or "").strip(),
                        "unique_name": (row.get("unique_name") or "").strip(),
                        "key_cricinfo": (row.get("key_cricinfo") or "").strip(),
                        "key_bcci": (row.get("key_bcci") or "").strip(),
                    }
        return register

    def _ensure_data_source(self) -> DataSource:
        src = self.db.scalar(select(DataSource).where(DataSource.code == self.SOURCE_CODE))
        if src:
            return src
        src = DataSource(
            code=self.SOURCE_CODE,
            name=self.SOURCE_NAME,
            source_type="zip_json",
            url=self.SOURCE_URL,
            license_name=self.LICENSE_NAME,
            license_url=self.LICENSE_URL,
            attribution_text=self.ATTRIBUTION,
            description="Ball-by-ball historical IPL match JSON dataset (v1.3.0) with Cricsheet People Register IDs.",
            is_active=True,
        )
        self.db.add(src)
        self.db.flush()
        return src

    def _ensure_competition(self) -> Competition:
        comp = self.db.scalar(select(Competition).where(Competition.code == "IPL"))
        if comp:
            return comp
        comp = Competition(
            code="IPL",
            name="Indian Premier League",
            short_name="IPL",
            match_type="T20",
            country="India",
            organizer="BCCI",
        )
        self.db.add(comp)
        self.db.flush()
        return comp

    def _seed_franchises(self) -> Dict[str, Franchise]:
        existing = {
            f.canonical_name: f for f in self.db.scalars(select(Franchise)).all()
        }
        for cname, meta in FRANCHISE_CATALOG.items():
            if cname not in existing:
                fr = Franchise(
                    canonical_name=cname,
                    short_name=str(meta["short_name"]),
                    city=str(meta["city"]),
                    country=str(meta["country"]),
                    founded_year=int(meta["founded_year"]),  # type: ignore[arg-type]
                    is_active=bool(meta["is_active"]),
                )
                self.db.add(fr)
                existing[cname] = fr
        self.db.flush()
        return existing

    def ingest_archive(
        self,
        archive_path: Path,
        people_csv_path: Optional[Path] = None,
        limit: Optional[int] = None,
        dry_run: bool = False,
        dataset_version: str = "cricsheet-ipl-json-1.3.0",
    ) -> DataImportRun:
        if not archive_path.exists():
            raise FileNotFoundError(f"Cricsheet archive not found at '{archive_path}'")

        batch_id = f"CRICSHEET_IPL_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        checksum = compute_sha256(archive_path)
        people_reg = self.load_people_register(people_csv_path)

        source = self._ensure_data_source()
        competition = self._ensure_competition()
        franchises = self._seed_franchises()

        import_run = DataImportRun(
            source_id=source.id,
            batch_id=batch_id,
            dataset_version=dataset_version,
            raw_archive_path=str(archive_path),
            raw_checksum=checksum,
            status="dry_run" if dry_run else "running",
            triggered_by=self.triggered_by,
        )
        self.db.add(import_run)
        self.db.flush()

        # Preload lookup caches
        teams_by_lower: Dict[str, Team] = {
            t.name.lower(): t for t in self.db.scalars(select(Team)).all()
        }
        # Link existing canonical teams to franchises
        for t in teams_by_lower.values():
            _, f_name, _ = normalize_franchise_and_team(t.name)
            if f_name in franchises and t.franchise_id is None:
                t.franchise_id = franchises[f_name].id

        venues_by_lower: Dict[str, Venue] = {
            v.name.lower(): v for v in self.db.scalars(select(Venue)).all()
        }
        all_existing_players = self.db.scalars(select(Player)).all()
        players_by_id: Dict[int, Player] = {p.id: p for p in all_existing_players}
        players_by_csid: Dict[str, Player] = {
            p.cricsheet_id: p for p in all_existing_players if p.cricsheet_id
        }
        players_by_lower_name: Dict[str, Player] = {
            p.name.lower(): p for p in all_existing_players
        }
        seasons_by_name: Dict[str, Season] = {
            s.name: s
            for s in self.db.scalars(
                select(Season).where(Season.competition_id == competition.id)
            ).all()
        }
        existing_match_ext_ids: Set[str] = set(
            self.db.scalars(
                select(Match.external_id).where(Match.external_id.is_not(None))
            ).all()
        )
        matchup_cache: Dict[Tuple[int, int], PlayerMatchup] = {
            (m.batter_id, m.bowler_id): m
            for m in self.db.scalars(select(PlayerMatchup)).all()
        }

        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        delivery_rows: List[Dict[str, Any]] = []
        squad_agg: Dict[Tuple[int, int, int], Dict[str, Any]] = {}
        player_season_stats: Dict[Tuple[int, int], Dict[str, Any]] = defaultdict(
            lambda: {"matches": set(), "bat_balls": 0, "bowl_balls": 0, "wk": False}
        )
        player_career_stats: Dict[int, Dict[str, Any]] = defaultdict(
            lambda: {"bat_balls": 0, "bowl_balls": 0, "wk": False}
        )

        def get_or_create_team(raw_name: str) -> Team:
            clean, franchise_name, abbr = normalize_franchise_and_team(raw_name)
            key = clean.lower()
            if key in teams_by_lower:
                t = teams_by_lower[key]
                if t.franchise_id is None and franchise_name in franchises:
                    t.franchise_id = franchises[franchise_name].id
                return t
            fr = franchises.get(franchise_name)
            t = Team(
                name=clean,
                short_name=abbr,
                abbreviation=abbr,
                city=fr.city if fr else None,
                country=fr.country if fr else "India",
                team_type="franchise",
                is_active=fr.is_active if fr else True,
                franchise_id=fr.id if fr else None,
                source_id=source.id,
            )
            self.db.add(t)
            self.db.flush()
            teams_by_lower[key] = t
            return t

        def get_or_create_venue(raw_venue: str, raw_city: Optional[str]) -> Venue:
            clean = raw_venue.strip()
            key = clean.lower()
            if key in venues_by_lower:
                return venues_by_lower[key]
            canonical, city, country = normalize_venue(clean, raw_city)
            v = Venue(
                name=clean,
                canonical_name=canonical,
                city=city,
                country=country,
                source_id=source.id,
            )
            self.db.add(v)
            self.db.flush()
            venues_by_lower[key] = v
            return v

        def get_or_create_season(season_str: str, m_date: date) -> Season:
            if season_str in seasons_by_name:
                s = seasons_by_name[season_str]
                if s.start_date is None or m_date < s.start_date:
                    s.start_date = m_date
                if s.end_date is None or m_date > s.end_date:
                    s.end_date = m_date
                return s
            s = Season(
                competition_id=competition.id,
                name=season_str,
                start_date=m_date,
                end_date=m_date,
                match_count=0,
            )
            self.db.add(s)
            self.db.flush()
            seasons_by_name[season_str] = s
            return s

        def get_or_create_player(raw_name: str, registry_map: Dict[str, str]) -> Player:
            clean_name = raw_name.strip()
            csid = (registry_map.get(clean_name) or "").strip() or None
            if csid and csid in players_by_csid:
                return players_by_csid[csid]

            reg_info = people_reg.get(csid, {}) if csid else {}
            unique_name = reg_info.get("unique_name") or clean_name
            display_name = reg_info.get("name") or clean_name

            # Only match by exact name if existing record has no cricsheet_id yet
            existing_no_id = players_by_lower_name.get(clean_name.lower())
            if existing_no_id and existing_no_id.cricsheet_id is None and csid:
                existing_no_id.cricsheet_id = csid
                existing_no_id.unique_name = unique_name
                existing_no_id.key_cricinfo = reg_info.get("key_cricinfo") or None
                existing_no_id.key_bcci = reg_info.get("key_bcci") or None
                existing_no_id.source_id = source.id
                players_by_csid[csid] = existing_no_id
                return existing_no_id

            if not csid and existing_no_id:
                return existing_no_id

            p = Player(
                cricsheet_id=csid,
                name=unique_name if len(unique_name) <= 150 else unique_name[:150],
                short_name=clean_name[:100] if clean_name != unique_name else None,
                unique_name=unique_name[:150],
                key_cricinfo=(reg_info.get("key_cricinfo") or None),
                key_bcci=(reg_info.get("key_bcci") or None),
                role=PlayerRole.BATTER,
                is_wicketkeeper=False,
                is_active=True,
                source_id=source.id,
            )
            self.db.add(p)
            self.db.flush()
            players_by_id[p.id] = p
            if csid:
                players_by_csid[csid] = p
            players_by_lower_name[p.name.lower()] = p
            return p

        with zipfile.ZipFile(archive_path, "r") as zf:
            json_files = sorted(n for n in zf.namelist() if n.endswith(".json"))
            if limit is not None:
                json_files = json_files[:limit]

            import_run.files_total = len(json_files)

            for idx, fname in enumerate(json_files, start=1):
                match_stem = Path(fname).stem
                ext_id = f"cricsheet_{match_stem}"
                import_run.matches_processed += 1

                if ext_id in existing_match_ext_ids:
                    import_run.matches_skipped += 1
                    continue

                try:
                    payload = json.loads(zf.read(fname).decode("utf-8"))
                except Exception as exc:
                    import_run.records_failed += 1
                    if len(errors) < 50:
                        errors.append({"file": fname, "error": f"Invalid JSON: {exc}"})
                    continue

                info = payload.get("info") or {}
                dates_list = info.get("dates") or []
                raw_teams = info.get("teams") or []
                raw_venue = info.get("venue")
                season_str = str(info.get("season") or "").strip()

                if not dates_list or len(raw_teams) < 2 or not raw_venue or not season_str:
                    import_run.records_failed += 1
                    if len(errors) < 50:
                        errors.append({
                            "file": fname,
                            "error": "Missing required match info fields (dates, teams, venue, or season).",
                        })
                    continue

                try:
                    match_date = date.fromisoformat(str(dates_list[0]))
                except ValueError:
                    import_run.records_failed += 1
                    if len(errors) < 50:
                        errors.append({"file": fname, "error": f"Invalid match date: {dates_list[0]}"})
                    continue

                raw_city = info.get("city")
                if not raw_city and len(warnings) < 100:
                    warnings.append({
                        "file": fname,
                        "code": "MISSING_RAW_CITY",
                        "message": f"Match {ext_id} omits info.city; resolved from canonical venue if known.",
                    })
                if not raw_city:
                    import_run.warnings_count += 1

                registry_map = (info.get("registry") or {}).get("people") or {}
                team_1 = get_or_create_team(raw_teams[0])
                team_2 = get_or_create_team(raw_teams[1])
                team_lookup = {team_1.name: team_1, team_2.name: team_2}
                venue = get_or_create_venue(raw_venue, raw_city)
                season = get_or_create_season(season_str, match_date)
                season.match_count = (season.match_count or 0) + 1

                outcome = info.get("outcome") or {}
                winner_name = outcome.get("winner")
                winner_team = get_or_create_team(winner_name) if winner_name else None
                outcome_result = outcome.get("result") or ("winner" if winner_team else "unknown")

                by_info = outcome.get("by") or {}
                if winner_name and "runs" in by_info:
                    result_desc = f"{winner_name} won by {by_info['runs']} runs"
                elif winner_name and "wickets" in by_info:
                    result_desc = f"{winner_name} won by {by_info['wickets']} wickets"
                elif outcome.get("eliminator"):
                    result_desc = f"Tie ({outcome['eliminator']} won eliminator)"
                elif outcome.get("result"):
                    result_desc = str(outcome["result"]).title()
                else:
                    result_desc = None

                toss = info.get("toss") or {}
                toss_winner_name = toss.get("winner")
                toss_winner = get_or_create_team(toss_winner_name) if toss_winner_name else None

                pom_list = info.get("player_of_match") or []
                pom_player = get_or_create_player(pom_list[0], registry_map) if pom_list else None

                match_obj = Match(
                    external_id=ext_id,
                    competition_id=competition.id,
                    season_id=season.id,
                    source_id=source.id,
                    season=season_str,
                    match_date=match_date,
                    match_type=MatchType.T20,
                    competition="IPL",
                    status="completed",
                    balls_per_over=int(info.get("balls_per_over") or 6),
                    overs_limit=int(info.get("overs") or 20),
                    venue_id=venue.id,
                    team_1_id=team_1.id,
                    team_2_id=team_2.id,
                    winner_team_id=winner_team.id if winner_team else None,
                    toss_winner_id=toss_winner.id if toss_winner else None,
                    toss_decision=toss.get("decision"),
                    player_of_match_id=pom_player.id if pom_player else None,
                    outcome_result=outcome_result,
                    result_description=result_desc,
                )
                self.db.add(match_obj)
                self.db.flush()
                existing_match_ext_ids.add(ext_id)

                # Record observed squad participation from info.players
                info_players = info.get("players") or {}
                for tname, plist in info_players.items():
                    t_obj = team_lookup.get(tname) or get_or_create_team(tname)
                    for pname in plist:
                        p_obj = get_or_create_player(pname, registry_map)
                        sq_key = (t_obj.id, season.id, p_obj.id)
                        if sq_key not in squad_agg:
                            squad_agg[sq_key] = {
                                "franchise_id": t_obj.franchise_id,
                                "matches": set(),
                            }
                        squad_agg[sq_key]["matches"].add(match_obj.id)
                        player_season_stats[(p_obj.id, season.id)]["matches"].add(match_obj.id)

                # Process innings & deliveries
                match_h2h_pairs: Set[Tuple[int, int]] = set()
                innings_list = payload.get("innings") or []
                for inn_idx, inn_data in enumerate(innings_list, start=1):
                    bat_team_name = inn_data.get("team")
                    if not bat_team_name:
                        continue
                    bat_team = team_lookup.get(bat_team_name) or get_or_create_team(bat_team_name)
                    bowl_team = team_2 if bat_team.id == team_1.id else team_1
                    is_super_over = bool(inn_data.get("super_over", False))
                    target_obj = inn_data.get("target") or {}

                    inn_obj = Innings(
                        match_id=match_obj.id,
                        innings_number=inn_idx,
                        batting_team_id=bat_team.id,
                        bowling_team_id=bowl_team.id,
                        total_runs=0,
                        wickets=0,
                        overs=0.0,
                        extras=0,
                        is_super_over=is_super_over,
                        target_runs=target_obj.get("runs"),
                        target_overs=target_obj.get("overs"),
                    )
                    self.db.add(inn_obj)
                    self.db.flush()

                    # Accumulators for this innings
                    inn_total_runs = 0
                    inn_wickets = 0
                    inn_extras = 0
                    inn_legal_balls = 0
                    inn_pp_runs = 0

                    bat_stats: Dict[int, Dict[str, Any]] = {}
                    bat_order_counter = 0
                    bowl_stats: Dict[int, Dict[str, Any]] = {}
                    bowl_order_counter = 0
                    field_stats: Dict[int, Dict[str, int]] = defaultdict(
                        lambda: {"catches": 0, "stumpings": 0, "run_outs_direct": 0, "run_outs_assisted": 0}
                    )

                    def ensure_batter(pid: int) -> Dict[str, Any]:
                        nonlocal bat_order_counter
                        if pid not in bat_stats:
                            bat_order_counter += 1
                            bat_stats[pid] = {
                                "pos": bat_order_counter,
                                "runs": 0,
                                "balls": 0,
                                "fours": 0,
                                "sixes": 0,
                                "dots": 0,
                                "pp": 0,
                                "mid": 0,
                                "death": 0,
                                "dismissal": "not_out",
                                "bowler_id": None,
                                "fielder_id": None,
                            }
                        return bat_stats[pid]

                    def ensure_bowler(pid: int) -> Dict[str, Any]:
                        nonlocal bowl_order_counter
                        if pid not in bowl_stats:
                            bowl_order_counter += 1
                            bowl_stats[pid] = {
                                "pos": bowl_order_counter,
                                "balls": 0,
                                "maidens": 0,
                                "runs": 0,
                                "wickets": 0,
                                "wides": 0,
                                "noballs": 0,
                                "dots": 0,
                                "pp_balls": 0,
                                "mid_balls": 0,
                                "death_balls": 0,
                            }
                        return bowl_stats[pid]

                    delivery_seq = 0
                    for ov in inn_data.get("overs") or []:
                        over_num = int(ov.get("over", 0))
                        over_bowler_runs: Dict[int, int] = defaultdict(int)
                        over_bowler_legal: Dict[int, int] = defaultdict(int)

                        for ball_idx, dlv in enumerate(ov.get("deliveries") or [], start=1):
                            delivery_seq += 1
                            batter = get_or_create_player(dlv["batter"], registry_map)
                            bowler = get_or_create_player(dlv["bowler"], registry_map)
                            non_striker = (
                                get_or_create_player(dlv["non_striker"], registry_map)
                                if dlv.get("non_striker")
                                else None
                            )

                            runs_info = dlv.get("runs") or {}
                            r_bat = int(runs_info.get("batter", 0))
                            r_ext = int(runs_info.get("extras", 0))
                            r_tot = int(runs_info.get("total", r_bat + r_ext))

                            extras_info = dlv.get("extras") or {}
                            extras_keys = list(extras_info.keys())
                            extras_type = extras_keys[0] if extras_keys else None
                            wides = int(extras_info.get("wides", 0))
                            noballs = int(extras_info.get("noballs", 0))
                            byes = int(extras_info.get("byes", 0))
                            legbyes = int(extras_info.get("legbyes", 0))

                            is_legal = (wides == 0 and noballs == 0)
                            is_four = (r_bat == 4 and not runs_info.get("non_boundary"))
                            is_six = (r_bat == 6 and not runs_info.get("non_boundary"))
                            phase = classify_phase(over_num, is_super_over=is_super_over)

                            inn_total_runs += r_tot
                            inn_extras += r_ext
                            if is_legal:
                                inn_legal_balls += 1
                            if phase == "powerplay":
                                inn_pp_runs += r_tot

                            # Batting accumulators
                            bs = ensure_batter(batter.id)
                            if non_striker:
                                ensure_batter(non_striker.id)

                            bs["runs"] += r_bat
                            if wides == 0:  # Nobel-ball deliveries count as balls faced by batter
                                bs["balls"] += 1
                                player_season_stats[(batter.id, season.id)]["bat_balls"] += 1
                                player_career_stats[batter.id]["bat_balls"] += 1
                                if r_bat == 0:
                                    bs["dots"] += 1
                            if is_four:
                                bs["fours"] += 1
                            if is_six:
                                bs["sixes"] += 1
                            if not is_super_over:
                                if phase == "powerplay":
                                    bs["pp"] += r_bat
                                elif phase == "middle":
                                    bs["mid"] += r_bat
                                else:
                                    bs["death"] += r_bat

                            # Bowling accumulators
                            bws = ensure_bowler(bowler.id)
                            bowler_runs_this_ball = r_tot - byes - legbyes
                            bws["runs"] += bowler_runs_this_ball
                            over_bowler_runs[bowler.id] += bowler_runs_this_ball
                            if wides:
                                bws["wides"] += wides
                            if noballs:
                                bws["noballs"] += noballs
                            if is_legal:
                                bws["balls"] += 1
                                over_bowler_legal[bowler.id] += 1
                                player_season_stats[(bowler.id, season.id)]["bowl_balls"] += 1
                                player_career_stats[bowler.id]["bowl_balls"] += 1
                                if bowler_runs_this_ball == 0:
                                    bws["dots"] += 1
                                if not is_super_over:
                                    if phase == "powerplay":
                                        bws["pp_balls"] += 1
                                    elif phase == "middle":
                                        bws["mid_balls"] += 1
                                    else:
                                        bws["death_balls"] += 1

                            # Wickets & fielding
                            wickets_list = dlv.get("wickets") or []
                            is_wicket = len(wickets_list) > 0
                            dismissal_kind: Optional[str] = None
                            player_out_id: Optional[int] = None
                            primary_fielder_id: Optional[int] = None

                            for wk in wickets_list:
                                inn_wickets += 1
                                raw_kind = str(wk.get("kind") or "other")
                                dismissal_kind = map_dismissal_kind(raw_kind)
                                out_name = wk.get("player_out")
                                out_player = (
                                    get_or_create_player(out_name, registry_map)
                                    if out_name
                                    else batter
                                )
                                player_out_id = out_player.id
                                out_bs = ensure_batter(out_player.id)
                                out_bs["dismissal"] = dismissal_kind
                                if raw_kind.lower() in BOWLER_WICKET_KINDS:
                                    out_bs["bowler_id"] = bowler.id
                                    bws["wickets"] += 1

                                fielders_raw = [
                                    f for f in (wk.get("fielders") or []) if f.get("name")
                                ]
                                for f_idx, f_item in enumerate(fielders_raw):
                                    f_player = get_or_create_player(f_item["name"], registry_map)
                                    if f_idx == 0:
                                        primary_fielder_id = f_player.id
                                        out_bs["fielder_id"] = f_player.id
                                    rk_low = raw_kind.lower()
                                    if rk_low in ("caught", "caught and bowled"):
                                        field_stats[f_player.id]["catches"] += 1
                                    elif rk_low == "stumped":
                                        field_stats[f_player.id]["stumpings"] += 1
                                        f_player.is_wicketkeeper = True
                                        player_season_stats[(f_player.id, season.id)]["wk"] = True
                                        player_career_stats[f_player.id]["wk"] = True
                                    elif rk_low == "run out":
                                        if len(fielders_raw) == 1:
                                            field_stats[f_player.id]["run_outs_direct"] += 1
                                        else:
                                            field_stats[f_player.id]["run_outs_assisted"] += 1
                                if raw_kind.lower() == "caught and bowled":
                                    field_stats[bowler.id]["catches"] += 1

                            # Matchup update (non-super-over regular deliveries)
                            if not is_super_over:
                                mu_key = (batter.id, bowler.id)
                                mu = matchup_cache.get(mu_key)
                                if mu is None:
                                    mu = PlayerMatchup(
                                        batter_id=batter.id,
                                        bowler_id=bowler.id,
                                        matches=0,
                                        balls=0,
                                        runs=0,
                                        dismissals=0,
                                        fours=0,
                                        sixes=0,
                                        dot_balls=0,
                                    )
                                    self.db.add(mu)
                                    matchup_cache[mu_key] = mu
                                if mu_key not in match_h2h_pairs:
                                    mu.matches += 1
                                    match_h2h_pairs.add(mu_key)
                                if wides == 0:
                                    mu.balls += 1
                                    if r_bat == 0:
                                        mu.dot_balls += 1
                                mu.runs += r_bat
                                if is_four:
                                    mu.fours += 1
                                if is_six:
                                    mu.sixes += 1
                                if is_wicket and dismissal_kind != "run_out" and player_out_id == batter.id:
                                    mu.dismissals += 1

                            delivery_rows.append(
                                {
                                    "match_id": match_obj.id,
                                    "innings_id": inn_obj.id,
                                    "over_number": over_num,
                                    "ball_number": ball_idx,
                                    "delivery_sequence": delivery_seq,
                                    "phase": phase,
                                    "batting_team_id": bat_team.id,
                                    "bowling_team_id": bowl_team.id,
                                    "batter_id": batter.id,
                                    "bowler_id": bowler.id,
                                    "non_striker_id": non_striker.id if non_striker else None,
                                    "runs_batter": r_bat,
                                    "runs_extras": r_ext,
                                    "runs_total": r_tot,
                                    "extras_type": extras_type,
                                    "is_legal_ball": is_legal,
                                    "is_boundary_four": is_four,
                                    "is_boundary_six": is_six,
                                    "is_wicket": is_wicket,
                                    "dismissal_kind": dismissal_kind,
                                    "player_out_id": player_out_id,
                                    "fielder_id": primary_fielder_id,
                                }
                            )

                        # Maiden over credit
                        for b_id, l_balls in over_bowler_legal.items():
                            if l_balls >= 6 and over_bowler_runs[b_id] == 0:
                                bowl_stats[b_id]["maidens"] += 1

                    # Finalize innings summary
                    inn_obj.total_runs = inn_total_runs
                    inn_obj.wickets = min(10, inn_wickets)
                    inn_obj.extras = inn_extras
                    inn_obj.overs = balls_to_cricket_overs(inn_legal_balls)
                    inn_obj.run_rate = round((inn_total_runs / (inn_legal_balls / 6.0)), 2) if inn_legal_balls > 0 else 0.0
                    inn_obj.powerplay_runs = inn_pp_runs if not is_super_over else None

                    # Persist batting performances
                    for pid, bs in bat_stats.items():
                        bp = BattingPerformance(
                            match_id=match_obj.id,
                            innings_id=inn_obj.id,
                            player_id=pid,
                            team_id=bat_team.id,
                            batting_position=bs["pos"],
                            runs=bs["runs"],
                            balls_faced=bs["balls"],
                            fours=bs["fours"],
                            sixes=bs["sixes"],
                            dot_balls=bs["dots"],
                            runs_powerplay=bs["pp"] if not is_super_over else None,
                            runs_middle=bs["mid"] if not is_super_over else None,
                            runs_death=bs["death"] if not is_super_over else None,
                            strike_rate=BattingPerformance.calculate_strike_rate(bs["runs"], bs["balls"]),
                            dismissal_type=bs["dismissal"],
                            dismissed_by_player_id=bs["bowler_id"],
                            fielder_player_id=bs["fielder_id"],
                        )
                        self.db.add(bp)

                    # Persist bowling performances
                    for pid, bws in bowl_stats.items():
                        b_overs = balls_to_cricket_overs(bws["balls"])
                        bw = BowlingPerformance(
                            match_id=match_obj.id,
                            innings_id=inn_obj.id,
                            player_id=pid,
                            team_id=bowl_team.id,
                            bowling_position=bws["pos"],
                            overs=b_overs,
                            balls_bowled=bws["balls"],
                            maidens=bws["maidens"],
                            runs_conceded=bws["runs"],
                            wickets=bws["wickets"],
                            wides=bws["wides"],
                            no_balls=bws["noballs"],
                            dot_balls=bws["dots"],
                            overs_powerplay=balls_to_cricket_overs(bws["pp_balls"]) if not is_super_over else None,
                            overs_middle=balls_to_cricket_overs(bws["mid_balls"]) if not is_super_over else None,
                            overs_death=balls_to_cricket_overs(bws["death_balls"]) if not is_super_over else None,
                            economy=BowlingPerformance.calculate_economy(bws["runs"], bws["balls"], b_overs),
                        )
                        self.db.add(bw)

                    # Persist fielding performances
                    for pid, fs in field_stats.items():
                        fp = FieldingPerformance(
                            match_id=match_obj.id,
                            innings_id=inn_obj.id,
                            player_id=pid,
                            team_id=bowl_team.id,
                            catches=fs["catches"],
                            stumpings=fs["stumpings"],
                            run_outs_direct=fs["run_outs_direct"],
                            run_outs_assisted=fs["run_outs_assisted"],
                        )
                        self.db.add(fp)

                import_run.matches_inserted += 1

                # Flush bulk deliveries periodically to keep memory bounded
                if len(delivery_rows) >= 25000 and not dry_run:
                    self.db.execute(insert(Delivery), delivery_rows)
                    import_run.deliveries_inserted += len(delivery_rows)
                    delivery_rows.clear()
                    self.db.flush()

        # Flush remaining deliveries
        if delivery_rows:
            if not dry_run:
                self.db.execute(insert(Delivery), delivery_rows)
                import_run.deliveries_inserted += len(delivery_rows)
            delivery_rows.clear()

        # Update derived matchup stats
        for mu in matchup_cache.values():
            mu.update_derived_stats()
            if mu.runs > 0:
                b_runs = (mu.fours * 4) + (mu.sixes * 6)
                mu.boundary_percentage = round((b_runs / mu.runs) * 100.0, 2)

        # Derive observed roles and upsert SquadMembership + PlayerRoleHistory
        def infer_role(bat_b: int, bowl_b: int, is_wk: bool) -> PlayerRole:
            if is_wk:
                return PlayerRole.WICKETKEEPER_BATTER
            if bowl_b >= 60 and bat_b >= 60:
                return PlayerRole.ALL_ROUNDER
            if bowl_b >= 60 and bat_b < 60:
                return PlayerRole.BOWLER
            if bowl_b >= 18 and bat_b >= 30:
                return PlayerRole.BOWLING_ALL_ROUNDER if bowl_b > bat_b else PlayerRole.ALL_ROUNDER
            if bowl_b >= 18 and bat_b < 18:
                return PlayerRole.BOWLER
            return PlayerRole.BATTER

        for pid, cstat in player_career_stats.items():
            p_obj = players_by_id.get(pid)
            if p_obj:
                p_obj.role = infer_role(cstat["bat_balls"], cstat["bowl_balls"], p_obj.is_wicketkeeper or cstat["wk"])

        existing_squads = {
            (sm.team_id, sm.season_id, sm.player_id): sm
            for sm in self.db.scalars(select(SquadMembership)).all()
        }
        for (tid, sid, pid), sq_meta in squad_agg.items():
            p_stat = player_season_stats.get((pid, sid), {"bat_balls": 0, "bowl_balls": 0, "wk": False})
            inferred = infer_role(p_stat["bat_balls"], p_stat["bowl_balls"], p_stat["wk"])
            sm = existing_squads.get((tid, sid, pid))
            if sm:
                sm.matches_played += len(sq_meta["matches"])
                sm.role_in_season = inferred
            else:
                self.db.add(
                    SquadMembership(
                        franchise_id=sq_meta["franchise_id"],
                        team_id=tid,
                        season_id=sid,
                        player_id=pid,
                        role_in_season=inferred,
                        matches_played=len(sq_meta["matches"]),
                        membership_source="observed_match_participation",
                    )
                )

        existing_role_hist = {
            (rh.player_id, rh.season_id): rh
            for rh in self.db.scalars(select(PlayerRoleHistory)).all()
        }
        for (pid, sid), p_stat in player_season_stats.items():
            inferred = infer_role(p_stat["bat_balls"], p_stat["bowl_balls"], p_stat["wk"])
            rh = existing_role_hist.get((pid, sid))
            if rh:
                rh.matches_observed += len(p_stat["matches"])
                rh.role = inferred
            else:
                self.db.add(
                    PlayerRoleHistory(
                        player_id=pid,
                        season_id=sid,
                        role=inferred,
                        evidence_source="observed_match_participation",
                        matches_observed=len(p_stat["matches"]),
                    )
                )

        import_run.errors_summary = {"items": errors} if errors else None
        import_run.warnings_summary = {"items": warnings} if warnings else None
        import_run.completed_at = datetime.now(timezone.utc)
        import_run.status = "dry_run" if dry_run else ("completed_with_errors" if errors else "completed")

        if dry_run:
            dry_snapshot = {
                "source_id": import_run.source_id,
                "batch_id": import_run.batch_id,
                "dataset_version": import_run.dataset_version,
                "raw_archive_path": import_run.raw_archive_path,
                "raw_checksum": import_run.raw_checksum,
                "status": "dry_run",
                "files_total": import_run.files_total,
                "matches_processed": import_run.matches_processed,
                "matches_inserted": import_run.matches_inserted,
                "matches_skipped": import_run.matches_skipped,
                "deliveries_inserted": import_run.deliveries_inserted,
                "records_failed": import_run.records_failed,
                "warnings_count": import_run.warnings_count,
                "errors_summary": import_run.errors_summary,
                "warnings_summary": import_run.warnings_summary,
                "triggered_by": import_run.triggered_by,
                "started_at": import_run.started_at,
                "completed_at": import_run.completed_at,
            }
            self.db.rollback()
            return DataImportRun(**dry_snapshot)

        # Also record DataProvenanceLog entry for unified audit visibility
        self.db.add(
            DataProvenanceLog(
                batch_id=batch_id,
                source_name=self.SOURCE_NAME,
                source_type="cricsheet_zip_json",
                source_url=self.SOURCE_URL,
                dataset_version=dataset_version,
                records_processed=import_run.matches_inserted,
                status=import_run.status,
                details={
                    "dataset_name": "Cricsheet IPL JSON",
                    "license": self.LICENSE_NAME,
                    "checksum_sha256": checksum,
                    "deliveries_inserted": import_run.deliveries_inserted,
                    "matches_skipped": import_run.matches_skipped,
                    "records_failed": import_run.records_failed,
                    "warnings_count": import_run.warnings_count,
                    "ingested_by": self.triggered_by,
                    "is_verified": True,
                },
            )
        )
        self.db.commit()
        self.db.refresh(import_run)
        return import_run
