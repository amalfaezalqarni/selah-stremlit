"""Plumbing, permission and signal-processing tests. They do not judge model quality."""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fakes import SCRIPT, Fake  # noqa: E402
from selah import auth  # noqa: E402
from selah.api import create_app  # noqa: E402
from selah.config import Settings  # noqa: E402
from selah.pipeline import audio  # noqa: E402

H = {"X-SELAH-Request": "1"}
PASSWORD = "test-password-123"


def tone(seconds, hz, amp):
    t = np.arange(int(seconds * audio.RATE)) / audio.RATE
    return (amp * (np.sin(2 * np.pi * hz * t) + 0.4 * np.sin(4 * np.pi * hz * t))).astype(np.float32)


def recording() -> np.ndarray:
    data = np.zeros((2, 15 * audio.RATE), dtype=np.float32)
    for speaker, start, end, _ in SCRIPT:
        chunk = tone(end - start, 210 if speaker == 0 else 120, 0.25)
        a = int(start * audio.RATE)
        data[speaker, a:a + len(chunk)] = chunk
    return data


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = Fake()
    for key, value in {"SELAH_DATA_DIR": str(tmp_path), "ELEVENLABS_API_KEY": "k", "ELEVENLABS_BASE_URL": fake.url,
                       "LLM_API_KEY": "k", "LLM_BASE_URL": fake.url, "SER_ENABLED": "false"}.items():
        monkeypatch.setenv(key, value)
    app = create_app(Settings())
    db = app.state.db
    ids = {name: auth.create_user(db, name, name.title(), role, PASSWORD)
           for name, role in (("boss", "supervisor"), ("emp1", "employee"), ("emp2", "employee"))}

    def client(name):
        c = TestClient(app)
        assert c.post("/api/auth/login", json={"username": name, "password": PASSWORD}, headers=H).status_code == 200
        return c

    yield type("Env", (), {"app": app, "fake": fake, "client": staticmethod(client), "ids": ids})
    fake.server.shutdown()


def upload(client, data=None, name="call.wav", **form):
    return client.post("/api/calls", headers=H, data=form,
                       files={"file": (name, audio.wav_bytes(recording()) if data is None else data, "audio/wav")})


def wait(client, call_id):
    for _ in range(200):
        row = client.get(f"/api/calls/{call_id}").json()
        if row["status"] not in ("queued", "processing"):
            return row
        time.sleep(0.05)
    raise AssertionError("analysis did not finish")


def analyse(client, call_id, **body):
    assert client.post(f"/api/calls/{call_id}/analyze", headers=H, json=body).status_code == 202
    return wait(client, call_id)


def test_full_pipeline_statistics_and_pdf(env):
    emp, boss = env.client("emp1"), env.client("boss")
    call_id = upload(emp).json()["id"]
    row = analyse(emp, call_id)
    assert row["status"] == "completed", row
    result = row["result"]
    assert result["audio"]["layout"] == "stereo" and result["speakers"]["method"] == "channel"
    assert [s["role"] for s in result["segments"]] == ["agent", "customer", "agent", "customer"]
    customer = result["segments"][1]
    assert customer["text_emotion"]["primary"] == "frustration" and customer["text_emotion"]["intensity"] == 78
    assert [c["text"] for c in customer["text_emotion"]["cues"]] == ["مقطوع"]  # invented cue dropped
    assert result["report"]["complaints"][0]["sentence_ids"] == [1]
    assert [e["label"] for e in result["report"]["customer_emotions"]] == ["frustration"]
    assert result["metrics"] == {"dead_air_s": pytest.approx(3.8, abs=0.5), "overtalk_s": 0.0, "qa_score": 50}
    assert result["audio_analysis"]["status"] == "disabled"
    assert env.fake.calls == ["asr", "llm", "llm"]  # one transcription, two Qwen calls

    stats = boss.get("/api/stats").json()
    assert stats["totalAnalyzed"] == 1 and stats["complaints"][0]["category"] == "technical_issue"
    assert stats["alerts"][0]["kinds"] == ["strong_negative", "unresolved_negative"]
    assert boss.get("/api/stats?emotion=joy").json()["totalAnalyzed"] == 0
    assert boss.get(f"/api/calls?emotion=frustration&employee={env.ids['emp1']}").json()
    assert not boss.get("/api/calls?date_to=2000-01-01").json()

    for lang in ("en", "ar"):
        pdf = emp.get(f"/api/calls/{call_id}/report.pdf?lang={lang}")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    env.fake.calls.clear()
    swapped = analyse(emp, call_id, agentSpeaker="speaker_0")
    assert swapped["result"]["segments"][0]["role"] == "customer"
    assert env.fake.calls == ["llm", "llm"]  # cached transcript, no second ASR charge


def test_mono_uses_diarization(env):
    emp = env.client("emp1")
    mono = recording().sum(axis=0, keepdims=True)
    row = analyse(emp, upload(emp, audio.wav_bytes(mono)).json()["id"])
    assert row["result"]["speakers"]["method"] == "diarization"
    assert row["result"]["metrics"]["overtalk_s"] is None


