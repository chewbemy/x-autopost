echo "== live@ unit"; sed -n '1,40p' /etc/systemd/system/live@.service
echo "== env shapes"; for f in /opt/live/8workouts.env /opt/live/8workouts-rumble.env; do echo $f; sed -E 's#(rtmps?://[^/]+/[^/]+/).*#\1***#; s#(DIR=).*#\1&#' $f; done
ls /opt/live | head -30
