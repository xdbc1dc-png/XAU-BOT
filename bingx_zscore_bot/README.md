# BingX XAUT-USDT Z-score bot

This is the supplied single-slot, one-way (`BOTH`) version. It defaults to VST demo, targets 100x leverage (subject to the contract and configured cap), and uses a 60-minute return divided by 240-bar volatility. It attempts 10 bps take profit, 8 bps stop loss and a five-closed-bar time stop.

**Do not use this code for live trading as supplied.** An entry is submitted before either protective order or local position state is saved. An error, timeout, or interruption can leave an untracked or unprotected position; a restart does not recover an exchange position when local state is empty. The bot also does not verify actual fills, exchange step sizes or minimum notional, and calculates brackets from the last close rather than the fill. Time stops depend on the process being online and receiving new candles. Leverage-setting errors do not stop trading.

Sizing uses 60% of available margin, capped by equity and the configured maximum notional. Unlike the supplied formula, zero available margin does not fall back to equity. At 100x, losses, fees, and slippage can be substantial. API behavior and risk controls require independent verification before even demo execution.

## Setup

1. Install dependencies with `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and set dedicated VST credentials. Never commit credentials; rotate any key exposed in chat or screenshots.
3. Keep `BINGX_DEMO=true` and confirm one-way mode and contract availability on the exchange. `dry_run` defaults to `False`; it is a Python configuration field, not an environment variable.
4. Review and address the execution risks above before running `python bot.py`. Do not reuse the state file across different accounts, modes, or environments.
