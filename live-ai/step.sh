echo "== crontab"; crontab -l 2>/dev/null | grep -v '^#' | cut -c1-150
echo "== timers"; systemctl list-timers --all --no-pager | grep -v -E '^$' | cut -c1-150 | tail -12
echo "== rotate.sh"; head -25 /opt/live/rotate.sh | cut -c1-150
echo "== watchdog.sh"; head -15 /opt/live/watchdog.sh | cut -c1-150
