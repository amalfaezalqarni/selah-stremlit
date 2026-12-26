"""HTTP API. Every permission check happens here, on the server."""
import json
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import auth, views
from .config import Settings
from .db import Database, now
from .jobs import Jobs
from .pdf import build_pdf

COOKIE = "selah_session"
CSRF_HEADER = "x-selah-request"
ALLOWED = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}
CALL_SQL = "SELECT c.*, u.name AS agent_name FROM calls c JOIN users u ON u.id=c.owner_id"


class Login(BaseModel):
    username: str = Field(max_length=80)
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class NewUser(BaseModel):
    username: str = Field(max_length=80)
    name: str = Field(max_length=80)
    role: str
    password: str = Field(max_length=200)


class UserUpdate(BaseModel):
    active: bool | None = None
    password: str | None = Field(default=None, max_length=200)


class Analyze(BaseModel):
    agentSpeaker: str | None = Field(default=None, max_length=40)


class Annotation(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    time: float | None = None


class Flag(BaseModel):
    coachingFlag: bool


def public_user(user) -> dict:
    return {"id": user["id"], "username": user["username"], "name": user["name"], "role": user["role"],
            "active": bool(user["active"])}


def create_app(settings: Settings | None = None, jobs_factory=Jobs) -> FastAPI:
    settings = settings or Settings()
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.data_dir / "selah.db")
    jobs = jobs_factory(db, settings)
    throttle = auth.LoginThrottle()
    app = FastAPI(title="SELAH API", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db, app.state.jobs, app.state.settings = db, jobs, settings
    api = APIRouter(prefix="/api")

    @app.middleware("http")
    async def security(request: Request, call_next):
        unsafe = request.method not in ("GET", "HEAD", "OPTIONS")
        # Browsers cannot send a custom header cross-site without CORS approval, which is never given.
        if unsafe and request.url.path.startswith("/api/") and request.headers.get(CSRF_HEADER) != "1":
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > (settings.max_upload_mb + 1) * 1024 * 1024:
            return JSONResponse({"detail": "file_too_large"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def current_user(request: Request):
        user = auth.session_user(db, request.cookies.get(COOKIE))
        if not user:
            raise HTTPException(401, "not_signed_in")
        return user

    def supervisor(user=Depends(current_user)):
        if user["role"] != "supervisor":
            raise HTTPException(403, "forbidden")
        return user

    def get_call(call_id: int, user=Depends(current_user)):
        row = db.one(f"{CALL_SQL} WHERE c.id=?", (call_id,))
        # Same answer for "missing" and "not yours", so ids cannot be probed.
        if not row or (user["role"] != "supervisor" and row["owner_id"] != user["id"]):
            raise HTTPException(404, "not_found")
        return row

    def visible_calls(user) -> list[dict]:
        where, args = ("", ()) if user["role"] == "supervisor" else (" WHERE c.owner_id=?", (user["id"],))
        return [views.summary(r) for r in db.all(f"{CALL_SQL}{where} ORDER BY c.id DESC", args)]

    def detail(row) -> dict:
        out = views.summary(row)
        out["result"] = json.loads(row["result"]) if row["result"] and row["status"] == "completed" else None
        cached = json.loads(row["transcript"]) if row["transcript"] else None
        out["partialTranscript"] = cached["segments"] if cached and out["result"] is None else None
        out["annotations"] = [dict(a) for a in db.all(
            "SELECT a.id, a.time, a.text, a.created_at AS createdAt, u.name AS author FROM annotations a "
            "JOIN users u ON u.id=a.user_id WHERE a.call_id=? ORDER BY a.id", (row["id"],))]
        return out

    @api.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @api.post("/auth/login")
    def login(body: Login, request: Request, response: Response):
        key = (body.username.lower(), request.client.host if request.client else "")
        if throttle.blocked(key):
            raise HTTPException(429, "too_many_attempts")
        user = auth.authenticate(db, body.username, body.password)
        if not user:
            throttle.fail(key)
            raise HTTPException(401, "bad_credentials")
        throttle.reset(key)
        token = auth.start_session(db, user["id"], settings.session_hours)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/",
                            secure=settings.cookie_secure or request.url.scheme == "https",
                            max_age=settings.session_hours * 3600)
        return public_user(user)

    @api.post("/auth/logout")
    def logout(request: Request, response: Response):
        auth.end_session(db, request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @api.get("/auth/me")
    def me(user=Depends(current_user)):
        return {**public_user(user), "setup": {"missing": settings.missing_configuration()},
                "timezone": settings.timezone}

    @api.post("/auth/password")
    def change_password(body: PasswordChange, user=Depends(current_user)):
        if not auth.verify_password(body.current, user["password_hash"]):
            raise HTTPException(400, "wrong_password")
        if len(body.new) < auth.MIN_PASSWORD:
            raise HTTPException(400, "password_too_short")
        db.run("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(body.new), user["id"]))
        db.run("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        return {"ok": True}

    @api.get("/users")
    def users(_=Depends(supervisor)):
        return [public_user(u) for u in db.all("SELECT * FROM users ORDER BY name")]

    @api.post("/users", status_code=201)
    def add_user(body: NewUser, _=Depends(supervisor)):
        try:
            user_id = auth.create_user(db, body.username, body.name, body.role, body.password)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return public_user(db.one("SELECT * FROM users WHERE id=?", (user_id,)))

    @api.patch("/users/{user_id}")
    def update_user(user_id: int, body: UserUpdate, actor=Depends(supervisor)):
        if not db.one("SELECT 1 FROM users WHERE id=?", (user_id,)):
            raise HTTPException(404, "not_found")
        if body.active is False and user_id == actor["id"]:
            raise HTTPException(400, "cannot_disable_yourself")
        if body.password is not None:
            if len(body.password) < auth.MIN_PASSWORD:
                raise HTTPException(400, "password_too_short")
            db.run("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(body.password), user_id))
        if body.active is not None:
            db.run("UPDATE users SET active=? WHERE id=?", (int(body.active), user_id))
        if body.password is not None or body.active is False:
            db.run("DELETE FROM sessions WHERE user_id=?", (user_id,))
        return public_user(db.one("SELECT * FROM users WHERE id=?", (user_id,)))

    @api.get("/calls")
    def list_calls(date_from: str = "", date_to: str = "", employee: int | None = None, emotion: str = "",
                   user=Depends(current_user)):
        return [c for c in visible_calls(user)
                if views.matches(c, settings.timezone, date_from, date_to, employee, emotion)]

    @api.get("/stats")
    def statistics(date_from: str = "", date_to: str = "", employee: int | None = None, emotion: str = "",
                   user=Depends(supervisor)):
        items = [c for c in visible_calls(user)
                 if views.matches(c, settings.timezone, date_from, date_to, employee, emotion)]
        return views.stats(items, settings.timezone)

    @api.post("/calls", status_code=201)
    def upload(file: UploadFile = File(...), owner_id: int | None = Form(None), user=Depends(current_user)):
        name = re.sub(r"[\x00-\x1f\x7f]", "", Path((file.filename or "").replace("\\", "/")).name)[:200]
        suffix = Path(name).suffix.lower()
        if suffix not in ALLOWED:
            raise HTTPException(400, "unsupported_format")
        owner = user["id"]
        if owner_id is not None and owner_id != user["id"]:
            if user["role"] != "supervisor":
                raise HTTPException(403, "forbidden")
            if not db.one("SELECT 1 FROM users WHERE id=? AND active=1", (owner_id,)):
                raise HTTPException(400, "unknown_employee")
            owner = owner_id
        stored = uuid.uuid4().hex + suffix
        target, size = settings.audio_dir / stored, 0
        with target.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_mb * 1024 * 1024:
                    out.close()
                    target.unlink()
                    raise HTTPException(413, "file_too_large")
                out.write(chunk)
        if not size:
            target.unlink()
            raise HTTPException(400, "empty_file")
        call_id = db.run(
            "INSERT INTO calls(owner_id,uploaded_by,filename,stored_name,size,status,created_at) VALUES(?,?,?,?,?,?,?)",
            (owner, user["id"], name, stored, size, "uploaded", now()))
        return views.summary(db.one(f"{CALL_SQL} WHERE c.id=?", (call_id,)))

    @api.get("/calls/{call_id}")
    def call_detail(row=Depends(get_call)):
        return detail(row)

    @api.post("/calls/{call_id}/analyze", status_code=202)
    def analyze(body: Analyze, row=Depends(get_call)):
        missing = settings.missing_configuration()
        if missing:
            raise HTTPException(503, "not_configured: " + ", ".join(missing))
        if body.agentSpeaker is not None:
            db.run("UPDATE calls SET agent_speaker=? WHERE id=?", (body.agentSpeaker, row["id"]))
        if not jobs.submit(row["id"]):
            raise HTTPException(409, "already_running")
        return {"ok": True}

    @api.patch("/calls/{call_id}")
    def flag_call(body: Flag, row=Depends(get_call), _=Depends(supervisor)):
        db.run("UPDATE calls SET coaching_flag=? WHERE id=?", (int(body.coachingFlag), row["id"]))
        return {"ok": True}

    @api.delete("/calls/{call_id}")
    def delete_call(row=Depends(get_call), user=Depends(current_user)):
        # Employees may withdraw a mistaken upload but not erase an analysed call from QA.
        if user["role"] != "supervisor" and (row["status"] == "completed" or row["result"]):
            raise HTTPException(403, "forbidden")
        if row["status"] in ("queued", "processing"):
            raise HTTPException(409, "already_running")
        db.run("DELETE FROM calls WHERE id=?", (row["id"],))
        (settings.audio_dir / row["stored_name"]).unlink(missing_ok=True)
        return {"ok": True}

    @api.get("/calls/{call_id}/audio")
    def audio_file(row=Depends(get_call), download: bool = False):
        path = settings.audio_dir / row["stored_name"]
        if not path.is_file():
            raise HTTPException(404, "not_found")
        return FileResponse(path, media_type=ALLOWED[path.suffix], filename=row["filename"],
                            content_disposition_type="attachment" if download else "inline")

    @api.get("/calls/{call_id}/report.pdf")
    def report_pdf(row=Depends(get_call), lang: str = "en"):
        if row["status"] != "completed" or not row["result"]:
            raise HTTPException(409, "not_analyzed")
        pdf = build_pdf(views.summary(row), json.loads(row["result"]), "ar" if lang == "ar" else "en", settings.timezone)
        return Response(pdf, media_type="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="SELAH-call-quality-report-{row["id"]}.pdf"'})

    @api.post("/calls/{call_id}/annotations", status_code=201)
    def annotate(body: Annotation, row=Depends(get_call), user=Depends(current_user)):
        db.run("INSERT INTO annotations(call_id,user_id,time,text,created_at) VALUES(?,?,?,?,?)",
               (row["id"], user["id"], body.time, body.text.strip(), now()))
        return {"ok": True}

    app.include_router(api)

    @app.get("/{path:path}")
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "not_found")
        root = settings.frontend_dir
        candidate = (root / path).resolve()
        if path and candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate)
        index = root / "index.html"
        if not index.is_file():
            raise HTTPException(404, "Frontend not built; see README")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
