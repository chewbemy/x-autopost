#!/bin/bash
# fetch and run the latest step script (cache-busted)
curl -s -H "Accept: application/vnd.github.raw" -o /tmp/step.sh "https://api.github.com/repos/chewbemy/x-autopost/contents/live-ai/step.sh?t=$(date +%s%N)"
clear; bash /tmp/step.sh "$@" 2>&1 | tail -45
