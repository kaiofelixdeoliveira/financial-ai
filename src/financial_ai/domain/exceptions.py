class ImmutabilityViolationError(Exception):
    """Raised when code attempts to modify an immutable record (audit_event, completed analysis)."""
