"""Local application layer connecting property identity to LPC records."""

from .resolver import get_property_context
from .schemas import PropertyContext

__all__ = ["get_property_context", "PropertyContext"]
