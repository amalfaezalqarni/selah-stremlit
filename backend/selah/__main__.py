"""python -m selah setup | serve | create-user"""
import argparse
import getpass
import logging
import os
import sys

from .config import Settings, load_env_file


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(prog="selah")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the web application")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8000))
    user = commands.add_parser("create-user", help="create an account (use this for the first supervisor)")
    user.add_argument("--username", required=True)
    user.add_argument("--name", required=True)
    user.add_argument("--role", choices=["supervisor", "employee"], required=True)
    commands.add_parser("setup", help="create the first supervisor if there is none")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = Settings()

    if args.command == "setup":
        from .auth import create_user
        from .db import Database
        db = Database(settings.data_dir / "selah.db")
        if db.one("SELECT 1 FROM users WHERE role='supervisor' AND active=1"):
            return
        print("\nFirst run: create the supervisor account.")
        while True:
            username = input("Username: ")
            name = input("Full name: ")
            password = getpass.getpass("Password (10+ characters, typing is hidden): ")
            if password != getpass.getpass("Repeat password: "):
                print("Passwords do not match, try again.")
                continue
            try:
                create_user(db, username, name, "supervisor", password)
                return
            except ValueError as exc:
                print(exc)

    if args.command == "create-user":
        from .auth import create_user
        from .db import Database
        password = os.environ.get("SELAH_PASSWORD")
        if not password:
            password = getpass.getpass("Password (10+ characters): ")
            if password != getpass.getpass("Repeat password: "):
                sys.exit("Passwords do not match")
        try:
            create_user(Database(settings.data_dir / "selah.db"), args.username, args.name, args.role, password)
        except ValueError as exc:
            sys.exit(str(exc))
        print(f"Created {args.role} '{args.username}'")
        return

    import uvicorn
    from .api import create_app
    missing = settings.missing_configuration()
    if missing:
        logging.warning("Analysis is not configured yet. Set in backend/.env: %s", ", ".join(missing))
    uvicorn.run(create_app(settings), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
