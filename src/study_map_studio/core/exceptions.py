"""Domain exception hierarchy."""

from __future__ import annotations


class StudyMapError(Exception):
    """Base application error."""


class NotFoundError(StudyMapError):
    """Raised when a requested domain record does not exist."""


class ValidationError(StudyMapError):
    """Raised on invalid input or business rule violation."""


class DatabaseError(StudyMapError):
    """Raised on database integrity or persistence errors."""


class SchemaValidationError(ValidationError):
    """Raised when Mindmap JSON fails schema v1.0 validation."""
