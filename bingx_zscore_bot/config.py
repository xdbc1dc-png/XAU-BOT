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
    interval: str = "1m"
    settlement_currency: str = "VST"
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

    def validate_for_trading(self) -> None:
        if not self.demo:
            raise RuntimeError("Live trading is disabled; set BINGX_DEMO=true to use VST demo.")
        if not self.api_key or not self.secret_key:
            raise RuntimeError("Set BINGX_API_KEY and BINGX_SECRET_KEY in your local .env file.")

    @property
    def base_url(self) -> str:
        return "https://open-api-vst.bingx.com"
