#!/bin/bash
# ダブルクリックで簡易サーバーを起動し、ブラウザで開きます。
cd "$(dirname "$0")"
PORT=8000
while lsof -i :$PORT >/dev/null 2>&1; do PORT=$((PORT+1)); done
( sleep 1; open "http://localhost:$PORT/?q=full" ) &
echo "http://localhost:$PORT/ で開いています。"
echo "終わるときはこのウィンドウで Control + C を押してください。"
python3 tools/serve.py $PORT
