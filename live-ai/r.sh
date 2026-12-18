#!/bin/bash
# fetch and run the latest step script (avoids typing symbols in the web console)
curl -s --location -o /tmp/step.sh "https://raw.githubusercontent.com/chewbemy/x-autopost/main/live-ai/step.sh?$(date +%s)"
clear; bash /tmp/step.sh 2>&1 | tail -40
