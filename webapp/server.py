# -*- coding: utf-8 -*-
"""سرور وب داشبورد نمره کیفی (FastAPI — معماری شبیه ELANE-KEIFI).

اجرا:  python run_web.py   یا   run_app.bat
ساختار: این فایل فقط API و سرو فرانت‌اند است؛ محاسبهٔ سنگین در نخِ جدا
اجرا می‌شود و پیشرفت آن از /api/run/status قابل پیگیری است. نتیجهٔ آخرین
محاسبه در data/cache.pkl ذخیره می‌شود تا بعد از بستن برنامه فوراً برگردد.
"""
from __future__ import annotations

import json
import pickle
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent.parent          # ریشهٔ پروژه
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "quality_score"))

import common as C          # noqa: E402
import calculate as K       # noqa: E402

APP_VERSION = "3.0"
STATIC = Path(__file__).resolve().parent / "static"
CACHE_PATH = HERE / "data" / "cache.pkl"

app = FastAPI(title="داشبورد نمره کیفی", version=APP_VERSION)

# ---------------------------------------------------------------------------
# وضعیت سراسری
# ---------------------------------------------------------------------------
STATE: dict[str, Any] = {"phase": "idle", "pct": 0, "msg": "", "log": [],
                         "error": "", "started_at": None, "finished_at": None,
                         "meta": None, "res": None}
EXPORT: dict[str, Any] = {"status": "idle", "pct": 0, "msg": "", "path": None,
                          "error": "", "finished_at": None}
UPDATE: dict[str, Any] = {"status": "idle", "pct": 0, "log": [], "error": "",
                          "done": None}

DEF_ZIR = "زیر عملیات"          # ستون زیرعملیاتِ منتسب‌شده در ریز خطاها
OP_COLS = ["کد پرسنلی", "نام اپراتور", "تولید سالم", "تولید همسنگ", "تعداد خطا",
           "PPM", "امتیاز PPM (از ۵۰)", "درصد امتیاز PPM",
           "نمره نهایی (از ۱۰۰)", "ملاحظات"]
DEF_COLS = ["ردیف", "ماه", "نقش در خطا", "عامل مسبب", "اپراتور", "بازرس",
            "نام محصول", "شرح عیب", "توضیحات تعمیرات", "تعداد خطا",
            "زیر عملیات", "روش انتساب",
            "خط (از فایل بازرس)", "قطعه SMD؟"]

REPORT_DATASETS = {
    "defects": {"label": "ریز خطاها", "frame": "defects",
                "fields": ["ماه", "نقش در خطا", "عامل مسبب", DEF_ZIR,
                           "خط (از فایل بازرس)",
                           "نام محصول", "روش انتساب", "شرح عیب"],
                "values": ["تعداد ردیف", "جمع تعداد خطا"]},
    "summary": {"label": "خلاصهٔ اپراتور-ماه", "frame": "summary",
                "fields": ["ماه", "گروه جدول PPM (غالب)", "خانواده محصول (غالب)",
                           "حجم تولید کافی (≥۵۰۰ همسنگ)"],
                "values": ["تعداد اپراتور-ماه", "جمع تولید همسنگ",
                           "جمع تعداد خطا", "میانگین نمره نهایی"]},
    "ppm": {"label": "میانگین PPM زیرعملیات", "frame": "ppm_sheet",
            "fields": ["ماه", "زیر عملیات یونیک شده"],
            "values": ["میانگین PPM", "جمع تعداد خطا", "جمع تولید همسنگ",
                       "تعداد اپراتور"]},
}


# ---------------------------------------------------------------------------
# ابزارها
# ---------------------------------------------------------------------------
def _df_json(df: pd.DataFrame):
    if df is None:
        return []
    return json.loads(df.to_json(orient="records", force_ascii=False,
                                 double_precision=4))


