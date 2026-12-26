<div dir="rtl">

# تشغيل SELAH على Streamlit

## على جهازك
1. ثبّت Python 3.12 من python.org وفعّل "Add Python to PATH".
2. فك الضغط واضغط مرتين على `start_streamlit.bat` (ويندوز)، أو شغّل `./start_streamlit.sh` (ماك/لينكس).
3. أول مرة: ضع مفتاحي ElevenLabs وOpenRouter في `backend/.env` واحفظ، ثم شغّل مرة ثانية وأنشئ حساب المشرف.
4. يفتح المتصفح على http://localhost:8501

لتحليل نبرة الصوت ثبّت `backend/requirements-audio.txt` (الخطوة 3 في RUNNING.md).

## على Streamlit Community Cloud
1. ارفع المشروع إلى مستودع **خاص** على GitHub. لا ترفع `backend/.env` ولا مجلد `backend/data`.
2. في share.streamlit.io أنشئ تطبيقاً واختر الملف `streamlit_app.py`.
3. في Settings ثم Secrets الصق محتوى `.streamlit/secrets.toml.example` واملأ القيم.

**انتبه قبل استخدام السحابة:**
- التخزين مؤقت: **الحسابات والمكالمات والتقارير تُمسح** عند إعادة تشغيل التطبيق. مناسب للتجربة والعرض فقط.
- نموذج تحليل نبرة الصوت كبير على الخطة المجانية، لذلك هو مطفأ. تبقى قياسات الصوت البسيطة وتحليل النص.
- لا ترفع تسجيلات عملاء حقيقيين إلا بموافقة جهتك.

</div>
