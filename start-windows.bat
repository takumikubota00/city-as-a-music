@echo off
rem ダブルクリックで簡易サーバーを起動し、ブラウザで開きます。
cd /d "%~dp0"
start "" "http://localhost:8000/?q=full"
echo http://localhost:8000/ で開いています。
echo 終わるときはこのウィンドウで Ctrl + C を押してください。
python tools/serve.py 8000
