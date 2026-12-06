import os
import sys

os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("WORKER_ENABLED", "false")
# Tests must never depend on a reachable clamd (or on backend/.env, which
# pydantic-settings would otherwise load). Explicitly exported values win.
os.environ.setdefault("CLAMAV_HOST", "")
os.environ.setdefault("CLAMAV_REQUIRED", "false")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))