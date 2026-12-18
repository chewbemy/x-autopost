systemctl restart live@rondanini; sleep 20
P=$(systemctl show -p MainPID --value live@rondanini); echo "pid $P"
a=$(grep wchar /proc/$P/io | awk '{print $2}'); sleep 10; b=$(grep wchar /proc/$P/io | awk '{print $2}')
echo "bytes sent in 10s: $((b-a))"
journalctl -u live@rondanini --no-pager -n 5 -o cat | sed -E 's#rtmps?://[^ ]+#<rtmp>#g' | cut -c1-160
