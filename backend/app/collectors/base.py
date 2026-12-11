"""Base collector interface and registry."""
import logging
from abc import ABC, abstractmethod
from typing import Any, Callable

from app.config import get_settings

COLLECTOR_REGISTRY: dict[str, "BaseCollector"] = {}

logger = logging.getLogger(__name__)


class CollectorError(RuntimeError):
    """Raised when a collector cannot obtain real data from the target system."""


def mock_or_raise(exc: Exception, mock_fn: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
    """Never silently substitute fabricated data for real evidence.

    By default a failed collection raises, which marks the collection job as failed.
    Sample data is only returned when ALLOW_MOCK_COLLECTORS is enabled (demo/dev),
    and it is always flagged with ``mock: True`` so it can never be mistaken for evidence.
    """
    if not get_settings().ALLOW_MOCK_COLLECTORS:
        raise CollectorError(f"Collection failed: {exc}") from exc

    logger.warning("ALLOW_MOCK_COLLECTORS is on; returning SAMPLE data after error: %s", exc)
    result = mock_fn(*args)
    result["mock"] = True
    result["summary"] = f"[SAMPLE DATA - NOT EVIDENCE] {result.get('summary', '')}"
    return result


def register_collector(collector_type: str):
    """Decorator to register a collector class in the global registry."""
    def decorator(cls):
        COLLECTOR_REGISTRY[collector_type] = cls()
        return cls
    return decorator


class BaseCollector(ABC):
    """Abstract base class for evidence collectors."""

    @abstractmethod
    async def collect(self, config: dict, credentials: dict | None = None) -> dict[str, Any]:
        """
        Run the collection and return result data.

        Returns a dict with:
          - status: "success" | "failure"
          - data: collected evidence payload
          - summary: human-readable summary
        """
        ...