def test_permissions(env):
    emp1, emp2, boss = env.client("emp1"), env.client("emp2"), env.client("boss")
    call_id = upload(emp1).json()["id"]
    analyse(emp1, call_id)
    anonymous = TestClient(env.app)
    for path in ("/api/calls", f"/api/calls/{call_id}", f"/api/calls/{call_id}/audio",
                 f"/api/calls/{call_id}/report.pdf", "/api/stats", "/api/users"):
        assert anonymous.get(path).status_code == 401, path
    for path in (f"/api/calls/{call_id}", f"/api/calls/{call_id}/audio", f"/api/calls/{call_id}/report.pdf"):
        assert emp2.get(path).status_code == 404, path
        assert emp1.get(path).status_code == 200, path
        assert boss.get(path).status_code == 200, path
    assert emp2.get("/api/calls").json() == []
    assert emp2.get(f"/api/calls?employee={env.ids['emp1']}").json() == []
    assert emp2.post(f"/api/calls/{call_id}/analyze", headers=H, json={}).status_code == 404
    assert emp2.delete(f"/api/calls/{call_id}", headers=H).status_code == 404
    assert emp1.delete(f"/api/calls/{call_id}", headers=H).status_code == 403  # analysed: supervisor only
    assert emp1.patch(f"/api/calls/{call_id}", headers=H, json={"coachingFlag": True}).status_code == 403
    for path in ("/api/stats", "/api/users"):
        assert emp1.get(path).status_code == 403
    assert emp1.post("/api/users", headers=H, json={"username": "x", "name": "x", "role": "supervisor",
                                                     "password": PASSWORD}).status_code == 403
    assert upload(emp1, owner_id=str(env.ids["emp2"])).status_code == 403
    assert emp1.post("/api/auth/logout").status_code == 403  # missing anti-CSRF header
    boss.patch(f"/api/users/{env.ids['emp1']}", headers=H, json={"active": False})
    assert emp1.get("/api/calls").status_code == 401
    assert boss.delete(f"/api/calls/{call_id}", headers=H).status_code == 200


def test_login_lockout_and_bad_uploads(env):
    c = TestClient(env.app)
    for _ in range(5):
        assert c.post("/api/auth/login", headers=H, json={"username": "emp2", "password": "no"}).status_code == 401
    assert c.post("/api/auth/login", headers=H, json={"username": "emp2", "password": PASSWORD}).status_code == 429
    emp = env.client("emp1")
    assert upload(emp, name="x.exe").status_code == 400
    assert upload(emp, data=b"").status_code == 400
    row = analyse(emp, upload(emp, data=b"not audio at all").json()["id"])
    assert (row["status"], row["errorCode"]) == ("failed", "invalid_audio")
    assert env.client("boss").get("/..%2F..%2Fselah.db").content[:6] != b"SQLite"


def test_provider_failure_then_retry(env):
    emp = env.client("emp1")
    call_id = upload(emp).json()["id"]
    env.fake.llm_status = 401
    row = analyse(emp, call_id)
    assert (row["status"], row["errorCode"], row["result"]) == ("failed", "llm_auth", None)
    assert row["partialTranscript"]  # the transcript is kept and shown
    env.fake.llm_status = 200
    env.fake.calls.clear()
    assert analyse(emp, call_id)["status"] == "completed"
    assert "asr" not in env.fake.calls


def test_missing_key_is_reported(env):
    emp = env.client("emp1")
    call_id = upload(emp).json()["id"]
    env.app.state.settings.llm_key, env.app.state.settings.llm_url = "", "https://example.invalid/v1"
    reply = emp.post(f"/api/calls/{call_id}/analyze", headers=H, json={})
    assert reply.status_code == 503 and "LLM_API_KEY" in reply.json()["detail"]


def test_acoustics():
    assert audio.measure(tone(1, 220, 0.2))["pitch_hz"] == pytest.approx(220, rel=0.03)
    assert audio.measure(tone(1, 110, 0.2))["pitch_hz"] == pytest.approx(110, rel=0.03)
    assert audio.is_separated_stereo(recording())
    both = recording().sum(axis=0)
    assert not audio.is_separated_stereo(np.stack([both, both]))
    data = np.concatenate([tone(2, 150, 0.08), tone(2, 150, 0.08), tone(2, 220, 0.4)])[None, :]
    segments = [{"speaker": "a", "channel": None, "start": s, "end": s + 2, "text": "one two three four"}
                for s in (0, 2, 4)]
    audio.acoustic_indicators(data, segments, False)
    assert segments[0]["audio"]["flags"] == []
    assert {"raised_voice", "raised_pitch", "possible_shouting"} <= set(segments[2]["audio"]["flags"])


def test_streamlit_service_permissions(env):
    from selah import service
    db, settings = env.app.state.db, env.app.state.settings
    emp1, emp2, boss = (service.active_user(db, env.ids[n]) for n in ("emp1", "emp2", "boss"))
    call_id = service.save_upload(db, settings, emp1, "a.wav", b"x", owner_id=env.ids["emp2"])
    assert service.get_call(db, emp1, call_id)["owner_id"] == emp1["id"]  # employees cannot assign to others
    assert service.get_call(db, emp2, call_id) is None and service.calls(db, emp2) == []
    assert not service.delete_call(db, settings, emp2, call_id)
    assert service.get_call(db, boss, call_id) and service.delete_call(db, settings, boss, call_id)
