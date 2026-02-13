"""
Paper trading engine.
Uses real Polymarket market data and prices but never submits orders.
Tracks all trades in a CSV log and prints a running P&L summary.
"""

import csv
import os
import logging
from datetime import datetime, timezone
from dataclasses import dataclass, field

import requests
from config import (
    POLYMARKET_HOST,
    BET_SIZE_USDC,
    MIN_ODDS_THRESHOLD,
    MAX_ODDS_THRESHOLD,
    TAKE_PROFIT_MIN_PCT,
    TAKE_PROFIT_MAX_PCT,
)

logger = logging.getLogger(__name__)

TRADE_LOG_FILE = "paper_trades.csv"


@dataclass
class PaperPosition:
    condition_id: str
    token_id: str
    outcome: str
    entry_price: float
    size: float
    cost_basis: float
    question: str
    opened_at: str
    partially_sold: bool = False


class PaperTrader:
    """Simulates trading with real market prices, no wallet needed."""

    def __init__(self):
        self.open_positions: list[PaperPosition] = []
        self._traded_markets: set[str] = set()
        self.total_pnl = 0.0
        self.daily_pnl = 0.0
        self.trades_today = 0
        self.total_trades = 0
        self.wins = 0
        self.losses = 0
        self._init_trade_log()

    def _init_trade_log(self):
        if not os.path.exists(TRADE_LOG_FILE):
            with open(TRADE_LOG_FILE, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "timestamp", "side", "outcome", "question",
                    "price", "size", "cost_or_proceeds", "pnl", "pnl_pct",
                    "cumulative_pnl",
                ])

    def _log_trade(self, side: str, outcome: str, question: str,
                   price: float, size: float, cost: float,
                   pnl: float = 0.0, pnl_pct: float = 0.0):
        with open(TRADE_LOG_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now(timezone.utc).isoformat(),
                side, outcome, question[:80],
                f"{price:.4f}", f"{size:.2f}", f"{cost:.2f}",
                f"{pnl:.2f}", f"{pnl_pct:.1f}",
                f"{self.total_pnl:.2f}",
            ])

    def get_price(self, token_id: str, side: str = "buy") -> float | None:
        try:
            resp = requests.get(
                f"{POLYMARKET_HOST}/price",
                params={"token_id": token_id, "side": side},
                timeout=10,
            )
            resp.raise_for_status()
            return float(resp.json().get("price", 0))
        except Exception as e:
            logger.error(f"Failed to get price: {e}")
            return None

    def place_bet(self, market: dict, signal: str) -> dict | None:
        condition_id = market.get("condition_id", "")
        if condition_id in self._traded_markets:
            logger.info(f"[PAPER] Already traded {condition_id}, skipping")
            return None

        token_ids = market.get("token_ids", [])
        outcomes = market.get("outcomes", [])

        if len(token_ids) < 2 or len(outcomes) < 2:
            return None

        target_idx = self._resolve_outcome_index(outcomes, signal)
        if target_idx is None:
            return None

        target_token_id = token_ids[target_idx]
        target_outcome = outcomes[target_idx]

        price = self.get_price(target_token_id, "buy")
        if price is None:
            return None

        if price < MIN_ODDS_THRESHOLD or price > MAX_ODDS_THRESHOLD:
            logger.info(f"[PAPER] Price {price:.3f} outside range, skipping")
            return None

        size = round(BET_SIZE_USDC / price, 2)
        if size < 1:
            return None

        cost_basis = price * size

        pos = PaperPosition(
            condition_id=condition_id,
            token_id=target_token_id,
            outcome=target_outcome,
            entry_price=price,
            size=size,
            cost_basis=cost_basis,
            question=market.get("question", ""),
            opened_at=datetime.now(timezone.utc).isoformat(),
        )
        self.open_positions.append(pos)
        self._traded_markets.add(condition_id)
        self.trades_today += 1
        self.total_trades += 1

        self._log_trade("BUY", target_outcome, pos.question, price, size, cost_basis)

        logger.info(
            f"[PAPER] BUY {target_outcome} x{size} @ {price:.3f} "
            f"(${cost_basis:.2f}) | {market.get('question', '')[:60]}"
        )
        return {"paper": True, "side": "BUY", "outcome": target_outcome, "price": price, "size": size}

    def check_and_take_profits(self, dry_run: bool = False) -> list[dict]:
        if not self.open_positions:
            return []

        results = []
        closed_indices = []

        for i, pos in enumerate(self.open_positions):
            current_price = self.get_price(pos.token_id, "sell")
            if current_price is None:
                continue

            pnl_pct = ((current_price - pos.entry_price) / pos.entry_price) * 100

            logger.info(
                f"[PAPER] {pos.outcome} ({pos.question[:40]}): "
                f"{pos.entry_price:.3f} -> {current_price:.3f} ({pnl_pct:+.1f}%)"
            )

            if pnl_pct >= TAKE_PROFIT_MAX_PCT:
                result = self._paper_sell(pos, pos.size, current_price, "full")
                results.append(result)
                closed_indices.append(i)

            elif pnl_pct >= TAKE_PROFIT_MIN_PCT and not pos.partially_sold:
                sell_size = round(pos.size / 2, 2)
                if sell_size < 1:
                    sell_size = pos.size
                result = self._paper_sell(pos, sell_size, current_price, "partial")
                results.append(result)
                pos.size = round(pos.size - sell_size, 2)
                pos.partially_sold = True
                if pos.size <= 0:
                    closed_indices.append(i)

        for i in sorted(closed_indices, reverse=True):
            self.open_positions.pop(i)

        return results

    def _paper_sell(self, pos: PaperPosition, size: float, price: float, exit_type: str) -> dict:
        proceeds = price * size
        cost = pos.entry_price * size
        pnl = proceeds - cost
        pnl_pct = ((price - pos.entry_price) / pos.entry_price) * 100

        self.total_pnl += pnl
        self.daily_pnl += pnl
        if pnl >= 0:
            self.wins += 1
        else:
            self.losses += 1

        self._log_trade("SELL", pos.outcome, pos.question, price, size, proceeds, pnl, pnl_pct)

        logger.info(
            f"[PAPER] SELL ({exit_type}) {pos.outcome} x{size} @ {price:.3f} "
            f"| PnL: ${pnl:+.2f} ({pnl_pct:+.1f}%) | Total: ${self.total_pnl:+.2f}"
        )
        return {"paper": True, "side": "SELL", "exit_type": exit_type, "pnl": pnl, "pnl_pct": pnl_pct}

    def print_summary(self):
        total = self.wins + self.losses
        win_rate = (self.wins / total * 100) if total > 0 else 0
        logger.info("=" * 50)
        logger.info("[PAPER] SESSION SUMMARY")
        logger.info(f"  Total trades: {self.total_trades}")
        logger.info(f"  Closed: {total} (W:{self.wins} L:{self.losses})")
        logger.info(f"  Win rate: {win_rate:.1f}%")
        logger.info(f"  Open positions: {len(self.open_positions)}")
        logger.info(f"  Daily P&L: ${self.daily_pnl:+.2f}")
        logger.info(f"  Total P&L: ${self.total_pnl:+.2f}")
        logger.info(f"  Trade log: {TRADE_LOG_FILE}")
        logger.info("=" * 50)

    def _resolve_outcome_index(self, outcomes: list[str], signal: str) -> int | None:
        outcomes_lower = [o.lower().strip() for o in outcomes]
        if signal == "UP":
            for i, o in enumerate(outcomes_lower):
                if o in ("up", "yes", "above"):
                    return i
            return 0
        elif signal == "DOWN":
            for i, o in enumerate(outcomes_lower):
                if o in ("down", "no", "below"):
                    return i
            return 1 if len(outcomes) > 1 else None
        return None

    def cancel_all_orders(self):
        pass

    def reset_daily_tracking(self):
        self.daily_pnl = 0.0
        self.trades_today = 0
        self._traded_markets.clear()
