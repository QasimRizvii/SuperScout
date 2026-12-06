"""
SuperScout Backend — Phase 1 Data Centre API Endpoints
"""
import math
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_client_ip
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.data_centre import (
    CricsheetImportTriggerRequest,
    DataCentreOverviewResponse,
    DataImportRunItem,
    DataSourceItem,
    SeasonCoverageItem,
    ValidationSummaryResponse,
)
from app.services.auth.audit_service import AuditService
from app.services.auth.dependencies import require_permission, require_roles
from app.services.auth.permissions import Permission
from app.services.auth.rate_limiter import rate_limit
from app.services.data_centre_service import DataCentreService

router = APIRouter(prefix="/data-centre", tags=["Data Centre"])


@router.get("/overview", response_model=DataCentreOverviewResponse)
def get_data_centre_overview(
    _: User = Depends(require_permission(Permission.DATA_CENTRE_READ)),
    db: Session = Depends(get_db),
):
    return DataCentreService.get_overview(db)


@router.get("/sources", response_model=List[DataSourceItem])
def list_data_sources(
    _: User = Depends(require_permission(Permission.DATA_CENTRE_READ)),
    db: Session = Depends(get_db),
):
    return DataCentreService.list_sources(db)


@router.get("/coverage", response_model=List[SeasonCoverageItem])
def get_season_coverage(
    _: User = Depends(require_permission(Permission.DATA_CENTRE_READ)),
    db: Session = Depends(get_db),
):
    return DataCentreService.get_season_coverage(db)


@router.get("/imports", response_model=PaginatedResponse[DataImportRunItem])
def list_import_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None),
    _: User = Depends(require_permission(Permission.DATA_CENTRE_READ)),
    db: Session = Depends(get_db),
):
    items, total = DataCentreService.list_imports(
        db, page=page, page_size=page_size, status_filter=status_filter
    )
    return PaginatedResponse[DataImportRunItem](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/validation-summary", response_model=ValidationSummaryResponse)
def get_validation_summary(
    _: User = Depends(require_permission(Permission.DATA_CENTRE_READ)),
    db: Session = Depends(get_db),
):
    return DataCentreService.get_validation_summary(db)


@router.post(
    "/imports/cricsheet",
    response_model=DataImportRunItem,
    dependencies=[Depends(rate_limit("admin_cricsheet_import", max_requests=2, window_seconds=60))],
)
def trigger_cricsheet_import(
    payload: CricsheetImportTriggerRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Administrator-only endpoint to validate (dry_run=True) or execute Cricsheet IPL import.
    Enforces authenticated Administrator session, rate limiting, and audit logging.
    """
    if not payload.confirm_admin_action:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation flag (confirm_admin_action=true) is required.",
        )
    try:
        result = DataCentreService.trigger_cricsheet_import(
            db,
            dry_run=payload.dry_run,
            limit=payload.limit,
            triggered_by=admin_user.email,
        )
        AuditService.record(
            db,
            action="ingestion.cricsheet.trigger",
            outcome="success",
            actor_user=admin_user,
            target_type="DataImportRun",
            target_id=result.batch_id,
            status_code=200,
            ip_address=get_client_ip(request),
            details={
                "dry_run": payload.dry_run,
                "limit": payload.limit,
                "matches_inserted": result.matches_inserted,
                "matches_skipped": result.matches_skipped,
                "status": result.status,
            },
            commit=True,
        )
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

