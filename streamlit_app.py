"""SELAH on Streamlit:  streamlit run streamlit_app.py

Uses the same analysis pipeline, accounts and database as the web version.
"""
import html
import json
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from selah import auth, service, views  # noqa: E402
from selah.config import Settings, load_env_file  # noqa: E402
from selah.db import Database  # noqa: E402
from selah.jobs import Jobs  # noqa: E402
from selah.pdf import LABELS, TERMS, build_pdf, clock, term  # noqa: E402

st.set_page_config(page_title="SELAH", page_icon="🎧", layout="wide")

# Streamlit Cloud keeps configuration in "Secrets"; the pipeline reads environment variables.
try:
    for key, value in st.secrets.items():
        if isinstance(value, (str, int, float, bool)):
            os.environ.setdefault(key, str(value))
except FileNotFoundError:
    pass
load_env_file()


@st.cache_resource
def backend():
    settings = Settings()
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.data_dir / "selah.db")
    admin, password = os.environ.get("SELAH_ADMIN_USERNAME"), os.environ.get("SELAH_ADMIN_PASSWORD")
    if admin and password and not db.one("SELECT 1 FROM users WHERE role='supervisor'"):
        auth.create_user(db, admin, os.environ.get("SELAH_ADMIN_NAME") or admin, "supervisor", password)
    return settings, db, Jobs(db, settings), auth.LoginThrottle()


settings, db, jobs, throttle = backend()

TEXT = {
    "Sign in": "تسجيل الدخول", "Username": "اسم المستخدم", "Password": "كلمة المرور", "Sign out": "تسجيل الخروج",
    "Wrong username or password.": "اسم المستخدم أو كلمة المرور غير صحيحة.",
    "Too many attempts. Try again in 15 minutes.": "محاولات كثيرة. حاول بعد 15 دقيقة.",
    "Dashboard": "لوحة المعلومات", "Upload": "رفع التسجيلات", "Calls": "المكالمات", "Employees": "الموظفون",
    "Start analysis": "بدء التحليل", "Analyzed calls": "المكالمات المحللة", "Satisfaction": "رضا العملاء",
    "QA score": "تقييم الجودة", "Alerts": "التنبيهات", "Employee": "الموظف", "Everyone": "الكل", "Emotion": "الشعور",
    "All": "الكل", "From": "من تاريخ", "To": "إلى تاريخ", "Emotion statistics": "إحصاءات المشاعر",
    "Frequent complaints": "الشكاوى المتكررة", "Trend": "الاتجاه", "Sentiment": "تصنيف المكالمات",
    "No data yet.": "لا توجد بيانات بعد.", "Choose a recording": "اختر تسجيلاً", "Save recording": "حفظ التسجيل",
    "Saved. Press Start analysis.": "تم الحفظ. اضغط بدء التحليل.", "Call": "المكالمة", "Delete": "حذف",
    "Report": "التقرير", "Transcript": "النص", "Emotions": "المشاعر", "Download PDF": "تنزيل PDF",
    "Analysis in progress": "التحليل جارٍ", "Analysis failed": "فشل التحليل", "Add user": "إضافة مستخدم",
    "Full name": "الاسم الكامل", "Role": "الدور", "Active": "نشط", "Disable": "تعطيل", "Enable": "تفعيل",
    "Swap speakers and re-analyze": "تبديل المتحدثين وإعادة التحليل", "Re-analyze": "إعادة التحليل",
    "Not configured. Missing:": "الإعداد ناقص:", "positive": "إيجابي", "neutral": "محايد", "negative": "سلبي",
    "uploaded": "تم الرفع", "queued": "في الانتظار", "processing": "قيد المعالجة", "completed": "مكتمل",
    "failed": "فشل", "supervisor": "مشرف", "employee": "موظف",
}

lang = "ar" if st.sidebar.radio("Language / اللغة", ["العربية", "English"], horizontal=True) == "العربية" else "en"
tr = lambda text: TEXT.get(text, text) if lang == "ar" else text

