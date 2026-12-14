#!/bin/bash
# update the Reddit alerts bot on the server: no small-business subs, freelance + SaaS + freebies, poll 90 s, Apify every 30 min
set -e
cd /opt/reddit-alerts
cp bot.py bot.py.bak; cp config.json config.json.bak
B=https://raw.githubusercontent.com/chewbemy/x-autopost/main/reddit-alerts
curl -sfL "$B/bot.py" -o bot.py.new && curl -sfL "$B/config.json" -o config.json.new
python3 -m py_compile bot.py.new && python3 -c "import json;json.load(open('config.json.new'))"
mv bot.py.new bot.py; mv config.json.new config.json
systemctl restart reddit-alerts
sleep 8
systemctl is-active reddit-alerts
journalctl -u reddit-alerts -n 6 --no-pager -o cat
echo "AGGIORNATO"
