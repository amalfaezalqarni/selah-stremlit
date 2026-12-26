"""Permission-checked operations for the Streamlit interface."""
import re
import uuid
from pathlib import Path

from . import views
from .db import now

ALLOWED = {".wav", ".mp3", ".m4a"}
CALL_SQL = "SELECT c.*, u.name AS agent_name FROM calls c JOIN users u ON u.id=c.owner_id"


def active_user(db, user_id):
    return db.one("SELECT * FROM users WHERE id=? AND active=1", (user_id,)) if user_id else None


def calls(db, user) -> list[dict]:
    where, args = ("", ()) if user["role"] == "supervisor" else (" WHERE c.owner_id=?", (user["id"],))
    return [views.summary(r) for r in db.all(f"{CALL_SQL}{where} ORDER BY c.id DESC", args)]


def get_call(db, user, call_id):
    """The row, or None when it does not exist or belongs to someone else."""
    row = db.one(f"{CALL_SQL} WHERE c.id=?", (call_id,))
    if row and (user["role"] == "supervisor" or row["owner_id"] == user["id"]):
        return row
    return None


def save_upload(db, settings, user, filename: str, data: bytes, owner_id=None) -> int:
    name = re.sub(r"[\x00-\x1f\x7f]", "", Path(filename.replace("\\", "/")).name)[:200]
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED:
        raise ValueError("unsupported_format")
    if not data:
        raise ValueError("empty_file")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ValueError("file_too_large")
    owner = owner_id if user["role"] == "supervisor" and owner_id else user["id"]
    stored = uuid.uuid4().hex + suffix
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    (settings.audio_dir / stored).write_bytes(data)
    return db.run(
        "INSERT INTO calls(owner_id,uploaded_by,filename,stored_name,size,status,created_at) VALUES(?,?,?,?,?,?,?)",
        (owner, user["id"], name, stored, len(data), "uploaded", now()))


def delete_call(db, settings, user, call_id) -> bool:
    row = get_call(db, user, call_id)
    if not row or row["status"] in ("queued", "processing"):
        return False
    if user["role"] != "supervisor" and row["result"]:
        return False
    db.run("DELETE FROM calls WHERE id=?", (call_id,))
    (settings.audio_dir / row["stored_name"]).unlink(missing_ok=True)
    return True
