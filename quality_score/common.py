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
    "insp": "اسامی بازرس.xlsx",         # نام اپراتور -> خط و فرآیند (برای بازرس)
    "part": "قطعه.xlsx",                # قطعاتی که عیب‌شان عمدتاً در خط SMD است
}

_AR_TO_FA = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه", "ۆ": "و"})


# ---------------------------------------------------------------------------
# پیدا کردن خودکار پوشه‌ی داده‌ها (مهم برای ویندوز و مسیرهای تو در تو)
# ---------------------------------------------------------------------------
def _base_name(name: str) -> str:
    """نام فایل بدون شماره/نسخهٔ انتهایی: «کارایی پرسنل (1)» → «کارایی پرسنل»."""
    stem = Path(name).stem
    base = re.sub(r"[\s._\-]*[\(\[]?\d+[\)\]]?\s*$", "", stem).strip()
    return base or stem


def resolve_data_file(root: "Path | str", name: str) -> "Path | None":
    """پیدا کردن فایل داده حتی اگر شمارهٔ انتهای اسم عوض شده باشد.

    «کارایی پرسنل (1).xlsx» → «کارایی پرسنل (2).xlsx» هم قبول است.
    بین چند نسخه، تازه‌ترین (بیشترین زمان تغییر) انتخاب می‌شود.
    """
    root = Path(root)
    exact = root / name
    if exact.exists():
        return exact
    base = _base_name(name)
    cands = [p for p in root.glob("*.xlsx")
             if p.name != name and _base_name(p.name) == base]
    if not cands:
        return None
    cands.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return cands[0]


def data_path(root: "Path | str", key: str) -> Path:
    """مسیر فایل دادهٔ کلید داده (با تشخیص شمارهٔ متغیر)."""
    p = resolve_data_file(root, DATA_FILES[key])
    if p is None:
        raise FileNotFoundError(
            f"فایل «{DATA_FILES[key]}» (یا نسخهٔ دیگر آن) در «{root}» پیدا نشد.")
    return p


def find_root(start: "Path | None" = None) -> Path:
    """بالا می‌رود تا اولین پوشه‌ای را پیدا کند که فایل‌های داده در آن است.

    این تابع باعث می‌شود فرقی نکند اسکریپت از کجا اجرا شود یا پوشه‌ی
    quality_score در چه عمقی کپی شده باشد.
    """
    here = (start or Path(__file__).resolve()).parent
    candidates = [here, *here.parents]
    for d in candidates:
        if any(resolve_data_file(d, name) for name in DATA_FILES.values()):
            return d
    # fallback: دو پوشه بالاتر (حالت استاندارد مخزن)
    return here.parent if here.parent != here else here


def missing_data_files(root: Path) -> list:
    """فایل‌های داده‌ای که نه با اسم دقیق و نه با شمارهٔ متغیر پیدا شدند."""
    return [name for name in DATA_FILES.values()
            if resolve_data_file(root, name) is None]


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
def _sheet_with_zir(path: Path) -> pd.DataFrame:
    """پیدا کردن شیتی که واقعاً نگاشت زیرعملیات را دارد.

    فایل ممکن است چند شیت داشته باشد و ترتیب/نام آن‌ها عوض شود؛ برای همین شیت
    درست بر اساس نام ستون‌ها تشخیص داده می‌شود (نه شماره یا نام شیت).
    """
    xl = pd.ExcelFile(path)
    for sh in xl.sheet_names:
        d = pd.read_excel(xl, sh)
        cols = [str(c).strip() for c in d.columns]
        if "زیر عملیات یونیک شده" in cols and "زیر عملیات" in cols:
            return d, sh
    raise ValueError(f"هیچ شیتی با ستون‌های «زیر عملیات»/«زیر عملیات یونیک شده» در {path} یافت نشد")


def _fix_parens(text: str) -> str:
    """اصلاح پرانتز نامتوازن مثل «(ICT(NODES» → «ICT(NODES)»."""
    if text.startswith("(") and "(" in text[1:]:
        text = text[1:]
    opens, closes = text.count("("), text.count(")")
    if opens > closes:
        text += ")" * (opens - closes)
    return text