rtl = """
.stMainBlockContainer, [data-testid="stSidebarUserContent"] { direction: rtl; text-align: right; }
.stMainBlockContainer [data-testid="stMetric"] * { text-align: right; }
""" if lang == "ar" else ""
st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=IBM+Plex+Sans+Arabic:wght@400;600;700&display=swap');
html, body, .stApp, button, input, textarea {{ font-family: Inter, 'IBM Plex Sans Arabic', sans-serif; }}
[data-testid="stSidebar"] {{ background: #142A3E; }}
[data-testid="stSidebar"] * {{ color: #d4deea; }}
[data-testid="stSidebar"] button {{ background: #1672E8; border-color: #1672E8; }}
[data-testid="stMetric"] {{ background: #fff; border: 1px solid #E4E9EF; border-radius: 8px; padding: 12px 14px; }}
.sentence {{ background: #f0f4fa; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px; direction: rtl; text-align: right; }}
.sentence.agent {{ background: #e2f3e9; }} .sentence small {{ color: #64758a; }}
[data-testid="stVegaLiteChart"] {{ direction: ltr; }}
{rtl}</style>""", unsafe_allow_html=True)
st.sidebar.markdown("## 🎧 SELAH")


def sign_in():
    st.title("SELAH")
    if not db.one("SELECT 1 FROM users"):
        st.warning("No account yet. Run start_streamlit (local) or set SELAH_ADMIN_USERNAME and "
                   "SELAH_ADMIN_PASSWORD (10+ characters) in the app secrets, then reboot the app.")
    with st.form("login"):
        username = st.text_input(tr("Username"))
        password = st.text_input(tr("Password"), type="password")
        if st.form_submit_button(tr("Sign in"), type="primary"):
            if throttle.blocked((username.lower(),)):
                st.error(tr("Too many attempts. Try again in 15 minutes."))
                return
            found = auth.authenticate(db, username, password)
            if not found:
                throttle.fail((username.lower(),))
                st.error(tr("Wrong username or password."))
                return
            throttle.reset((username.lower(),))
            st.session_state.user_id = found["id"]
            st.rerun()


# Checked on every rerun, so a disabled account loses access immediately.
user = service.active_user(db, st.session_state.get("user_id"))
if not user:
    # Only drop a stale session: clearing on every run would also discard the sign-in form's input.
    if "user_id" in st.session_state:
        st.session_state.clear()
    sign_in()
    st.stop()

supervisor = user["role"] == "supervisor"
pages = ["Dashboard", "Upload", "Calls", "Employees"] if supervisor else ["Upload", "Calls"]
page = st.sidebar.radio("SELAH", pages, format_func=tr, label_visibility="collapsed")
st.sidebar.caption(f"{user['name']} · {tr(user['role'])}")
if st.sidebar.button(tr("Sign out")):
    st.session_state.clear()
    st.rerun()

missing = settings.missing_configuration()
if missing:
    st.error(f"{tr('Not configured. Missing:')} {', '.join(missing)}")


def employees():
    return {u["id"]: u["name"] for u in db.all("SELECT id, name FROM users ORDER BY name")}


def dashboard():
    st.title(tr("Dashboard"))
    names = employees()
    a, b, c, d = st.columns(4)
    date_from = a.date_input(tr("From"), value=None)
    date_to = b.date_input(tr("To"), value=None)
    employee = c.selectbox(tr("Employee"), [0, *names], format_func=lambda i: names.get(i, tr("Everyone")))
    emotion = d.selectbox(tr("Emotion"), ["", *list(TERMS)[:14]],
                          format_func=lambda e: term(e, lang) if e else tr("All"))
    items = [i for i in service.calls(db, user) if views.matches(
        i, settings.timezone, str(date_from or ""), str(date_to or ""), employee or None, emotion)]
    stats = views.stats(items, settings.timezone)
    percent = lambda v: "—" if v is None else f"{v}%"
    for column, (label, value) in zip(st.columns(4), (
            ("Analyzed calls", stats["totalAnalyzed"]), ("Satisfaction", percent(stats["satisfaction"])),
            ("QA score", percent(stats["avgQa"])), ("Alerts", stats["alertCount"]))):
        column.metric(tr(label), value)
    if not stats["totalAnalyzed"]:
        st.info(tr("No data yet."))
        return
    left, right = st.columns(2)
    with left:
        st.subheader(tr("Trend"))
        trend = pd.DataFrame(stats["trend"]).set_index("date")[["satisfaction", "qa"]]
        st.bar_chart(trend.rename(columns={"satisfaction": tr("Satisfaction"), "qa": tr("QA score")}), stack=False)
        st.subheader(tr("Emotion statistics"))
        st.bar_chart(pd.DataFrame({tr("Emotion"): [term(e["label"], lang) for e in stats["emotions"]],
                                   tr("Calls"): [e["calls"] for e in stats["emotions"]]}).set_index(tr("Emotion")), horizontal=True)
    with right:
        st.subheader(tr("Sentiment"))
        st.bar_chart(pd.DataFrame({tr("Calls"): list(stats["sentiment"].values())},
                                  index=[tr(k) for k in stats["sentiment"]]), horizontal=True)
        st.subheader(tr("Frequent complaints"))
        for complaint in stats["complaints"][:6]:
            st.write(f"**{complaint['count']}×** {complaint['category'].replace('_', ' ')}: "
                     f"{complaint['example'][lang]} (#{complaint['example']['callId']})")
    st.subheader(tr("Employees"))
    columns = {"name": tr("Employee"), "calls": tr("Calls"), "avgQa": tr("QA score"), "satisfaction": tr("Satisfaction"),
               "negative": tr("negative"), "alerts": tr("Alerts")}
    st.dataframe(pd.DataFrame(stats["agents"])[list(columns)].rename(columns=columns), hide_index=True, width="stretch")


def upload():
    st.title(tr("Upload"))
    owner = None
    if supervisor:
        names = employees()
        owner = st.selectbox(tr("Employee"), list(names), index=list(names).index(user["id"]), format_func=names.get)
    with st.form("upload", clear_on_submit=True):
        file = st.file_uploader(tr("Choose a recording"), type=["wav", "mp3", "m4a"])
        if st.form_submit_button(tr("Save recording"), type="primary") and file:
            try:
                st.session_state.call_id = service.save_upload(db, settings, user, file.name, file.getvalue(), owner)
                st.success(tr("Saved. Press Start analysis."))
            except ValueError as exc:
                st.error(str(exc))
    if st.session_state.get("call_id"):
        show_call(st.session_state.call_id)


def start(call_id, agent_speaker=None):
    if not service.get_call(db, user, call_id) or missing:
        return
    if agent_speaker:
        db.run("UPDATE calls SET agent_speaker=? WHERE id=?", (agent_speaker, call_id))
    jobs.submit(call_id)


@st.fragment(run_every=3)
def progress(call_id):
    row = service.get_call(db, user, call_id)
    if row and row["status"] in ("queued", "processing"):
        st.info(f"{tr('Analysis in progress')}: {row['stage'] or row['status']}…")
    else:
        st.rerun()


def show_call(call_id):
    row = service.get_call(db, user, call_id)
    if not row:
        return
    st.divider()
    st.subheader(f"{tr('Call')} #{row['id']} · {row['agent_name']} · {row['filename']}")
    path = settings.audio_dir / row["stored_name"]
    if path.is_file():
        st.audio(str(path))
    if row["status"] in ("queued", "processing"):
        progress(call_id)
        return
    if row["status"] == "failed":
        st.error(f"{tr('Analysis failed')}: {row['error_code']} {row['error_detail'] or ''}")
    if row["status"] != "completed":
        st.button(tr("Start analysis"), type="primary", disabled=bool(missing), on_click=start, args=(call_id,),
                  key=f"start{call_id}")
    else:
        show_result(row)
    if (supervisor or not row["result"]) and st.button(tr("Delete"), key=f"delete{call_id}"):
        service.delete_call(db, settings, user, call_id)
        st.session_state.pop("call_id", None)
        st.rerun()


def show_result(row):
    result = json.loads(row["result"])
    report, metrics = result["report"], result["metrics"]
    label = lambda key: LABELS[key][1 if lang == "ar" else 0]
    percent = lambda v: "—" if v is None else f"{v}%"
    for column, (name, value) in zip(st.columns(4), (
            (label("qa"), percent(metrics["qa_score"])), (label("satisfaction"), percent(report["satisfaction"])),
            (label("outcome"), term(report["outcome"], lang)), (label("duration"), clock(result["audio"]["duration"])))):
        column.metric(name, value)
    tab_report, tab_text, tab_emotions = st.tabs([tr("Report"), tr("Transcript"), tr("Emotions")])
    with tab_report:
        for key, field in (("summary", "summary"), ("main_issue", "main_issue")):
            st.markdown(f"#### {label(key)}")
            st.write(report[field][lang])
        for key in ("complaints", "requests"):
            st.markdown(f"#### {label(key)}")
            for item in report[key]:
                st.write(f"- {item['text'][lang]}")
            if not report[key]:
                st.caption(label("none"))
        for key, field in (("changes", "emotional_changes"), ("text", "text_findings"),
                           ("audio", "audio_findings"), ("conclusions", "conclusions")):
            st.markdown(f"#### {label(key)}")
            st.write(report[field][lang])
        voice = result["audio_analysis"]
        if voice["status"] != "ok":
            st.caption(f"Voice emotion model: {voice['status']}. {voice['error'] or ''}")
        st.markdown(f"#### {label('recommendations')}")
        for item in report["recommendations"]:
            st.write(f"- {item[lang]}")
        st.download_button(tr("Download PDF"), build_pdf(views.summary(row), result, lang, settings.timezone),
                           file_name=f"SELAH-call-{row['id']}.pdf", mime="application/pdf")
    with tab_emotions:
        st.markdown(f"#### {label('emotions')}")
        for e in report["customer_emotions"]:
            st.progress(e["intensity"] / 100, text=f"{term(e['label'], lang)}: {e['intensity']}/100")
    with tab_text:
        for s in result["segments"]:
            who = label({"agent": "agent_role"}.get(s["role"], s["role"]))
            tags = []
            if s["text_emotion"]:
                tags.append(f"{label('words')}: " + "، ".join(
                    f"{term(e['label'], lang)} {e['intensity']}/100" for e in s["text_emotion"]["emotions"]))
            sound = [term(f, lang) for f in s["audio"]["flags"]]
            if s["audio"]["ser"]:
                sound.insert(0, f"{term(s['audio']['ser']['label'], lang)} {round(s['audio']['ser']['score'] * 100)}%")
            if sound:
                tags.append(f"{label('voice')}: " + "، ".join(sound))
            # Transcript text is untrusted: escape it before placing it in HTML.
            st.markdown(f"<div class='sentence {s['role'] == 'agent' and 'agent' or ''}'><small>{clock(s['start'])} · "
                        f"{html.escape(who)}</small><br>{html.escape(s['text'])}<br><small>{html.escape(' | '.join(tags))}"
                        "</small></div>", unsafe_allow_html=True)
    other = next((s["speaker"] for s in result["segments"] if s["speaker"] != result["speakers"]["agent"]), None)
    left, right = st.columns(2)
    left.button(tr("Re-analyze"), on_click=start, args=(row["id"],), disabled=bool(missing), key=f"re{row['id']}")
    if other and result["speakers"]["method"] != "llm":
        right.button(tr("Swap speakers and re-analyze"), on_click=start, args=(row["id"], other),
                     disabled=bool(missing), key=f"swap{row['id']}")


def calls_page():
    st.title(tr("Calls"))
    items = service.calls(db, user)
    if not items:
        st.info(tr("No data yet."))
        return
    by_id = {c["id"]: c for c in items}
    chosen = st.selectbox(tr("Call"), list(by_id), format_func=lambda i: (
        f"#{i} · {by_id[i]['agent']} · {by_id[i]['filename']} · {tr(by_id[i]['status'])}"))
    show_call(chosen)


def users_page():
    st.title(tr("Employees"))
    with st.form("new_user", clear_on_submit=True):
        name = st.text_input(tr("Full name"))
        username = st.text_input(tr("Username"))
        password = st.text_input(tr("Password"), type="password")
        role = st.selectbox(tr("Role"), ["employee", "supervisor"], format_func=tr)
        if st.form_submit_button(tr("Add user"), type="primary"):
            try:
                auth.create_user(db, username, name, role, password)
                st.success("✓")
            except ValueError as exc:
                st.error(str(exc))
    for u in db.all("SELECT * FROM users ORDER BY name"):
        a, b = st.columns([4, 1])
        a.write(f"{u['name']} · {u['username']} · {tr(u['role'])} {'' if u['active'] else '⛔'}")
        if u["id"] != user["id"] and b.button(tr("Disable") if u["active"] else tr("Enable"), key=f"user{u['id']}"):
            db.run("UPDATE users SET active=? WHERE id=?", (0 if u["active"] else 1, u["id"]))
            st.rerun()


# Role is enforced here, not by the menu: supervisor pages refuse other roles.
if page == "Dashboard" and supervisor:
    dashboard()
elif page == "Employees" and supervisor:
    users_page()
elif page == "Upload":
    upload()
else:
    calls_page()
