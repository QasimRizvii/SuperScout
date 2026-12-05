"""
SuperScout Backend — Phase 1 Data Centre API Endpoints
"""
import math
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.data_centre import (
    CricsheetImportTriggerRequest,
    DataCentreOverviewResponse,
    DataImportRunItem,
    DataSourceItem,
    SeasonCoverageItem,
    ValidationSummaryResponse,
)
from app.services.data_centre_service import DataCentreService

router = APIRouter(prefix="/data-centre", tags=["Data Centre"])


@router.get("/overview", response_model=DataCentreOverviewResponse)
def get_data_centre_overview(db: Session = Depends(get_db)):
    return DataCentreService.get_overview(db)


@router.get("/sources", response_model=List[DataSourceItem])
def list_data_sources(db: Session = Depends(get_db)):
    return DataCentreService.list_sources(db)


@router.get("/coverage", response_model=List[SeasonCoverageItem])
def get_season_coverage(db: Session = Depends(get_db)):
    return DataCentreService.get_season_coverage(db)


@router.get("/imports", response_model=PaginatedResponse[DataImportRunItem])
def list_import_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None),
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
def get_validation_summary(db: Session = Depends(get_db)):
    return DataCentreService.get_validation_summary(db)


@router.post("/imports/cricsheet", response_model=DataImportRunItem)
def trigger_cricsheet_import(
    payload: CricsheetImportTriggerRequest,
    db: Session = Depends(get_db),
):
    """
    Admin-gated endpoint to validate (dry_run=True) or execute Cricsheet IPL import.
    Requires explicit confirm_admin_action=True until full Phase 2 RBAC auth is wired.
    """
    if not payload.confirm_admin_action:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit admin confirmation (confirm_admin_action=true) is required to run ingestion.",
        )
    try:
        return DataCentreService.trigger_cricsheet_import(
            db,
            dry_run=payload.dry_run,
            limit=payload.limit,
            triggered_by=payload.triggered_by,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

