curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/engine.py "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/engine.py"
grep -c "tag:v" /opt/live-ai/engine.py
systemctl restart live-ai@coach; sleep 40
systemctl --no-pager --lines=0 status live-ai@coach | grep -E "Active|CPU"
journalctl -u live-ai@coach --no-pager -n 10 -o cat --since "-45s" | sed -E 's#rtmps?://[^ ]+#<rtmp>#g'
top -bn1 | head -10 | tail -4
