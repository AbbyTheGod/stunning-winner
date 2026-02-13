#!/usr/bin/env python3
"""
Polymarket 5-Minute Bitcoin Trading Bot

Modes:
  --paper    Paper trade with real prices, no wallet needed (recommended first)
  --dry-run  Log what would happen, no price tracking
  (default)  Live trading with real orders

Usage:
  pip install -r requirements.txt
  python bot.py --paper          # paper trade first
  python bot.py --dry-run        # just see signals
  python bot.py                  # live (needs .env with keys)
"""

import argparse
import logging
import signal
import sys
import time
from datetime import datetime, timezone

from config import (
    MOMENTUM_LOOKBACK_MINUTES,
    MOMENTUM_THRESHOLD_PERCENT,
    MAX_DAILY_LOSS_USDC,
    BET_SIZE_USDC,
    POLL_INTERVAL_SECONDS,
    TAKE_PROFIT_MIN_PCT,
    TAKE_PROFIT_MAX_PCT,
    PROFIT_CHECK_INTERVAL_SECONDS,
)
from market_scanner import find_active_5m_btc_markets
from price_feed import compute_momentum, get_btc_price

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", mode="a"),
    ],
)
logger = logging.getLogger("polymarket-bot")

shutdown_requested = False


def signal_handler(sig, frame):
    global shutdown_requested
    logger.info("Shutdown signal received, finishing current cycle...")
    shutdown_requested = True


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


def run_bot(mode: str = "live"):
    logger.info("=" * 60)
    logger.info("Polymarket 5-Minute BTC Bot Starting")
    logger.info(f"  Mode: {mode.upper()}")
    logger.info(f"  Bet size: ${BET_SIZE_USDC}")
    logger.info(f"  Max daily loss: ${MAX_DAILY_LOSS_USDC}")
    logger.info(f"  Momentum lookback: {MOMENTUM_LOOKBACK_MINUTES}m")
    logger.info(f"  Momentum threshold: {MOMENTUM_THRESHOLD_PERCENT}%")
    logger.info(f"  Take profit: {TAKE_PROFIT_MIN_PCT}%-{TAKE_PROFIT_MAX_PCT}%")
    logger.info(f"  Profit check interval: {PROFIT_CHECK_INTERVAL_SECONDS}s")
    logger.info("=" * 60)

    # Select trader based on mode
    if mode == "paper":
        from paper_trader import PaperTrader
        trader = PaperTrader()
        logger.info("Paper trading mode - using real prices, no orders submitted")
        logger.info("Trade log will be saved to paper_trades.csv")
    elif mode == "dry-run":
        from trader import PolymarketTrader
        trader = PolymarketTrader()
        logger.info("Dry-run mode - logging signals only")
    else:
        from trader import PolymarketTrader
        trader = PolymarketTrader()
        try:
            trader.initialize()
        except Exception as e:
            logger.error(f"Failed to initialize trader: {e}")
            logger.error("Check your PRIVATE_KEY and FUNDER_ADDRESS in .env")
            sys.exit(1)

    is_dry_run = mode == "dry-run"
    is_paper = mode == "paper"
    last_day = datetime.now(timezone.utc).date()
    cycle = 0

    while not shutdown_requested:
        cycle += 1
        now = datetime.now(timezone.utc)

        if now.date() != last_day:
            logger.info("New day - resetting daily tracking")
            if is_paper:
                trader.print_summary()
            trader.reset_daily_tracking()
            last_day = now.date()

        if trader.daily_pnl < -MAX_DAILY_LOSS_USDC:
            logger.warning(
                f"Daily loss limit reached (${trader.daily_pnl:.2f}), pausing until next day"
            )
            time.sleep(60)
            continue

        logger.info(f"--- Cycle {cycle} at {now.isoformat()} ---")

        btc_price = get_btc_price()
        if btc_price:
            logger.info(f"Current BTC price: ${btc_price:,.2f}")

        signal_dir = compute_momentum(
            lookback_minutes=MOMENTUM_LOOKBACK_MINUTES,
            threshold_pct=MOMENTUM_THRESHOLD_PERCENT,
        )

        if signal_dir is None:
            logger.info("No clear momentum signal, waiting for next cycle")
            # Still check open positions for profit even without new signal
            if hasattr(trader, 'open_positions') and trader.open_positions:
                _monitor_profits(trader, is_dry_run or is_paper)
            else:
                time.sleep(POLL_INTERVAL_SECONDS)
            continue

        logger.info(f"Momentum signal: {signal_dir}")

        markets = find_active_5m_btc_markets()
        if not markets:
            logger.info("No active 5M BTC markets found, waiting...")
            time.sleep(POLL_INTERVAL_SECONDS)
            continue

        logger.info(f"Found {len(markets)} tradeable markets")

        for market in markets:
            if shutdown_requested:
                break

            logger.info(f"Evaluating: {market['question']}")

            if is_dry_run:
                logger.info(
                    f"[DRY RUN] Would place {signal_dir} bet on "
                    f"'{market['question']}' with ${BET_SIZE_USDC}"
                )
                trader._traded_markets.add(market.get("condition_id", ""))
                break

            result = trader.place_bet(market, signal_dir)
            if result:
                logger.info(f"Trade executed: {result}")
                if not is_paper:
                    trader.daily_pnl -= BET_SIZE_USDC
                break

        # Monitor positions for profit-taking
        if hasattr(trader, 'open_positions') and trader.open_positions:
            _monitor_profits(trader, is_dry_run or is_paper)
        else:
            logger.info(f"Sleeping {POLL_INTERVAL_SECONDS}s until next cycle...")
            time.sleep(POLL_INTERVAL_SECONDS)

    # Shutdown
    logger.info("Bot shutting down gracefully")
    if is_paper:
        trader.print_summary()
    elif not is_dry_run and hasattr(trader, 'cancel_all_orders'):
        logger.info("Cancelling any remaining open orders...")
        trader.cancel_all_orders()


def _monitor_profits(trader, is_simulated: bool):
    """Poll positions for profit-taking between trade cycles."""
    logger.info(f"Monitoring {len(trader.open_positions)} open position(s)...")
    wait_elapsed = 0
    while wait_elapsed < POLL_INTERVAL_SECONDS and not shutdown_requested:
        sells = trader.check_and_take_profits(dry_run=is_simulated)
        for s in sells:
            logger.info(f"Profit taken: {s}")
        time.sleep(PROFIT_CHECK_INTERVAL_SECONDS)
        wait_elapsed += PROFIT_CHECK_INTERVAL_SECONDS


def main():
    parser = argparse.ArgumentParser(description="Polymarket 5M BTC Trading Bot")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--paper",
        action="store_true",
        help="Paper trade: real prices, simulated orders, CSV trade log",
    )
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run: log signals only, no simulated positions",
    )
    args = parser.parse_args()

    if args.paper:
        mode = "paper"
    elif args.dry_run:
        mode = "dry-run"
    else:
        mode = "live"

    run_bot(mode=mode)


if __name__ == "__main__":
    main()
