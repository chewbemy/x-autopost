journalctl -u live-ai@chiara --no-pager -n 25 -o cat | sed -E 's#rtmps?://[^ ]+#<rtmp>#g' | cut -c1-200
grep -c ANTHROPIC_API_KEY /opt/reddit-alerts/env
