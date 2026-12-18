curl -s -H "Accept: application/vnd.github.raw" -o /opt/live-ai/configure.sh "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/configure.sh"
echo "configure.sh updated: $(wc -l < /opt/live-ai/configure.sh) lines"
