# Polymarket 5-Minute Bitcoin Trading Bot

Automated trading bot for [Polymarket's](https://polymarket.com) 5-minute Bitcoin "Up or Down" prediction markets. Uses a momentum-based strategy powered by real-time Binance BTC price data.

## How It Works

1. **Scans** Polymarket for active 5-minute BTC markets via the Gamma API
2. **Computes** BTC momentum from Binance 1-minute klines over a configurable lookback window
3. **Buys** the "Up" or "Down" outcome based on the momentum signal
4. **Monitors** positions and takes profit at 10% (partial) and 20% (full exit)
5. **Repeats** every 30 seconds with daily loss limits and duplicate trade prevention

## Quick Start

```bash
pip install -r requirements.txt

# 1. Paper trade first (no wallet needed, uses real prices)
python bot.py --paper

# 2. See signals without any trading
python bot.py --dry-run

# 3. Live trading (requires .env config)
cp .env.example .env
# Edit .env with your keys
python bot.py
```

## Configuration

Copy `.env.example` to `.env` and configure:

| Variable | Default | Description |
|----------|---------|-------------|
| `PRIVATE_KEY` | - | Polygon wallet private key (0x-prefixed) |
| `FUNDER_ADDRESS` | - | Polymarket proxy wallet address |
| `BET_SIZE_USDC` | 5.0 | USDC amount per trade |
| `MAX_DAILY_LOSS_USDC` | 25.0 | Stop trading after this daily loss |
| `MOMENTUM_LOOKBACK_MINUTES` | 15 | Minutes of price history for signal |
| `MOMENTUM_THRESHOLD_PERCENT` | 0.05 | Min % move to trigger a signal |
| `MIN_ODDS_THRESHOLD` | 0.35 | Don't buy below this price |
| `MAX_ODDS_THRESHOLD` | 0.65 | Don't buy above this price |
| `TAKE_PROFIT_MIN_PCT` | 10.0 | Sell half at this % profit |
| `TAKE_PROFIT_MAX_PCT` | 20.0 | Sell all at this % profit |

## Modes

| Mode | Command | Wallet Needed | Orders | Use Case |
|------|---------|--------------|--------|----------|
| Paper | `--paper` | No | Simulated | Test strategy with real prices |
| Dry Run | `--dry-run` | No | None | See signals only |
| Live | (default) | Yes | Real | Actual trading |

Paper trading saves all trades to `paper_trades.csv` with entry/exit prices and P&L.

## Project Structure

```
bot.py              # Main entry point and trading loop
config.py           # Configuration from .env
market_scanner.py   # Finds active 5M BTC markets via Gamma API
price_feed.py       # BTC price and momentum from Binance
trader.py           # Live trading via py-clob-client
paper_trader.py     # Paper trading with CSV trade log
```

## VPS Deployment

### Docker
```bash
cp .env.example .env && nano .env
docker compose up -d
docker compose logs -f
```

### Systemd (Ubuntu/Debian)
```bash
bash deploy.sh
sudo nano /opt/polymarket-bot/.env
sudo systemctl start polymarket-bot
sudo journalctl -u polymarket-bot -f
```

## Requirements

- Python 3.9+
- No wallet needed for paper trading / dry-run
- For live trading: Polygon wallet with USDC, Polymarket account

## Disclaimer

This bot is for educational purposes. Trading on prediction markets involves risk. Use paper trading mode to evaluate the strategy before risking real funds. The authors are not responsible for any financial losses.
