"""Verify files intentionally kept byte-for-byte from autonomous_car."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / 'SOURCE_PROVENANCE.json').read_text())
for record in manifest['unchanged_control_files']:
    path = root / record['path']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256'], record['path']
print(f"PASS {len(manifest['unchanged_control_files'])} original source/header files unchanged")
