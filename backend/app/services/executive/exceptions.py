"""
SuperScout Backend — Executive Intelligence Exceptions
"""


class ExecutiveServiceError(Exception):
    """Base exception for executive intelligence service errors."""
    pass


class ExecutiveResourceNotFoundException(ExecutiveServiceError):
    """Raised when a requested resource (e.g. team/squad/player) is not found."""
    pass


class InvalidScenarioException(ExecutiveServiceError):
    """Raised when an executive scenario request is invalid or malformed."""
    pass
