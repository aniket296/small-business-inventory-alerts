"""Shared pytest fixtures for isolated SQLite inventory testing."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.models.inventory_models import StockStatus


class MockClock:
    """Deterministic monotonic clock for cooldown unit tests."""

    def __init__(self, initial: float = 1000.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def inventory_db(tmp_path: Path) -> Iterator[InventoryDatabase]:
    """Isolated temporary SQLite database with clean teardown."""
    db = InventoryDatabase(tmp_path / "test_inventory.db")
    yield db
    db.close()


@pytest.fixture
def inventory_engine(inventory_db: InventoryDatabase) -> InventoryEngine:
    return InventoryEngine(inventory_db)


@pytest.fixture
def mock_clock() -> MockClock:
    return MockClock()


@pytest.fixture
def audio_log() -> list[StockStatus]:
    return []


@pytest.fixture
def alert_engine(
    inventory_db: InventoryDatabase,
    audio_log: list[StockStatus],
    mock_clock: MockClock,
) -> ThresholdAlertEngine:
    return ThresholdAlertEngine(
        db=inventory_db,
        cooldown_sec=60,
        audio_player=lambda severity: audio_log.append(severity),
        time_provider=mock_clock,
    )


@pytest.fixture
def po_engine() -> PurchaseOrderEngine:
    return PurchaseOrderEngine()
