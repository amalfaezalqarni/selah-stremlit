"""Run one real recording through the real models and print what each step returned.

    python scripts/check_pipeline.py path/to/call.wav [--save report]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selah.config import Settings, load_env_file  # noqa: E402
from selah.errors import PipelineError  # noqa: E402
from selah.pdf import build_pdf  # noqa: E402
from selah.pipeline import runner  # noqa: E402
from selah.db import now  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("recording", type=Path)
    parser.add_argument("--save", type=Path, help="also write <name>.json and <name>.pdf")
    args = parser.parse_args()
    load_env_file()
    settings = Settings()
    if settings.missing_configuration():
        sys.exit("Missing in backend/.env: " + ", ".join(settings.missing_configuration()))
    if not args.recording.is_file():
        sys.exit(f"File not found: {args.recording}")
    try:
        result = runner.run(args.recording, settings, on_stage=lambda s: print(f"... {s}", flush=True))
    except PipelineError as exc:
        sys.exit(f"FAILED [{exc.code}] {exc.detail}")
    voice = result["audio_analysis"]
    print(f"\nAudio: {result['audio']['duration']}s, {result['audio']['layout']}")
    print(f"Speech-to-text: {result['asr']['model']}, {result['coverage']['sentences']} sentences")
    for seg in result["segments"]:
        emotion = seg["text_emotion"]
        label = f"{emotion['primary']} {emotion['intensity']}" if emotion else "-"
        tone = seg["audio"]["ser"]["label"] if seg["audio"]["ser"] else "-"
        print(f"  {seg['start']:7.1f}  {seg['role']:8}  text={label:22} voice={tone:10} {seg['text']}")
    print(f"\nText analysis: {result['coverage']['text_analysed']}/{result['coverage']['sentences']} sentences")
    print(f"Voice model: {voice['status']} ({voice['analysed']}/{voice['eligible']}) {voice['error'] or ''}")
    print(f"Summary: {result['report']['summary']['en']}")
    print(f"Seconds per step: {result['timings']}")
    total = result["timings"]["total"]
    print(f"Total {total}s: {'within' if total <= 300 else 'OVER'} the 5-minute target")
    if args.save:
        args.save.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        call = {"id": 0, "agent": "-", "createdAt": now(), "duration": result["audio"]["duration"]}
        args.save.with_suffix(".pdf").write_bytes(build_pdf(call, result, "ar", settings.timezone))


if __name__ == "__main__":
    main()
