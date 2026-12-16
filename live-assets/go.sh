#!/bin/bash
# Self-installing Rondanini 24/7 YouTube live. Usage: bash go.sh <STREAM_KEY>
KEY="${1:?manca la stream key}"
which ffmpeg >/dev/null 2>&1 || { apt-get update -y && apt-get install -y ffmpeg; }
curl -sfL https://raw.githubusercontent.com/chewbemy/x-autopost/main/live-assets/rondanini-live.mp4 -o /root/rondanini-live.mp4
cat > /etc/systemd/system/rondanini-live.service <<UNIT
[Unit]
Description=Rondanini Publishing live
After=network-online.target
[Service]
Restart=always
RestartSec=5
ExecStart=/bin/bash -c 'ffmpeg -stream_loop -1 -re -i /root/rondanini-live.mp4 -f lavfi -i anullsrc=channel_layout=stereo:sample_rate=44100 -map 0:v -map 1:a -vf scale=1280:720 -c:v libx264 -preset veryfast -b:v 2500k -maxrate 2500k -bufsize 5000k -pix_fmt yuv420p -g 120 -c:a aac -b:a 128k -f flv rtmp://a.rtmp.youtube.com/live2/$KEY'
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now rondanini-live
sleep 3
systemctl is-active rondanini-live
