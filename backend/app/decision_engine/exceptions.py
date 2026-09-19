"""
SuperScout Backend — Match Decision Engine Exceptions

Custom domain exception classes for Match Intelligence & Tactical Decision Engine operations.
Includes explicit handling for invalid match contexts, unsupported formats, and insufficient matchup data.
"""

class DecisionEngineError(Exception):
    """Base exception for all decision engine errors."""
    def __init__(self, message: str = "An error occurred in the decision engine."):
        self.message = message
        super().__init__(self.message)


class InvalidMatchContextError(DecisionEngineError):
    """Raised when match context parameters violate cricket rules or format boundaries."""
    def __init__(self, message: str = "Invalid match context parameters provided."):
        super().__init__(message)


class UnsupportedMatchFormatError(DecisionEngineError):
    """Raised when an unsupported or unrecognized match format is provided."""
    def __init__(self, match_type: str):
        self.match_type = match_type
        message = f"Match format '{match_type}' is not supported by the decision engine."
        super().__init__(message)


class MatchupNotFoundError(DecisionEngineError):
    """Raised when batter or bowler ID cannot be found for matchup analysis."""
    def __init__(self, batter_id: int, bowler_id: int):
        self.batter_id = batter_id
        self.bowler_id = bowler_id
        message = f"Matchup query failed: Batter ID {batter_id} or Bowler ID {bowler_id} not found."
        super().__init__(message)


class InsufficientMatchupDataError(DecisionEngineError):
    """Raised when matchup statistics are unavailable or insufficient for evaluation."""
    def __init__(self, message: str = "Insufficient historical matchup data available for reliable projection."):
        super().__init__(message)


class InsufficientBowlersError(DecisionEngineError):
    """Raised when no eligible bowlers are available under quota/consecutive-over rules."""
    def __init__(self, message: str = "No eligible bowlers available for the current over."):
        super().__init__(message)


class InsufficientBattersError(DecisionEngineError):
    """Raised when no eligible batters are available in the squad/order."""
    def __init__(self, message: str = "No eligible batters available for entry."):
        super().__init__(message)