def load_zir_map(path: Path) -> pd.DataFrame:
    raw, sheet = _sheet_with_zir(path)
    ren = {}
    for c in raw.columns:
        t = str(c).strip()
        if t == "زیر عملیات":
            ren[c] = "زیر عملیات"
        elif t == "زیر عملیات یونیک شده":
            ren[c] = "زیر عملیات یونیک شده"
        elif t == "کد کالا":
            ren[c] = "کد کالا"
        elif t == "خانواده محصول":
            ren[c] = "خانواده زیرعملیات"
    raw = raw.rename(columns=ren)
    raw["زیر عملیات"] = raw["زیر عملیات"].map(norm)
    raw["زیر عملیات یونیک شده"] = (
        raw["زیر عملیات یونیک شده"].map(norm).map(lambda v: _fix_parens(v) if isinstance(v, str) else v))
    raw["کد"] = raw.get("کد کالا", "").map(code_str)
    if "خانواده زیرعملیات" not in raw.columns:
        raw["خانواده زیرعملیات"] = ""
    raw["خانواده زیرعملیات"] = raw["خانواده زیرعملیات"].map(lambda v: norm(v) or "")
    return raw[["زیر عملیات", "زیر عملیات یونیک شده", "کد", "خانواده زیرعملیات"]]


def yunik_base(name: str) -> str:
    """نام پایه بدون پسوند خط: «تکمیل کاری(کلید)» → «تکمیل کاری»."""
    t = str(name).strip()
    out = re.sub(r"\s*[（(][^()]*[)）]\s*$", "", t).strip()
    return out or t


def zir_resolution_maps(zir: pd.DataFrame) -> dict:
    """ساختارهای لازم برای یونیک‌شدن با پسوندِ خط (فایل «زیر عملیات یونیک شده»).

    خروجی:
      by_code      : (زیرعملیات، کد کالا) → یونیک (با پسوند)
      by_name_fam  : (زیرعملیات، خانواده) → یونیک (با پسوند)
      suffixed_for : نام پایه → {خانواده: یونیک با پسوند}  (برای پسوندگذاری اهداف خطا)
    """
    by_code: dict = {}
    by_name_fam: dict = {}
    suffixed_for: dict = {}
    for _, r in zir.iterrows():
        z, y = r.get("زیر عملیات"), r.get("زیر عملیات یونیک شده")
        if not isinstance(z, str) or not z.strip() or not isinstance(y, str) or not y.strip():
            continue
        z, y = z.strip(), y.strip()
        code = str(r.get("کد") or "").strip()
        fam = str(r.get("خانواده زیرعملیات") or "").strip()
        if code:
            by_code.setdefault((z, code), y)
        if fam:
            by_name_fam.setdefault((z, fam), y)
        base = yunik_base(y)
        suffixed_for.setdefault(base, {})
        suffixed_for[base].setdefault(fam, y)
    return {"by_code": by_code, "by_name_fam": by_name_fam, "suffixed_for": suffixed_for}


def load_parts(path: Path) -> set:
    """کد قطعه‌هایی که عیب‌شان عمدتاً در خط SMD رخ می‌دهد (فایل «قطعه.xlsx»)."""
    if not Path(path).exists():
        return set()
    xl = pd.ExcelFile(path)
    out = set()
    for sh in xl.sheet_names:
        d = pd.read_excel(xl, sh)
        cols = {str(c).strip(): c for c in d.columns}
        col = cols.get("کد قطعه")
        if col is None:
            continue
        for v in d[col].dropna():
            t = code_str(v).strip()
            if t:
                out.add(t)
    return out


