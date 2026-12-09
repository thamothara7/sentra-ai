"""Shared domain exception types."""


class MalformedDocumentError(Exception):
    """Raised when document bytes, manifests, dates, tables, or assertions are malformed."""
