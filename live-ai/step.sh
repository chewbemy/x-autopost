curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/configure-seoyun.sh "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/configure-seoyun.sh"
echo "configure-seoyun.sh: $(wc -l < /opt/live-ai/configure-seoyun.sh) lines"
