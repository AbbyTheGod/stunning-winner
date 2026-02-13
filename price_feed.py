import time
import requests
import logging
from config import BINANCE_KLINES_URL, BINANCE_TICKER_URL

logger = logging.getLogger(__name__)


def get_btc_price() -> float | None:
    """Get current BTC/USDT price from Binance."""
    try:
        resp = requests.get(BINANCE_TICKER_URL, params={"symbol": "BTCUSDT"}, timeout=10)
        resp.raise_for_status()
        return float(resp.json()["price"])
    except Exception as e:
        logger.error(f"Failed to get BTC price: {e}")
        return None


def get_btc_klines(interval: str = "1m", limit: int = 15) -> list[dict] | None:
    """
    Get recent BTC/USDT klines from Binance.
    Returns list of dicts with open, high, low, close, volume, close_time.
    """
    try:
        resp = requests.get(
            BINANCE_KLINES_URL,
            params={"symbol": "BTCUSDT", "interval": interval, "limit": limit},
            timeout=10,
        )
        resp.raise_for_status()
        klines = []
        for k in resp.json():
            klines.append({
                "open_time": k[0],
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "close_time": k[6],
            })
        return klines
    except Exception as e:
        logger.error(f"Failed to get BTC klines: {e}")
        return None


def compute_momentum(lookback_minutes: int = 15, threshold_pct: float = 0.05) -> str | None:
    """
    Compute momentum signal from recent BTC price action.
    Returns "UP", "DOWN", or None (no clear signal).

    Strategy: Compare price at lookback_minutes ago vs current.
    If change > threshold_pct%, signal UP.
    If change < -threshold_pct%, signal DOWN.
    """
    klines = get_btc_klines(interval="1m", limit=lookback_minutes)
    if not klines or len(klines) < 2:
        return None

    price_start = klines[0]["open"]
    price_end = klines[-1]["close"]
    pct_change = ((price_end - price_start) / price_start) * 100

    logger.info(
        f"Momentum: {price_start:.2f} -> {price_end:.2f} ({pct_change:+.4f}%) "
        f"over {lookback_minutes}m, threshold={threshold_pct}%"
    )

    if pct_change > threshold_pct:
        return "UP"
    elif pct_change < -threshold_pct:
        return "DOWN"
    return None
