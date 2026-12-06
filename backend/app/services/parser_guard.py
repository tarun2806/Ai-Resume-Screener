"""Bounded execution guard for CPU-heavy document parsing/scoring.

Parsing untrusted uploads (PyMuPDF, python-docx, TF-IDF) can consume
unbounded CPU/memory. This module runs such work on a small dedicated
thread pool with a hard wall-clock timeout so a malicious or corrupt
document cannot exhaust the web server's worker threads.

Notes:
- The timeout abandons the result but cannot kill the thread; the bounded
  pool (parser_max_workers) caps concurrent parser executions.
- Timed-out tasks still occupy a worker until they finish; sustained abuse
  is additionally limited by upload rate limits.
"""
import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

from app.config import settings

log = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(
    max_workers=max(1, settings.parser_max_workers),
    thread_name_prefix="doc-parser",
)


class ParserTimeout(Exception):
    """Document processing exceeded PARSER_TIMEOUT_SECONDS."""


def run_cpu_task(fn, *args, timeout: float | None = None, **kwargs):
    """Run fn(*args, **kwargs) on the parser pool with a timeout.

    Raises ParserTimeout on expiry, or re-raises the task's own exception.
    """
    limit = timeout if timeout is not None else settings.parser_timeout_seconds
    future = _executor.submit(fn, *args, **kwargs)
    try:
        return future.result(timeout=limit)
    except FuturesTimeout as e:
        log.warning("document processing timed out after %.1fs", limit)
        raise ParserTimeout(f"Document processing timed out after {limit:.0f}s") from e
