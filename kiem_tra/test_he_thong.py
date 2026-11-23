"""HTTP server + Pi mock thật, kiểm tra ảnh tự động lên server không bấm chụp."""

import unittest, subprocess, os, sys, time, json, urllib.request, tempfile, shutil
from pathlib import Path

R = Path(__file__).resolve().parents[1]


class TestE2E(unittest.TestCase):
    def test_web_auto(self):
        env = dict(os.environ, XE_TOKEN="test-01234567890123456789012345", XE_AI_MO_PHONG="1")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name) / "server"
        fixture = Path(tmp.name) / 'project'
        shutil.copytree(R/'cau_hinh', fixture/'cau_hinh')
        cam_cfg = json.loads((fixture/'cau_hinh/camera.json').read_text())
        cam_cfg['server'] = 'http://127.0.0.1:8080'
        (fixture/'cau_hinh/camera.json').write_text(json.dumps(cam_cfg))
        env.update(XE_DATA=str(data), XE_PI_DATA=str(Path(tmp.name) / "pi"),
                   XE_PORT="8080", XE_BIND="127.0.0.1")
        procs = []

        def api(path, x=None):
            req = urllib.request.Request(
                "http://127.0.0.1:8080" + path,
                data=json.dumps(x).encode() if x is not None else None,
                headers={"Authorization": "Bearer " + env["XE_TOKEN"]},
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                return json.load(r)

        try:
            procs.append(
                subprocess.Popen(
                    [sys.executable, "-m", "may_chu.chay_server"], cwd=R, env=env
                )
            )
            for _ in range(40):
                try:
                    api("/api/trang_thai")
                    break
                except Exception:
                    time.sleep(0.1)
            procs.append(
                subprocess.Popen(
                    [sys.executable, '-c',
                     "from raspberry_pi import main; from pathlib import Path; import sys; main.ROOT=Path(sys.argv[1]); sys.argv=['main','--che-do','mo-phong']; main.main()",
                     str(fixture)], cwd=R, env=env
                )
            )
            api("/api/lenh", {"loai": "DAT_Z_QUET", "z": 10})
            api("/api/lenh", {"loai": "BAT_DAU_CHUYEN", "tram": [f"tram_{i:02}" for i in range(1,7)]})
            for _ in range(600):
                jobs = api("/api/trang_thai")["jobs"]
                images = []
                for j in jobs:
                    if j["result"] and j["state"] == "XONG":
                        images += (
                            json.loads(j["result"]).get("ket_qua", {}).get("anh", [])
                        )
                ended=any(j['result'] and json.loads(j['result']).get('ket_qua',{}).get('ket_thuc_chuyen') for j in jobs)
                if len(images)==12 and ended:
                    break
                time.sleep(0.1)
            self.assertTrue(ended, 'Chưa hoàn tất END')
            self.assertEqual(len(images),12)
            for i in range(1,7):
                pair=[a for a in images if a['tram']==f'tram_{i:02}']
                self.assertEqual({a['ben'] for a in pair},{'phai','trai'})
            first = [a for a in images if a["tram"] == "tram_01"]
            self.assertEqual(len(first), 2)
            self.assertEqual([a["ben"] for a in sorted(first, key=lambda a:a["time"])], ["phai", "trai"])
            self.assertEqual({a["tu_the"]["z"] for a in first}, {10})
            self.assertEqual(len({a["ma_quet"] for a in first}), 1)
            self.assertTrue(all(a["mo_phong"] for a in first))
            # Simulate ACK loss and resend an already-completed image.
            import base64
            a = first[0]
            aid = a["anh_id"]
            jpeg = data / "anh" / (aid + ".jpg")
            res = api("/api/ket_qua", {"id": aid, "ket_qua": {"anh": [
                {**a, "anh_goc_base64": base64.b64encode(jpeg.read_bytes()).decode()}
            ]}})
            self.assertTrue(res["da_co"])
            self.assertEqual(next(j for j in api("/api/trang_thai")["jobs"] if j["id"] == aid)["state"], "XONG")
            for a in images:
                self.assertTrue(
                    (data / "anh" / (a["anh_id"] + ".jpg")).is_file()
                )
            api("/api/live/xem", {})
            jpeg = None
            for _ in range(30):
                try:
                    req = urllib.request.Request(
                        "http://127.0.0.1:8080/api/live/frame",
                        headers={"Authorization": "Bearer " + env["XE_TOKEN"]},
                    )
                    with urllib.request.urlopen(req, timeout=2) as res:
                        jpeg = res.read()
                    break
                except Exception:
                    time.sleep(0.1)
            self.assertTrue(jpeg.startswith(bytes([255, 216])))
        finally:
            for p in reversed(procs):
                p.terminate()
                p.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
