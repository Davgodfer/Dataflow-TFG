"""
Domain-level exceptions for the ingestion engine.
These are raised by service classes and caught by API views.
"""


class IngestionError(Exception):
    """Base exception for all ingestion engine errors."""


class UnsupportedFileFormat(IngestionError):
    """Raised when the uploaded file has an unsupported extension."""


class HeaderDetectionError(IngestionError):
    """Raised when no readable header row can be found in the file."""


class MappingError(IngestionError):
    """Raised when the provided mapping dict is invalid or incomplete."""


class ValidationFatal(IngestionError):
    """Raised when validation produces fatal errors that prevent import."""


class StorageError(IngestionError):
    """Raised when a file cannot be saved or resolved."""
