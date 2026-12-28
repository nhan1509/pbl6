"""Update the existing web installation, retaining photos and the mission model."""
from pathlib import Path
import getpass
import hashlib
import paramiko
import shlex
from leaf_models import MODELS

root = Path(__file__).resolve().parents[1]
files = {f: root/f for f in ("scripts/leaf_models.py", "scripts/leaf_web.py",
                              "edge/src/pbl6_edge/vision/leaf_disease.py",
                              "web/leaf.html", "web/LEAF.md", "scripts/leaf_offline.sh")}
files.update({"edge/models/"+name: root/name for name in MODELS})
with paramiko.SSHClient() as client:
    client.load_host_keys(str(Path.home()/".ssh/known_hosts"))
    client.connect("tomato", username="pi", password=getpass.getpass(), timeout=10,
                   allow_agent=False, look_for_keys=False)
    def run(command):
        _, out, err = client.exec_command("set -eu; cd ~/PBL6-Leaf-Web; "+command, timeout=100)
        result = out.read().decode().strip()
        if out.channel.recv_exit_status():
            raise RuntimeError(result + err.read().decode())
        return result

    print(run("hostname; hostname -I; lsusb | grep -Ei '046d|4c4a' || true"), flush=True)
    staging = run("mktemp -d $HOME/PBL6-Leaf-Web/update.XXXXXXXX")
    with client.open_sftp() as sftp:
        for dest, src in files.items():
            remote = staging+"/"+src.name
            data = src.read_bytes()
            if dest.endswith(".sh"):
                data = data.replace(b"\r\n", b"\n")
            with sftp.open(remote, "wb") as f:
                f.write(data)
            assert run("sha256sum "+shlex.quote(remote)).split()[0] == hashlib.sha256(data).hexdigest()
    run("mkdir -p "+staging+"/backup; "+ "; ".join(
        f"if test -f {dest}; then cp {dest} {staging}/backup/{src.name}; fi; cp {staging}/{src.name} {dest}"
        for dest, src in files.items()))
    print("Backup:", staging+"/backup", flush=True)
    print(run("bash scripts/leaf_offline.sh"), flush=True)
    print(run("""source ~/.venv-leaf/bin/activate
python - <<'PY'
import json,sys
from urllib.request import urlopen
sys.path[:0]=['scripts','edge/src']
from leaf_models import MODELS
from pbl6_edge.vision.leaf_disease import LeafDiseaseDetector
assert json.load(urlopen('http://127.0.0.1:8088/history'))['models']==list(MODELS)
for name in MODELS:
    model=LeafDiseaseDetector('edge/models/'+name)
    detections,ms=model.infer_path('sample.jpg')
    print(name,model.size,len(detections),round(ms))
PY"""))
