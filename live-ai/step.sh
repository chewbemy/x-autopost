cd /opt/live-ai
export KOKORO_DIR=/opt/live-ai/kokoro
timeout 200 python3 -W ignore -X faulthandler engine.py /opt/live-ai/coach --test 8 2>&1 | grep -v -i deprecat | tail -25
ls -la coach/test.mp4
