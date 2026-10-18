# -*- coding: utf-8 -*-
"""اپ گرافیکی محاسبه نمره کیفی اپراتورها (Streamlit).

اجرا (ویندوز):  python -m streamlit run app.py
یا دابل‌کلیک روی run_app.bat

مسیر پوشه داده‌ها را در نوار کنار بدهید (پوشه‌ای که فایل‌های اکسل در آن هستند)،
«اجرای محاسبه» را بزنید و گزارش گرافیکی را ببینید. فایل اکسل کامل هم با
دکمه دانلود ساخته می‌شود.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "quality_score"))

import common as C  # noqa: E402
import calculate as K  # noqa: E402
import pandas as pd  # noqa: E402

st.set_page_config(page_title="نمره کیفی اپراتورها", page_icon="📊", layout="wide")

st.title("📊 نمره کیفی اپراتورها")
st.caption("تولید همسنگ = تولید سالم × ضریب | PPM = خطا ÷ همسنگ × ۱٫۰۰۰٫۰۰۰")


# ---------------------------------------------------------------------------
# ابزارها
# ---------------------------------------------------------------------------
def data_fingerprint(root: Path) -> str:
    """اثر انگشت فایل‌های ورودی (زمان آخرین تغییر) برای کش شدن نتایج."""
    parts = []
    for name in C.DATA_FILES.values():
        f = C.resolve_data_file(root, name)   # شمارهٔ انتهای اسم متغیر باشد هم پیدا می‌شود
        if f is not None:
            parts.append(f"{f.name}:{f.stat().st_mtime_ns}")
    return "|".join(parts)


@st.cache_data(show_spinner=False)
def run_compute(folder: str, month: str, fingerprint: str):
    """اجرای محاسبه — فقط وقتی فایل‌های ورودی عوض شده‌اند دوباره اجرا می‌شود."""
    root = Path(folder)
    log = []

    def progress(msg):
        log.append(str(msg))

    res = K.compute(month_filter=month or None, root=root, progress=progress)
    res["log"] = log
    # جدول‌های نمایشی اصلی
    report = res["report"]
    res["master"] = K.build_master(report["summary"], report["detail"])
    res["ppm_sheet"] = K.build_ppm_sheet(report["detail"], res["defects"], res["unnamed"])
    return res


# ---------------------------------------------------------------------------
# نوار کناری: پوشه داده + ماه + اجرا
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ ورودی")
    folder = st.text_input("پوشه داده‌ها (فایل‌های اکسل)", value=str(HERE))
    root = Path(folder.strip() or HERE)
    missing = C.missing_data_files(root)
    if missing:
        st.error("این فایل‌ها پیدا نشدند (شمارهٔ انتهای اسم فرقی نمی‌کند):\n"
                 + "\n".join(f"• {m}" for m in missing))
    else:
        st.success("همه فایل‌های ورودی موجود است ✅")
        for key, label in (("perf", "کارایی"), ("quality", "کیفیت")):
            f = C.resolve_data_file(root, C.DATA_FILES[key])
            if f is not None and f.name != C.DATA_FILES[key]:
                st.caption(f"({label} از فایل «{f.name}» خوانده می‌شود)")
    month = st.text_input("فقط یک ماه (مثل 1405/03 — خالی = همه ماه‌ها)", value="")
    month = month.strip() or None
    if st.button("▶ اجرای محاسبه", type="primary", use_container_width=True,
                 disabled=bool(missing)):
        st.session_state["run_key"] = (str(root), month, data_fingerprint(root))
        st.session_state.pop("res", None)

st.divider()

if "run_key" not in st.session_state:
    st.info("👈 مسیر پوشه داده‌ها را در نوار کناری چک کنید و «اجرای محاسبه» را بزنید. "
            "محاسبه حدود ۱ تا ۳ دقیقه طول می‌کشد.")
    st.markdown(
        "### فایل‌های لازم در پوشه داده\n"
        "- کارایی پرسنل (1).xlsx — تولید سالم هر اپراتور\n"
        "- اطلاعات جامع کیفیت حین تولید (7).xlsx — ریز عیوب\n"
        "- گروه بندی محصولات.xlsx | زیر عملیات یونیک شده.xlsx | ضریب ایستگاه های تولیدی.xlsx\n"
        "- PPM.xlsx (جدول امتیازدهی) | اسامی بازرس.xlsx | قطعه.xlsx"
    )
    st.stop()

with st.status("در حال محاسبه ...", expanded=True) as status:
    try:
        res = run_compute(st.session_state["run_key"][0],
                          st.session_state["run_key"][1] or "",
                          st.session_state["run_key"][2])
    except Exception as exc:  # noqa: BLE001
        status.update(label="خطا در محاسبه", state="error")
        st.error(f"خطا: {exc}")
        st.stop()
    for line in res["log"]:
        st.write(line)
    status.update(label="محاسبه تمام شد ✅", state="complete", expanded=False)

# ---------------------------------------------------------------------------
# داده‌های آماده نمایش
# ---------------------------------------------------------------------------
master: pd.DataFrame = res["master"]
ppm: pd.DataFrame = res["ppm_sheet"]
defects: pd.DataFrame = res["defects"]
unnamed: pd.DataFrame = res["unnamed"]
months: list = res["months"]

tot_ops = master[master["سطح"] == "جمع کل دوره اپراتور"]
ppm_tot = ppm[ppm["ماه"] == "کل دوره"].copy()
ppm_mon = ppm[ppm["ماه"] != "کل دوره"].copy()

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["📊 نمای کلی", "🏆 اپراتورها", "📈 میانگین PPM زیرعملیات", "🐞 ریز خطاها", "📥 خروجی اکسل"])

# ---------------------------------------------------------------------------
# تب ۱: نمای کلی
# ---------------------------------------------------------------------------
with tab1:
    n_named = float(defects["تعداد خطا"].sum())
    n_unnamed = float(unnamed["تعداد خطا"].sum()) if len(unnamed) else 0.0
    n_insp = float(defects.loc[defects["نقش در خطا"] == "بازرس مسبب", "تعداد خطا"].sum()) \
        if "نقش در خطا" in defects.columns else 0.0
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("اپراتورها", f"{len(tot_ops):,}")
    c2.metric("ماه‌ها", len(months))
    c3.metric("خطاهای نام‌دار", f"{n_named:,.0f}")
    c4.metric("خطاهای بدون اسم", f"{n_unnamed:,.0f}")
    c5.metric("خطاهای بازرس‌ها", f"{n_insp:,.0f}")

    st.subheader("PPM میانگین هر زیرعملیات (کل دوره)")
    ch = ppm_tot.dropna(subset=["تولید_همسنگ"])
    ch = ch[ch["تولید_همسنگ"] > 0].sort_values("PPM میانگین (با خطاهای بدون اسم)",
                                                ascending=False)
    st.bar_chart(ch.set_index("زیر عملیات یونیک شده")
                 [["PPM میانگین", "PPM میانگین (با خطاهای بدون اسم)"]],
                 horizontal=True, height=520,
                 x_label="PPM", y_label="زیرعملیات")
    st.caption("نوار روشن‌تر = با احتساب ایرادهای بدون اسم (عامل اپراتور ولی بدون نام)")

    st.subheader("روند ماهانه PPM یک زیرعملیات")
    zirs = sorted(ppm_mon["زیر عملیات یونیک شده"].unique())
    sel = st.selectbox("زیرعملیات", zirs, index=0)
    line_df = ppm_mon[ppm_mon["زیر عملیات یونیک شده"] == sel].set_index("ماه")
    if len(line_df):
        st.line_chart(line_df[["PPM میانگین", "PPM میانگین (با خطاهای بدون اسم)"]],
                      x_label="ماه", y_label="PPM")

    st.subheader("تعداد خطا به تفکیک زیرعملیات (کل دوره)")
    err_ch = ppm_tot.set_index("زیر عملیات یونیک شده")[
        ["تعداد خطا (کل نام‌دار)", "تعداد خطا (بدون اسم)"]].sort_values(
        "تعداد خطا (کل نام‌دار)", ascending=True)
    st.bar_chart(err_ch, horizontal=True, height=520)

# ---------------------------------------------------------------------------
# تب ۲: اپراتورها
# ---------------------------------------------------------------------------
with tab2:
    st.subheader("جمع کل دوره هر اپراتور")
    q = st.text_input("جستجوی نام اپراتور", "")
    cols = ["کد پرسنلی", "نام اپراتور", "تولید سالم", "تولید همسنگ", "تعداد خطا",
            "PPM", "امتیاز PPM (از ۵۰)", "نمره نهایی (از ۱۰۰)", "ملاحظات"]
    cols = [c for c in cols if c in tot_ops.columns]
    show = tot_ops[cols].copy()
    if q.strip():
        show = show[show["نام اپراتور"].astype(str).str.contains(q.strip(), na=False)]
    st.dataframe(show.sort_values("نمره نهایی (از ۱۰۰)", ascending=False),
                 use_container_width=True, height=560)

    left, right = st.columns(2)
    with left:
        st.subheader("۱۰ نفر برتر (نمره نهایی)")
        top = (tot_ops.dropna(subset=["نمره نهایی (از ۱۰۰)"])
               .nlargest(10, "نمره نهایی (از ۱۰۰)")
               .set_index("نام اپراتور")["نمره نهایی (از ۱۰۰)"])
        st.bar_chart(top, horizontal=True)
    with right:
        st.subheader("۱۰ نفر پایین (نمره نهایی)")
        bot = (tot_ops.dropna(subset=["نمره نهایی (از ۱۰۰)"])
               .nsmallest(10, "نمره نهایی (از ۱۰۰)")
               .set_index("نام اپراتور")["نمره نهایی (از ۱۰۰)"])
        st.bar_chart(bot, horizontal=True)

# ---------------------------------------------------------------------------
# تب ۳: میانگین PPM زیرعملیات
# ---------------------------------------------------------------------------
with tab3:
    st.subheader("میانگین PPM هر زیرعملیات (ماهانه + کل دوره)")
    st.dataframe(ppm.sort_values(["ماه", "زیر عملیات یونیک شده"]),
                 use_container_width=True, height=600)
    csv = ppm.to_csv(index=False).encode("utf-8-sig")
    st.download_button("⬇️ دانلود CSV این جدول", csv, "میانگین PPM زیرعملیات.csv",
                       "text/csv")

# ---------------------------------------------------------------------------
# تب ۴: ریز خطاها
# ---------------------------------------------------------------------------
with tab4:
    st.subheader("ریز خطاها با فیلتر")
    f1, f2, f3, f4 = st.columns(4)
    role = f1.multiselect("نقش در خطا", list(defects["نقش در خطا"].dropna().unique()))
    mo = f2.multiselect("ماه", months)
    zir = f3.multiselect("زیرعملیات",
                         sorted(defects["زیر عملیات"].dropna().astype(str).unique()))
    agent = f4.multiselect("عامل مسبب",
                           sorted(defects["عامل مسبب"].dropna().astype(str).unique()))
    txt = st.text_input("جستجو در نام اپراتور/بازرس/شرح عیب", "")
    d = defects.copy()
    if role:
        d = d[d["نقش در خطا"].isin(role)]
    if mo:
        d = d[d["ماه"].isin(mo)]
    if zir:
        d = d[d["زیر عملیات"].isin(zir)]
    if agent:
        d = d[d["عامل مسبب"].isin(agent)]
    if txt.strip():
        mask = pd.Series(False, index=d.index)
        for c in ("اپراتور", "بازرس", "شرح عیب", "نام محصول"):
            if c in d.columns:
                mask |= d[c].astype(str).str.contains(txt.strip(), na=False)
        d = d[mask]
    dcols = [c for c in ["ردیف", "ماه", "نقش در خطا", "عامل مسبب", "اپراتور", "بازرس",
                         "نام محصول", "شرح عیب", "توضیحات تعمیرات", "تعداد خطا",
                         "زیر عملیات", "روش انتساب", "قطعه SMD؟"] if c in d.columns]
    st.caption(f"{len(d):,} ردیف | جمع خطا: {d['تعداد خطا'].sum():.0f}")
    st.dataframe(d[dcols], use_container_width=True, height=600)

# ---------------------------------------------------------------------------
# تب ۵: خروجی اکسل
# ---------------------------------------------------------------------------
with tab5:
    st.subheader("ساخت و دانلود فایل اکسل جامع (۱۷ برگه)")
    st.caption("ساخت فایل حدود ۲ تا ۳ دقیقه طول می‌کشد؛ فایل را در اکسل باز نکنید.")
    if st.button("🛠 ساخت فایل اکسل", type="primary"):
        with st.spinner("در حال نوشتن ۱۷ برگه ..."):
            out_dir = Path(tempfile.mkdtemp())
            out_path = out_dir / "نمره کیفی.xlsx"
            K.write_output(res["report"], defects, unnamed, res["prod"], res["cfg"],
                           months, out_path, res["dup_rows"])
        st.success("فایل ساخته شد ✅")
        st.download_button("⬇️ دانلود نمره کیفی.xlsx", out_path.read_bytes(),
                           "نمره کیفی.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
