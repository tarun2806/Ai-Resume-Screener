import os

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings

# Disabled in tests (RATE_LIMIT_ENABLED=false) since TestClient shares one bucket.
# RATE_LIMIT_STORAGE_URI selects a shared backend (e.g. redis://host:6379/0) so
# counters are shared across instances. Empty = per-process memory (single
# instance only). If the shared backend becomes unreachable, slowapi marks the
# storage dead and enforces the same limits against per-process memory until
# the backend recovers — requests are never failed open.
limiter = Limiter(
    key_func=get_remote_address,
    enabled=os.getenv("RATE_LIMIT_ENABLED", "true").lower() != "false",
    storage_uri=settings.rate_limit_storage_uri or None,
    in_memory_fallback_enabled=True,
)