def load_family_maps(path: Path) -> tuple:
    """(کد کالا -> خانواده، نام محصول ترکیبی -> خانواده)

    از همان شیت نگاشت زیرعملیات گرفته می‌شود؛ مبنای تفکیکِ CLUSTER و NODE.
    """
    raw, _ = _sheet_with_zir(path)
    cols = {str(c).strip(): c for c in raw.columns}
    by_code, by_name = {}, {}
    if "کد کالا" not in cols or "خانواده محصول" not in cols:
        return by_code, by_name
    for _, r in raw.iterrows():
        fam = str(r[cols["خانواده محصول"]] or "").strip()
        if not fam:
            continue
        code = code_str(r[cols["کد کالا"]])
        if code:
            by_code[code] = fam
        if "نام محصول ترکیبی" in cols:
            nm = str(r[cols["نام محصول ترکیبی"]] or "").strip()
            if nm:
                by_name[nm] = fam
    return by_code, by_name


def resolve_family(code, khanevadeh, name, by_code: dict, by_name: dict) -> str:
    """تعیین خانواده (CLUSTER/NODE/...) به صورت لایه‌لایه.

    ۱) کد کالا در شیت نگاشت زیرعملیات
    ۲) نام خانوادهٔ گروه‌بندی محصول (مثل «ICN1 207»)
    ۳) حدس از نام محصول (جلوآمپر -> CLUSTER، NBCM/SBM/BCMI -> NODE، کلید -> SWITCH)
    """
    fam = by_code.get(str(code or "").strip(), "")
    if fam:
        return fam
    fam = by_name.get(str(khanevadeh or "").strip(), "")
    if fam:
        return fam
    n = str(name or "")
    if "جلوآمپر" in n or "ICN" in n or "IPD" in n:
        return "Cluster Instrument"
    if any(k in n for k in ("NBCM", "SBM", "BCMI")):
        return "Nodes"
    if "کلید" in n:
        return "Switch"
    return ""


