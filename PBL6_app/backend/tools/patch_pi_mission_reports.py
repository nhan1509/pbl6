"""Run on Pi project root to add mission identity to result reports; no hardware I/O."""
from pathlib import Path
import ast
import shutil

path = Path('raspberry_pi/dieu_phoi/bo_dieu_phoi.py')
source = path.read_text(encoding='utf-8')
old = 'self.luu({"id": ma, "ket_qua": ket_qua or {}, "loi": loi})'
new = 'self.luu({"id": ma, "ma_chuyen": self.nv.ma_chuyen, "ket_qua": ket_qua or {}, "loi": loi})'
if new in source:
    print('Already patched; no changes.')
elif source.count(old) != 1:
    raise SystemExit('Source differs from reference; no changes. Send current _ket_qua implementation for review.')
else:
    modified = source.replace(old, new)
    ast.parse(modified)
    backup = path.with_suffix('.py.before_app_missions')
    if backup.exists():
        raise SystemExit('Backup exists; no changes. Review it before applying again.')
    shutil.copy2(path, backup)
    path.write_text(modified, encoding='utf-8')
    print('Patched result mission ID. Original backup:', backup)
