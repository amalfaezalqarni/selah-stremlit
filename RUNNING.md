# Running SELAH with real call analysis
(العربية في نهاية الملف)

## 1. What you need
- Python 3.10, 3.11 or 3.12 (on Windows, tick "Add Python to PATH" while installing).
- An **ElevenLabs** API key (speech-to-text): elevenlabs.io → API keys.
- An **OpenRouter** API key with some credit (Qwen3): openrouter.ai → Keys.

Node.js is **not** needed: the interface is already built. ffmpeg is installed by pip.

## 2. Start
- **Windows:** double-click `start.bat`.
- **macOS / Linux:** `./start.sh`

The first run creates `backend/.env`. Put your keys after `ELEVENLABS_API_KEY=` and `LLM_API_KEY=`,
save, and start again. You will then create the supervisor account (there are no default
passwords). Open http://127.0.0.1:8000. Add employees under **Agents → Add user**.

## 3. Voice emotion model (recommended, separate install)
Without it the app works, and reports say the voice model did not run.

Windows (from the project folder):

    backend\.venv\Scripts\python -m pip install -r backend\requirements-audio.txt

macOS:

    backend/.venv/bin/python -m pip install -r backend/requirements-audio.txt

Linux without a GPU (install the small CPU build of torch first):

    backend/.venv/bin/python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
    backend/.venv/bin/python -m pip install -r backend/requirements-audio.txt

The first analysis downloads the model (over 1 GB) from ModelScope. Allow 8 GB of RAM.

## 4. Test with a real recording (do this first)
    backend\.venv\Scripts\python backend\scripts\check_pipeline.py "C:\path\call.wav" --save result     (Windows)
    backend/.venv/bin/python backend/scripts/check_pipeline.py /path/call.wav --save result             (macOS/Linux)

It prints the transcript, the text and voice labels per sentence, the time of each step and
whether the total is within 5 minutes. It writes `result.json` and `result.pdf`.
Run it once to download the voice model, then again to measure normal speed.

Check by listening to the call: are the words right? Is customer/employee the right way round
(if not, use **Actions → Swap speakers**)? Do the emotions make sense?

## 5. How one call is analysed
1. ffmpeg decodes the file; stereo with one speaker per channel is detected automatically,
   otherwise ElevenLabs separates the speakers.
2. ElevenLabs Scribe writes the transcript with time stamps.
3. In parallel: loudness, pitch, rate and pauses are measured; emotion2vec+ reads the voice
   on your computer; Qwen3 labels each sentence from the **text only**.
4. Qwen3 writes the report, keeping text findings and audio findings apart.

One transcription and two Qwen3 requests per call (more for very long calls or to repair an
incomplete reply). Re-analysis reuses the saved transcript.

## 6. Limits you should know
- QA score, satisfaction, emotions and checklist are AI estimates. Review them before using
  them to judge an employee.
- Raised voice, strain and shouting indicators are simple measurements compared with the same
  speaker's usual voice. They are not emotions. Crying is reported only if the speech-to-text
  service tags the sound.
- emotion2vec+ is not validated for Saudi/Hijazi Arabic. Its license is a custom model license:
  read it before commercial use.
- Overtalk is measured only on stereo recordings.
- The checklist is judged on general call-handling practice. The Knowledge Base documents are
  not read by the AI, and that page still stores its list only in the browser (as before).

## 7. Privacy and security
- **Audio is sent to ElevenLabs and transcripts to OpenRouter's model providers.** Check that your
  organisation allows this (for Saudi customer data, consider PDPL) before using real calls.
- Recordings and the database are in `backend/data/`. Back it up and restrict access to it.
  It is not encrypted by the app.
- Employees see only their own calls; this is enforced by the server. They can delete a
  recording only before it has been analysed.
- The default address is this computer only. To serve a team, put it behind an HTTPS proxy,
  set `COOKIE_SECURE=true`, and run `python -m selah serve --host 0.0.0.0`.
- Replit: the `.replit` configuration still starts the original Node services. It was not
  changed or tested for this Python backend.

## 8. Using Jais-ASR later
Jais-ASR (`IFM/Jais-ASR`) has no hosted API and needs a GPU with about 12 GB of memory.
Serve it on a GPU machine as described on its model card, then set in `backend/.env`:

    ASR_PROVIDER=openai_compatible
    ASR_BASE_URL=http://your-gpu-server:8000/v1
    ASR_MODEL=IFM/Jais-ASR

This path has not been tried against a real Jais server.

## 9. Development
    pip install -r backend/requirements-dev.txt
    python -m pytest backend/tests          # uses local stand-ins for the APIs, no keys needed
    pnpm install                            # only to change the interface (Linux x64 / Replit)
    PORT=5173 BASE_PATH=/ pnpm --filter @workspace/call-center-qa run build

## 10. Problems
| Message | What to do |
|---|---|
| the API key was rejected | Check the key in `backend/.env`, then restart |
| usage limit or credit is exhausted | Add credit, then press Retry |
| the model is not available | Set `LLM_MODEL` to a Qwen3 model your provider lists |
| Qwen3: the request was rejected | With OpenRouter, remove the `LLM_EXTRA_BODY` line if no provider accepts it |
| Voice emotion model did not run | Do step 3; check internet access and memory |

---

<div dir="rtl">

## طريقة التشغيل باختصار

1. ثبّت Python (الإصدار 3.10 إلى 3.12).
2. احصل على مفتاح من ElevenLabs (تحويل الكلام إلى نص) ومفتاح من OpenRouter مع رصيد (نموذج Qwen3).
3. في ويندوز اضغط مرتين على `start.bat`، وفي ماك أو لينكس شغّل `./start.sh`.
4. ضع المفتاحين في ملف `backend/.env` ثم شغّل مرة أخرى وأنشئ حساب المشرف.
5. افتح http://127.0.0.1:8000 وأضف الموظفين من صفحة «الموظفون».
6. لتفعيل تحليل نبرة الصوت نفّذ الخطوة 3 أعلاه.
7. جرّب مكالمة حقيقية أولاً (الخطوة 4) وتأكد من صحة النص والمشاعر قبل الاعتماد على النتائج.

**تنبيه:** التسجيلات تُرسل إلى خدمة ElevenLabs والنصوص إلى مزودي OpenRouter. تأكد من موافقة جهتك على ذلك.

</div>
