"""Speech emotion recognition on the voice alone, using emotion2vec+ through FunASR.

The model was trained mostly on non-Arabic speech, so its labels are shown as
supporting signals with the model's own score, never as emotion intensity.
"""
import logging
import tempfile
import threading
import time
from pathlib import Path

from . import audio

log = logging.getLogger("selah.ser")
_lock = threading.Lock()
_model = None


def _load(settings):
    global _model
    if _model is None:
        from funasr import AutoModel  # heavy import, only when the feature is used
        _model = AutoModel(model=settings.ser_model, hub=settings.ser_hub, device=settings.ser_device,
                           disable_update=True, disable_pbar=True)
    return _model


def _label(raw: str) -> str:
    name = raw.split("/")[-1].strip().lower().strip("<>")
    return {"unk": "unknown"}.get(name, name)


def analyse(data, segments: list[dict], separated: bool, settings) -> dict:
    """Fill segment["audio"]["ser"]; customer sentences go first in case time runs out."""
    if not settings.ser_enabled:
        return {"status": "disabled", "model": None, "analysed": 0, "eligible": 0, "error": None}
    eligible = [s for s in segments if s["end"] - s["start"] >= 0.8]
    eligible.sort(key=lambda s: (s.get("role") != "customer", s["start"]))
    info = {"status": "ok", "model": settings.ser_model, "analysed": 0, "eligible": len(eligible), "error": None}
    mono = data.mean(axis=0)
    try:
        with _lock, tempfile.TemporaryDirectory() as tmp:
            try:
                model = _load(settings)
            except ImportError:
                raise
            except Exception:
                log.exception("Could not load the speech emotion model")
                info.update(status="unavailable", error=f"Could not load {settings.ser_model}. "
                            "The first run needs internet access to download it; see the server log.")
                return info
            started = time.monotonic()
            for seg in eligible:
                if time.monotonic() - started > settings.ser_budget_seconds:
                    info["status"] = "partial"
                    break
                signal = data[seg["channel"]] if separated and seg.get("channel") is not None else mono
                path = Path(tmp) / "segment.wav"
                path.write_bytes(audio.wav_bytes(audio.clip(signal, seg["start"], min(seg["end"], seg["start"] + 20))))
                out = model.generate(str(path), granularity="utterance", extract_embedding=False, disable_pbar=True)
                scores = sorted(zip(map(_label, out[0]["labels"]), map(float, out[0]["scores"])), key=lambda p: -p[1])
                seg["audio"]["ser"] = {"label": scores[0][0], "score": round(scores[0][1], 3),
                                       "top": [{"label": l, "score": round(v, 3)} for l, v in scores[:3]]}
                info["analysed"] += 1
    except ImportError:
        info.update(status="unavailable", error="Install backend/requirements-audio.txt to enable voice emotion")
    except Exception as exc:  # model download, memory or inference failure: keep the rest of the report
        log.exception("Speech emotion model failed")
        info.update(status="unavailable", error=f"{type(exc).__name__}: {exc}"[:300])
    return info
