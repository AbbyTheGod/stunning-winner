import logging
import time
import requests
from dataclasses import dataclass, field
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import OrderArgs, OrderType
from py_clob_client.order_builder.constants import BUY, SELL
from config import (
    POLYMARKET_HOST,
    CHAIN_ID,
    PRIVATE_KEY,
    FUNDER_ADDRESS,
    BET_SIZE_USDC,
    MIN_ODDS_THRESHOLD,
    MAX_ODDS_THRESHOLD,
    TAKE_PROFIT_MIN_PCT,
    TAKE_PROFIT_MAX_PCT,
    PROFIT_CHECK_INTERVAL_SECONDS,
)

logger = logging.getLogger(__name__)


@dataclass
class Position:
    condition_id: str
    token_id: str
    outcome: str
    entry_price: float
    size: float
    question: str
    neg_risk: bool = False
    tick_size: str = "0.01"


class PolymarketTrader:
    def __init__(self):
        self.client: ClobClient | None = None
        self.daily_pnl = 0.0
        self.trades_today = 0
        self._traded_markets: set[str] = set()
        self.open_positions: list[Position] = []

    def initialize(self):
        """Initialize the CLOB client with credentials."""
        if not PRIVATE_KEY:
            raise ValueError("PRIVATE_KEY not set in .env")

        if FUNDER_ADDRESS:
            self.client = ClobClient(
                POLYMARKET_HOST,
                key=PRIVATE_KEY,
                chain_id=CHAIN_ID,
                signature_type=2,
                funder=FUNDER_ADDRESS,
            )
        else:
            self.client = ClobClient(
                POLYMARKET_HOST,
                key=PRIVATE_KEY,
                chain_id=CHAIN_ID,
            )

        api_creds = self.client.create_or_derive_api_creds()
        self.client.set_api_creds(api_creds)
        logger.info("API credentials derived and set successfully")

    def get_price(self, token_id: str, side: str = "buy") -> float | None:
        """Get current price for a token from the CLOB."""
        try:
            resp = requests.get(
                f"{POLYMARKET_HOST}/price",
                params={"token_id": token_id, "side": side},
                timeout=10,
            )
            resp.raise_for_status()
            return float(resp.json().get("price", 0))
        except Exception as e:
            logger.error(f"Failed to get price for {token_id}: {e}")
            return None

    def get_orderbook(self, token_id: str) -> dict | None:
        """Fetch the orderbook for a token."""
        try:
            return self.client.get_order_book(token_id)
        except Exception as e:
            logger.error(f"Failed to get orderbook for {token_id}: {e}")
            return None

    def place_bet(self, market: dict, signal: str) -> dict | None:
        """
        Place a bet on a 5-minute BTC market based on momentum signal.
        Tracks the position for profit-taking.
        """
        if not self.client:
            logger.error("Client not initialized")
            return None

        condition_id = market.get("condition_id", "")
        if condition_id in self._traded_markets:
            logger.info(f"Already traded market {condition_id}, skipping")
            return None

        token_ids = market.get("token_ids", [])
        outcomes = market.get("outcomes", [])
        neg_risk = market.get("neg_risk", False)

        if len(token_ids) < 2 or len(outcomes) < 2:
            logger.warning(f"Market missing token_ids or outcomes: {market.get('question')}")
            return None

        target_idx = self._resolve_outcome_index(outcomes, signal)
        if target_idx is None:
            logger.warning(f"Cannot map signal '{signal}' to outcomes {outcomes}")
            return None

        target_token_id = token_ids[target_idx]
        target_outcome = outcomes[target_idx]

        price = self.get_price(target_token_id, "buy")
        if price is None:
            logger.warning("Could not fetch price, skipping trade")
            return None

        if price < MIN_ODDS_THRESHOLD or price > MAX_ODDS_THRESHOLD:
            logger.info(
                f"Price {price:.3f} outside range [{MIN_ODDS_THRESHOLD}, {MAX_ODDS_THRESHOLD}], skipping"
            )
            return None

        size = round(BET_SIZE_USDC / price, 2)
        if size < 1:
            logger.warning(f"Calculated size {size} too small, skipping")
            return None

        tick_size = self._get_tick_size(market)
        tick_val = float(tick_size)
        price = round(round(price / tick_val) * tick_val, len(tick_size.split(".")[-1]))

        logger.info(
            f"Placing BUY order: {target_outcome} @ {price}, "
            f"size={size}, market='{market.get('question')}'"
        )

        try:
            order_args = OrderArgs(
                price=price,
                size=size,
                side=BUY,
                token_id=target_token_id,
            )
            signed_order = self.client.create_order(order_args)
            resp = self.client.post_order(signed_order, OrderType.FOK)

            self._traded_markets.add(condition_id)
            self.trades_today += 1

            # Track the position for profit-taking
            self.open_positions.append(Position(
                condition_id=condition_id,
                token_id=target_token_id,
                outcome=target_outcome,
                entry_price=price,
                size=size,
                question=market.get("question", ""),
                neg_risk=neg_risk,
                tick_size=tick_size,
            ))
            logger.info(f"Position opened: {target_outcome} @ {price}, size={size}")
            logger.info(f"Order response: {resp}")
            return resp

        except Exception as e:
            logger.error(f"Failed to place order: {e}")
            return None

    def check_and_take_profits(self, dry_run: bool = False) -> list[dict]:
        """
        Check all open positions and sell if price has risen 10-20% above entry.
        Uses a graduated approach:
          - At TAKE_PROFIT_MIN_PCT (10%): sell half the position
          - At TAKE_PROFIT_MAX_PCT (20%): sell remaining position
        Returns list of sell results.
        """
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
                f"Position '{pos.outcome}' ({pos.question[:50]}): "
                f"entry={pos.entry_price:.3f}, now={current_price:.3f}, "
                f"PnL={pnl_pct:+.1f}%"
            )

            if pnl_pct >= TAKE_PROFIT_MAX_PCT:
                # Full exit at 20%+ profit
                sell_size = pos.size
                logger.info(
                    f"TAKE PROFIT (full): {pnl_pct:+.1f}% >= {TAKE_PROFIT_MAX_PCT}%, "
                    f"selling {sell_size} shares @ {current_price:.3f}"
                )
                result = self._sell_position(pos, sell_size, current_price, dry_run)
                if result:
                    profit = (current_price - pos.entry_price) * sell_size
                    self.daily_pnl += profit
                    results.append(result)
                    closed_indices.append(i)

            elif pnl_pct >= TAKE_PROFIT_MIN_PCT:
                # Partial exit at 10%+ profit - sell half
                sell_size = round(pos.size / 2, 2)
                if sell_size < 1:
                    sell_size = pos.size  # too small to split, sell all

                logger.info(
                    f"TAKE PROFIT (partial): {pnl_pct:+.1f}% >= {TAKE_PROFIT_MIN_PCT}%, "
                    f"selling {sell_size} of {pos.size} shares @ {current_price:.3f}"
                )
                result = self._sell_position(pos, sell_size, current_price, dry_run)
                if result:
                    profit = (current_price - pos.entry_price) * sell_size
                    self.daily_pnl += profit
                    results.append(result)
                    pos.size = round(pos.size - sell_size, 2)
                    if pos.size <= 0:
                        closed_indices.append(i)

        # Remove fully closed positions (reverse order to keep indices valid)
        for i in sorted(closed_indices, reverse=True):
            closed = self.open_positions.pop(i)
            logger.info(f"Position closed: {closed.outcome} ({closed.question[:50]})")

        return results

    def _sell_position(self, pos: Position, size: float, price: float, dry_run: bool = False) -> dict | None:
        """Place a SELL order for a position."""
        if dry_run:
            profit_pct = ((price - pos.entry_price) / pos.entry_price) * 100
            logger.info(
                f"[DRY RUN] Would SELL {size} '{pos.outcome}' @ {price:.3f} "
                f"(entry: {pos.entry_price:.3f}, profit: {profit_pct:+.1f}%)"
            )
            return {"dry_run": True, "side": "SELL", "size": size, "price": price}

        if not self.client:
            return None

        # Round price to tick size
        tick_val = float(pos.tick_size)
        price = round(round(price / tick_val) * tick_val, len(pos.tick_size.split(".")[-1]))

        try:
            order_args = OrderArgs(
                price=price,
                size=size,
                side=SELL,
                token_id=pos.token_id,
            )
            signed_order = self.client.create_order(order_args)
            resp = self.client.post_order(signed_order, OrderType.FOK)
            logger.info(f"Sell order response: {resp}")
            return resp
        except Exception as e:
            logger.error(f"Failed to sell position: {e}")
            return None

    def _get_tick_size(self, market: dict) -> str:
        """Extract tick size from market data."""
        raw_tick = market.get("tick_size")
        if raw_tick:
            tick_map = {1: "0.1", 2: "0.01", 3: "0.001", 4: "0.0001"}
            return tick_map.get(int(raw_tick), "0.01")
        return "0.01"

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

    def get_open_orders(self) -> list:
        try:
            return self.client.get_orders()
        except Exception as e:
            logger.error(f"Failed to get orders: {e}")
            return []

    def cancel_all_orders(self):
        try:
            self.client.cancel_all()
            logger.info("All orders cancelled")
        except Exception as e:
            logger.error(f"Failed to cancel all orders: {e}")

    def reset_daily_tracking(self):
        self.daily_pnl = 0.0
        self.trades_today = 0
        self._traded_markets.clear()
