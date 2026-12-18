systemctl stop live@rondanini; echo stopped; sleep 75
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,sample_rate -of compact /opt/live/rondanini/loop1080.mp4 /opt/live/rondanini/audio.m4a 2>&1 | head
systemctl start live@rondanini; echo started; sleep 5; systemctl is-active live@rondanini
