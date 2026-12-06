from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
FIXED_NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
def clock() -> Any:
    return lambda: FIXED_NOW
