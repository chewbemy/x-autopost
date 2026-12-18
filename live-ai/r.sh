#!/bin/bash
# fetch and run the latest step script (GitHub API: no CDN cache; avoids typing symbols in the web console)
curl -s -H "Accept: application/vnd.github.raw" -o /tmp/step.sh "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/step.sh?ref=main&t=$(date +%s)"
clear; bash /tmp/step.sh "$@" 2>&1 | tail -45
