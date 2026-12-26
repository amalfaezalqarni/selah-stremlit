"""Runs one recording through speech-to-text, the three analyses and the report."""
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..errors import PipelineError
from . import asr, audio, report, ser, text_analysis
from .llm import chat_json


def _assign_roles(segments: list[dict], text: dict, override: str | None) -> str | None:
    speakers = [s["speaker"] for s in segments]
    if set(speakers) == {"unknown"}:
        for seg in segments:
            seg["role"] = text["roles"].get(seg["id"], "unknown")
        return None
    agent = override if override in speakers else text["agent_speaker"]
    if agent not in speakers:
        agent = speakers[0]  # the employee normally opens the call
    for seg in segments:
        seg["role"] = "agent" if seg["speaker"] == agent else "customer"
    return agent


def _metrics(segments: list[dict], separated: bool) -> dict:
    dead_air, overtalk, last_end = 0.0, 0.0, None
    for seg in segments:
        if last_end is not None:
            gap = seg["start"] - last_end
            if gap >= 3:
                dead_air += gap
        last_end = max(seg["end"], last_end or 0)
    if separated:
        agent = [s for s in segments if s["role"] == "agent"]
        for c in (s for s in segments if s["role"] == "customer"):
            overtalk += sum(max(0.0, min(a["end"], c["end"]) - max(a["start"], c["start"])) for a in agent)
    # Overlap cannot be measured reliably on a mixed mono recording.
    return {"dead_air_s": round(dead_air, 1), "overtalk_s": round(overtalk, 1) if separated else None}


def _audio_summary(segments: list[dict]) -> dict:
    out = {}
    for role in ("customer", "agent"):
        own = [s for s in segments if s["role"] == role]
        flags = Counter(f for s in own for f in s["audio"]["flags"])
        labels = Counter(s["audio"]["ser"]["label"] for s in own if s["audio"]["ser"])
        out[role] = {"sentences": len(own), "flags": dict(flags), "model_labels": dict(labels)}
    return out


def run(path: Path, settings, *, cached_transcript=None, agent_override=None,
        on_stage=lambda stage: None, on_transcript=lambda t: None, chat=chat_json) -> dict:
    timings, started = {}, time.monotonic()

    def timed(name, func, *args, **kwargs):
        begin = time.monotonic()
        try:
            return func(*args, **kwargs)
        finally:
            timings[name] = round(time.monotonic() - begin, 1)

    on_stage("preparing")
    data = timed("decode", audio.decode, path, settings.max_audio_minutes)
    separated = audio.is_separated_stereo(data)

    on_stage("transcribing")
    wanted_model = settings.elevenlabs_model if settings.asr_provider == "elevenlabs" else settings.asr_model
    if cached_transcript and (cached_transcript.get("provider"), cached_transcript.get("model")) == (settings.asr_provider, wanted_model):
        transcript = cached_transcript
    else:
        transcript = timed("speech_to_text", asr.transcribe, data, separated, settings)
        on_transcript(transcript)
    segments = [dict(s) for s in transcript["segments"]]

    on_stage("analyzing")
    timed("acoustics", audio.acoustic_indicators, data, segments, separated)
    # Voice model (local CPU) and text model (API) run side by side; neither sees the other's output.
    with ThreadPoolExecutor(max_workers=2) as pool:
        voice = pool.submit(timed, "voice_emotion", ser.analyse, data, segments, separated, settings)
        text = timed("text_emotion", text_analysis.analyse, segments, settings, chat)
        audio_info = voice.result()
    if not text["sentences"]:
        raise PipelineError("llm_bad_response", "No sentence received a valid emotion analysis")
    agent = _assign_roles(segments, text, agent_override)
    for seg in segments:
        seg["text_emotion"] = text["sentences"].get(seg["id"])

    on_stage("report")
    final = timed("report", report.build, segments, audio_info, settings, chat)
    if audio_info["status"] in ("disabled", "unavailable") and not any(
            s["audio"]["flags"] or s["audio"]["events"] for s in segments):
        final["audio_findings"] = {
            "en": "No notable vocal indicators were measured, and the speech-emotion model did not run.",
            "ar": "لم تُرصد مؤشرات صوتية لافتة، ولم يعمل نموذج التعرف على المشاعر من الصوت."}
    timings["total"] = round(time.monotonic() - started, 1)

    for seg in segments:
        seg.pop("channel", None)
    duration = round(data.shape[1] / audio.RATE, 1)
    return {
        "version": 1,
        "asr": {"provider": transcript["provider"], "model": transcript["model"]},
        "llm": {"model": settings.llm_model},
        "audio": {"duration": duration, "layout": "stereo" if separated else "mono", "peaks": audio.waveform_peaks(data)},
        "speakers": {"method": transcript["speaker_method"], "agent": agent},
        "segments": segments,
        "audio_analysis": {**audio_info, "roles": _audio_summary(segments)},
        "report": final,
        "metrics": {**_metrics(segments, separated), "qa_score": report.qa_score(final["checklist"])},
        "coverage": {"sentences": len(segments), "text_analysed": len(text["sentences"])},
        "timings": timings,
    }
