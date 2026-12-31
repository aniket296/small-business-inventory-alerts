"""Real-time threshold monitor, 30-day runout forecaster, and native Windows audio alerter."""

from __future__ import annotations

import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Optional

from src.core.inventory_db import InventoryDatabase, utc_now_iso
from src.models.inventory_models import (
    AlertEvent,
    MovementType,
    ProductItem,
    RunoutForecast,
    StockStatus,
)

try:
    import winsound  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows fallback
    winsound = None  # type: ignore[assignment]


def default_windows_audio_player(severity: StockStatus) -> None:
    """Play distinct native Windows winsound beeps with graceful silent fallback."""
    if winsound is None:
        return
    try:
        if severity == StockStatus.OUT_OF_STOCK:
            winsound.Beep(1200, 130)
            winsound.Beep(1560, 180)
        elif severity == StockStatus.LOW_STOCK:
            winsound.Beep(880, 160)
    except Exception:
        # Silently fall back if no audio device / headless environment
        pass


class ThresholdAlertEngine:
    """Evaluates SKU reorder thresholds, forecasts stockout runout, and triggers audio chimes."""

    def __init__(
        self,
        db: InventoryDatabase,
        cooldown_sec: int = 60,
        audio_player: Optional[Callable[[StockStatus], None]] = None,
        time_provider: Optional[Callable[[], float]] = None,
    ) -> None:
        self.db = db
        self.cooldown_sec = max(int(cooldown_sec), 0)
        self._audio_player = audio_player or default_windows_audio_player
        self._time_provider = time_provider or time.monotonic
        self._last_chime_ts: Optional[float] = None

    def reset_cooldown(self) -> None:
        """Reset audio chime cooldown timestamp."""
        self._last_chime_ts = None

    def play_audio_chime(self, severity: StockStatus, muted: bool = False) -> bool:
        """Play severity-specific audio chime respecting mute flag and cooldown window."""
        if muted or severity == StockStatus.HEALTHY:
            return False

        now = self._time_provider()
        if (
            self._last_chime_ts is not None
            and (now - self._last_chime_ts) < self.cooldown_sec
        ):
            return False

        try:
            self._audio_player(severity)
        except Exception:
            return False

        self._last_chime_ts = now
        return True

    def evaluate_thresholds(
        self, trigger_audio: bool = True, muted: bool = False
    ) -> dict[str, Any]:
        """Scan active SKUs, persist deduplicated alert events, and optionally chime."""
        products = self.db.list_products(active_only=True)
        existing_unack = self.db.list_alert_events(unacknowledged_only=True)
        existing_keys = {(ev.product_id, ev.severity) for ev in existing_unack}

        low_stock_items: list[ProductItem] = []
        out_of_stock_items: list[ProductItem] = []
        new_alerts: list[AlertEvent] = []

        for item in products:
            if item.product_id is None:
                continue
            status = item.status
            if status == StockStatus.OUT_OF_STOCK:
                out_of_stock_items.append(item)
                if (item.product_id, StockStatus.OUT_OF_STOCK) not in existing_keys:
                    msg = (
                        f"CRITICAL: {item.sku} ({item.name}) is OUT OF STOCK "
                        f"(0 on hand; reorder point {item.reorder_point})."
                    )
                    created = self.db.insert_alert_event(
                        AlertEvent(
                            alert_id=None,
                            product_id=item.product_id,
                            sku=item.sku,
                            product_name=item.name,
                            severity=StockStatus.OUT_OF_STOCK,
                            qty_on_hand=item.qty_on_hand,
                            reorder_point=item.reorder_point,
                            message=msg,
                            acknowledged=False,
                            created_at=utc_now_iso(),
                        )
                    )
                    new_alerts.append(created)
                    existing_keys.add((item.product_id, StockStatus.OUT_OF_STOCK))
            elif status == StockStatus.LOW_STOCK:
                low_stock_items.append(item)
                if (item.product_id, StockStatus.LOW_STOCK) not in existing_keys:
                    msg = (
                        f"WARNING: {item.sku} ({item.name}) is LOW STOCK "
                        f"({item.qty_on_hand} left vs. reorder point {item.reorder_point})."
                    )
                    created = self.db.insert_alert_event(
                        AlertEvent(
                            alert_id=None,
                            product_id=item.product_id,
                            sku=item.sku,
                            product_name=item.name,
                            severity=StockStatus.LOW_STOCK,
                            qty_on_hand=item.qty_on_hand,
                            reorder_point=item.reorder_point,
                            message=msg,
                            acknowledged=False,
                            created_at=utc_now_iso(),
                        )
                    )
                    new_alerts.append(created)
                    existing_keys.add((item.product_id, StockStatus.LOW_STOCK))

        active_alerts = self.db.list_alert_events(unacknowledged_only=True)

        highest_severity: Optional[StockStatus] = None
        if out_of_stock_items:
            highest_severity = StockStatus.OUT_OF_STOCK
        elif low_stock_items:
            highest_severity = StockStatus.LOW_STOCK

        audio_played = False
        if trigger_audio and highest_severity is not None:
            audio_played = self.play_audio_chime(highest_severity, muted=muted)

        return {
            "low_stock_items": low_stock_items,
            "out_of_stock_items": out_of_stock_items,
            "new_alerts": new_alerts,
            "active_alerts": active_alerts,
            "audio_played": audio_played,
        }

    def compute_runout_forecasts(
        self, window_days: int = 30, as_of: Optional[date] = None
    ) -> list[RunoutForecast]:
        """Compute 30-day average daily outflow velocity and projected Days Until Stockout."""
        days = max(int(window_days), 1)
        ref_date = as_of or datetime.now(timezone.utc).date()
        since_date = ref_date - timedelta(days=days)
        since_iso = f"{since_date.isoformat()}T00:00:00Z"
        until_iso = f"{(ref_date + timedelta(days=1)).isoformat()}T00:00:00Z"

        products = self.db.list_products(active_only=True)
        suppliers = {s.supplier_id: s for s in self.db.list_suppliers()}
        movements = self.db.list_movements(since_iso=since_iso)

        outflow_by_product: dict[int, int] = defaultdict(int)
        for mov in movements:
            if mov.created_at and mov.created_at >= until_iso:
                continue
            if mov.movement_type in (MovementType.STOCK_OUT, MovementType.DAMAGED):
                outflow_by_product[mov.product_id] += abs(mov.qty_delta)

        forecasts: list[RunoutForecast] = []
        days_dec = Decimal(days)

        for item in products:
            if item.product_id is None:
                continue
            total_outflow = outflow_by_product.get(item.product_id, 0)
            raw_velocity = Decimal(total_outflow) / days_dec
            avg_daily_outflow = raw_velocity.quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

            if total_outflow <= 0:
                days_left: Optional[Decimal] = None
            elif item.qty_on_hand <= 0:
                days_left = Decimal("0.0")
            else:
                days_left = (Decimal(item.qty_on_hand) / raw_velocity).quantize(
                    Decimal("0.1"), rounding=ROUND_HALF_UP
                )

            supplier = suppliers.get(item.supplier_id) if item.supplier_id else None
            lead_time = supplier.lead_time_days if supplier is not None else 5
            at_risk = days_left is not None and days_left <= Decimal(lead_time)

            forecasts.append(
                RunoutForecast(
                    product_id=item.product_id,
                    sku=item.sku,
                    product_name=item.name,
                    qty_on_hand=item.qty_on_hand,
                    avg_daily_outflow=avg_daily_outflow,
                    days_until_stockout=days_left,
                    supplier_lead_time_days=lead_time,
                    lead_time_at_risk=at_risk,
                )
            )

        forecasts.sort(
            key=lambda f: (
                not f.lead_time_at_risk,
                f.days_until_stockout is None,
                f.days_until_stockout if f.days_until_stockout is not None else Decimal("999999"),
                f.sku,
            )
        )
        return forecasts
