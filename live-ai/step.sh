P=$(systemctl show -p MainPID --value live@rondanini); echo "pid $P since $(ps -o etime= -p $P)"
ps -o pid,pcpu,etime,args -p $P | cut -c1-120
ss -tnp | grep "pid=$P," | awk '{print $1,$3,$5}'
cat /proc/$P/io | grep -E "write_bytes|wchar"; sleep 5; cat /proc/$P/io | grep wchar
cat /opt/live/rondanini/fixed.conf; sed -E 's#(key|token)[^,]*#\1=<h>#g' /opt/live/rondanini/stillwave.conf | cut -c1-200
top -bn1 | head -14 | tail -8
