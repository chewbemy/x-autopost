cd /opt/live-ai
export KOKORO_DIR=/opt/live-ai/kokoro
python3 -c "import onnxruntime as o; print('onnxruntime', o.__version__)" 2>&1 | tail -2
python3 -c "import av; print('av', av.__version__)" 2>&1 | tail -2
python3 -c "
from kokoro_onnx import Kokoro
k=Kokoro('kokoro/kokoro.onnx','kokoro/voices.bin'); a,sr=k.create('Hello my friend.',voice='bm_george',lang='en-gb'); print('voice ok',len(a))" 2>&1 | tail -4
ls -la kokoro
grep -c avx /proc/cpuinfo; grep -o 'avx[^ ]*' /proc/cpuinfo | sort -u | tr '\n' ' '
