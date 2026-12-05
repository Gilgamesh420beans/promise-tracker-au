import os
import tempfile

# Must run before any ptracker import: the database location is read at import time.
os.environ.setdefault("PT_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("PT_TODAY", "2026-12-01")
os.environ.pop("ANTHROPIC_API_KEY", None)
