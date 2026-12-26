"""Password hashing, server-side sessions and login throttling."""
import base64
import hashlib
import hmac
import secrets
import threading
import time

from .db import Database, now

MIN_PASSWORD = 10
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=_N, r=_R, p=_P)
        return hmac.compare_digest(actual, base64.b64decode(digest))
    except ValueError:
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(16))


def create_user(db: Database, username: str, name: str, role: str, password: str) -> int:
    username, name = username.strip(), name.strip()
    if not username or not name:
        raise ValueError("Username and name are required")
    if role not in ("supervisor", "employee"):
        raise ValueError("Role must be supervisor or employee")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters")
    if db.one("SELECT 1 FROM users WHERE username=?", (username,)):
        raise ValueError("Username already exists")
    return db.run(
        "INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)",
        (username, name, role, hash_password(password), now()),
    )


def authenticate(db: Database, username: str, password: str):
    user = db.one("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),))
    # Hash even for unknown users so response time does not reveal which names exist.
    ok = verify_password(password, user["password_hash"] if user else _DUMMY_HASH)
    return user if user and ok else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Database, user_id: int, hours: int) -> str:
    token = secrets.token_urlsafe(32)
    db.run("DELETE FROM sessions WHERE expires_at<?", (time.time(),))
    db.run("INSERT INTO sessions VALUES(?,?,?)", (_token_hash(token), user_id, time.time() + hours * 3600))
    return token


def session_user(db: Database, token: str | None):
    if not token:
        return None
    return db.one(
        "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
        "WHERE s.token_hash=? AND s.expires_at>? AND u.active=1",
        (_token_hash(token), time.time()),
    )


def end_session(db: Database, token: str | None) -> None:
    if token:
        db.run("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))


class LoginThrottle:
    """Five failures per username and address lock that pair for 15 minutes."""

    def __init__(self, limit: int = 5, window: int = 900) -> None:
        self.limit, self.window = limit, window
        self._failures: dict[tuple, list[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, key: tuple) -> bool:
        with self._lock:
            recent = [t for t in self._failures.get(key, []) if t > time.time() - self.window]
            self._failures[key] = recent
            return len(recent) >= self.limit

    def fail(self, key: tuple) -> None:
        with self._lock:
            self._failures.setdefault(key, []).append(time.time())

    def reset(self, key: tuple) -> None:
        with self._lock:
            self._failures.pop(key, None)
