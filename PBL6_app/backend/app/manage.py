import argparse
import getpass
import sys

from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import User
from .security import passwords


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Quản lý tài khoản PBL6")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap-admin")
    create = commands.add_parser("create-user")
    create.add_argument("--email", required=True)
    create.add_argument(
        "--role", choices=["OWNER", "OPERATOR", "VIEWER"], default="VIEWER"
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        email = (
            (settings.admin_email if args.command == "bootstrap-admin" else args.email)
            .strip()
            .lower()
        )
        if db.scalar(select(User).where(User.email == email)):
            print("Tài khoản đã tồn tại. Không thay đổi mật khẩu.")
            return
        password = (
            settings.admin_password
            if args.command == "bootstrap-admin"
            else getpass.getpass("Mật khẩu: ")
        )
        if len(password) < 12 or len(password) > 256:
            parser.error("Mật khẩu phải dài từ 12 đến 256 ký tự.")
        user = User(
            email=email,
            role="ADMIN" if args.command == "bootstrap-admin" else args.role,
            password_hash=passwords.hash(password),
        )
        db.add(user)
        db.commit()
        print(f"Đã tạo tài khoản {email}, ID {user.id}.")


if __name__ == "__main__":
    main()
