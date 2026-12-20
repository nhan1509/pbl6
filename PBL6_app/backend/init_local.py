"""Create local credentials once. Never overwrite an existing environment file."""

import secrets
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

path = Path(__file__).parent / ".env"
if path.exists():
    print(".env đã tồn tại, giữ nguyên cấu hình.")
else:
    password = secrets.token_hex(24)
    path.write_text(
        f"DATABASE_URL=postgresql+psycopg://pbl6:{password}@127.0.0.1:15432/pbl6\n"
        f"POSTGRES_PASSWORD={password}\n"
        f"JWT_SECRET={secrets.token_hex(32)}\n"
        "ADMIN_EMAIL=admin@pbl6.local\n"
        f"ADMIN_PASSWORD={secrets.token_urlsafe(24)}\n"
        "MEDIA_ROOT=storage\n",
        encoding="utf-8",
    )
    print(
        "Đã tạo backend/.env với mật khẩu ngẫu nhiên. Xem file này để lấy tài khoản local."
    )
