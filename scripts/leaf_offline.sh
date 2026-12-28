#!/bin/bash
set -eu
exec 2>&1
echo "Installing in $PWD"
lsusb | grep -Ei '4c4a|046d' || true
if [ ! -x "$HOME/.venv-leaf/bin/python" ]; then
    python3 -m venv --system-site-packages "$HOME/.venv-leaf"
fi
source "$HOME/.venv-leaf/bin/activate"
python -c 'import platform,sys; print(platform.machine(),sys.version)'
python -m pip install --disable-pip-version-check --no-index --find-links=leaf-wheels -r edge/requirements-leaf-inference.txt
python -c 'import cv2,onnxruntime;print("OpenCV",cv2.__version__,"ONNX Runtime",onnxruntime.__version__)'
if [ -f server.pid ]; then
    old=$(cat server.pid)
    if [[ "$old" =~ ^[1-9][0-9]*$ ]] && [ "$(readlink "/proc/$old/cwd")" = "$PWD" ] &&
       grep -zFxq scripts/leaf_web.py "/proc/$old/cmdline"; then
        kill -TERM "$old"
        for i in {1..30}; do
            kill -0 "$old" 2>/dev/null || break
            sleep 0.2
        done
    fi
fi
if curl -fsS --max-time 3 http://127.0.0.1:8088/history >/dev/null 2>&1; then
    echo "Port 8088 is still occupied. Check server.pid."
    exit 1
else
    nohup python -u scripts/leaf_web.py --host 0.0.0.0 >server.log 2>&1 </dev/null &
    pid=$!
    echo "$pid" > server.pid
    for i in {1..30}; do
        sleep 1
        if ! kill -0 "$pid" 2>/dev/null; then cat server.log; exit 1; fi
        if curl -fsS --max-time 2 http://127.0.0.1:8088/history >/dev/null 2>&1; then break; fi
    done
fi
curl -fsS --max-time 5 http://127.0.0.1:8088/history >/dev/null
echo "Web ready: http://tomato:8088"
hostname -I
echo "Select Jieli USB or Logitech BRIO in the web interface."
