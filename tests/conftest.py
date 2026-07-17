"""Pytest configuration: put src/ on sys.path so tests import modules
exactly as Lambda does (flat package layout)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
