"""
SuperScout Backend — AI Stadium Intelligence & Dynamic Field Placement API Endpoints

RBAC Enforcement:
- Reads (stadiums, weather, pitch, batsman/bowler ball-by-ball intel, opponent weaknesses, rules): HISTORICAL_READ / ANALYTICS_READ
- Strategy computations (wind, field recommendation, field validation, bowling plan): SCENARIOS_RUN
- Save/delete custom field placements: SCOUTING_WRITE (with personal ownership or Admin) + AuditLog
- Stadium catalog edits, rule edits & platform provider configuration: ADMIN role + AuditLog
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_client_ip
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import UserRole
from app.models.stadium import CompetitionFieldingRule, FieldPlacementConfig, StadiumProfile
from app.schemas.stadium import (
    BatsmanIntelResponse,
    BowlerIntelResponse,
    CompetitionRuleResponse,
    CompetitionRuleUpdateRequest,
    FieldConfigSavedResponse,
    FieldConfigSaveRequest,
    FieldRecommendationRequest,
    FieldRecommendationResponse,
    FieldValidationRequest,
    FieldValidationResponse,
    OpponentWeaknessResponse,
    PitchConditionResponse,
    PlatformConfigResponse,
    PlatformConfigUpdateRequest,
    StadiumProfileCreate,
    StadiumProfileResponse,
    StadiumProfileUpdate,
    WeatherIntelligenceResponse,
    WindAnalysisRequest,
    WindAnalysisResponse,
)
from app.services.auth.audit_service import AuditService
from app.services.auth.dependencies import require_permission, require_roles
from app.services.auth.permissions import Permission
from app.services.auth.rate_limiter import rate_limit
from app.services.stadium.bowling_strategy_engine import BowlingStrategyEngine
from app.services.stadium.field_placement_engine import FieldPlacementEngine
from app.services.stadium.pitch_service import PitchAnalysisService
from app.services.stadium.player_intel_service import PlayerIntelService
from app.services.stadium.rules_engine import RulesEngine
from app.services.stadium.stadium_service import StadiumService
from app.services.stadium.weather_service import WeatherService
from app.services.stadium.wind_service import WindAnalysisService

router = APIRouter(prefix="/stadium-analytics", tags=["Stadium Analytics & Field Placement"])


@router.get("/stadiums", response_model=List[StadiumProfileResponse])
def list_stadiums(
    search: Optional[str] = Query(None),
    country: Optional[str] = Query(None),
    include_history: bool = Query(False),
    _: User = Depends(require_permission(Permission.HISTORICAL_READ)),
    db: Session = Depends(get_db),
):
    return StadiumService.list_stadiums(
        db, search=search, country=country, include_history=include_history
    )


@router.get("/stadiums/{stadium_id}", response_model=StadiumProfileResponse)
def get_stadium_detail(
    stadium_id: int,
    _: User = Depends(require_permission(Permission.HISTORICAL_READ)),
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")
    resp = StadiumProfileResponse.model_validate(stadium)
    resp.historical_summary = StadiumService.get_historical_summary(db, stadium)
    return resp


@router.get("/stadiums/{stadium_id}/weather", response_model=WeatherIntelligenceResponse)
def get_stadium_weather(
    stadium_id: int,
    provider: Optional[str] = Query(None, pattern="^(open_meteo|openweathermap)$"),
    force_refresh: bool = Query(False),
    _: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")
    cfg = StadiumService.get_platform_config(db)
    return WeatherService.get_stadium_weather(
        stadium,
        provider_override=provider or cfg.weather_provider,
        force_refresh=force_refresh,
    )


@router.get("/stadiums/{stadium_id}/pitch-analysis", response_model=PitchConditionResponse)
def get_stadium_pitch_analysis(
    stadium_id: int,
    format: str = Query("T20", pattern="^(T20|ODI|Test|Domestic)$"),
    _: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")
    return PitchAnalysisService.analyze(db, stadium, match_format=format)


@router.post(
    "/wind-analysis",
    response_model=WindAnalysisResponse,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("stadium_wind", max_requests=60, window_seconds=60)),
    ],
)
def analyze_wind_impact(
    req: WindAnalysisRequest,
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, req.stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")

    w_speed = req.wind_speed_kmh
    w_dir = req.wind_direction_deg
    humidity = req.humidity_pct
    cloud = req.cloud_cover_pct

    if w_speed is None or w_dir is None:
        cfg = StadiumService.get_platform_config(db)
        weather = WeatherService.get_stadium_weather(stadium, provider_override=cfg.weather_provider)
        if w_speed is None:
            w_speed = weather.wind_speed_kmh
        if w_dir is None:
            w_dir = weather.wind_direction_deg
        if humidity is None:
            humidity = weather.humidity_pct
        if cloud is None:
            cloud = weather.cloud_cover_pct

    return WindAnalysisService.analyze(
        stadium,
        wind_speed_kmh=w_speed,
        wind_direction_deg=w_dir,
        humidity_pct=humidity,
        cloud_cover_pct=cloud,
        bowling_end=req.bowling_end,
        bowler_type=req.bowler_type,
        delivery_type=req.delivery_type,
    )


@router.get("/batsman/{player_id}", response_model=BatsmanIntelResponse)
def get_batsman_intelligence(
    player_id: int,
    _: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
):
    res = PlayerIntelService.analyze_batsman(db, player_id)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batsman not found.")
    return res


@router.get("/bowler/{player_id}", response_model=BowlerIntelResponse)
def get_bowler_intelligence(
    player_id: int,
    batter_id: Optional[int] = Query(None),
    _: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
):
    res = PlayerIntelService.analyze_bowler(db, player_id, batter_id=batter_id)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bowler not found.")
    return res


@router.get("/opponent-weakness/{batter_id}", response_model=OpponentWeaknessResponse)
def get_opponent_weakness_prediction(
    batter_id: int,
    bowler_id: Optional[int] = Query(None),
    _: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
):
    res = PlayerIntelService.predict_opponent_weaknesses(db, batter_id, bowler_id=bowler_id)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batter not found.")
    return res


@router.get("/rules", response_model=List[CompetitionRuleResponse])
def list_competition_rules(
    _: User = Depends(require_permission(Permission.HISTORICAL_READ)),
    db: Session = Depends(get_db),
):
    StadiumService.ensure_seeded(db)
    rows = db.scalars(select(CompetitionFieldingRule).order_by(CompetitionFieldingRule.id.asc())).all()
    return [CompetitionRuleResponse.model_validate(r) for r in rows]


@router.post(
    "/validate-field",
    response_model=FieldValidationResponse,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("stadium_validate_field", max_requests=120, window_seconds=60)),
    ],
)
def validate_field_placement(
    req: FieldValidationRequest,
    batter_hand: str = Query("RHB", pattern="^(RHB|LHB)$"),
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, req.stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")
    return RulesEngine.validate_field(
        db,
        stadium,
        req.fielders,
        match_format=req.format,
        over_number=req.over_number,
        rule_code=req.rule_code,
        bowling_end=req.bowling_end,
        batter_hand=batter_hand,
    )


@router.post(
    "/recommend-field",
    response_model=FieldRecommendationResponse,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("stadium_recommend_field", max_requests=60, window_seconds=60)),
    ],
)
def recommend_dynamic_field(
    req: FieldRecommendationRequest,
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, req.stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")

    batsman_intel = (
        PlayerIntelService.analyze_batsman(db, req.striker_id) if req.striker_id else None
    )
    bowler_intel = (
        PlayerIntelService.analyze_bowler(db, req.bowler_id, batter_id=req.striker_id)
        if req.bowler_id
        else None
    )

    cfg = StadiumService.get_platform_config(db)
    w_speed = req.wind_speed_kmh
    w_dir = req.wind_direction_deg
    humidity = None
    cloud = None
    if w_speed is None or w_dir is None:
        weather = WeatherService.get_stadium_weather(stadium, provider_override=cfg.weather_provider)
        if w_speed is None:
            w_speed = weather.wind_speed_kmh
        if w_dir is None:
            w_dir = weather.wind_direction_deg
        humidity = weather.humidity_pct
        cloud = weather.cloud_cover_pct

    wind = WindAnalysisService.analyze(
        stadium,
        wind_speed_kmh=w_speed,
        wind_direction_deg=w_dir,
        humidity_pct=humidity,
        cloud_cover_pct=cloud,
        bowling_end=req.bowling_end,
        bowler_type=req.bowler_style,
    )

    fielders, summary, conf = FieldPlacementEngine.recommend(
        db,
        stadium,
        req,
        batsman_intel=batsman_intel,
        crosswind_kmh=wind.crosswind_kmh,
        tailwind_kmh=wind.tailwind_kmh,
    )
    validation = RulesEngine.validate_field(
        db,
        stadium,
        fielders,
        match_format=req.format,
        over_number=req.over_number,
        rule_code=req.rule_code,
        bowling_end=req.bowling_end,
        batter_hand=req.batter_hand,
    )
    bowling_plan = BowlingStrategyEngine.generate(
        stadium,
        req,
        fielders=fielders,
        wind=wind,
        batsman_intel=batsman_intel,
        bowler_intel=bowler_intel,
    )

    rrr: Optional[float] = None
    if req.target_score and req.innings_number == 2 and req.format.lower() in ("t20", "odi", "domestic"):
        max_overs = 20 if req.format.lower() in ("t20", "domestic") else 50
        overs_left = max(0.5, max_overs - (req.over_number - 1))
        rrr = round(max(0, req.target_score - req.current_score) / overs_left, 2)

    return FieldRecommendationResponse(
        stadium_id=stadium.id,
        stadium_name=stadium.name,
        format=req.format,
        strategy_mode=req.strategy_mode,
        bowling_end=req.bowling_end,
        batter_hand=req.batter_hand,
        required_run_rate=rrr,
        fielders=fielders,
        validation=validation,
        bowling_strategy=bowling_plan,
        wind_summary=wind,
        tactical_summary=summary,
        confidence_score=conf,
    )


# ── Saved Field Strategies ────────────────────────────────────────────────────

@router.get("/field-configs", response_model=List[FieldConfigSavedResponse])
def list_saved_field_configs(
    stadium_id: Optional[int] = Query(None),
    _: User = Depends(require_permission(Permission.SCOUTING_READ)),
    db: Session = Depends(get_db),
):
    stmt = select(FieldPlacementConfig)
    if stadium_id is not None:
        stmt = stmt.where(FieldPlacementConfig.stadium_id == stadium_id)
    rows = db.scalars(stmt.order_by(desc(FieldPlacementConfig.created_at)).limit(50)).all()
    return [FieldConfigSavedResponse.model_validate(r) for r in rows]


@router.post("/field-configs", response_model=FieldConfigSavedResponse, status_code=status.HTTP_201_CREATED)
def save_field_config(
    req: FieldConfigSaveRequest,
    request: Request,
    batter_hand: str = Query("RHB", pattern="^(RHB|LHB)$"),
    current_user: User = Depends(require_permission(Permission.SCOUTING_WRITE)),
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, req.stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")

    val = RulesEngine.validate_field(
        db,
        stadium,
        req.fielders,
        match_format=req.format,
        over_number=req.over_number,
        rule_code=req.rule_code,
        bowling_end=req.bowling_end,
        batter_hand=batter_hand,
    )
    if not val.is_legal:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Cannot save an illegal field placement violating cricket rules.",
                "violations": [v.model_dump() for v in val.violations],
            },
        )

    cfg = FieldPlacementConfig(
        name=req.name.strip(),
        stadium_id=req.stadium_id,
        format=req.format,
        strategy_mode=req.strategy_mode,
        rule_code=req.rule_code,
        batter_id=req.batter_id,
        bowler_id=req.bowler_id,
        bowling_end=req.bowling_end,
        innings_number=req.innings_number,
        over_number=req.over_number,
        current_score=req.current_score,
        wickets_lost=req.wickets_lost,
        target_score=req.target_score,
        fielders=[f.model_dump() for f in val.corrected_fielders or req.fielders],
        is_legal=val.is_legal,
        validation_summary={
            "rule": val.rule_applied.code,
            "inside_circle": val.inside_circle_count,
            "outside_circle": val.outside_circle_count,
        },
        tactical_summary=req.tactical_summary,
        created_by_user_id=current_user.id,
    )
    db.add(cfg)
    db.flush()

    AuditService.record(
        db,
        action="stadium.field_config.save",
        outcome="success",
        actor_user=current_user,
        target_type="FieldPlacementConfig",
        target_id=cfg.id,
        status_code=201,
        ip_address=get_client_ip(request),
        details={"stadium_id": req.stadium_id, "name": cfg.name, "strategy_mode": cfg.strategy_mode},
    )
    db.commit()
    db.refresh(cfg)
    return FieldConfigSavedResponse.model_validate(cfg)


@router.delete("/field-configs/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_field_config(
    config_id: int,
    request: Request,
    current_user: User = Depends(require_permission(Permission.SCOUTING_WRITE)),
    db: Session = Depends(get_db),
):
    cfg = db.get(FieldPlacementConfig, config_id)
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved strategy not found.")
    is_admin = current_user.role == UserRole.ADMIN or str(current_user.role) == UserRole.ADMIN.value
    if cfg.created_by_user_id is not None and cfg.created_by_user_id != current_user.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete another user's saved field configuration.",
        )
    db.delete(cfg)
    AuditService.record(
        db,
        action="stadium.field_config.delete",
        outcome="success",
        actor_user=current_user,
        target_type="FieldPlacementConfig",
        target_id=config_id,
        status_code=204,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return None


# ── Administrator Controls ────────────────────────────────────────────────────

@router.post("/admin/stadiums", response_model=StadiumProfileResponse, status_code=status.HTTP_201_CREATED)
def admin_create_stadium(
    payload: StadiumProfileCreate,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(StadiumProfile.id).where(StadiumProfile.code == payload.code)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Stadium code already exists.")
    created = StadiumService.create_stadium(db, payload)
    AuditService.record(
        db,
        action="admin.stadium.create",
        outcome="success",
        actor_user=admin_user,
        target_type="StadiumProfile",
        target_id=created.id,
        status_code=201,
        ip_address=get_client_ip(request),
        details={"code": created.code, "name": created.name},
        commit=True,
    )
    return StadiumProfileResponse.model_validate(created)


@router.patch("/admin/stadiums/{stadium_id}", response_model=StadiumProfileResponse)
def admin_update_stadium(
    stadium_id: int,
    payload: StadiumProfileUpdate,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    stadium = StadiumService.get_stadium(db, stadium_id)
    if not stadium:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stadium not found.")
    updated = StadiumService.update_stadium(db, stadium, payload)
    AuditService.record(
        db,
        action="admin.stadium.update",
        outcome="success",
        actor_user=admin_user,
        target_type="StadiumProfile",
        target_id=stadium_id,
        status_code=200,
        ip_address=get_client_ip(request),
        details={"updated_fields": list(payload.model_dump(exclude_unset=True).keys())},
        commit=True,
    )
    resp = StadiumProfileResponse.model_validate(updated)
    resp.historical_summary = StadiumService.get_historical_summary(db, updated)
    return resp


@router.patch("/admin/rules/{rule_code}", response_model=CompetitionRuleResponse)
def admin_update_fielding_rule(
    rule_code: str,
    payload: CompetitionRuleUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    StadiumService.ensure_seeded(db)
    rule = db.scalar(select(CompetitionFieldingRule).where(CompetitionFieldingRule.code == rule_code))
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Competition rule not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rule, k, v)
    AuditService.record(
        db,
        action="admin.rule.update",
        outcome="success",
        actor_user=admin_user,
        target_type="CompetitionFieldingRule",
        target_id=rule_code,
        status_code=200,
        ip_address=get_client_ip(request),
        details=payload.model_dump(exclude_unset=True),
    )
    db.commit()
    db.refresh(rule)
    return CompetitionRuleResponse.model_validate(rule)


@router.get("/admin/settings", response_model=PlatformConfigResponse)
def admin_get_platform_settings(
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    cfg = StadiumService.get_platform_config(db)
    settings = get_settings()
    return PlatformConfigResponse(
        key=cfg.key,
        weather_provider=cfg.weather_provider,
        cricket_data_provider=cfg.cricket_data_provider,
        live_match_provider=cfg.live_match_provider,
        ai_explanation_mode=cfg.ai_explanation_mode,
        weather_api_key_configured=bool((settings.OPENWEATHER_API_KEY or "").strip()),
        cricket_api_key_configured=bool((settings.CRICAPI_KEY or "").strip()),
        updated_at=cfg.updated_at,
    )


@router.patch("/admin/settings", response_model=PlatformConfigResponse)
def admin_update_platform_settings(
    payload: PlatformConfigUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    cfg = StadiumService.update_platform_config(db, payload, admin_user.id)
    AuditService.record(
        db,
        action="admin.platform_config.update",
        outcome="success",
        actor_user=admin_user,
        target_type="PlatformConfig",
        target_id="default",
        status_code=200,
        ip_address=get_client_ip(request),
        details=payload.model_dump(exclude_unset=True),
        commit=True,
    )
    settings = get_settings()
    return PlatformConfigResponse(
        key=cfg.key,
        weather_provider=cfg.weather_provider,
        cricket_data_provider=cfg.cricket_data_provider,
        live_match_provider=cfg.live_match_provider,
        ai_explanation_mode=cfg.ai_explanation_mode,
        weather_api_key_configured=bool((settings.OPENWEATHER_API_KEY or "").strip()),
        cricket_api_key_configured=bool((settings.CRICAPI_KEY or "").strip()),
        updated_at=cfg.updated_at,
    )
