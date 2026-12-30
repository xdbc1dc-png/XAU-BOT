import json
import logging
import os
import tempfile
import time
from typing import Any, Dict, List, Tuple
import numpy as np

from bingx_client import BingXClient, BingXError, floor_to_step, round_price
from config import BotConfig
from strategy import calculate_margin_order_size, compute_zscore_signal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
)
log = logging.getLogger("bingx-bot")


def parse_contract_specs(contracts: List[Dict[str, Any]], symbol: str) -> Tuple[int, float, int]:
    for c in contracts:
        if c.get("symbol") == symbol:
            price_prec = int(c.get("pricePrecision", 2))
            qty_prec = int(c.get("quantityPrecision", 4))
            qty_step = 10 ** (-qty_prec)
            max_lev = int(c.get("maxLeverage", 50))
            return price_prec, qty_step, max_lev
    return 2, 0.0001, 50


def extract_closed_candles(raw_klines: List[Dict[str, Any]]) -> List[Tuple[int, float]]:
    bars = []
    for k in raw_klines:
        if isinstance(k, dict):
            t = int(k.get("time", 0))
            c = float(k.get("close", 0.0))
        else:
            t = int(k[0])
            c = float(k[4])
        bars.append((t, c))
    bars.sort(key=lambda x: x[0])
    return bars[:-1] if len(bars) > 1 else []


