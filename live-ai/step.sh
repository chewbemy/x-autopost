for u in live@rondanini live@chiara live@cohabiting live@ember live@megaptera live-ai@coach live-ai@chiara live-ai@seoyun; do printf "%-22s %s\n" $u "$(systemctl is-active $u) $(systemctl is-enabled $u 2>/dev/null)"; done
journalctl -u live@rondanini --no-pager -n 8 -o short | sed -E 's#rtmps?://[^ ]+#<rtmp>#g' | cut -c1-160
tail -3 /opt/live/rotate.log
uptime; free -m | head -2
