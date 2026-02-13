import os
from dotenv import load_dotenv

load_dotenv()

POLYMARKET_HOST = "https://clob.polymarket.com"
GAMMA_API_HOST = "https://gamma-api.polymarket.com"
CHAIN_ID = 137  # Polygon mainnet

PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")
FUNDER_ADDRESS = os.getenv("FUNDER_ADDRESS", "")

BET_SIZE_USDC = float(os.getenv("BET_SIZE_USDC", "5.0"))
MAX_DAILY_LOSS_USDC = float(os.getenv("MAX_DAILY_LOSS_USDC", "25.0"))

# Momentum strategy params
MOMENTUM_LOOKBACK_MINUTES = int(os.getenv("MOMENTUM_LOOKBACK_MINUTES", "15"))
MOMENTUM_THRESHOLD_PERCENT = float(os.getenv("MOMENTUM_THRESHOLD_PERCENT", "0.05"))

# Only trade when odds are between these bounds (avoid extreme prices)
MIN_ODDS_THRESHOLD = float(os.getenv("MIN_ODDS_THRESHOLD", "0.35"))
MAX_ODDS_THRESHOLD = float(os.getenv("MAX_ODDS_THRESHOLD", "0.65"))

# Profit-taking params
TAKE_PROFIT_MIN_PCT = float(os.getenv("TAKE_PROFIT_MIN_PCT", "10.0"))
TAKE_PROFIT_MAX_PCT = float(os.getenv("TAKE_PROFIT_MAX_PCT", "20.0"))
PROFIT_CHECK_INTERVAL_SECONDS = int(os.getenv("PROFIT_CHECK_INTERVAL_SECONDS", "5"))

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
BINANCE_TICKER_URL = "https://api.binance.com/api/v3/ticker/price"

POLL_INTERVAL_SECONDS = 30
