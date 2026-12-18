curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/configure-chiara.sh "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/configure-chiara.sh"
echo "configure-chiara.sh: $(wc -l < /opt/live-ai/configure-chiara.sh) lines"
