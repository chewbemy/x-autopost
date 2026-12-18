#!/bin/bash
# AI live engine (8workouts Coach, Chiara...) - install / update on the live server.
# Usage: curl -sfL <short-url> -o la.sh; bash la.sh
# Re-running it only updates the code and assets; it never touches running loop lives.
set -e
R=https://raw.githubusercontent.com/chewbemy/x-autopost/main/live-ai
D=/opt/live-ai
mkdir -p $D/kokoro $D/coach
echo "== packages"
export DEBIAN_FRONTEND=noninteractive
which ffmpeg >/dev/null 2>&1 && dpkg -s fonts-dejavu-core >/dev/null 2>&1 && dpkg -s python3-pip >/dev/null 2>&1 || {
  apt-get update -y -qq && apt-get install -y -qq ffmpeg python3-pip fonts-dejavu-core >/dev/null; }
python3 -c "import kokoro_onnx, av, PIL, numpy" 2>/dev/null || \
  pip3 install -q --break-system-packages kokoro-onnx av pillow numpy soundfile
echo "== voice model"
[ -s $D/kokoro/kokoro.onnx ] || curl -sfL -o $D/kokoro/kokoro.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx
[ -s $D/kokoro/voices.bin ] || curl -sfL -o $D/kokoro/voices.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
echo "== code"
curl -sfL -o $D/engine.py $R/engine.py
curl -sfL -o $D/configure.sh $R/configure.sh
for f in character.json closed.png talk.png blink.png; do curl -sfL -o $D/coach/$f $R/coach/$f; done
cat > /etc/systemd/system/live-ai@.service <<'UNIT'
[Unit]
Description=AI live %i
After=network-online.target
[Service]
EnvironmentFile=-/opt/reddit-alerts/env
EnvironmentFile=/opt/live-ai/%i.env
Environment=KOKORO_DIR=/opt/live-ai/kokoro
WorkingDirectory=/opt/live-ai
ExecStart=/usr/bin/python3 -W ignore /opt/live-ai/engine.py /opt/live-ai/%i
Restart=always
RestartSec=90
RuntimeMaxSec=42300
Nice=5
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
echo "== quick test (10 s, no streaming)"
cd $D && timeout 240 python3 -W ignore engine.py $D/coach --test 10 >/dev/null 2>&1 && ls -la $D/coach/test.mp4 | awk '{print "test video ok:", $5, "bytes"}' || echo "TEST FAILED"
echo "== current loop lives (keys hidden)"
for f in /opt/live/*.env; do [ -f "$f" ] && echo "$(basename $f): $(sed 's/=.*/=.../' $f | tr '\n' ' ')"; done
systemctl list-units 'live*' --all --no-pager --plain | grep -E 'live' | awk '{print $1, $3, $4}'
echo "== cpu"; nproc; uptime
echo "INSTALL DONE"
