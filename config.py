import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in ("true", "1", "yes", "on"):
        return True
    if value in ("false", "0", "no", "off"):
        return False
    raise ValueError(f"{name} must be a boolean value.")


@dataclass(frozen=True)
class BotConfig:
    api_key: str = os.getenv("BINGX_API_KEY", "")
    secret_key: str = os.getenv("BINGX_SECRET_KEY", "")
    demo: bool = _env_bool("BINGX_DEMO", True)
    symbol: str = "XAUT-USDT"
    interval: str = "5m"
    settlement_currency: str = "VST"
    lookback_bars: int = 60
    vol_window_bars: int = 240
    z_threshold: float = 1.6
    margin_fraction: float = 0.35
    leverage: int = 35
    max_leverage_cap: int = 100
    tp_pct: float = 0.0120
    sl_pct: float = 0.0030
    max_hold_bars: int = 18
    max_notional_usd: float = 5000.0
    recv_window_ms: int = 5000
    poll_seconds: float = 5.0
    bar_seconds: int = 300
    z_confirm_min: float = 0.8
    atr_max_pct: float = 0.0045
    trend_ema_period: int = 50
    allow_counter_trend: bool = False
    fee_rt_est: float = 0.0020
    min_tp_fee_mult: float = 2.0
    breakeven_trigger_pct: float = 0.0045
    dry_run: bool = False
    max_runtime_hours: float = 24.0
    state_file: str = "bot_state.json"

    def validate_for_trading(self) -> None:
        if not self.demo:
            raise RuntimeError("Live trading is disabled; set BINGX_DEMO=true to use VST demo.")
        if not self.api_key or not self.secret_key:
            raise RuntimeError("Set BINGX_API_KEY and BINGX_SECRET_KEY in your local .env file.")

    @property
    def base_url(self) -> str:
        return "https://open-api-vst.bingx.com"
