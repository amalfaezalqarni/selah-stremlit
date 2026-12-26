"""Stand-in for the speech-to-text and Qwen3 APIs. Used by tests only, never by the app."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# (speaker, start, end, text)
SCRIPT = [
    (1, 0.3, 2.6, "أهلاً وسهلاً، معك خدمة العملاء."),
    (0, 3.0, 5.8, "الإنترنت مقطوع من أمس وما أحد رد علي."),
    (1, 6.2, 8.2, "أعتذر منك، بأرفع طلب عاجل."),
    (0, 12.0, 13.5, "طيب، شكراً لك."),
]


def elevenlabs_reply(multichannel: bool) -> dict:
    groups = {0: [], 1: []}
    for speaker, start, end, text in SCRIPT:
        tokens = text.split()
        step = (end - start) / len(tokens)
        for i, token in enumerate(tokens):
            groups[speaker].append({"text": token, "type": "word", "start": start + i * step,
                                    "end": start + (i + 0.9) * step, "speaker_id": f"speaker_{speaker}"})
    if multichannel:
        return {"transcripts": [{"channel_index": c, "words": w} for c, w in groups.items()]}
    return {"words": sorted(groups[0] + groups[1], key=lambda w: w["start"])}


def llm_reply(payload: dict) -> dict:
    if "analyse_ids" in payload:
        sentences = []
        for line in payload["sentences"]:
            if line["id"] in payload["analyse_ids"]:
                label = "frustration" if "مقطوع" in line["text"] else "neutrality"
                sentences.append({"id": line["id"], "role": "customer",
                                  "emotions": [{"label": label, "intensity": 78 if label == "frustration" else 20, "confidence": 0.9}],
                                  "cues": [{"text": "مقطوع", "emotion": "frustration"}, {"text": "غير موجودة", "emotion": "anger"}]})
        agent = next((s["speaker"] for s in payload["sentences"] if "خدمة العملاء" in s["text"]), "speaker_1")
        return {"agent_speaker": agent, "sentences": sentences}
    both = lambda en, ar: {"en": en, "ar": ar}
    return {
        "summary": both("TEST REPLY: internet outage since yesterday.", "رد اختباري: انقطاع الإنترنت منذ أمس."),
        "main_issue": both("Internet outage", "انقطاع الإنترنت"), "intent": both("Technical complaint", "شكوى فنية"),
        "complaints": [{"category": "technical_issue", "text": both("No internet", "لا يوجد إنترنت"), "sentence_ids": [1, 99]}],
        "requests": [{"text": both("Restore service", "إعادة الخدمة"), "sentence_ids": [1]}],
        "customer_emotions": [{"label": "frustration", "intensity": 78}, {"label": "made_up", "intensity": 5}],
        "emotional_changes": both("Calmer at the end", "أهدأ في النهاية"),
        "text_findings": both("Words show frustration.", "تدل الكلمات على الإحباط."),
        "audio_findings": both("No notable vocal change.", "لا تغير صوتي لافت."),
        "conclusions": both("Follow up.", "يلزم المتابعة."), "recommendations": [both("Give a time frame", "حدد مدة")],
        "keywords": [both("internet", "الإنترنت")], "overall_sentiment": "negative", "satisfaction": 40,
        "outcome": "escalated", "manager_requested": False, "active_listening": 60,
        "checklist": {"greeting": {"status": "completed"}, "idCheck": {"status": "incomplete"},
                      "closing": {"status": "partial"}},
    }


class Fake:
    def __init__(self) -> None:
        self.llm_status, self.calls = 200, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path.endswith("/speech-to-text"):
                    fake.calls.append("asr")
                    status, reply = 200, elevenlabs_reply(b'name="use_multi_channel"' in body)
                else:
                    fake.calls.append("llm")
                    status = fake.llm_status
                    request = json.loads(body)
                    content = llm_reply(json.loads(request["messages"][1]["content"]))
                    reply = {"choices": [{"finish_reason": "stop", "message": {
                        "content": "<think>x</think>```json\n" + json.dumps(content, ensure_ascii=False) + "\n```"}}]}
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
