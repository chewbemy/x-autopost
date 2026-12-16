#!/bin/bash
# Rondanini Publishing 24/7 YouTube loop. Usage: bash rondanini-live.sh <YOUTUBE_STREAM_KEY>
set -u
KEY="${1:?manca la stream key}"
cd ~
which ffmpeg >/dev/null 2>&1 || { apt-get update -y && apt-get install -y ffmpeg; }
curl -sfL -o rondanini-live.mp4 https://raw.githubusercontent.com/chewbemy/x-autopost/main/live-assets/rondanini-live.mp4
while true; do
  ffmpeg -stream_loop -1 -re -i rondanini-live.mp4 \
    -f lavfi -i anullsrc=channel_layout=stereo:sample_rate=44100 \
    -map 0:v -map 1:a -vf scale=1280:720 \
    -c:v libx264 -preset veryfast -b:v 2500k -maxrate 2500k -bufsize 5000k \
    -pix_fmt yuv420p -g 120 -c:a aac -b:a 128k -f flv \
    "rtmp://a.rtmp.youtube.com/live2/$KEY"
  echo "ffmpeg uscito, riavvio tra 5s"; sleep 5
done