def _num(v):
    """تبدیل امن به float برای JSON (NaN/None → None)."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return None if (f != f or f in (float("inf"), float("-inf"))) else f


def data_fingerprint(root: Path) -> str:
    parts = []
    for name in C.DATA_FILES.values():
        f = C.resolve_data_file(root, name)
        if f is not None:
            parts.append(f"{f.name}:{f.stat().st_mtime_ns}")
    return "|".join(parts)


def _save_cache():
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CACHE_PATH, "wb") as f:
            pickle.dump({"meta": STATE["meta"], "res": STATE["res"]}, f,
                        protocol=pickle.HIGHEST_PROTOCOL)
    except Exception:                                   # noqa: BLE001
        pass


def _load_cache():
    if not CACHE_PATH.exists():
        return
    try:
        with open(CACHE_PATH, "rb") as f:
            blob = pickle.load(f)
        STATE["res"] = blob["res"]
        STATE["meta"] = blob["meta"]
        STATE["phase"] = "ready"
        STATE["pct"] = 100
        STATE["msg"] = "نتیجهٔ ذخیره‌شده بارگذاری شد"
    except Exception:                                   # noqa: BLE001
        pass


def _require_res():
    if STATE["res"] is None:
        raise HTTPException(409, "هنوز محاسبه‌ای انجام نشده؛ اول «اجرای محاسبه» را بزنید.")
    return STATE["res"]


# ---------------------------------------------------------------------------
# اجرای محاسبه در نخ جدا
# ---------------------------------------------------------------------------
class RunBody(BaseModel):
    folder: str = ""
    month: str = ""


def _run_thread(folder: str, month: str):
    try:
        root = Path(folder.strip() or HERE)
        missing = C.missing_data_files(root)
        if missing:
            raise RuntimeError("فایل‌های ورودی پیدا نشدند: " + "، ".join(missing))

        def prog(msg, pct=None):
            STATE["msg"] = str(msg)
            if pct is not None:
                STATE["pct"] = max(STATE["pct"], min(int(pct), 99))
            STATE["log"] = (STATE["log"] + [f"{time.strftime('%H:%M:%S')}  {msg}"])[-200:]

        STATE["log"] = []
        STATE["pct"] = 1
        res = K.compute(month_filter=month.strip() or None, root=root,
                        progress=prog)
        prog("ساخت جدول جامع اپراتورها ...", 97)
        res["master"] = K.build_master(res["report"]["summary"],
                                       res["report"]["detail"])
        res["ppm_sheet"] = K.build_ppm_sheet(res["report"]["detail"],
                                             res["defects"], res["unnamed"])
        STATE["res"] = res
        ops = res["master"]
        n_ops = int((ops["سطح"] == "جمع کل دوره اپراتور").sum())
        STATE["meta"] = {
            "folder": str(root), "month": month.strip() or None,
            "fingerprint": data_fingerprint(root),
            "months": list(res["months"]),
            "n_ops": n_ops,
            "n_defects": int(res["defects"]["تعداد خطا"].sum())
            if len(res["defects"]) else 0,
            "saved_at": time.time(),
        }
        STATE["phase"] = "ready"
        STATE["pct"] = 100
        STATE["msg"] = "محاسبه تمام شد ✓"
        STATE["finished_at"] = time.time()
        _save_cache()
    except Exception as exc:                            # noqa: BLE001
        STATE["phase"] = "error"
        STATE["error"] = f"{exc}"
        STATE["msg"] = "خطا در محاسبه"
        STATE["log"] = STATE["log"] + [traceback.format_exc()[-1500:]]
    finally:
        STATE["finished_at"] = time.time()


@app.post("/api/run")
def api_run(body: RunBody):
    if STATE["phase"] == "running":
        raise HTTPException(409, "محاسبه در حال اجراست؛ صبر کنید.")
    STATE.update(phase="running", pct=0, msg="شروع ...", error="",
                 started_at=time.time(), finished_at=None, meta=None, res=None)
    threading.Thread(target=_run_thread, args=(body.folder, body.month),
                     daemon=True).start()
    return {"ok": True}


@app.get("/api/run/status")
def api_run_status():
    return {"phase": STATE["phase"], "pct": STATE["pct"], "msg": STATE["msg"],
            "log": STATE["log"][-60:], "error": STATE["error"],
            "meta": STATE["meta"],
            "finished_at": STATE["finished_at"]}


# ---------------------------------------------------------------------------
# فایل‌های داده
# ---------------------------------------------------------------------------
@app.get("/api/files")
def api_files(folder: str = ""):
    root = Path(folder.strip() or HERE)
    ok = root.exists() and root.is_dir()
    files = []
    if ok:
        for name in C.DATA_FILES.values():
            f = C.resolve_data_file(root, name)
            if f is not None:
                files.append({"name": f.name,
                              "size_kb": round(f.stat().st_size / 1024),
                              "mtime": f.stat().st_mtime})
    return {"folder": str(root), "exists": ok,
            "missing": C.missing_data_files(root) if ok else
                       ["مسیر پوشه پیدا نشد"],
            "files": files, "is_repo_default": str(root) == str(HERE)}


# ---------------------------------------------------------------------------
# داشبورد
# ---------------------------------------------------------------------------
@app.get("/api/dashboard")
def api_dashboard():
    res = _require_res()
    master = res["master"]
    ppm = res["ppm_sheet"]
    defects, unnamed = res["defects"], res["unnamed"]
    tot = master[master["سطح"] == "جمع کل دوره اپراتور"].copy()
    ppm_tot = ppm[ppm["ماه"] == "کل دوره"].copy()
    ppm_mon = ppm[ppm["ماه"] != "کل دوره"].copy()

    n_insp = 0.0
    if "نقش در خطا" in defects.columns:
        n_insp = float(defects.loc[defects["نقش در خطا"] == "بازرس مسبب",
                                   "تعداد خطا"].sum())
    score = pd.to_numeric(tot["نمره نهایی (از ۱۰۰)"], errors="coerce")
    kpis = {
        "n_ops": int(len(tot)),
        "months": list(res["months"]),
        "ham": _num(tot["تولید همسنگ"].sum()),
        "n_named": _num(defects["تعداد خطا"].sum()) if len(defects) else 0.0,
        "n_unnamed": _num(unnamed["تعداد خطا"].sum()) if len(unnamed) else 0.0,
        "n_insp": _num(n_insp),
        "score_avg": _num(score.mean()),
        "n_ops_scored": int(score.notna().sum()),
    }

    # PPM هر زیرعملیات (مرتب بر اساس PPM)
    ch = ppm_tot[ppm_tot["تولید_همسنگ"] > 0].sort_values(
        "PPM میانگین (با خطاهای بدون اسم)")
    ppm_chart = {
        "zirs": ch["زیر عملیات یونیک شده"].tolist(),
        "ppm": [_num(v) for v in ch["PPM میانگین"]],
        "ppm_all": [_num(v) for v in ch["PPM میانگین (با خطاهای بدون اسم)"]],
        "errs": [_num(v) for v in ch["تعداد خطا (کل نام‌دار)"]],
        "errs_un": [_num(v) for v in ch["تعداد خطا (بدون اسم)"]],
    }

    # خطا بر اساس خط
    line_col = "خط (از فایل بازرس)"
    by_line = None
    if line_col in defects.columns and len(defects):
        g = (defects.assign(خط=defects[line_col].fillna("نامشخص"))
             .groupby("خط")["تعداد خطا"].sum().sort_values())
        by_line = {"labels": g.index.tolist(),
                   "values": [_num(v) for v in g.values]}

    # روند ماهانه (هر زیرعملیات + میانگین کل)
    mon_rows = []
    for z, g in ppm_mon.groupby("زیر عملیات یونیک شده"):
        g = g.sort_values("ماه")
        mon_rows.append({"zir": z, "months": g["ماه"].tolist(),
                         "ppm": [_num(v) for v in g["PPM میانگین"]],
                         "ppm_all": [_num(v) for v in
                                     g["PPM میانگین (با خطاهای بدون اسم)"]]})
    trend_months = sorted(ppm_mon["ماه"].unique().tolist())

    # نقش / عامل
    by_role = by_agent = None
    if len(defects):
        r = defects.groupby("نقش در خطا")["تعداد خطا"].sum()
        by_role = {"labels": r.index.tolist(), "values": [_num(v) for v in r.values]}
        if "عامل مسبب" in defects.columns:
            a = defects.groupby(defects["عامل مسبب"].fillna("نامشخص"))["تعداد خطا"].sum()
            a = a.sort_values(ascending=False).head(10)
            by_agent = {"labels": a.index.tolist(), "values": [_num(v) for v in a.values]}

    # برترین / پایین‌ترین ۱۰
    def _top(df, col, n, asc):
        d = df.dropna(subset=[col]).nlargest(n, col) if not asc else \
            df.dropna(subset=[col]).nsmallest(n, col)
        d = d.sort_values(col, ascending=asc)
        return {"names": d["نام اپراتور"].tolist(),
                "values": [_num(v) for v in d[col]]}

    top10 = _top(tot, "نمره نهایی (از ۱۰۰)", 10, False)
    bot10 = _top(tot, "نمره نهایی (از ۱۰۰)", 10, True)

    # توزیع نمره
    bins = [0, 50, 60, 70, 80, 90, 95, 100.01]
    labels = ["<۵۰", "۵۰–۶۰", "۶۰–۷۰", "۷۰–۸۰", "۸۰–۹۰", "۹۰–۹۵", "۹۵–۱۰۰"]
    cut = pd.cut(score.dropna(), bins=bins, labels=labels, right=False)
    dist = cut.value_counts().reindex(labels).fillna(0)

    return {"kpis": kpis, "ppm_chart": ppm_chart, "by_line": by_line,
            "monthly": mon_rows, "trend_months": trend_months,
            "by_role": by_role, "by_agent": by_agent,
            "top10": top10, "bot10": bot10,
            "dist": {"labels": labels, "values": [int(v) for v in dist.values]}}


# ---------------------------------------------------------------------------
# اپراتورها
# ---------------------------------------------------------------------------
@app.get("/api/operators")
def api_operators(search: str = "", zir: str = "", month: str = "",
                  sort: str = "نمره نهایی (از ۱۰۰)", dir: str = "desc",
                  page: int = 1, size: int = 25):
    res = _require_res()
    master = res["master"]
    tot = master[master["سطح"] == "جمع کل دوره اپراتور"].copy()
    if search.strip():
        tot = tot[tot["نام اپراتور"].astype(str).str.contains(
            search.strip(), na=False)]
    if zir:
        tot = tot[tot["زیرعملیات"].astype(str).str.contains(zir, na=False,
                                                            regex=False)]
    if month:
        tot = tot[tot["ماه"].astype(str) == month]
    cols = [c for c in OP_COLS if c in tot.columns]
    df = tot[cols].copy()
    if sort in df.columns:
        df = df.sort_values(sort, ascending=(dir == "asc"),
                            na_position="last")
    total = int(len(df))
    size = max(5, min(size, 200))
    page = max(1, page)
    df = df.iloc[(page - 1) * size: page * size]
    zirs = sorted({z.strip() for x in master["زیرعملیات"].dropna().astype(str)
                   for z in [x]})
    return {"rows": _df_json(df), "columns": cols, "total": total,
            "page": page, "size": size,
            "zirs": [z for z in zirs if z not in ("جمع کل دوره", "تعیین‌نشده")],
            "months": list(res["months"])}


@app.get("/api/operators/detail")
def api_operator_detail(code: str, name: str):
    res = _require_res()
    master = res["master"]
    code_s = str(code).strip()
    m = master[(master["نام اپراتور"] == name)]
    if code_s:
        m = m[m["کد پرسنلی"].astype(str).str.strip() == code_s]
    per_month = m[m["سطح"] == "جمع ماهانه اپراتور"].sort_values("ماه")
    per_zir = m[m["سطح"] == "زیرعملیات"]
    total_row = m[m["سطح"] == "جمع کل دوره اپراتور"]

    defects = res["defects"]
    d = defects[defects["اپراتور"].astype(str) == str(name)] if len(defects) \
        else defects
    dcols = [c for c in DEF_COLS if c in d.columns]
    return {"total": _df_json(total_row), "monthly": _df_json(per_month),
            "by_zir": _df_json(per_zir), "defects": _df_json(d[dcols])}


# ---------------------------------------------------------------------------
# ریز خطاها
# ---------------------------------------------------------------------------
@app.get("/api/defects/facets")
def api_defects_facets():
    res = _require_res()
    d = res["defects"]
    def uniq(col):
        if col not in d.columns:
            return []
        return sorted(x for x in d[col].dropna().astype(str).unique() if x)
    return {"roles": uniq("نقش در خطا"), "months": list(res["months"]),
            "zirs": uniq(DEF_ZIR),
            "agents": uniq("عامل مسبب"),
            "lines": uniq("خط (از فایل بازرس)")}


@app.get("/api/defects")
def api_defects(role: str = "", month: str = "", zir: str = "", agent: str = "",
                line: str = "", q: str = "", page: int = 1, size: int = 50,
                csv: int = 0):
    res = _require_res()
    d = res["defects"].copy()
    if role:
        d = d[d["نقش در خطا"].astype(str) == role]
    if month:
        d = d[d["ماه"].astype(str) == month]
    if zir:
        d = d[d[DEF_ZIR].astype(str) == zir]
    if agent:
        d = d[d["عامل مسبب"].astype(str) == agent]
    if line:
        d = d[d["خط (از فایل بازرس)"].astype(str) == line]
    if q.strip():
        mask = pd.Series(False, index=d.index)
        for c in ("اپراتور", "بازرس", "شرح عیب", "نام محصول", "توضیحات تعمیرات"):
            if c in d.columns:
                mask |= d[c].astype(str).str.contains(q.strip(), na=False)
        d = d[mask]
    dcols = [c for c in DEF_COLS if c in d.columns]
    if csv:
        out = d[dcols].to_csv(index=False).encode("utf-8-sig")
        return Response(out, media_type="text/csv",
                        headers={"Content-Disposition":
                                 "attachment; filename=defects.csv"})
    total = int(len(d))
    sum_err = _num(d["تعداد خطا"].sum()) if len(d) else 0.0
    size = max(5, min(size, 500))
    page = max(1, page)
    dd = d[dcols].iloc[(page - 1) * size: page * size]
    return {"rows": _df_json(dd), "columns": dcols, "total": total,
            "sum_err": sum_err, "page": page, "size": size}


# ---------------------------------------------------------------------------
# میانگین PPM زیرعملیات
# ---------------------------------------------------------------------------
@app.get("/api/ppm")
def api_ppm(month: str = "", csv: int = 0):
    res = _require_res()
    ppm = res["ppm_sheet"]
    if month:
        ppm = ppm[ppm["ماه"].astype(str) == month]
    ppm = ppm.sort_values(["ماه", "زیر عملیات یونیک شده"])
    if csv:
        out = ppm.to_csv(index=False).encode("utf-8-sig")
        return Response(out, media_type="text/csv",
                        headers={"Content-Disposition":
                                 "attachment; filename=ppm.csv"})
    return {"rows": _df_json(ppm),
            "months": ["کل دوره"] + list(res["months"])}


# ---------------------------------------------------------------------------
# گزارش‌ها: گروه‌بندی + جدول متقاطع
# ---------------------------------------------------------------------------
def _report_frame(dataset: str) -> pd.DataFrame:
    res = _require_res()
    spec = REPORT_DATASETS.get(dataset)
    if not spec:
        raise HTTPException(400, f"مجموعهٔ ناشناخته: {dataset}")
    frame = spec["frame"]
    if frame == "summary":                    # داخل res["report"] است
        return res["report"]["summary"], spec
    return res[frame], spec


def _agg_value(df: pd.DataFrame, value: str):
    """محاسبهٔ مقدار تجمیعی بر اساس نام مقدار گزارش."""
    if value == "تعداد ردیف" or value == "تعداد اپراتور-ماه":
        return df.assign(_v=1)["_v"]
    if value == "جمع تعداد خطا":
        return pd.to_numeric(df.get("تعداد خطا"), errors="coerce").fillna(0)
    if value == "جمع تولید همسنگ":
        return pd.to_numeric(df.get("تولید_همسنگ", df.get("تولید همسنگ")),
                             errors="coerce").fillna(0)
    if value == "میانگین نمره نهایی":
        return pd.to_numeric(df.get("نمره نهایی (با فرض امتیاز کامل الزامات)"),
                             errors="coerce")
    if value == "میانگین PPM":
        return pd.to_numeric(df.get("PPM میانگین"), errors="coerce")
    if value == "تعداد اپراتور":
        return pd.to_numeric(df.get("تعداد_اپراتور"), errors="coerce").fillna(0)
    raise HTTPException(400, f"مقدار ناشناخته: {value}")


@app.get("/api/report/group")
def api_report_group(dataset: str = "defects", by: str = "ماه",
                     value: str = "جمع تعداد خطا", top: int = 20):
    df, spec = _report_frame(dataset)
    if by not in df.columns:
        raise HTTPException(400, f"فیلد ناشناخته: {by}")
    d = df.copy()
    d["_k"] = d[by].fillna("نامشخص").astype(str)
    d["_v"] = _agg_value(df, value)
    avg_mode = value.startswith("میانگین")
    if avg_mode:
        g = d.groupby("_k")["_v"].mean()
    else:
        g = d.groupby("_k")["_v"].sum().sort_values(ascending=False)
    total = float(g.sum()) if not avg_mode else None
    rows = [{"key": k, "value": _num(v),
             "pct": (round(v / total * 100, 1) if total else None)}
            for k, v in g.items()]
    if avg_mode:
        rows = sorted(rows, key=lambda r: (r["value"] is None,
                                           -(r["value"] or 0)))
    if not avg_mode and len(rows) > top:
        rest = sum(r["value"] or 0 for r in rows[top:])
        rows = rows[:top]
        if rest:
            rows.append({"key": "سایر", "value": _num(rest),
                         "pct": round(rest / total * 100, 1) if total else None})
    return {"dataset": dataset, "by": by, "value": value, "rows": rows,
            "total": _num(total) if total is not None else None,
            "avg_mode": avg_mode}


@app.get("/api/report/pivot")
def api_report_pivot(dataset: str = "ppm", rows: str = "زیر عملیات یونیک شده",
                     cols: str = "ماه", value: str = "میانگین PPM"):
    df, spec = _report_frame(dataset)
    for f in (rows, cols):
        if f not in df.columns:
            raise HTTPException(400, f"فیلد ناشناخته: {f}")
    d = df.copy()
    d["_r"] = d[rows].fillna("نامشخص").astype(str)
    d["_c"] = d[cols].fillna("نامشخص").astype(str)
    d["_v"] = _agg_value(df, value)
    avg_mode = value.startswith("میانگین")
    agg = "mean" if avg_mode else "sum"
    pv = pd.pivot_table(d, index="_r", columns="_c", values="_v",
                        aggfunc=agg)
    col_order = [c for c in pv.columns.tolist()]
    if "کل دوره" in col_order:
        col_order = ["کل دوره"] + [c for c in col_order if c != "کل دوره"]
    else:
        col_order = sorted(col_order)
    pv = pv.reindex(columns=col_order)
    if avg_mode:
        # میانگین کل: میانگین همهٔ ردیف‌ها (وزن‌نشده)
        pv["میانگین"] = pv.mean(axis=1)
    else:
        pv["جمع"] = pv.sum(axis=1)
    pv = pv.sort_values(pv.columns[-1], ascending=False)
    return {"rows_field": rows, "cols_field": cols, "value": value,
            "columns": pv.columns.tolist(),
            "rows": [{"key": idx,
                      "values": [_num(v) for v in pv.loc[idx].tolist()]}
                     for idx in pv.index]}


@app.get("/api/report/options")
def api_report_options():
    out = {}
    for key, spec in REPORT_DATASETS.items():
        df, _spec = _report_frame(key)
        fields = [f for f in spec["fields"] if f in df.columns]
        out[key] = {"label": spec["label"], "fields": fields,
                    "values": spec["values"]}
    return {"datasets": out}


# ---------------------------------------------------------------------------
# خروجی اکسل
# ---------------------------------------------------------------------------
def _export_thread():
    try:
        import tempfile
        res = STATE["res"]
        EXPORT.update(status="running", pct=0, msg="آماده‌سازی ...",
                      error="", path=None)
        out_dir = Path(tempfile.mkdtemp(prefix="nomre_xlsx_"))
        out_path = out_dir / "نمره کیفی.xlsx"

        def prog(msg, pct=None):
            EXPORT["msg"] = str(msg)
            if pct is not None:
                EXPORT["pct"] = min(int(pct), 100)

        K.write_output(res["report"], res["defects"], res["unnamed"],
                       res["prod"], res["cfg"], res["months"], out_path,
                       res["dup_rows"], progress=prog)
        EXPORT.update(status="ready", pct=100, path=str(out_path),
                      msg="فایل ساخته شد ✓", finished_at=time.time())
    except Exception as exc:                            # noqa: BLE001
        EXPORT.update(status="error", error=str(exc), msg="خطا در ساخت فایل")


@app.post("/api/export")
def api_export():
    _require_res()
    if EXPORT["status"] == "running":
        raise HTTPException(409, "ساخت فایل در جریان است.")
    threading.Thread(target=_export_thread, daemon=True).start()
    return {"ok": True}


@app.get("/api/export/status")
def api_export_status():
    return {"status": EXPORT["status"], "pct": EXPORT["pct"],
            "msg": EXPORT["msg"], "error": EXPORT["error"],
            "finished_at": EXPORT["finished_at"]}


@app.get("/api/export/download")
def api_export_download():
    if EXPORT["status"] != "ready" or not EXPORT["path"]:
        raise HTTPException(409, "فایل آماده نیست.")
    p = Path(EXPORT["path"])
    if not p.exists():
        raise HTTPException(410, "فایل پیدا نشد؛ دوباره بسازید.")
    return FileResponse(p, filename="نمره کیفی.xlsx",
                        media_type="application/vnd.openxmlformats-"
                                   "officedocument.spreadsheetml.sheet")


# ---------------------------------------------------------------------------
# بروزرسانی کد (مثل ELANE-KEIFI: از تنظیمات، با پیشرفت)
# ---------------------------------------------------------------------------
def _update_thread():
    try:
        UPDATE.update(status="running", pct=5, log=[], error="", done=None)

        def prog(msg, pct=None):
            UPDATE["log"] = (UPDATE["log"] + [str(msg)])[-80:]
            if pct is not None:
                UPDATE["pct"] = max(UPDATE["pct"], min(int(pct), 95))

        import updater
        ok, msg, err = updater.update_code(HERE, progress=prog)
        UPDATE.update(status="done", pct=100,
                      done={"ok": ok, "msg": msg, "err": err})
    except Exception as exc:                            # noqa: BLE001
        UPDATE.update(status="done",
                      done={"ok": False, "msg": "", "err": str(exc)})


@app.post("/api/update")
def api_update():
    if UPDATE["status"] == "running":
        raise HTTPException(409, "بروزرسانی در جریان است.")
    threading.Thread(target=_update_thread, daemon=True).start()
    return {"ok": True}


@app.get("/api/update/status")
def api_update_status():
    return {"status": UPDATE["status"], "pct": UPDATE["pct"],
            "log": UPDATE["log"][-40:], "done": UPDATE["done"]}


# ---------------------------------------------------------------------------
# عمومی
# ---------------------------------------------------------------------------
@app.get("/api/health")
def api_health():
    return {"ok": True, "version": APP_VERSION, "phase": STATE["phase"]}


@app.get("/api/version")
def api_version():
    return {"version": APP_VERSION}


@app.on_event("startup")
def _startup():
    _load_cache()


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")
