#!/bin/bash
# Usage:  bash configure-chiara.sh <token> <twitchchannel>   -> Chiara AI live on YouTube (chiara channel) + Twitch
#         bash configure-chiara.sh back                     -> back to the old chiara video loop
set -u
cd /opt/live-ai
if [ "${1:-}" = "back" ]; then
  systemctl disable --now live-ai@chiara; systemctl enable --now live@chiara
  systemctl --no-pager --lines=0 status live@chiara | grep Active; exit 0
fi
G="https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai"
mkdir -p /opt/live-ai/chiara
for f in character.json background.jpg closed.png talk.png blink.png; do
  curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/chiara/$f "$G/chiara/$f"
done
ls -la /opt/live-ai/chiara | tail -5
YT=$(. /opt/live/chiara.env; echo "$URL")
KEY=$(curl -s "https://live-setup.chewbemy.workers.dev/get?t=$1&n=twitch" | tr -d '\r\n ')
case "$KEY" in live_*) echo "twitch key: received"; TW="rtmp://live.twitch.tv/app/$KEY";; *) echo "twitch key: NOT received (YouTube only)"; TW="";; esac
umask 077
if [ -n "$TW" ]; then U="$YT|$TW"; else U="$YT"; fi
printf 'RTMP_URLS="%s"\nTWITCH_CHANNEL="%s"\n' "$U" "${2:-}" > /opt/live-ai/chiara.env
systemctl disable --now live@chiara 2>/dev/null
systemctl enable --now live-ai@chiara
sleep 30
systemctl --no-pager --lines=0 status live-ai@chiara | grep -E "Active|CPU"
journalctl -u live-ai@chiara --no-pager -n 10 -o cat | sed -E 's#rtmps?://[^ ]+#<rtmp>#g'
top -bn1 | head -11 | tail -5
