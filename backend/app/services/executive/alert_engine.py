"""
Franchise Alert Engine for SuperScout Executive Intelligence.

Generates actionable alerts for critical squad gaps, budget risks, data trust warnings,
statistical anomalies, and duplicate records.
"""

from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.team import Team
from app.services.squad.squad_service import SquadIntelligenceService
from app.services.data_quality.data_quality_service import DataQualityService
from app.services.executive.schemas import FranchiseAlertItem, FranchiseAlertResponse
from app.services.executive.exceptions import ExecutiveResourceNotFoundException


class FranchiseAlertEngine:
    """
    Evaluates squad, auction, and data quality status to trigger executive alerts.
    """

    def __init__(self, db: Session):
        self.db = db
        self.squad_service = SquadIntelligenceService(db)
        self.quality_service = DataQualityService(db)

    def generate_alerts(self, team_id: int) -> FranchiseAlertResponse:
        """
        Generates franchise alerts for a team.
        """
        team = self.db.scalar(select(Team).where(Team.id == team_id))
        if not team:
            raise ExecutiveResourceNotFoundException(f"Team with ID {team_id} not found.")

        alerts: List[FranchiseAlertItem] = []

        # 1. Check Squad Gaps & Balance Alerts
        try:
            gaps = self.squad_service.identify_gaps(team_id)
            for gap in gaps:
                sev = gap.priority.upper() if hasattr(gap, "priority") else "WARNING"
                alerts.append(
                    FranchiseAlertItem(
                        alert_id=f"ALERT_GAP_{gap.gap_title.upper().replace(' ', '_')}",
                        severity=sev,
                        category="SQUAD",
                        title=f"Role Deficit: {gap.gap_title}",
                        description=f"Squad has a structural deficit: {gap.reason}",
                        evidence=[
                            f"Target Profile: {gap.target_player_profile}",
                            f"Priority: {gap.priority}",
                            gap.reason
                        ],
                        recommended_action=f"Prioritize recruiting a player matching profile '{gap.target_player_profile}'.",
                        confidence=92.0
                    )
                )
        except Exception:
            pass

        # 2. Check Data Quality / Trust Alerts
        try:
            report = self.quality_service.get_full_quality_report()
            if report.overall_score < 80.0:
                alerts.append(
                    FranchiseAlertItem(
                        alert_id="ALERT_DATA_QUALITY_LOW",
                        severity="WARNING" if report.overall_score >= 60.0 else "CRITICAL",
                        category="DATA_TRUST",
                        title="Sub-optimal Data Quality Index",
                        description=f"System data quality index is {report.overall_score:.1f}%. Some metrics are evaluated on incomplete player records.",
                        evidence=[
                            f"Overall Score: {report.overall_score:.1f}%",
                            f"Total consistency issues: {len(report.consistency_issues)}"
                        ],
                        recommended_action="Ingest official historic scorecards to improve evaluation accuracy.",
                        confidence=95.0
                    )
                )
        except Exception:
            pass

        # 3. Check Statistical Anomalies Alerts
        try:
            anomalies = self.quality_service.detect_anomalies()
            critical_anomalies = [a for a in anomalies if a.severity == "CRITICAL"]
            if critical_anomalies:
                alerts.append(
                    FranchiseAlertItem(
                        alert_id="ALERT_STATISTICAL_ANOMALY",
                        severity="WARNING",
                        category="PERFORMANCE",
                        title="Extreme Performance Anomalies Detected",
                        description=f"Detected {len(critical_anomalies)} critical statistical performance anomaly outliers in match data.",
                        evidence=[a.description for a in critical_anomalies[:3]],
                        recommended_action="Audit player match performances for contradictory or extreme stats.",
                        confidence=90.0
                    )
                )
        except Exception:
            pass

        # 4. Check Duplicate Candidate Alerts
        try:
            duplicates = self.quality_service.detect_duplicates(name_threshold=0.85)
            if duplicates:
                alerts.append(
                    FranchiseAlertItem(
                        alert_id="ALERT_DUPLICATE_CANDIDATES",
                        severity="INFO",
                        category="DATA_TRUST",
                        title="Duplicate Player Candidates Detected",
                        description=f"Detected {len(duplicates)} potential duplicate candidate player record pair(s).",
                        evidence=[f"{d.player1_name} (ID #{d.player1_id}) vs {d.player2_name} (ID #{d.player2_id}) - {d.similarity_score:.0f}% similarity" for d in duplicates[:2]],
                        recommended_action="Merge duplicate player records into single master player profile.",
                        confidence=85.0
                    )
                )
        except Exception:
            pass

        critical_c = sum(1 for a in alerts if a.severity == "CRITICAL")
        warning_c = sum(1 for a in alerts if a.severity == "WARNING")
        info_c = sum(1 for a in alerts if a.severity == "INFO")

        return FranchiseAlertResponse(
            total_alerts=len(alerts),
            critical_count=critical_c,
            warning_count=warning_c,
            info_count=info_c,
            alerts=alerts
        )
