"""Loads testdata/<api>/<file>.json (cached). Safe to call at collection time."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

TESTDATA_DIR = Path(__file__).resolve().parent.parent / "testdata"


@lru_cache(maxsize=None)
def load_testdata(api: str, name: str = "expected_values") -> dict[str, Any]:
    return json.loads((TESTDATA_DIR / api / f"{name}.json").read_text(encoding="utf-8"))