# ---------------------------------------------------------------------------
# ضریب ایستگاه‌های تولیدی
# ---------------------------------------------------------------------------
def load_coefficients(path: Path) -> pd.DataFrame:
    """خواندن فایل ضریب ایستگاه‌های تولیدی.

    ساختار جدید فایل:
      نام محصولات | زیر عملیات | نام فرآیند کنترلی /تولیدی | ضریب | خانواده محصول

    ستون «زیر عملیات» ممکن است چند نام را با «،» جدا کرده باشد
    (مثلاً «مونتاژ عقربه ها،مونتاژ عقربه ها و تست LCD»)؛ همه باز می‌شوند.
    """
    raw = pd.read_excel(path)
    cols = {str(c).strip(): c for c in raw.columns}
    def col(*names):
        for n in names:
            if n in cols:
                return cols[n]
        return None
    c_prod = col("نام محصولات")
    c_zir = col("زیر عملیات")
    c_proc = col("نام فرآیند کنترلی /تولیدی")
    c_coef = col("ضریب")
    c_fam = col("خانواده محصول")

    rows = []
    for _, r in raw.iterrows():
        coef = pd.to_numeric(r.get(c_coef), errors="coerce") if c_coef else None
        if coef is None or pd.isna(coef):
            continue
        prod = norm(r.get(c_prod))
        fam = norm(r.get(c_fam)) if c_fam else None
        proc = norm(r.get(c_proc)) if c_proc else None
        zirs = str(r.get(c_zir) or "")
        # جداکننده‌ها: ویرگول فارسی/انگلیسی، خط تیره، اسلش، پایپ
        parts = [z for z in re.split(r"[،,/|]", zirs) if norm(z)]
        for z in parts:
            rows.append({"محصول": prod, "خانواده": fam, "زیر عملیات": norm(z),
                         "فرآیند": proc, "ضریب": float(coef)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    # در صورت تکرار، بزرگ‌ترین ضریب نگه داشته می‌شود (محافظه‌کارانه به نفع تولید)
    out = (out.sort_values("ضریب", ascending=False)
              .drop_duplicates(["محصول", "زیر عملیات"], keep="first")
              .sort_values(["محصول", "زیر عملیات"])
              .reset_index(drop=True))
    return out


def zir_alternatives(text) -> List[str]:
    """نام‌های جایگزین یک زیرعملیات.

    فایل ضریب گاهی چند نام را با «،» کنار هم نوشته
    (مثلاً «مونتاژLCD و صفحه دایال،مونتاژLCD و صفحهDIAL»).
    خودِ رشته‌ی کامل همیشه اولین کلید است تا نام‌های مرکب
    (مثل «مونتاژ اهرم رابر،برد در PCB CASE») نشکنند.
    """
    if text is None:
        return []
    base = norm(text)
    if not base:
        return []
    out = [base]
    for part in re.split(r"[،,;؛|]", str(text)):
        p = norm(part)
        if p and p != base:
            out.append(p)
    return out


def coef_maps(coef: pd.DataFrame) -> Tuple[Dict, Dict]:
    """دو نگاشت برای جست‌وجوی ضریب:
      by_prod: (محصول، زیرعملیات) -> ضریب
      by_fam : (خانواده، زیرعملیات) -> ضریب
    """
    by_prod: Dict = {}
    by_fam: Dict = {}

    def put(mp, key, value):
        mp[key] = max(mp.get(key, 0.0), float(value))

    for _, r in coef.iterrows():
        for alt in zir_alternatives(r.get("زیر عملیات")):
            if r.get("محصول"):
                put(by_prod, (r["محصول"], alt), r["ضریب"])
            if r.get("خانواده"):
                put(by_fam, (r["خانواده"], alt), r["ضریب"])
    return by_prod, by_fam


def find_coef(mp: Dict, key: str, zir: str) -> Tuple[float | None, str]:
    """جست‌وجوی ضریب: ابتدا تطبیق دقیق، بعد تطبیق زیررشته‌ای.

    خروجی: (ضریب یا None، روش)
    """
    z = norm(zir)
    if not key or not z:
        return None, ""
    if (key, z) in mp:
        return mp[(key, z)], "دقیق"
    best_val, best_len = None, 0
    for (k, alt), val in mp.items():
        if k != key or len(alt) < 5:
            continue
        if z in alt or alt in z:
            if len(alt) > best_len:
                best_val, best_len = val, len(alt)
    if best_val is not None:
        return best_val, "زیررشته‌ای"
    return None, ""


def load_inspectors(path: Path) -> pd.DataFrame:
    """خواندن فایل «اسامی بازرس»: نام اپراتور -> خط و فرآیند."""
    df = pd.read_excel(path)
    cols = {str(c).strip(): c for c in df.columns}
    c_name = cols.get("نام اپراتور")
    c_line = cols.get("خط")
    c_proc = cols.get("فرآیند")
    out = pd.DataFrame({
        "نام": df[c_name].map(norm) if c_name else None,
        "خط بازرس": df[c_line].map(norm) if c_line else None,
        "فرآیند بازرس": df[c_proc].map(norm) if c_proc else None,
    })
    out = out[out["نام"].notna()].drop_duplicates("نام", keep="first").reset_index(drop=True)
    return out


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
def mark_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """علامت‌گذاری ردیف‌هایی که **تمام** اطلاعاتشان با ردیف دیگری یکسان است.

    چنین ردیف‌هایی ثبتِ تکراری در نظر گرفته می‌شوند: اولین مورد نگه داشته
    می‌شود («تکراری_اضافی = False») و بقیه برای حذف از محاسبات علامت
    می‌خورند («تکراری_اضافی = True»).
    """
    df = df.copy()
    extra = df.duplicated(keep="first")
    in_group = df.duplicated(keep=False)
    df["تکراری_اضافی"] = extra
    df["در_گروه_تکراری"] = in_group
    # تعداد عضوهای هر گروه تکراری (برای گزارش)
    keys = [c for c in df.columns if c not in ("تکراری_اضافی", "در_گروه_تکراری")]
    df["تعداد_در_گروه"] = df.groupby(keys, dropna=False)["در_گروه_تکراری"].transform("size")
    return df


def load_quality(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    df = mark_duplicates(df)  # قبل از افزودن ستون‌های کمکی (مثل شماره ردیف)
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
    # فقط «تعداد عیب مربوطه» مبنای محاسبه است؛ اگر خالی باشد صفر در نظر گرفته می‌شود
    df["تعداد خطا"] = pd.to_numeric(df["تعداد عیب مربوطه"], errors="coerce").fillna(0.0)
    df.insert(0, "ردیف", range(1, len(df) + 1))
    return df
