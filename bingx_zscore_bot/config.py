import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("true", "1", "yes", "on")


@dataclass(frozen=True)
class BotConfig:
    api_key: str = os.getenv("BINGX_API_KEY", "")
    secret_key: str = os.getenv("BINGX_SECRET_KEY", "")
    demo: bool = _env_bool("BINGX_DEMO", True)
    symbol: str = "XAUT-USDT"
    interval: str = "1m"
    settlement_currency: str = "VST" if _env_bool("BINGX_DEMO", True) else "USDT"
    lookback_bars: int = 60
    vol_window_bars: int = 240
    z_threshold: float = 2.0
    margin_fraction: float = 0.60
    leverage: int = 100
    max_leverage_cap: int = 100
    tp_pct: float = 0.0010
    sl_pct: float = 0.0008
    max_hold_bars: int = 5
    max_notional_usd: float = 100000.0
    recv_window_ms: int = 5000
    poll_seconds: float = 5.0
    dry_run: bool = False
    state_file: str = "bot_state.json"

    @property
    def base_url(self) -> str:
        return "https://open-api-vst.bingx.com" if self.demo else "https://open-api.bingx.com"
