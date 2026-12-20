"""Richiesta di taratura: capitale della simulazione (facoltativo, con limiti)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from iip.api.main import CalibrationRequest


def test_capital_is_optional_and_bounded() -> None:
    assert CalibrationRequest().capitale is None
    assert CalibrationRequest(capitale=50_000).capitale == 50_000
    with pytest.raises(ValidationError):
        CalibrationRequest(capitale=10)
