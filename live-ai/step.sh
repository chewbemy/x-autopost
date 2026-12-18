. /opt/live/rondanini.env
echo "host: $(echo $URL | cut -d/ -f3)"
for s in live@rondanini live@cohabiting; do P=$(systemctl show -p MainPID --value $s); a=$(grep wchar /proc/$P/io|awk '{print $2}'); sleep 5; b=$(grep wchar /proc/$P/io|awk '{print $2}'); echo "$s sent5s=$((b-a))"; done
ss -tn | grep -E ":1935|:443" | awk '{print $2,$3,$5}' | head
systemctl stop live@rondanini
timeout 25 ffmpeg -hide_banner -loglevel verbose -re -i /opt/live/rondanini/loop1080.mp4 -t 20 -c copy -f flv "$URL" 2>&1 | sed -E 's#rtmps?://[^ ]+#<rtmp>#g' | grep -viE "^ *(Stream|Metadata|encoder|handler|vendor|creation|major|minor|compatible|Duration|Input|Output)" | tail -12
systemctl start live@rondanini
