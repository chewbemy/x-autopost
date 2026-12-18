#!/bin/bash
# Usage:  bash configure.sh <token>   -> switch 8workouts YouTube+Rumble from the video loop to the AI coach
#         bash configure.sh back      -> go back to the old video loop
set -u
cd /opt/live-ai
if [ "${1:-}" = "back" ]; then
  systemctl disable --now live-ai@coach
  systemctl enable --now live@8workouts live@8workouts-rumble
  systemctl --no-pager --lines=0 status live@8workouts live@8workouts-rumble | grep -E "Active|live@"
  exit 0
fi
YT=$(. /opt/live/8workouts.env; echo "$URL")
RU=$(. /opt/live/8workouts-rumble.env; echo "$URL")
API=""
if [ -n "${1:-}" ]; then
  API=$(curl -s "https://live-setup.chewbemy.workers.dev/get?t=$1&n=rumble" | tr -d '\r\n ')
  case "$API" in https://*) echo "rumble chat link: received";; *) echo "rumble chat link: NOT received (chat off, idle talk only)"; API="";; esac
fi
umask 077
printf 'RTMP_URLS="%s|%s"\nRUMBLE_API_URL="%s"\n' "$YT" "$RU" "$API" > /opt/live-ai/coach.env
echo "coach.env written ($(wc -c < coach.env) bytes)"
systemctl disable --now live@8workouts live@8workouts-rumble 2>/dev/null
systemctl daemon-reload
systemctl enable --now live-ai@coach
sleep 25
systemctl --no-pager --lines=0 status live-ai@coach | grep -E "Active|Memory|CPU"
journalctl -u live-ai@coach --no-pager -n 12 -o cat | sed -E 's#rtmps?://[^ ]+#<rtmp>#g; s#https://[^ ]*rumble[^ ]*#<rumble-api>#g'
echo "== cpu"; top -bn1 | head -12 | tail -6
