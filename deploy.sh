#!/bin/bash
# Deploy Polymarket Bot to a VPS (Ubuntu/Debian)
# Usage: scp -r polymarket-btc-bot/ user@your-vps:/opt/
#        ssh user@your-vps 'cd /opt/polymarket-btc-bot && bash deploy.sh'

set -e

APP_DIR="/opt/polymarket-bot"
SERVICE_NAME="polymarket-bot"

echo "=== Polymarket Bot VPS Deployment ==="

# 1. System deps
echo "[1/6] Installing system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y -qq python3 python3-venv python3-pip

# 2. Create bot user (if needed)
echo "[2/6] Setting up bot user..."
if ! id -u botuser &>/dev/null; then
    sudo useradd -r -s /bin/false -d $APP_DIR botuser
fi

# 3. Setup app directory
echo "[3/6] Setting up application..."
sudo mkdir -p $APP_DIR
sudo cp *.py requirements.txt $APP_DIR/
sudo chown -R botuser:botuser $APP_DIR

# 4. Create venv and install deps
echo "[4/6] Installing Python dependencies..."
sudo -u botuser python3 -m venv $APP_DIR/venv
sudo -u botuser $APP_DIR/venv/bin/pip install -q -r $APP_DIR/requirements.txt

# 5. Setup .env (prompt if missing)
if [ ! -f "$APP_DIR/.env" ]; then
    echo ""
    echo "=== .env not found ==="
    echo "Copy your .env file to $APP_DIR/.env before starting."
    echo "Example: sudo cp .env.example $APP_DIR/.env && sudo nano $APP_DIR/.env"
    echo ""
    sudo cp .env.example $APP_DIR/.env 2>/dev/null || true
    sudo chown botuser:botuser $APP_DIR/.env
    sudo chmod 600 $APP_DIR/.env
fi

# 6. Install systemd service
echo "[5/6] Installing systemd service..."
sudo cp polymarket-bot.service /etc/systemd/system/$SERVICE_NAME.service
sudo systemctl daemon-reload
sudo systemctl enable $SERVICE_NAME

echo "[6/6] Deployment complete!"
echo ""
echo "=== Next Steps ==="
echo "1. Edit your config:  sudo nano $APP_DIR/.env"
echo "2. Paper trade first: sudo systemctl stop $SERVICE_NAME"
echo "   Edit service to use --paper flag, then start"
echo "3. View logs:         sudo journalctl -u $SERVICE_NAME -f"
echo "   Or:                tail -f $APP_DIR/bot.log"
echo "4. Start bot:         sudo systemctl start $SERVICE_NAME"
echo "5. Check status:      sudo systemctl status $SERVICE_NAME"
echo "6. Stop bot:          sudo systemctl stop $SERVICE_NAME"
echo ""
echo "=== Quick Commands ==="
echo "Paper trade:  sudo -u botuser $APP_DIR/venv/bin/python -u $APP_DIR/bot.py --paper"
echo "Live trade:   sudo systemctl start $SERVICE_NAME"
