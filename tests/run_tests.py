#!/usr/bin/env python3
"""Run the ConnectEd test suite (all tests, or the pytest arguments given)."""

import sys
import pytest

from pathlib import Path

if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[1]
    sys.exit(pytest.main(["--rootdir", str(repo), *(sys.argv[1:] or [str(repo / "tests")])]))
