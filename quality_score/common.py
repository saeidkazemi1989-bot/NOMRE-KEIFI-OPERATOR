# -*- coding: utf-8 -*-
"""توابع مشترک خواندن و پاک‌سازی فایل‌های ورودی محاسبه نمره کیفی."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

# ---------------------------------------------------------------------------
# نام فایل‌های ورودی (در ریشه مخزن)
# ---------------------------------------------------------------------------
DATA_FILES = {
    "perf": "کارایی پرسنل (1).xlsx",            # گزارش ثبت عملکرد تولید
    "quality": "اطلاعات جامع کیفیت حین تولید (7).xlsx",  # خطاهای حین تولید
    "group": "گروه بندی محصولات.xlsx",           # کد کالا -> محصول/خانواده
    "coef": "ضریب ایستگاه های تولیدی.xlsx",      # ضریب ایستگاه (PFMEA)
    "zir": "زیر عملیات یونیک شده.xlsx",          # زیرعملیات -> زیرعملیات یونیک شده
    "ppm": "PPM.xlsx",                           # جدول امتیازدهی PPM
}

_AR_TO_FA = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه", "ۆ": "و"})


# ---------------------------------------------------------------------------
# پیدا کردن خودکار پوشه‌ی داده‌ها (مهم برای ویندوز و مسیرهای تو در تو)
# ---------------------------------------------------------------------------
def find_root(start: "Path | None" = None) -> Path:
    """بالا می‌رود تا اولین پوشه‌ای را پیدا کند که فایل‌های داده در آن است.

    این تابع باعث می‌شود فرقی نکند اسکریپت از کجا اجرا شود یا پوشه‌ی
    quality_score در چه عمقی کپی شده باشد.
    """
    here = (start or Path(__file__).resolve()).parent
    candidates = [here, *here.parents]
    for d in candidates:
        if any((d / name).exists() for name in DATA_FILES.values()):
            return d
    # fallback: دو پوشه بالاتر (حالت استاندارد مخزن)
    return here.parent if here.parent != here else here


def missing_data_files(root: Path) -> list:
    """لیست فایل‌های داده‌ای که در پوشه‌ی داده‌ها پیدا نشده‌اند."""
    return [name for name in DATA_FILES.values() if not (root / name).exists()]


def setup_utf8_console() -> None:
    """جلوگیری از خطای نمایش فارسی در کنسول ویندوز."""
    import sys
    for stream in ("stdout", "stderr"):
        s = getattr(sys, stream, None)
        try:
            if s is not None and hasattr(s, "reconfigure"):
                s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def norm(value) -> str | None:
    """نرمال‌سازی متن فارسی: یکسان‌سازی ی/ک، حذف نیم‌فاصله و فاصله‌های اضافی."""
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value).translate(_AR_TO_FA)
    text = text.replace("\u200c", " ").replace("\u200d", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def code_str(value) -> str | None:
    """تبدیل کد کالا/محصول به رشته استاندارد (بدون اعشار)."""
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    try:
        return str(int(float(value)))
    except (TypeError, ValueError):
        text = norm(value)
        return text


def month_of(jalali_date) -> str | None:
    """گرفتن ماه شمسی از رشته تاریخ (مثل 1405/03/12 -> 1405/03)."""
    text = norm(jalali_date)
    if not text:
        return None
    match = re.match(r"^(\d{4})[/\-.](\d{1,2})", text)
    if not match:
        return None
    return f"{match.group(1)}/{int(match.group(2)):02d}"


def read_excel(path: Path, **kwargs) -> pd.DataFrame:
    return pd.read_excel(path, **kwargs)


# ---------------------------------------------------------------------------
# گروه‌بندی محصولات
# ---------------------------------------------------------------------------
def load_product_groups(path: Path) -> pd.DataFrame:
    """خواندن فایل گروه‌بندی محصولات.

    خروجی: ستون‌های کد محصول، نام محصول، خانواده محصول، نام محصول ترکیبی،
    گروه محصول نهایی، برنچ
    """
    raw = pd.read_excel(path, header=None)
    raw = raw.iloc[:, :7]
    raw.columns = [
        "کد محصول",
        "نام محصول کامل",
        "نام محصول",
        "خانواده محصول",
        "نام محصول ترکیبی",
        "گروه محصول نهایی",
        "برنچ",
    ]
    raw = raw.iloc[1:].copy()  # ردیف اول در واقع سرستونِ واقعی نیست
    raw["کد"] = raw["کد محصول"].map(code_str)
    for col in raw.columns:
        if col != "کد":
            raw[col] = raw[col].map(norm)
    raw = raw[raw["کد"].notna()]
    dup = raw[raw.duplicated("کد", keep=False)].copy()
    groups = raw.drop_duplicates("کد", keep="first").reset_index(drop=True)
    return groups, dup


# ---------------------------------------------------------------------------
# زیرعملیات یونیک شده
# ---------------------------------------------------------------------------
def load_zir_map(path: Path) -> pd.DataFrame:
    raw = pd.read_excel(path)
    raw = raw.rename(columns={raw.columns[0]: "زیر عملیات",
                              raw.columns[1]: "زیر عملیات یونیک شده",
                              raw.columns[2]: "کد کالا"})
    raw["زیر عملیات"] = raw["زیر عملیات"].map(norm)
    raw["زیر عملیات یونیک شده"] = raw["زیر عملیات یونیک شده"].map(norm)
    raw["کد"] = raw["کد کالا"].map(code_str)
    return raw[["زیر عملیات", "زیر عملیات یونیک شده", "کد"]]


# ---------------------------------------------------------------------------
# ضریب ایستگاه‌های تولیدی
# ---------------------------------------------------------------------------
def load_coefficients(path: Path) -> pd.DataFrame:
    raw = pd.read_excel(path)
    raw = raw.rename(columns={raw.columns[1]: "نام محصولات",
                              raw.columns[2]: "نام فرآیند کنترلی /تولیدی",
                              raw.columns[3]: "ضریب"})
    raw = raw[["نام محصولات", "نام فرآیند کنترلی /تولیدی", "ضریب"]].copy()
    raw["محصول"] = raw["نام محصولات"].map(norm)
    raw["فرآیند"] = raw["نام فرآیند کنترلی /تولیدی"].map(norm)
    raw = raw[raw["محصول"].notna() & raw["فرآیند"].notna() & raw["ضریب"].notna()]
    raw["ضریب"] = pd.to_numeric(raw["ضریب"], errors="coerce")
    raw = raw[raw["ضریب"].notna()]
    raw = raw.drop_duplicates(["محصول", "فرآیند"], keep="first").reset_index(drop=True)
    return raw[["محصول", "فرآیند", "ضریب"]]


# ---------------------------------------------------------------------------
# جدول PPM
# ---------------------------------------------------------------------------
def parse_ppm_table(path: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """استخراج گروه‌های ایستگاه و بازه‌های امتیاز از فایل PPM.

    خروجی:
      groups: گروه، عنوان ایستگاه، زیر عملیات، سهم امتیاز PPM، سهم امتیاز الزامات کیفی
      bands : گروه، از، تا، امتیاز
    """
    raw = pd.read_excel(path, header=None)
    groups: List[Dict] = []
    bands: List[Dict] = []
    current = None
    group_idx = 0
    last_upper = None
    for _, row in raw.iterrows():
        station = norm(row[1]) if len(row) > 1 else None
        zir = norm(row[2]) if len(row) > 2 else None
        method = norm(row[3]) if len(row) > 3 else None
        note = norm(row[7]) if len(row) > 7 else None  # یادداشت میانگین PPM خط
        if note:
            method = f"{method} | {note}" if method else note
        if station:
            # ردیف‌های سرستون، توضیحات و پانویس گروه معتبر نیستند
            if station in ("ایستگاه",) or "بازنگری" in station or "امتیاز دهی" in station:
                current = None
                continue
            group_idx += 1
            current = {
                "گروه": f"G{group_idx}",
                "عنوان ایستگاه": station,
                "زیر عملیات": zir,
                "سهم امتیاز PPM": _parse_shares(method)[0],
                "سهم امتیاز الزامات کیفی": _parse_shares(method)[1],
                "میانگین PPM مبنا": _parse_baseline(method),
                "توضیح": method,
            }
            groups.append(current)
            last_upper = 0
            continue
        if current is None:
            continue
        low, high, score = row[4], row[5], row[6]
        if pd.isna(score):
            continue
        try:
            score_val = float(score)
        except (TypeError, ValueError):
            continue
        low_val = _to_number(low)
        high_val = _to_number(high)
        if low_val is None and isinstance(low, str) and "بیشتر" in norm(low):
            low_val = (last_upper or 0) + 1
        high_val = _to_number(high)
        if high_val is None:
            high_val = float("inf")
        if low_val is None:
            low_val = 0.0
        last_upper = high_val if high_val != float("inf") else last_upper
        bands.append({"گروه": current["گروه"], "از": low_val, "تا": high_val, "امتیاز": score_val})
    return pd.DataFrame(groups), pd.DataFrame(bands)


def _parse_baseline(method: str | None) -> float | None:
    """استخراج میانگین PPM مبنای خط از یادداشت جدول PPM."""
    if not method:
        return None
    m = re.search(r"میانگین\s*PPM[^\d]*([\d,\.]+)", method)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _parse_shares(method: str | None) -> Tuple[float, float]:
    """استخراج سهم امتیاز PPM و الزامات کیفی از متن روش محاسبه."""
    ppm_share, req_share = 0.0, 0.0
    if not method:
        return ppm_share, req_share
    text = method
    m = re.search(r"(\d+)\s*امتیاز\s*PPM", text)
    if m:
        ppm_share = float(m.group(1))
    m = re.search(r"(\d+)\s*امتیاز\s*الزا?\s*مات\s*کیفی", text.replace("\n", " "))
    if m:
        req_share = float(m.group(1))
    if ppm_share == 0 and req_share == 0 and "الزامات کیفی" in text:
        req_share = 100.0
    return ppm_share, req_share


def _to_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value)
    text = norm(value)
    if not text:
        return None
    if "بیشتر" in text:
        return None
    digits = re.sub(r"[^\d.]", "", text)
    if not digits:
        return None
    try:
        return float(digits)
    except ValueError:
        return None


def ppm_score(ppm_value, bands: pd.DataFrame) -> float | None:
    """امتیاز PPM بر اساس بازه‌های یک گروه جدول PPM.

    - PPM صفر => بیشترین امتیاز آن گروه
    - PPM بیشتر از آخرین بازه => کمترین امتیاز (۰)
    """
    if ppm_value is None or pd.isna(ppm_value):
        return None
    if bands is None or bands.empty:
        return None
    sub = bands
    if ppm_value <= 0:
        return float(sub["امتیاز"].max())
    hit = sub[(sub["از"] <= ppm_value) & (ppm_value <= sub["تا"])]
    if not hit.empty:
        return float(hit.iloc[0]["امتیاز"])
    # بالاترین بازه (بیشتر از آخرین حد) => کمترین امتیاز
    return float(sub.sort_values("تا").iloc[-1]["امتیاز"])


# ---------------------------------------------------------------------------
# گزارش کارایی پرسنل
# ---------------------------------------------------------------------------
def load_performance(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    df["ماه"] = df["تاریخ شروع ثبت عملکرد"].map(month_of)
    df["کد"] = df["کد کالا"].map(code_str)
    df["نام پرسنل"] = df["نام پرسنل"].map(norm)
    df["کد پرسنلی"] = df["کد پرسنلی"].map(lambda v: code_str(v) if pd.notna(v) else None)
    df["زیر عملیات"] = df["زیر عملیات"].map(norm)
    df["مرکز کاری"] = df["مرکز کاری"].map(norm)
    df["مرکز هزینه"] = df["مرکز هزینه"].map(norm)
    df["نام کالا"] = df["نام کالا"].map(norm)
    df["مقدار سالم"] = pd.to_numeric(df["مقدار سالم"], errors="coerce").fillna(0)
    df["مقدار ضایعات"] = pd.to_numeric(df["مقدار ضایعات"], errors="coerce").fillna(0)
    return df


# ---------------------------------------------------------------------------
# اطلاعات جامع کیفیت حین تولید
# ---------------------------------------------------------------------------
def load_quality(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    df["ماه"] = df["تاریخ سفارش"].map(month_of)
    df["کد"] = df["کد محصول"].map(code_str)
    df["اپراتور"] = df["اپراتور مسبب ایراد"].map(norm)
    df["بازرس"] = df["بازرس مسبب ایراد"].map(norm)
    df["عامل مسبب"] = df["Mعامل مسبب 6"].map(norm)
    df["فرآیند OPC"] = df["نام فرآیند OPC"].map(norm)
    df["شرح عیب"] = df["شرح عیب"].map(norm)
    df["ایستگاه"] = df["ایستگاه"].map(norm)
    df["تعداد عیب مربوطه"] = pd.to_numeric(df["تعداد عیب مربوطه"], errors="coerce")
    df["تعداد عیب"] = pd.to_numeric(df["تعداد عیب"], errors="coerce")
    df = df.copy()
    df["تعداد خطا"] = df["تعداد عیب مربوطه"].fillna(df["تعداد عیب"]).fillna(1.0)
    df.insert(0, "ردیف", range(1, len(df) + 1))
    return df