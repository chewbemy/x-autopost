#!/bin/bash
# Usage:  bash configure-seoyun.sh <token> <twitchchannel>   -> Seo-yun AI live on YouTube (seoyun channel) + Twitch
#         bash configure-seoyun.sh back                     -> back to the old seoyun video loop
set -u
cd /opt/live-ai
if [ "${1:-}" = "back" ]; then
  systemctl disable --now live-ai@seoyun; exit 0
fi
G="https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai"
mkdir -p /opt/live-ai/seoyun
for f in character.json background.jpg closed.png talk.png blink.png; do
  curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/seoyun/$f "$G/seoyun/$f"
done
ls -la /opt/live-ai/seoyun | tail -5
KEY=$(curl -s "https://live-setup.chewbemy.workers.dev/get?t=$1&n=seoyun" | tr -d '\r\n ')
case "$KEY" in live_*) echo "twitch key: received"; TW="rtmp://live.twitch.tv/app/$KEY";; *) echo "twitch key: NOT received "; TW="";; esac
umask 077
U="$TW"; [ -z "$U" ] && { echo "no Twitch key, stop"; exit 1; }
printf 'RTMP_URLS="%s"\nTWITCH_CHANNEL="%s"\n' "$U" "${2:-}" > /opt/live-ai/seoyun.env
systemctl enable --now live-ai@seoyun
sleep 30
systemctl --no-pager --lines=0 status live-ai@seoyun | grep -E "Active|CPU"
journalctl -u live-ai@seoyun --no-pager -n 10 -o cat | sed -E 's#rtmps?://[^ ]+#<rtmp>#g'
top -bn1 | head -11 | tail -5
