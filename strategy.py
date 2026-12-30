from dataclasses import dataclass
from typing import Optional
import numpy as np


@dataclass(frozen=True)
class SignalResult:
    side: Optional[str]
    z_score: float
    r60: float
    sigma: float


def compute_zscore_signal(
    closed_closes: np.ndarray,
    lookback: int = 60,
    vol_window: int = 240,
    z_threshold: float = 2.0,
) -> SignalResult:
    """Causal return fade using closed candles ordered oldest to newest."""
    if len(closed_closes) < lookback + vol_window + 1:
        return SignalResult(side=None, z_score=0.0, r60=0.0, sigma=0.0)
    closes = np.asarray(closed_closes, dtype=float)
    prev_slice = closes[-vol_window - lookback : -lookback]
    curr_slice = closes[-vol_window:]
    r60_series = (curr_slice - prev_slice) / prev_slice
    r60_now = float(r60_series[-1])
    sigma = float(np.std(r60_series, ddof=1))
    if sigma <= 1e-12:
        return SignalResult(side=None, z_score=0.0, r60=r60_now, sigma=sigma)
    z = r60_now / sigma
    if z > z_threshold:
        return SignalResult(side="SELL", z_score=z, r60=r60_now, sigma=sigma)
    if z < -z_threshold:
        return SignalResult(side="BUY", z_score=z, r60=r60_now, sigma=sigma)
    return SignalResult(side=None, z_score=z, r60=r60_now, sigma=sigma)


def calculate_margin_order_size(
    equity: float,
    available_margin: float,
    entry_price: float,
    margin_fraction: float,
    leverage: int,
    max_notional_usd: float,
) -> float:
    """Single-slot margin sizing (60% of balance @ 100x in current config)."""
    if equity <= 0 or available_margin <= 0 or entry_price <= 0 or leverage <= 0:
        return 0.0
    margin_budget = min(equity, available_margin * margin_fraction)
    notional = min(margin_budget * leverage, max_notional_usd)
    return notional / entry_price
