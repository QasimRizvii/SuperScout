"""
System Data Quality Engine for SuperScout.

Aggregates entity completeness, cross-entity consistency, statistical anomaly detection,
duplicate detection, and relationship integrity into a comprehensive System Data Quality Report.
"""

from typing import Dict, List, Any
from sqlalchemy.orm import Session

from app.services.data_quality.completeness import CompletenessChecker
from app.services.data_quality.consistency import ConsistencyChecker
from app.services.data_quality.anomaly_detector import AnomalyDetector
from app.services.data_quality.duplicate_detector import DuplicateDetector
from app.services.data_quality.relationship_integrity import RelationshipIntegrityEngine
from app.services.data_quality.schemas import (
    DataQualityReportResponse,
    CompletenessReport,
    ConsistencyIssue,
    AnomalyReport,
    DuplicateCandidate,
    IntegrityIssue,
)


class DataQualityEngine:
    """
    Executes end-to-end data quality checks across the entire system database.
    """

    def __init__(self, db_session: Session):
        self.db = db_session
        self.completeness_checker = CompletenessChecker(db_session)
        self.consistency_checker = ConsistencyChecker(db_session)
        self.anomaly_detector = AnomalyDetector(db_session)
        self.duplicate_detector = DuplicateDetector(db_session)
        self.integrity_engine = RelationshipIntegrityEngine(db_session)

    def generate_full_report(self) -> DataQualityReportResponse:
        """
        Runs comprehensive data quality audits across all system entities.
        """
        # 1. Completeness Reports (preserving core + Phase 1 entities)
        player_comp = self.completeness_checker.check_player_completeness()
        match_comp = self.completeness_checker.check_match_completeness()
        perf_comp = self.completeness_checker.check_performance_completeness()
        venue_comp = self.completeness_checker.check_venue_completeness()
        innings_comp = self.completeness_checker.check_innings_completeness()

        completeness_reports: List[CompletenessReport] = [
            player_comp,
            match_comp,
            perf_comp,
            venue_comp,
            innings_comp,
        ]
        avg_completeness = sum(c.completeness_percentage for c in completeness_reports) / len(completeness_reports)

        # Core structural completeness excludes optional historical biographical metadata
        # (Cricsheet does not distribute DOB / batting_style / bowling_style / nationality)
        core_completeness = (
            (match_comp.completeness_percentage * 0.35)
            + (perf_comp.completeness_percentage * 0.30)
            + (innings_comp.completeness_percentage * 0.25)
            + (venue_comp.completeness_percentage * 0.10)
        )

        # 2. Consistency Issues
        consistency_issues: List[ConsistencyIssue] = self.consistency_checker.check_all_consistency()
        high_consistency = [i for i in consistency_issues if i.severity == "HIGH"]
        medium_consistency = [i for i in consistency_issues if i.severity != "HIGH"]

        # 3. Statistical Anomalies
        anomalies: List[AnomalyReport] = self.anomaly_detector.detect_all_anomalies()
        critical_anomalies = [a for a in anomalies if a.severity == "CRITICAL"]

        # 4. Duplicates (Players + Matches)
        duplicate_candidates: List[DuplicateCandidate] = self.duplicate_detector.find_duplicate_players()
        duplicate_matches = self.duplicate_detector.find_duplicate_matches()

        # 5. Relationship Integrity Issues
        integrity_issues: List[IntegrityIssue] = self.integrity_engine.check_all_integrity()

        # Scale-aware health score (0-100) so large historical corpora are graded fairly
        # while critical/high errors still reduce the score significantly.
        total_perf_base = max(1, perf_comp.total_records)
        deduction = (
            min(35.0, len(high_consistency) * 2.0)
            + min(10.0, len(medium_consistency) * 0.5)
            + min(15.0, (len(critical_anomalies) * 3.0) + (len(anomalies) / total_perf_base) * 20.0)
            + min(20.0, len(duplicate_candidates) * 4.0 + duplicate_matches.duplicate_pairs_found * 5.0)
            + min(30.0, len(integrity_issues) * 8.0)
        )
        overall_score = round(max(0.0, min(100.0, core_completeness - deduction)), 2)

        summary: Dict[str, Any] = {
            "overall_health_score": overall_score,
            "average_completeness_percentage": round(avg_completeness, 2),
            "core_structural_completeness_percentage": round(core_completeness, 2),
            "total_consistency_issues": len(consistency_issues),
            "critical_consistency_issues": len(high_consistency),
            "warning_consistency_issues": len(medium_consistency),
            "total_anomalies_detected": len(anomalies),
            "critical_anomalies_detected": len(critical_anomalies),
            "total_duplicate_candidates": len(duplicate_candidates),
            "duplicate_match_candidates": duplicate_matches.duplicate_pairs_found,
            "total_integrity_issues": len(integrity_issues),
            "health_grade": (
                "A" if overall_score >= 90
                else "B" if overall_score >= 75
                else "C" if overall_score >= 60
                else "D"
            ),
        }

        recommendations: List[str] = []
        if duplicate_candidates:
            recommendations.append(f"Review {len(duplicate_candidates)} duplicate candidate player records (no auto-merge applied)")
        if duplicate_matches.duplicate_pairs_found:
            recommendations.append(f"Review {duplicate_matches.duplicate_pairs_found} potential duplicate match records sharing date & teams")
        if integrity_issues:
            recommendations.append(f"Resolve {len(integrity_issues)} orphaned records violating foreign key integrity")
        if high_consistency:
            recommendations.append(f"Investigate {len(high_consistency)} critical cricket rule/score inconsistencies")
        if anomalies:
            recommendations.append(f"Inspect {len(anomalies)} statistical performance outliers (flagged without altering raw data)")
        if player_comp.completeness_percentage < 50.0:
            recommendations.append("Historical player bio fields (DOB, nationality, bat/bowl styles) require an authorized biographical enrichment source")

        return DataQualityReportResponse(
            overall_score=overall_score,
            completeness=completeness_reports,
            consistency_issues=consistency_issues,
            anomalies=anomalies,
            duplicate_candidates=duplicate_candidates,
            integrity_issues=integrity_issues,
            summary=summary,
            recommendations=recommendations,
        )
