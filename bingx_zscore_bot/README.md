# BingX XAUT-USDT Z-score bot

This is the single-slot, one-way (`BOTH`) version. It is locked to the BingX VST demo endpoint and VST settlement; live trading is disabled. It targets 100x leverage (subject to the contract and configured cap), and uses a 60-minute return divided by 240-bar volatility. It attempts 10 bps take profit, 8 bps stop loss and a five-closed-bar time stop.

**Demo mode does not eliminate execution risk.** An entry is submitted before either protective order or local position state is saved. An error, timeout, or interruption can leave an untracked or unprotected position; a restart does not recover an exchange position when local state is empty. The bot also does not verify actual fills, exchange step sizes or minimum notional, and calculates brackets from the last close rather than the fill. Time stops depend on the process being online and receiving new candles.

Sizing uses 60% of available margin, capped by equity and the configured maximum notional. Unlike the supplied formula, zero available margin does not fall back to equity. At 100x, losses, fees, and slippage can be substantial. API behavior and risk controls require independent verification before even demo execution.

## Setup

1. Install Python 3.10+ and dependencies with `python -m pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` in this directory and enter a dedicated VST API key and secret locally. Grant only required read and perpetual-futures demo permissions. Never share credentials in chat or commit `.env`.
3. Keep `BINGX_DEMO=true`. Startup checks require credentials, a listed VST contract, a funded VST balance, successful leverage setup, and no exchange position when local state has none.
4. Confirm the BingX demo account is in One-Way mode and verify `XAUT-USDT` is available. If VST balance is zero, fund the demo account through BingX before launching.
5. From this directory, launch with `python bot.py`. This submits real orders to the **demo** account (`dry_run` defaults to `False`). Stop with Ctrl+C. Do not copy real-account credentials into this project.
