systemctl cat live@rondanini | grep -v '^#' | grep -E "Exec|Environment|Runtime" | sed -E 's#rtmps?://[^ ]+#<rtmp>#g' | cut -c1-200
ls -la /etc/systemd/system/live@rondanini.service.d/ 2>/dev/null
ls /opt/live/rondanini | head; sed -E 's#=.*rtmp.*#=<rtmp>#' /opt/live/rondanini.env | cut -c1-120
journalctl -u live@rondanini --no-pager -n 4 -o cat --since "-30min" | cut -c1-160