def load_state(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    data.setdefault("last_closed_bar_ms", 0)
    data.setdefault("position", None)
    return data


def save_state_atomic(path: str, state: Dict[str, Any]) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".state_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass



def sync_consecutive_losses(client, cfg, state, log) -> None:
    import hmac, hashlib, urllib.parse, urllib.request
    now_ms = int(time.time() * 1000)
    start_ms = now_ms - 24 * 60 * 60 * 1000
    base = getattr(client, "base_url", None) or getattr(cfg, "base_url", "https://open-api-vst.bingx.com")
    key = getattr(client, "api_key", None) or getattr(cfg, "api_key", "")
    secret = getattr(client, "secret_key", None) or getattr(cfg, "secret_key", "")
    if not (key and secret):
        return
    params = {
        "symbol": cfg.symbol,
        "startTime": start_ms,
        "endTime": now_ms,
        "limit": 10,
        "timestamp": now_ms,
        "recvWindow": getattr(cfg, "recv_window_ms", 5000),
    }
    qs = urllib.parse.urlencode(sorted(params.items()))
    sig = hmac.new(secret.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url = f"{base}/openApi/swap/v2/trade/positionHistory?{qs}&signature={sig}"
    req = urllib.request.Request(url, headers={"X-BX-APIKEY": key})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            payload = json.loads(r.read().decode())
    except Exception as exc:
        log.warning("Could not sync positionHistory for loss breaker: %s", exc)
        return
    rows = payload.get("data") or []
    if not rows:
        return
    latest = rows[0]
    pos_id = str(latest.get("positionId") or "")
    if not pos_id or pos_id == state.get("last_counted_pos_id"):
        return
    net_pnl = float(latest.get("netProfit") or 0.0)
    prev = int(state.get("consecutive_losses", 0))
    state["consecutive_losses"] = (prev + 1) if net_pnl < 0 else 0
    state["last_counted_pos_id"] = pos_id
    log.info(
        "Synced posId=%s netProfit=%.4f -> consecutive_losses=%d",
        pos_id,
        net_pnl,
        state["consecutive_losses"],
    )

def run_bot(cfg: BotConfig) -> None:
    cfg.validate_for_trading()
    client = BingXClient(
        api_key=cfg.api_key,
        secret_key=cfg.secret_key,
        base_url=cfg.base_url,
        recv_window_ms=cfg.recv_window_ms,
    )

    contracts = client.get_contracts(cfg.symbol)
    if not any(c.get("symbol") == cfg.symbol for c in contracts):
        raise RuntimeError(f"{cfg.symbol} is not available on BingX VST demo.")
    price_prec, qty_step, contract_max_lev = parse_contract_specs(contracts, cfg.symbol)
    effective_lev = min(cfg.leverage, cfg.max_leverage_cap, contract_max_lev)
    balance = client.get_balance(cfg.settlement_currency)
    equity = float(balance.get("equity") or balance.get("balance") or 0.0)
    available_margin = float(balance.get("availableMargin") or 0.0)
    if equity <= 0 or available_margin <= 0:
        raise RuntimeError(
            "VST demo account has no usable balance. Fund the demo account, then restart."
        )

    # --- ONYX_24H_CAP ---
    import time as _time
    _run_started_mono = _time.monotonic()
    _max_runtime_sec = float(getattr(cfg, "max_runtime_hours", 24.0) or 0.0) * 3600.0
    log.info(
        "Starting BingX Bot | mode=%s | lev=%dx | margin=%.0f%% | TP=%.2f%% | SL=%.2f%% | hold=%dm",
        "VST_DEMO" if cfg.demo else "LIVE",
        effective_lev,
        cfg.margin_fraction * 100,
        cfg.tp_pct * 100,
        cfg.sl_pct * 100,
        cfg.max_hold_bars,
    )

    if not cfg.dry_run:
        try:
            for _side in ("LONG", "SHORT"):
                try:
                    client.set_leverage(cfg.symbol, effective_lev, side=_side)
                except Exception:
                    if _side == "LONG":
                        client.set_leverage(cfg.symbol, effective_lev, side="BOTH")
                        break
                    raise
        except BingXError as exc:
            raise RuntimeError(f"Could not set {effective_lev}x leverage; refusing to start.") from exc

    state = load_state(cfg.state_file)
    if state.get("position") is None:
        positions = client.get_positions(cfg.symbol)
        if any(abs(float(p.get("positionAmt", 0) or 0)) > 0 for p in positions):
            raise RuntimeError(
                f"An existing {cfg.symbol} position is open but absent from local state. "
                "Reconcile or close it before starting this bot."
            )

    while True:
        try:
            raw_klines = client.get_klines(
                symbol=cfg.symbol,
                interval=cfg.interval,
                limit=cfg.lookback_bars + cfg.vol_window_bars + 10,
            )
            closed_bars = extract_closed_candles(raw_klines)
            if not closed_bars:
                time.sleep(cfg.poll_seconds)
                continue

            latest_bar_ms = closed_bars[-1][0]
            if latest_bar_ms <= state["last_closed_bar_ms"]:
                time.sleep(cfg.poll_seconds)
                continue

            state["last_closed_bar_ms"] = latest_bar_ms
            closes = np.array([c for _, c in closed_bars], dtype=float)
            pos = state.get("position")

            if pos is not None and not cfg.dry_run:
                try:
                    exch_positions = client.get_positions(cfg.symbol)
                    has_open = any(abs(float(p.get("positionAmt", 0) or 0)) > 0 for p in exch_positions)
                    if not has_open:
                        log.info("Position closed on exchange; clearing state and cancelling leftover orders.")
                        client.cancel_all_orders(cfg.symbol)
                        sync_consecutive_losses(client, cfg, state, log)
                        state["position"] = None
                        pos = None
                except BingXError as exc:
                    log.warning("Position check failed: %s", exc)

            if pos is not None:
                pos["bars_held"] = int(pos.get("bars_held", 0)) + 1
                if pos["bars_held"] >= cfg.max_hold_bars:
                    close_side = "SELL" if pos["side"] == "BUY" else "BUY"
                    pos_side = pos.get("position_side") or ("LONG" if pos["side"] == "BUY" else "SHORT")
                    log.info("TIME STOP %s (%s) | qty=%g", pos["side"], pos_side, pos["qty"])
                    if not cfg.dry_run:
                        client.place_order(
                            symbol=cfg.symbol,
                            side=close_side,
                            order_type="MARKET",
                            quantity=pos["qty"],
                            position_side=pos_side,
                        )
                        client.cancel_all_orders(cfg.symbol)
                    state["position"] = None
                    pos = None
                if _max_runtime_sec > 0 and (_time.monotonic() - _run_started_mono) >= _max_runtime_sec:
                    save_state_atomic(cfg.state_file, state)
                    time.sleep(cfg.poll_seconds)
                    continue
                log.info("24h runtime lock reached (%.1f hours); stopping cleanly.", getattr(cfg, "max_runtime_hours", 24.0))
                break
            save_state_atomic(cfg.state_file, state)
                time.sleep(cfg.poll_seconds)
                continue

            sig = compute_zscore_signal(
                closed_closes=closes,
                lookback=cfg.lookback_bars,
                vol_window=cfg.vol_window_bars,
                z_threshold=cfg.z_threshold,
            )
            closes = [c for _, c in closed_bars]
            lb = getattr(cfg, "lookback_bars", 60)
            z_now = float(getattr(sig, "z_score", 0.0) or 0.0)
            z_prev = 0.0
            if len(closes) >= lb + 2:
                def _z_at(arr):
                    win = arr[-lb:]
                    mean = sum(win) / len(win)
                    var = sum((x - mean) ** 2 for x in win) / len(win)
                    std = math.sqrt(var)
                    return (arr[-1] - mean) / std if std > 0 else 0.0
                z_prev = _z_at(closes[:-1])
            atr_pct = (abs(closes[-1] - closes[-2]) / closes[-2]) if len(closes) >= 2 and closes[-2] else 0.0
            ema_n = getattr(cfg, "trend_ema_period", 50)
            if len(closes) >= ema_n + 2:
                k = 2.0 / (ema_n + 1.0)
                ema = closes[0]
                prev_ema = ema
                for c in closes[1:]:
                    prev_ema = ema
                    ema = c * k + ema * (1.0 - k)
                ema_slope = (ema - prev_ema) / ema if ema else 0.0
            else:
                ema_slope = 0.0
            raw_side = (sig.side or "").upper()
            gated_sig_side, gate_reason = evaluate_gated_signal(
                raw_side, z_now, z_prev, atr_pct, ema_slope, cfg
            )
            if raw_side in ("BUY", "SELL") and gated_sig_side == "FLAT":
                log.info(
                    "Gated %s -> FLAT (%s) | z_now=%+.3f z_prev=%+.3f atr=%.4f%%",
                    raw_side, gate_reason, z_now, z_prev, atr_pct * 100,
                )
                sig.side = None
            log.info(
                "Bar %d | close=%.2f | z60=%+.3f | sig=%s",
                latest_bar_ms, closes[-1], sig.z_score, sig.side or "FLAT",
            )
            if sig.side is None:
                save_state_atomic(cfg.state_file, state)
                time.sleep(cfg.poll_seconds)
                continue

            bal = client.get_balance(cfg.settlement_currency)
            equity = float(bal.get("equity") or bal.get("balance") or 0.0)
            avail = float(bal.get("availableMargin") or 0.0)
            entry_px = closes[-1]

            expected_rt_fee = getattr(cfg, "expected_round_trip_fee_pct", 0.0020)
            min_tp_pct = expected_rt_fee * 1.5
            if cfg.tp_pct <= min_tp_pct:
                log.warning(
                    "Skipping entry: tp_pct=%.4f%% <= fee floor %.4f%%",
                    cfg.tp_pct * 100,
                    min_tp_pct * 100,
                )
                save_state_atomic(cfg.state_file, state)
                time.sleep(cfg.poll_seconds)
                continue

            max_consec_losses = getattr(cfg, "max_consecutive_losses", 3)
            if int(state.get("consecutive_losses", 0)) >= max_consec_losses:
                log.warning(
                    "Circuit breaker active: consecutive_losses=%d >= %d",
                    int(state.get("consecutive_losses", 0)),
                    max_consec_losses,
                )
                save_state_atomic(cfg.state_file, state)
                time.sleep(cfg.poll_seconds)
                continue

            raw_qty = calculate_margin_order_size(
                equity=equity,
                available_margin=avail,
                entry_price=entry_px,
                margin_fraction=cfg.margin_fraction,
                leverage=effective_lev,
                max_notional_usd=cfg.max_notional_usd,
            )
            qty = floor_to_step(raw_qty, qty_step)
            if qty <= 0:
                save_state_atomic(cfg.state_file, state)
                time.sleep(cfg.poll_seconds)
                continue

            if sig.side == "BUY":
                tp_px = round_price(entry_px * (1.0 + cfg.tp_pct), price_prec)
                sl_px = round_price(entry_px * (1.0 - cfg.sl_pct), price_prec)
                close_side = "SELL"
                pos_side = "LONG"
            else:
                tp_px = round_price(entry_px * (1.0 - cfg.tp_pct), price_prec)
                sl_px = round_price(entry_px * (1.0 + cfg.sl_pct), price_prec)
                close_side = "BUY"
                pos_side = "SHORT"

            if not cfg.dry_run:
                client.place_order(
                    symbol=cfg.symbol,
                    side=sig.side,
                    order_type="MARKET",
                    quantity=qty,
                    position_side=pos_side,
                )
                client.place_order(
                    symbol=cfg.symbol,
                    side=close_side,
                    order_type="TAKE_PROFIT_MARKET",
                    quantity=qty,
                    position_side=pos_side,
                    stop_price=tp_px,
                )
                client.place_order(
                    symbol=cfg.symbol,
                    side=close_side,
                    order_type="STOP_MARKET",
                    quantity=qty,
                    position_side=pos_side,
                    stop_price=sl_px,
                )

            state["position"] = {
                "side": sig.side,
                "position_side": pos_side,
                "qty": qty,
                "entry_px": entry_px,
                "tp_px": tp_px,
                "sl_px": sl_px,
                "bars_held": 0,
                "opened_bar_ms": latest_bar_ms,
            }
            save_state_atomic(cfg.state_file, state)

        except Exception as exc:
            log.exception("Loop error: %s", exc)

        time.sleep(cfg.poll_seconds)


if __name__ == "__main__":
    run_bot(BotConfig())

# --- ONYX_GATE_HELPER ---
def _fee_floor_ok(cfg) -> bool:
    fee_rt = getattr(cfg, "fee_rt_est", 0.0020)
    mult = getattr(cfg, "min_tp_fee_mult", 2.0)
    return getattr(cfg, "tp_pct", 0.0) >= (fee_rt * mult)

def evaluate_gated_signal(raw_sig: str, z_now: float, z_prev: float, atr_pct: float, ema_slope: float, cfg):
    if raw_sig not in ("BUY", "SELL"):
        return "FLAT", "no_raw_sig"
    if not _fee_floor_ok(cfg):
        return "FLAT", "tp_below_fee_floor"
    z_min = getattr(cfg, "z_confirm_min", 0.8)
    if abs(z_now) < z_min:
        return "FLAT", "z_below_confirm"
    # Require Z-score to be rolling over / decelerating on fade entries
    if raw_sig == "SELL" and z_now >= z_prev:
        return "FLAT", "sell_not_rolling_over"
    if raw_sig == "BUY" and z_now <= z_prev:
        return "FLAT", "buy_not_rolling_over"
    atr_max = getattr(cfg, "atr_max_pct", 0.0)
    if atr_max > 0 and atr_pct > atr_max:
        return "FLAT", "atr_spike_block"
    if not getattr(cfg, "allow_counter_trend", True):
        if raw_sig == "SELL" and ema_slope > 0:
            return "FLAT", "uptrend_blocks_short"
        if raw_sig == "BUY" and ema_slope < 0:
            return "FLAT", "downtrend_blocks_long"
    return raw_sig, "gated_ok"
