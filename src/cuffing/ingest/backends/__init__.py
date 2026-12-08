"""Concrete TrendsClient backends, keyed by the names used in settings.backend_order."""

from cuffing.ingest.backends.official import OfficialBackend

BACKENDS = {
    "official": OfficialBackend,
}

__all__ = ["BACKENDS", "OfficialBackend"]
