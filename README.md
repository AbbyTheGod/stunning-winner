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
git clone https://github.com/YOUR_USERNAME/polymarket-btc-bot.git
cd polymarket-btc-bot
pip install -r requirements.txt
```

## Step 1: Paper Trade First (Recommended)

Paper trading uses **real Polymarket prices** but never submits actual orders. No wallet or keys needed. This is how you validate the strategy before risking real money.

```bash
python bot.py --paper
```

What happens:
- Bot fetches live BTC prices from Binance every 30 seconds
- Computes momentum signal (UP/DOWN/neutral)
- Finds active 5-minute BTC markets on Polymarket
- Simulates buying the predicted outcome at the real market price
- Monitors positions every 5 seconds, sells at 10% (half) and 20% (full) profit
- Logs every trade to `paper_trades.csv` with timestamps, prices, and P&L
- Prints a session summary (win rate, total P&L) when you hit Ctrl+C

Example output:
```
[PAPER] BUY Up x10.2 @ 0.490 ($5.00) | Bitcoin Up or Down - Feb 13, 11:10PM-11:15PM ET
[PAPER] Up (Bitcoin Up or Down...): 0.490 -> 0.540 (+10.2%)
[PAPER] SELL (partial) Up x5.1 @ 0.540 | PnL: +$0.26 (+10.2%) | Total: +$0.26
[PAPER] Up (Bitcoin Up or Down...): 0.490 -> 0.590 (+20.4%)
[PAPER] SELL (full) Up x5.1 @ 0.590 | PnL: +$0.51 (+20.4%) | Total: +$0.77
```

Open `paper_trades.csv` in Excel/Google Sheets to review all trades:
```
timestamp,side,outcome,question,price,size,cost_or_proceeds,pnl,pnl_pct,cumulative_pnl
```

**Run paper trading for at least a few hours (ideally 24h+) before going live.** Check your win rate and P&L in the CSV to decide if the strategy works for you.

You can tweak parameters in `.env` (or `.env.example` defaults apply if no `.env` exists) and re-run paper trading to compare results:
- Lower `MOMENTUM_THRESHOLD_PERCENT` to trade more often
- Raise `TAKE_PROFIT_MIN_PCT` / `MAX_PCT` for bigger targets
- Adjust `BET_SIZE_USDC` to simulate different position sizes

## Step 2: Dry Run (Optional)

See what signals the bot generates without tracking any positions:

```bash
python bot.py --dry-run
```

## Step 3: Go Live

Once you're happy with paper trading results:

**a) Get your keys:**
1. Export your private key from [reveal.polymarket.com](https://reveal.polymarket.com) or your wallet (MetaMask, etc.)
2. Find your Polymarket proxy wallet address at [polymarket.com/settings](https://polymarket.com/settings)
3. Make sure you have USDC in your Polymarket wallet on Polygon

**b) Configure:**
```bash
cp .env.example .env
```
Edit `.env` and fill in:
```env
PRIVATE_KEY=0xYOUR_PRIVATE_KEY_HERE
FUNDER_ADDRESS=0xYOUR_PROXY_WALLET_HERE
BET_SIZE_USDC=1.0    # start small!
```

**c) Run:**
```bash
python bot.py
```

> **Start with `BET_SIZE_USDC=1.0`** (the minimum) for your first few live sessions. Scale up only after confirming it works as expected.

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
# 1. Paper trade first
cp .env.example .env
docker compose run bot python -u bot.py --paper
# Let it run for a while, then Ctrl+C and check paper_trades.csv

# 2. When ready for live, edit .env with your keys
nano .env

# 3. Start live bot in background
docker compose up -d
docker compose logs -f       # watch logs
docker compose down           # stop
```

### Systemd (Ubuntu/Debian)

```bash
# 1. Deploy and install
bash deploy.sh
sudo nano /opt/polymarket-bot/.env    # fill in keys

# 2. Paper trade first
sudo -u botuser /opt/polymarket-bot/venv/bin/python -u /opt/polymarket-bot/bot.py --paper
# Ctrl+C when done, review results

# 3. Start live bot as a service
sudo systemctl start polymarket-bot
sudo journalctl -u polymarket-bot -f  # watch logs
sudo systemctl stop polymarket-bot    # stop
```

## Requirements

- Python 3.9+
- No wallet needed for paper trading / dry-run
- For live trading: Polygon wallet with USDC, Polymarket account

## Disclaimer

This bot is for educational purposes. Trading on prediction markets involves risk. Use paper trading mode to evaluate the strategy before risking real funds. The authors are not responsible for any financial losses.
