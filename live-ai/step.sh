curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/engine.py "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/engine.py"
grep -c "llm empty" /opt/live-ai/engine.py
systemctl restart live-ai@chiara live-ai@coach; sleep 5; systemctl is-active live-ai@chiara live-ai@coach
