# -*- coding: utf-8 -*-
"""داشبورد گرافیکی نمره کیفی اپراتورها (Streamlit).

اجرا:  python -m streamlit run app.py   یا دابل‌کلیک روی run_app.bat
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "quality_score"))

import common as C          # noqa: E402
import calculate as K       # noqa: E402

st.set_page_config(page_title="داشبورد نمره کیفی", page_icon="📊",
                   layout="wide", initial_sidebar_state="expanded")

APP_VERSION = "2.0"

# ---------------------------------------------------------------------------
# استایل
# ---------------------------------------------------------------------------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;600;800&display=swap');
html, body, .stApp, .stMarkdown, p, span, div, button, input, label, li {
    font-family: 'Vazirmatn', 'Segoe UI', Tahoma, sans-serif !important;
}
.block-container { padding-top: 1.1rem; padding-bottom: 2rem; direction: rtl; }
section[data-testid="stSidebar"] > div { direction: rtl; }
.qs-banner {
    background: linear-gradient(120deg, #0f3057 0%, #00587a 55%, #008891 100%);
    color: #fff; border-radius: 18px; padding: 1.25rem 1.8rem 1.05rem;
    box-shadow: 0 8px 22px rgba(15,48,87,.28); margin-bottom: .5rem;
}
.qs-banner h1 { color: #fff; font-weight: 800; font-size: 1.85rem; margin: 0; }
.qs-banner p  { color: #d3edf2; margin: .35rem 0 0; font-size: .95rem; }
[data-testid="stMetric"] {
    background: #fff; border: 1px solid #e6ecf2; border-top: 4px solid #008891;
    border-radius: 14px; padding: .8rem 1rem .65rem;
    box-shadow: 0 2px 10px rgba(16,42,67,.07);
}
[data-testid="stMetricValue"] { font-weight: 800; color: #0f3057; }
[data-testid="stMetricLabel"] { color: #5c7080; }
.stButton > button { border-radius: 12px; font-weight: 700; }
.stTabs [data-baseweb="tab"] { font-weight: 600; font-size: .95rem; }
.stTabs [aria-selected="true"] { background: #e6f4f6; color: #00587a; }
[data-testid="stDataFrame"] { border: 1px solid #e6ecf2; border-radius: 12px; overflow: hidden; }
.qs-footer { text-align: center; color: #90a4b3; font-size: .78rem; margin-top: 2.2rem; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

st.markdown(
    '<div class="qs-banner"><h1>📊 داشبورد نمره کیفی اپراتورها</h1>'
    '<p>تولید همسنگ = تولید سالم × ضریب PFMEA&nbsp;&nbsp;|&nbsp;&nbsp;'
    'PPM = تعداد خطا ÷ تولید همسنگ × ۱٫۰۰۰٫۰۰۰</p></div>',
    unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# ابزارها
# ---------------------------------------------------------------------------
def data_fingerprint(root: Path) -> str:
    """اثر انگشت فایل‌های ورودی (زمان آخرین تغییر) برای تشخیص تغییر داده."""
    parts = []
    for name in C.DATA_FILES.values():
        f = C.resolve_data_file(root, name)   # شمارهٔ انتهای اسم متغیر باشد هم پیدا می‌شود
        if f is not None:
            parts.append(f"{f.name}:{f.stat().st_mtime_ns}")
    return "|".join(parts)


def style_fig(fig, height=500, x_title=None, y_title=None):
    """تم یکسان برای همه نمودارها."""
    fig.update_layout(
        template="plotly_white", height=height,
        font=dict(family="Vazirmatn, Segoe UI, Tahoma", size=13),
        margin=dict(l=10, r=30, t=30, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        xaxis_title=x_title, yaxis_title=y_title,
        hoverlabel=dict(font_size=13))
    return fig


C_MAIN, C_ALT, C_OK, C_BAD = "#008891", "#f0b429", "#2e9e6b", "#d9534f"

# ---------------------------------------------------------------------------
# نوار کناری
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### ⚙️ تنظیمات")
    folder = st.text_input("پوشه داده‌ها (فایل‌های اکسل)", value=str(HERE))
    root = Path(folder.strip() or HERE)
    missing = C.missing_data_files(root)

    if missing:
        st.error("این فایل‌ها پیدا نشدند (شمارهٔ انتهای اسم فرقی نمی‌کند):\n"
                 + "\n".join(f"• {m}" for m in missing))
    else:
        st.success("همه فایل‌های ورودی موجود است ✅")
        rows_info = []
        for name in C.DATA_FILES.values():
            f = C.resolve_data_file(root, name)
            if f is not None:
                rows_info.append({"فایل": f.name,
                                  "حجم (KB)": round(f.stat().st_size / 1024)})
        with st.expander("📁 فایل‌های شناسایی‌شده"):
            st.dataframe(pd.DataFrame(rows_info), hide_index=True,
                         use_container_width=True)

    month = st.text_input("فقط یک ماه (مثل 1405/03 — خالی = همه ماه‌ها)", value="")
    month = month.strip() or None

    if st.button("▶ اجرای محاسبه", type="primary", use_container_width=True,
                 disabled=bool(missing)):
        st.session_state["run_key"] = (str(root), month, data_fingerprint(root))
        st.session_state.pop("res", None)
        st.session_state.pop("res_key", None)

    st.divider()
    if st.button("🔄 بروزرسانی کد از گیت‌هاب", use_container_width=True):
        import updater
        status = st.status("بروزرسانی کد (داده‌ها دست نمی‌خورند) ...",
                          expanded=True)
        box = status.empty()

        def _prog(msg, pct=None):
            m = str(msg)
            if pct is None:
                box.caption(m)
            else:
                box.progress(min(100, int(pct)) / 100.0, text=m)

        try:
            ok, msg, err = updater.update_code(HERE, progress=_prog)
        except Exception as exc:  # noqa: BLE001
            ok, err = False, str(exc)
        status.update(label="بروزرسانی کامل شد ✓" if ok else "بروزرسانی ناموفق",
                      state="complete" if ok else "error", expanded=False)
        if ok:
            st.success(f"کد بروز شد ✓ ({msg})")
            st.warning("برای اعمال تغییرات، اپ را ببندید و دوباره run_app.bat "
                       "را اجرا کنید.")
            st.session_state.pop("run_key", None)
        else:
            st.error(f"بروزرسانی ناموفق: {err}")
    st.caption("به‌روزرسانی فقط کد را عوض می‌کند؛ اکسل‌ها، پوشه config و "
               "خروجی‌ها دست نمی‌خورند.")
    st.caption("مخزن گیت‌هاب خصوصی است؛ هنگام بروزرسانی مرورگر باز می‌شود و"
               " فایل ~۱ مگابایتی را ذخیره می‌کنید — بقیهٔ کار خودکار است.")
    st.caption(f"نسخه {APP_VERSION}")

# ---------------------------------------------------------------------------
# اجرای محاسبه (با پیشرفت زنده) یا استفاده از نتیجهٔ ذخیره‌شده
# ---------------------------------------------------------------------------
if "run_key" not in st.session_state:
    st.markdown(
        '<div style="text-align:center; padding: 3.2rem 1rem;">'
        '<div style="font-size:3.4rem">📊</div>'
        '<h2 style="color:#0f3057;">آمادهٔ محاسبهٔ نمره کیفی</h2>'
        '<p style="color:#5c7080; font-size:1.05rem;">مسیر پوشهٔ داده‌ها را در نوار کناری چک کنید و'
        ' «اجرای محاسبه» را بزنید.<br>محاسبه ۱ تا ۳ دقیقه طول می‌کشد و پیشرفت آن'
        ' لحظه‌ای نمایش داده می‌شود.</p></div>', unsafe_allow_html=True)
    st.stop()

folder_s, month_s, fp = st.session_state["run_key"]
key = (folder_s, month_s, fp)

if st.session_state.get("res_key") == key and "res" in st.session_state:
    res = st.session_state["res"]            # نتیجهٔ همین داده‌ها → بدون محاسبهٔ مجدد
else:
    bar = st.progress(0.0, text="آماده‌سازی ...")
    box = st.status("در حال محاسبه ...", expanded=True)

    def live(msg, pct=None):
        box.write(str(msg))
        if pct is not None:
            p = min(int(pct), 100)
            bar.progress(p / 100, text=f"{msg} — ٪{p}")

    try:
        res = K.compute(month_filter=month_s or None, root=Path(folder_s),
                        progress=live)
        report = res["report"]
        res["master"] = K.build_master(report["summary"], report["detail"])
        res["ppm_sheet"] = K.build_ppm_sheet(report["detail"], res["defects"],
                                              res["unnamed"])
    except Exception as exc:  # noqa: BLE001
        box.update(label="خطا در محاسبه", state="error", expanded=True)
        st.error(f"خطا: {exc}")
        st.stop()
    bar.progress(1.0, text="محاسبه تمام شد ✓")
    box.update(label="محاسبه تمام شد ✓", state="complete", expanded=False)
    st.session_state["res"] = res
    st.session_state["res_key"] = key

# ---------------------------------------------------------------------------
# داده‌های نمایش
# ---------------------------------------------------------------------------
master: pd.DataFrame = res["master"]
ppm: pd.DataFrame = res["ppm_sheet"]
defects: pd.DataFrame = res["defects"]
unnamed: pd.DataFrame = res["unnamed"]
months: list = res["months"]

tot_ops = master[master["سطح"] == "جمع کل دوره اپراتور"].copy()
ppm_tot = ppm[ppm["ماه"] == "کل دوره"].copy()
ppm_mon = ppm[ppm["ماه"] != "کل دوره"].copy()

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["📊 نمای کلی", "🏆 اپراتورها", "📈 میانگین PPM زیرعملیات",
     "🐞 ریز خطاها", "📥 خروجی اکسل"])

# ---------------------------------------------------------------------------
# تب ۱: نمای کلی
# ---------------------------------------------------------------------------
with tab1:
    n_named = float(defects["تعداد خطا"].sum())
    n_unnamed = float(unnamed["تعداد خطا"].sum()) if len(unnamed) else 0.0
    n_insp = float(defects.loc[defects["نقش در خطا"] == "بازرس مسبب",
                               "تعداد خطا"].sum()) \
        if "نقش در خطا" in defects.columns else 0.0
    tot_ham = float(tot_ops["تولید همسنگ"].sum())
    c = st.columns(6)
    c[0].metric("👩‍🏭 اپراتورها", f"{len(tot_ops):,}")
    c[1].metric("🗓 ماه‌ها", len(months))
    c[2].metric("⚖️ تولید همسنگ", f"{tot_ham:,.0f}")
    c[3].metric("🐞 خطاهای نام‌دار", f"{n_named:,.0f}")
    c[4].metric("👤‍➖ بدون اسم", f"{n_unnamed:,.0f}")
    c[5].metric("🔍 خطاهای بازرس‌ها", f"{n_insp:,.0f}")

    st.markdown("#### PPM میانگین هر زیرعملیات — کل دوره")
    ch = ppm_tot[ppm_tot["تولید_همسنگ"] > 0].sort_values(
        "PPM میانگین (با خطاهای بدون اسم)")
    fig = go.Figure()
    fig.add_trace(go.Bar(y=ch["زیر عملیات یونیک شده"],
                         x=ch["PPM میانگین (با خطاهای بدون اسم)"],
                         name="با خطاهای بدون اسم", orientation="h",
                         marker_color=C_ALT, opacity=.92))
    fig.add_trace(go.Bar(y=ch["زیر عملیات یونیک شده"], x=ch["PPM میانگین"],
                         name="نام‌دار (مبنای امتیاز)", orientation="h",
                         marker_color=C_MAIN))
    fig.update_layout(barmode="overlay")
    st.plotly_chart(style_fig(fig, 560, "PPM"), use_container_width=True)
    st.caption("🟦 نوار سبزآبی = فقط ایرادهای نام‌دار | 🟨 نوار زرد = با احتساب "
               "ایرادهای بدون اسم (عامل اپراتور ولی بدون نام)")

    l, r = st.columns([2, 3])
    with l:
        st.markdown("#### روند ماهانه")
        zirs = sorted(ppm_mon["زیر عملیات یونیک شده"].unique())
        sel = st.selectbox("زیرعملیات", zirs, index=0)
    with r:
        st.markdown("&nbsp;")
    line_df = ppm_mon[ppm_mon["زیر عملیات یونیک شده"] == sel].sort_values("ماه")
    if len(line_df):
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=line_df["ماه"], y=line_df["PPM میانگین"],
                                 name="نام‌دار", mode="lines+markers",
                                 line=dict(color=C_MAIN, width=3)))
        fig.add_trace(go.Scatter(
            x=line_df["ماه"], y=line_df["PPM میانگین (با خطاهای بدون اسم)"],
            name="با خطاهای بدون اسم", mode="lines+markers",
            line=dict(color=C_ALT, width=3, dash="dot")))
        st.plotly_chart(style_fig(fig, 330, None, "PPM"), use_container_width=True)

    st.markdown("#### تعداد خطا به تفکیک زیرعملیات — کل دوره")
    e = ppm_tot.set_index("زیر عملیات یونیک شده")[
        ["تعداد خطا (کل نام‌دار)", "تعداد خطا (بدون اسم)"]].fillna(0)
    e = e.sort_values("تعداد خطا (کل نام‌دار)")
    fig = go.Figure()
    fig.add_bar(y=e.index, x=e["تعداد خطا (کل نام‌دار)"], name="نام‌دار",
                orientation="h", marker_color=C_MAIN)
    fig.add_bar(y=e.index, x=e["تعداد خطا (بدون اسم)"], name="بدون اسم",
                orientation="h", marker_color=C_ALT)
    fig.update_layout(barmode="stack")
    st.plotly_chart(style_fig(fig, 520, "تعداد خطا"), use_container_width=True)

# ---------------------------------------------------------------------------
# تب ۲: اپراتورها
# ---------------------------------------------------------------------------
with tab2:
    st.markdown("#### جمع کل دوره هر اپراتور")
    q = st.text_input("🔎 جستجوی نام اپراتور", "")
    cols = ["کد پرسنلی", "نام اپراتور", "تولید سالم", "تولید همسنگ", "تعداد خطا",
            "PPM", "امتیاز PPM (از ۵۰)", "درصد امتیاز PPM",
            "نمره نهایی (از ۱۰۰)", "ملاحظات"]
    cols = [c for c in cols if c in tot_ops.columns]
    show = tot_ops[cols].copy()
    if q.strip():
        show = show[show["نام اپراتور"].astype(str).str.contains(q.strip(), na=False)]
    show = show.sort_values("نمره نهایی (از ۱۰۰)", ascending=False,
                            na_position="last")
    cfg_cols = {
        "تولید سالم": st.column_config.NumberColumn(format="%,.0f"),
        "تولید همسنگ": st.column_config.NumberColumn(format="%,.0f"),
        "تعداد خطا": st.column_config.NumberColumn(format="%.0f"),
        "PPM": st.column_config.NumberColumn(format="%.1f"),
        "امتیاز PPM (از ۵۰)": st.column_config.NumberColumn(format="%.0f"),
        "نمره نهایی (از ۱۰۰)": st.column_config.NumberColumn(format="%.0f"),
    }
    if "درصد امتیاز PPM" in show.columns:
        cfg_cols["درصد امتیاز PPM"] = st.column_config.ProgressColumn(
            "درصد امتیاز PPM", min_value=0, max_value=100, format="%.0f%%")
    st.dataframe(show, use_container_width=True, height=560, hide_index=True,
                 column_config=cfg_cols)

    l, r = st.columns(2)
    with l:
        st.markdown("#### 🥇 ۱۰ نفر برتر (نمره نهایی)")
        top = (tot_ops.dropna(subset=["نمره نهایی (از ۱۰۰)"])
               .nlargest(10, "نمره نهایی (از ۱۰۰)")
               .sort_values("نمره نهایی (از ۱۰۰)"))
        fig = go.Figure(go.Bar(x=top["نمره نهایی (از ۱۰۰)"], y=top["نام اپراتور"],
                               orientation="h", marker_color=C_OK,
                               text=top["نمره نهایی (از ۱۰۰)"],
                               textposition="outside"))
        st.plotly_chart(style_fig(fig, 380), use_container_width=True)
    with r:
        st.markdown("#### ⚠️ ۱۰ نفر پایین (نمره نهایی)")
        bot = (tot_ops.dropna(subset=["نمره نهایی (از ۱۰۰)"])
               .nsmallest(10, "نمره نهایی (از ۱۰۰)")
               .sort_values("نمره نهایی (از ۱۰۰)", ascending=False))
        fig = go.Figure(go.Bar(x=bot["نمره نهایی (از ۱۰۰)"], y=bot["نام اپراتور"],
                               orientation="h", marker_color=C_BAD,
                               text=bot["نمره نهایی (از ۱۰۰)"],
                               textposition="outside"))
        st.plotly_chart(style_fig(fig, 380), use_container_width=True)

# ---------------------------------------------------------------------------
# تب ۳: میانگین PPM زیرعملیات
# ---------------------------------------------------------------------------
with tab3:
    st.markdown("#### میانگین PPM هر زیرعملیات (ماهانه + کل دوره)")
    st.dataframe(ppm.sort_values(["ماه", "زیر عملیات یونیک شده"]),
                 use_container_width=True, height=600, hide_index=True)
    st.download_button("⬇️ دانلود CSV این جدول",
                       ppm.to_csv(index=False).encode("utf-8-sig"),
                       "میانگین PPM زیرعملیات.csv", "text/csv")

# ---------------------------------------------------------------------------
# تب ۴: ریز خطاها
# ---------------------------------------------------------------------------
with tab4:
    st.markdown("#### ریز خطاها با فیلتر")
    f1, f2, f3, f4 = st.columns(4)
    role = f1.multiselect("نقش در خطا",
                          list(defects["نقش در خطا"].dropna().unique()))
    mo = f2.multiselect("ماه", months)
    zir = f3.multiselect("زیرعملیات",
                         sorted(defects["زیر عملیات"].dropna().astype(str).unique()))
    agent = f4.multiselect("عامل مسبب",
                           sorted(defects["عامل مسبب"].dropna().astype(str).unique()))
    txt = st.text_input("🔎 جستجو در نام اپراتور/بازرس/شرح عیب", "")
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
        for c_ in ("اپراتور", "بازرس", "شرح عیب", "نام محصول"):
            if c_ in d.columns:
                mask |= d[c_].astype(str).str.contains(txt.strip(), na=False)
        d = d[mask]
    k1, k2 = st.columns(2)
    k1.metric("ردیف‌های فیلترشده", f"{len(d):,}")
    k2.metric("جمع خطا", f"{d['تعداد خطا'].sum():.0f}")
    dcols = [c for c in ["ردیف", "ماه", "نقش در خطا", "عامل مسبب", "اپراتور",
                         "بازرس", "نام محصول", "شرح عیب", "توضیحات تعمیرات",
                         "تعداد خطا", "زیر عملیات", "روش انتساب", "قطعه SMD؟"]
             if c in d.columns]
    st.dataframe(d[dcols], use_container_width=True, height=560, hide_index=True)

# ---------------------------------------------------------------------------
# تب ۵: خروجی اکسل
# ---------------------------------------------------------------------------
with tab5:
    st.markdown("#### 🧾 ساخت فایل اکسل جامع (۱۷ برگه)")
    st.caption("ساخت فایل حدود ۱ تا ۲ دقیقه طول می‌کشد؛ فایل را در اکسل باز نکنید.")
    if st.button("🛠 ساخت فایل اکسل", type="primary"):
        bar = st.progress(0.0, text="در حال نوشتن برگه‌ها ...")

        def sheet_progress(msg, pct=None):
            p = min(int(pct or 0), 100)
            bar.progress(p / 100, text=f"{msg} — ٪{p}")

        out_dir = Path(tempfile.mkdtemp())
        out_path = out_dir / "نمره کیفی.xlsx"
        try:
            K.write_output(res["report"], res["defects"], res["unnamed"],
                           res["prod"], res["cfg"], res["months"], out_path,
                           res["dup_rows"], progress=sheet_progress)
        except Exception as exc:  # noqa: BLE001
            st.error(f"خطا در ساخت فایل: {exc}")
            st.stop()
        bar.progress(1.0, text="فایل ساخته شد ✓")
        st.success("فایل ساخته شد ✅")
        st.download_button(
            "⬇️ دانلود نمره کیفی.xlsx", out_path.read_bytes(),
            "نمره کیفی.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

st.markdown(f'<div class="qs-footer">داشبورد نمره کیفی — نسخه {APP_VERSION} | '
            f'{len(tot_ops):,} اپراتور در {len(months)} ماه | '
            'موتور محاسبه: quality_score</div>', unsafe_allow_html=True)
