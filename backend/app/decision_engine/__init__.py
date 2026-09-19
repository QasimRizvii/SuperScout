"""
SuperScout Backend — Match Decision Engine Package

Exported foundational schemas and domain exceptions for Step 10.
"""

from app.decision_engine.exceptions import (
    DecisionEngineError,
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
    MatchupNotFoundError,
    InsufficientMatchupDataError,
    InsufficientBowlersError,
    InsufficientBattersError,
)
from app.decision_engine.schemas import (
    MatchContextInput,
    MatchContextSummary,
    MatchupQueryRequest,
    MatchupAnalysisResponse,
    BowlerOptionInput,
    BowlingTacticsRequest,
    BowlingOptionRecommendation,
    DisqualifiedBowlerInfo,
    BowlingTacticsResponse,
    BatterOptionInput,
    BattingTacticsRequest,
    BattingOptionRecommendation,
    BattingTacticsResponse,
    UnifiedTacticsRequest,
    UnifiedTacticsResponse,
)
from app.decision_engine.context import MatchContextEngine
from app.decision_engine.matchup import BatterBowlerMatchupEngine
from app.decision_engine.bowling_strategy import BowlingStrategyEngine
from app.decision_engine.batting_strategy import BattingStrategyEngine
from app.decision_engine.unified_recommendation import UnifiedRecommendationEngine

__all__ = [
    "MatchContextEngine",
    "BatterBowlerMatchupEngine",
    "BowlingStrategyEngine",
    "BattingStrategyEngine",
    "UnifiedRecommendationEngine",
    # Exceptions
    "DecisionEngineError",
    "InvalidMatchContextError",
    "UnsupportedMatchFormatError",
    "MatchupNotFoundError",
    "InsufficientMatchupDataError",
    "InsufficientBowlersError",
    "InsufficientBattersError",
    # Schemas
    "MatchContextInput",
    "MatchContextSummary",
    "MatchupQueryRequest",
    "MatchupAnalysisResponse",
    "BowlerOptionInput",
    "BowlingTacticsRequest",
    "BowlingOptionRecommendation",
    "DisqualifiedBowlerInfo",
    "BowlingTacticsResponse",
    "BatterOptionInput",
    "BattingTacticsRequest",
    "BattingOptionRecommendation",
    "BattingTacticsResponse",
    "UnifiedTacticsRequest",
    "UnifiedTacticsResponse",
]
