# -*- coding: utf-8 -*-
"""ساخت/به‌روزرسانی فایل‌های نگاشت (config) از روی فایل‌های ورودی.

این اسکریپت فایل‌های زیر را در پوشه config می‌سازد. اگر فایل از قبل وجود داشته
باشد، ردیف‌های دستی شما حفظ می‌شود و فقط کلیدهای جدید اضافه می‌گردد؛ بنابراین
می‌توانید بعد از هر بار اجرا، مقادیر پیشنهادی را اصلاح کنید.

  negasht_zir_amaliat.csv  زیرعملیات -> زیرعملیات یونیک شده
  negasht_zarib.csv        (محصول، زیرعملیات) -> فرآیند فایل ضریب + ضریب
  negasht_ppm.csv          زیرعملیات یونیک شده (+خانواده) -> گروه جدول PPM
  negasht_khata.csv        نوع خطا/فرآیند OPC -> زیرعملیات یونیک شده
  ppm_bands.csv            بازه‌ها و امتیازهای جدول PPM
  ppm_groups.csv           گروه‌های ایستگاه در جدول PPM
"""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

import pandas as pd

# وارد کردن ماژول common بدون وابستگی به محل اجرای اسکریپت
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
try:
    import common as C  # noqa: E402
except ModuleNotFoundError:  # پوشه‌ها تو در تو کپی شده باشند
    for _p in _HERE.parents:
        if (_p / "common.py").exists():
            sys.path.insert(0, str(_p))
            break
    import common as C  # noqa: E402

C.setup_utf8_console()

ROOT = C.find_root()
CONFIG = ROOT / "config"
CONFIG.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# واژه‌نامه کمکی برای تطبیق نام‌های انگلیسی زیرعملیات با نام‌های فارسی فایل ضریب
# ---------------------------------------------------------------------------
TOKEN_ALIAS = {
    "insert": "قطعه گذاری",
    "hand": "دستی",
    "soldering": "لحیم کاری",
    "solder": "لحیم",
    "machine": "ماشینی",
    "assembly": "مونتاژ",
    "assy": "مونتاژ",
    "programing": "برنامه دهی",
    "programming": "برنامه دهی",
    "program": "برنامه دهی",
    "flashing": "برنامه دهی",
    "flash": "برنامه دهی",
    "forming": "فرم دهی",
    "test": "تست",
    "testing": "تست",
    "function": "تست",
    "functional": "تست",
    "ict": "ict",
    "qv": "کنترل چشمی",
    "packaging": "بسته بندی",
    "package": "بسته بندی",
    "packing": "بسته بندی",
    "labling": "لیبل",
    "labeling": "لیبل",
    "lable": "لیبل",
    "label": "لیبل",
    "laser": "لیزر",
    "engraving": "حک",
    "dial": "دایال",
    "printing": "چاپ",
    "cover": "کاور",
    "back": "بک",
    "screw": "پیچ",
    "screws": "پیچ",
    "fastening": "بستن",
    "fasthing": "بستن",
    "bracket": "براکت",
    "housing": "هوزینگ",
    "upper": "بالایی",
    "lower": "پایینی",
    "pcb": "برد",
    "pcba": "برد",
    "bezel": "بزل",
    "bazel": "بزل",
    "stepper": "استپر",
    "motor": "موتور",
    "light": "لایت",
    "box": "باکس",
    "lcd": "lcd",
    "tin": "وان قلع",
    "soldering": "لحیم کاری",
    "winding": "سیم پیچ",
    "harness": "دسته سیم",
    "spool": "اسپول",
    "connector": "کانکتور",
    "drilling": "دریل",
    "aging": "پیرسازی",
    "leakage": "نشت",
    "filler": "فیلر",
    "silicon": "سیلیکون",
    "gluing": "چسب",
    "cleaning": "تمیزکاری",
    "mounting": "مونتاژ",
    "pedal": "پدال",
    "grommet": "ضربه گیر",
    "arm": "اهرم",
    "spring": "فنر",
    "rubber": "رابر",
    "ruber": "رابر",
    "idle": "دور آرام",
    "adjusting": "تنظیم",
    "unpacking": "بازکردن",
    "version": "ورژن",
    "vertion": "ورژن",
    "check": "کنترل",
    "final": "نهایی",
    "punch": "برش",
    "cutting": "برش",
    "cap": "کپ",
    "install": "نصب",
    "keys": "کلید",
    "key": "کلید",
    "wire": "سیم",
    "glue": "چسب",
    "locking": "قفل",
    "setter": "تنظیم",
    "استپر": "استپر",
}


def translate_tokens(text: str) -> set:
    """تبدیل نام زیرعملیات به مجموعه‌ای از نشانه‌های فارسی/انگلیسی یکسان."""
    if not text:
        return set()
    text = text.lower()
    text = re.sub(r"[+\-/&,().]", " ", text)
    tokens = []
    for tok in text.split():
        tok = tok.strip()
        if not tok:
            continue
        tokens.append(TOKEN_ALIAS.get(tok, tok))
    return set(tokens)


# ---------------------------------------------------------------------------
# قواعد اکتشافی برای زیرعملیات‌هایی که در فایل «زیرعملیات یونیک شده» نیستند
# (ترتیب مهم است: اولین قاعده‌ی منطبق استفاده می‌شود)
# ---------------------------------------------------------------------------
ZIR_HEURISTICS = [
    (r"^تکمیل کاری", "تکمیل کاری"),
    (r"شارژ دستی", "شارژ دستی"),
    (r"ICT", "ICT"),
    (r"وان قلع|^Tin$", "وان قلع"),
    (r"کنترل چشمی", "کنترل چشمی"),
    (r"Insert", "قطعه گذاری و شارژ دستی"),
    (r"Machine Assembly|SMD|ماشینی", "قطعه گذاری ماشینی"),
    (r"Program|Flash|Unpack|پروگرام|برنامه", "پروگرام"),
    (r"Forming|فرمینگ|فرم دهی", "فرمینگ"),
    (r"Soldering|لحیم", "قطعه گذاری و شارژ دستی"),
    (r"QV|qv", "کنترل چشمی"),
    (r"Test|تست|کنترل|Leakage|Aging|Verify|بازرسی", "کنترل نهایی"),
    (r"مونتاژ|بسته بندی|Packaging|Labling|Label|Laser|Engraving|Punch|Printing|"
     r"Winding|Filler|Glue|Cleaning|Assy|Install|Mounting|Bracket|Cover|Housing|"
     r"Connector|Harness|Drilling|چاپ|نصب|بادگیری|گیج|آماده|پیش مونتاژ|ساچمه|تامپو",
     "تکمیل کاری"),
]


def heuristic_yunik(zir: str) -> str | None:
    """حدس زیرعملیات یونیک شده برای زیرعملیات‌هایی که در فایل مرجع نیستند."""
    for pattern, target in ZIR_HEURISTICS:
        if re.search(pattern, zir):
            return target
    return None


def similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    ta, tb = translate_tokens(a), translate_tokens(b)
    jaccard = len(ta & tb) / max(1, len(ta | tb))
    seq = difflib.SequenceMatcher(None, a, b).ratio()
    return round(0.6 * jaccard + 0.4 * seq, 3)


def suggest_process(zir: str, candidates: list[str]) -> tuple[str | None, float, str, str]:
    """بهترین فرآیند منتخب از فایل ضریب برای یک زیرعملیات."""
    if not candidates:
        return None, 0.0, "بدون نامزد", ""
    exact = [c for c in candidates if c == zir]
    if exact:
        return exact[0], 1.0, "تطبیق دقیق", ""
    scored = sorted(((similarity(zir, c), c) for c in candidates), reverse=True)
    best_score, best = scored[0]
    others = " | ".join(c for _, c in scored[1:4])
    method = "تطبیق فازی" if best_score >= 0.45 else "نامطمئن"
    return best, best_score, method, others


# ---------------------------------------------------------------------------
# قواعد پیش‌فرض انتساب خطا به زیرعملیات (بر اساس فرآیند OPC و نوع عیب)
# اولویت: عدد کمتر = مقدم‌تر
# ---------------------------------------------------------------------------
DEFAULT_DEFECT_RULES = [
    # (اولویت، الگوی محصول، الگوی فرآیند OPC، الگوی شرح عیب، زیرعملیات هدف، الگوی خانواده)
    # الگوی خانواده: اگر پر باشد، قاعده فقط برای همان خانواده محصول اعمال می‌شود
    # (مثلاً «پاشش قلع» در خانواده CLUSTER -> قطعه گذاری و لحیم کاری دستی
    #   و در خانواده NODE -> وان قلع)
    (5, "", "پاشش قلع", "", "قطعه گذاری و شارژ دستی", "Cluster"),
    (5, "", "", "پاشش قلع", "قطعه گذاری و شارژ دستی", "Cluster"),
    (6, "", "پاشش قلع", "", "وان قلع", "Nodes"),
    (6, "", "", "پاشش قلع", "وان قلع", "Nodes"),
    (10, "", "بادگیری", "", "تکمیل کاری", ""),
    (10, "", "BEZEL", "", "تکمیل کاری"),
    (10, "", "Bezel", "", "تکمیل کاری"),
    (10, "", "Bezzel", "", "تکمیل کاری"),
    (10, "", "Dial", "", "تکمیل کاری"),
    (10, "", "دایال", "", "تکمیل کاری"),
    (10, "", "Back Cover", "", "تکمیل کاری"),
    (10, "", "رابر", "", "تکمیل کاری"),
    (10, "", "اهرم", "", "تکمیل کاری"),
    (10, "", "Light Box", "", "تکمیل کاری"),
    (10, "", "LIGHT BOX", "", "تکمیل کاری"),
    (10, "", "PCB CASE", "", "تکمیل کاری"),
    (10, "", "LCD", "", "تکمیل کاری"),
    (10, "", "عقربه", "", "تکمیل کاری"),
    (10, "", "ضربه گیر", "", "تکمیل کاری"),
    (10, "", "انتقال PCBA", "", "تکمیل کاری"),
    (10, "", "STEPPER", "", "قطعه گذاری و شارژ دستی"),
    (10, "", "استپر", "", "قطعه گذاری و شارژ دستی"),
    (9, "ICN|IPD|MFD", "قطعه گذاری ولحیم کاری دستی", "", "قطعه گذاری و شارژ دستی"),
    (10, "", "قطعه گذاری ولحیم کاری دستی", "", "قطعه گذاری و شارژ دستی"),
    (10, "", "قطعه گذاری SMD", "", "قطعه گذاری ماشینی"),
    (10, "", "پاشش قلع", "", "وان قلع"),
    # --- نوع عیب ---
    (20, "", "", "نشتی دور قاب", "تکمیل کاری"),
    (20, "", "", "قاب باز", "تکمیل کاری"),
    (20, "", "", "پیچ", "تکمیل کاری"),
    (20, "", "", "BEZEL", "تکمیل کاری"),
    (20, "", "", "دایال", "تکمیل کاری"),
    (20, "", "", "DIAL", "تکمیل کاری"),
    (20, "", "", "عقربه", "تکمیل کاری"),
    (20, "", "", "LCD", "تکمیل کاری"),
    (20, "", "", "BACKLIGHT", "تکمیل کاری"),
    (20, "", "", "پرز", "تکمیل کاری"),
    (20, "", "", "تگ", "تکمیل کاری"),
    (20, "", "", "LED", "قطعه گذاری و شارژ دستی"),
    (20, "", "", "قلع", "وان قلع"),
    (20, "", "", "اتصال کوتاه", "وان قلع"),
    (20, "", "", "تار عنکبوتی", "وان قلع"),
    (20, "", "", "بازر", "قطعه گذاری و شارژ دستی"),
    (20, "", "", "نبودن قطعه", "قطعه گذاری و شارژ دستی"),
    (20, "", "", "فاصله نامناسب", "قطعه گذاری و شارژ دستی"),
    (25, "NBCM", "", "کار نمی کند", "ICT"),
    (25, "SBM", "", "کار نمی کند", "ICT"),
    (25, "ECU", "", "کار نمی کند", "کنترل نهایی"),
    (25, "", "", "کار نمی کند", "کنترل نهایی"),
    (25, "", "", "تست نمی شود", "کنترل نهایی"),
    (30, "", "", "کلید", "تکمیل کاری"),
    (30, "", "", "MIRROR", "تکمیل کاری"),
    (30, "", "", "قفل کودک", "تکمیل کاری"),
    (30, "", "", "FOULD", "تکمیل کاری"),
    (99, "", "", "", "تکمیل کاری"),  # پیش‌فرض نهایی
]

# ---------------------------------------------------------------------------
# زنجیره جایگزین: اگر زیرعملیات هدف در میان زیرعملیات‌های واقعی اپراتور نبود،
# به ترتیب این جایگزین‌ها امتحان می‌شوند (سپس ایستگاه غالب)
# ---------------------------------------------------------------------------
DEFAULT_ALIASES = [
    ("وان قلع", "قطعه گذاری و لحیم کاری دستی|قطعه گذاری و شارژ دستی|تکمیل کاری"),
    ("قطعه گذاری و شارژ دستی", "قطعه گذاری و شارژ دستی|تکمیل کاری"),
    ("قطعه گذاری و شارژ دستی", "قطعه گذاری و لحیم کاری دستی|تکمیل کاری"),
    ("ICT", "کنترل نهایی|قطعه گذاری ماشینی|تکمیل کاری"),
    ("کنترل نهایی", "تکمیل کاری|ICT|کنترل چشمی"),
    ("کنترل چشمی", "کنترل نهایی|تکمیل کاری"),
    ("قطعه گذاری ماشینی", "فرمینگ|پروگرام|تکمیل کاری"),
    ("پروگرام", "قطعه گذاری ماشینی|ICT|تکمیل کاری"),
    ("فرمینگ", "قطعه گذاری ماشینی|تکمیل کاری"),
    ("تکمیل کاری", "قطعه گذاری و شارژ دستی|قطعه گذاری و لحیم کاری دستی|کنترل نهایی"),
    ("شارژ دستی", "قطعه گذاری و لحیم کاری دستی|تکمیل کاری"),
]

# ---------------------------------------------------------------------------
# قواعد پیش‌فرض انتخاب جدول PPM بر اساس زیرعملیات یونیک شده (+خانواده محصول)
# ---------------------------------------------------------------------------
DEFAULT_PPM_RULES = [
    # (زیرعملیات یونیک شده، الگوی خانواده محصول، گروه جدول PPM، توضیح)
    ("قطعه گذاری و شارژ دستی", "", "G2", "مونتاژ دستی جلوآمپر و سنسور ABS"),
    ("قطعه گذاری و شارژ دستی", "", "G2", "مونتاژ دستی جلوآمپر و سنسور ABS"),
    ("قطعه گذاری ماشینی", "", "G3", "مونتاژ ماشینی SMD"),
    ("قطعه گذاری", "", "G3", "اینسرت/فرمینگ NBCM - ایستگاه ماشینی مشابه SMD"),
    ("پروگرام", "", "G3", "ایستگاه ماشینی - مشابه SMD"),
    ("فرمینگ", "", "G3", "ایستگاه ماشینی - مشابه SMD"),
    ("وان قلع", "", "G3", "ایستگاه ماشینی - مشابه SMD"),
    ("کنترل چشمی", "", "G4", "یونیت و آنتن و QV"),
    ("کنترل نهایی", "", "G4", "کنترل - مشابه جدول QV"),
    ("ICT", "", "G4", "کنترل - مشابه جدول QV"),
    ("شارژ دستی", "", "G6", "مونتاژ دستی NBCM - فقط الزامات کیفی"),
    ("تکمیل کاری", "Switch", "G5", "تکمیل کاری کلید"),
    ("تکمیل کاری", "کلید", "G5", "تکمیل کاری کلید"),
    ("تکمیل کاری", "NBCM", "G6", "تکمیل کاری NBCM - فقط الزامات کیفی"),
    ("تکمیل کاری", "SBM", "G6", "تکمیل کاری نودها - فقط الزامات کیفی"),
    ("تکمیل کاری", "یونیت", "G4", "خط یونیت و آنتن"),
    ("تکمیل کاری", "آنتن ایموبلایزر", "G4", "خط یونیت و آنتن"),
    ("تکمیل کاری", "", "G1", "تکمیل کاری جلوآمپر و پدال گاز"),
]

# گروه جدول PPM برای یونیک‌های «با پسوند خط» (فایل «زیر عملیات یونیک شده»)
# نام کامل → (گروه، توضیح)
SUFFIXED_PPM_GROUPS = {
    "ICT(NODES)": ("G4", "کنترل نودها - مشابه جدول QV"),
    "تکمیل کاری(NODES)": ("G6", "تکمیل کاری نودها - فقط الزامات کیفی"),
    "تکمیل کاری(جلو آمپر)": ("G1", "تکمیل کاری جلوآمپر و پدال گاز"),
    "تکمیل کاری(کلید)": ("G5", "تکمیل کاری کلید"),
    "شارژ دستی(NODES)": ("G6", "مونتاژ دستی NBCM - فقط الزامات کیفی"),
    "قطعه گذاری ماشینی(SMD)": ("G3", "مونتاژ ماشینی SMD"),
    "قطعه گذاری و شارژ دستی(جلوآمپر)": ("G2", "مونتاژ دستی جلوآمپر و سنسور ABS"),
    "قطعه گذاری و شارژ دستی(ماژول)": ("G2", "مونتاژ دستی ماژول/یونیت"),
    "قطعه گذاری و شارژ دستی(کلید)": ("G2", "مونتاژ دستی کلید"),
    "قطعه گذاری(NODES)": ("G3", "اینسرت/فرمینگ NBCM - ایستگاه ماشینی مشابه SMD"),
    "وان قلع(NODES)": ("G3", "ایستگاه ماشینی - مشابه SMD"),
    "پروگرام (MFD)": ("G3", "ایستگاه ماشینی - مشابه SMD"),
    "پروگرام(NODES)": ("G3", "ایستگاه ماشینی - مشابه SMD"),
    "پروگرام(جلوآمپر)": ("G3", "ایستگاه ماشینی - مشابه SMD"),
    "پروگرام(کلید)": ("G3", "ایستگاه ماشینی - مشابه SMD"),
    "کنترل نهایی(MFD)": ("G4", "کنترل - مشابه جدول QV"),
    "کنترل نهایی(NODES)": ("G4", "کنترل نودها - مشابه جدول QV"),
    "کنترل نهایی(کلید)": ("G4", "کنترل کلید - مشابه جدول QV"),
}


def upsert(path: Path, df: pd.DataFrame, key_cols: list[str]) -> pd.DataFrame:
    """افزودن ردیف‌های جدید به فایل نگاشت موجود بدون از بین بردن اصلاحات دستی."""
    if path.exists():
        old = pd.read_csv(path, dtype=str).fillna("")
        merged = pd.concat([old, df], ignore_index=True)
        merged = merged.drop_duplicates(subset=key_cols, keep="first")
    else:
        merged = df.drop_duplicates(subset=key_cols, keep="first")
    merged.to_csv(path, index=False, encoding="utf-8-sig")
    return merged


def main() -> None:
    perf = C.load_performance(ROOT / C.DATA_FILES["perf"])
    groups, dup_groups = C.load_product_groups(ROOT / C.DATA_FILES["group"])
    zir_map = C.load_zir_map(ROOT / C.DATA_FILES["zir"])
    coef = C.load_coefficients(ROOT / C.DATA_FILES["coef"])
    ppm_groups, ppm_bands = C.parse_ppm_table(ROOT / C.DATA_FILES["ppm"])

    ppm_groups.to_csv(CONFIG / "ppm_groups.csv", index=False, encoding="utf-8-sig")
    ppm_bands.to_csv(CONFIG / "ppm_bands.csv", index=False, encoding="utf-8-sig")
    print(f"PPM: {len(ppm_groups)} گروه، {len(ppm_bands)} بازه")

    # --- اتصال کد کالا به گروه‌بندی محصول -----------------------------------
    prod_map = perf.merge(groups[["کد", "نام محصول", "خانواده محصول",
                                  "گروه محصول نهایی", "برنچ"]], on="کد", how="left")
    missing_codes = (prod_map[prod_map["نام محصول"].isna()]
                     .groupby("کد")
                     .agg(تعداد_ردیف=("مقدار سالم", "size"),
                          مقدار_تولید=("مقدار سالم", "sum"),
                          نمونه_نام_کالا=("نام کالا", "first"))
                     .reset_index()
                     .sort_values("مقدار_تولید", ascending=False))
    missing_codes["نام محصول"] = ""
    missing_codes["خانواده محصول"] = ""
    upsert(CONFIG / "negasht_mahsul.csv",
           missing_codes[["کد", "نام محصول", "خانواده محصول", "نمونه_نام_کالا",
                          "تعداد_ردیف", "مقدار_تولید"]],
           ["کد"])
    print(f"کدهای کالای بدون گروه‌بندی: {len(missing_codes)}")

    perf = perf.merge(groups[["کد", "نام محصول", "خانواده محصول",
                              "گروه محصول نهایی", "برنچ"]],
                      on="کد", how="left")

    # --- ۱) نگاشت زیرعملیات -> زیرعملیات یونیک شده ---------------------------
    # نام پایه (بدون پسوند خط) در فایل config می‌نشیند؛ پسوندِ خط (مثل
    # «تکمیل کاری(کلید)») موقع محاسبه بر اساس کد کالا/خانواده محصول اضافه می‌شود.
    rows = []
    by_pair = {(r["زیر عملیات"], r["کد"]): r["زیر عملیات یونیک شده"]
               for _, r in zir_map.iterrows() if r["زیر عملیات"]}
    by_name = {}
    for _, r in zir_map.iterrows():
        by_name.setdefault(r["زیر عملیات"], r["زیر عملیات یونیک شده"])
    for zir in sorted(perf["زیر عملیات"].dropna().unique()):
        if zir in by_name:
            base = C.yunik_base(by_name[zir])
            rows.append({"زیر عملیات": zir, "کد کالا": "",
                         "زیر عملیات یونیک شده": base, "منبع": "فایل زیرعملیات"})
        else:
            guess = heuristic_yunik(zir)
            rows.append({"زیر عملیات": zir, "کد کالا": "",
                         "زیر عملیات یونیک شده": guess or zir,
                         "منبع": "قاعده اکتشافی" if guess else "پیش‌فرض (خود زیرعملیات)"})
    zir_df = pd.DataFrame(rows)
    upsert(CONFIG / "negasht_zir_amaliat.csv", zir_df, ["زیر عملیات", "کد کالا"])
    print(f"نگاشت زیرعملیات: {len(zir_df)} ردیف")

    # --- ۲) نگاشت ضریب (محصول -> خانواده -> پیش‌فرض ۱) -----------------------
    # کلیدهای فایل ضریب (با نام‌های جایگزین)
    coef_prod, coef_fam = C.coef_maps(coef)

    pairs = (perf.groupby(["نام محصول", "زیر عملیات", "گروه محصول نهایی", "خانواده محصول"])
             ["مقدار سالم"].agg(["sum", "size"]).reset_index()
             .rename(columns={"sum": "مقدار تولید", "size": "تعداد ردیف"}))
    pairs = pairs.sort_values("مقدار تولید", ascending=False)

    out = []
    for _, r in pairs.iterrows():
        prod = r["نام محصول"] if isinstance(r["نام محصول"], str) else ""
        fam_final = r["گروه محصول نهایی"] if isinstance(r["گروه محصول نهایی"], str) else ""
        fam_kind = r["خانواده محصول"] if isinstance(r["خانواده محصول"], str) else ""
        zir = r["زیر عملیات"]
        zir_n = C.norm(zir)
        prod_n = C.norm(prod)
        level, value, note = "پیش‌فرض ۱", 1.0, "در فایل ضریب نیست"

        v, how = C.find_coef(coef_prod, prod_n, zir)
        if v is not None:
            level, value = "محصول", float(v)
            note = f"محصول + زیرعملیات ({how})"
        else:
            for fam_name, fam_label in ((fam_final, fam_final), (fam_kind, fam_kind)):
                if not fam_name:
                    continue
                v, how = C.find_coef(coef_fam, C.norm(fam_name), zir)
                if v is not None:
                    level, value = "خانواده", float(v)
                    note = f"خانواده «{fam_name}» + زیرعملیات ({how})"
                    break

        # پیشنهاد دستی کاربر همیشه مقدم است (در ستون «ضریب مصرفی»)
        out.append({
            "محصول": prod,
            "زیر عملیات": zir,
            "خانواده محصول": fam_kind,
            "گروه محصول نهایی": fam_final,
            "سطح تطابق": level,
            "ضریب از فایل": value,
            "ضریب مصرفی": "",     # خالی = همان «ضریب از فایل»
            "توضیح": note,
            "مقدار تولید": float(r["مقدار تولید"]),
            "تعداد ردیف": int(r["تعداد ردیف"]),
        })
    coef_df = pd.DataFrame(out)
    # حفظ اصلاحات دستی قبلی
    path = CONFIG / "negasht_zarib.csv"
    if path.exists():
        old = pd.read_csv(path, dtype=str).fillna("")
        manual = old[old["ضریب مصرفی"].str.strip() != ""]
        if not manual.empty:
            coef_df = coef_df.merge(manual[["محصول", "زیر عملیات", "ضریب مصرفی"]],
                                    on=["محصول", "زیر عملیات"], how="left",
                                    suffixes=("", "_دستی"))
            coef_df["ضریب مصرفی"] = coef_df["ضریب مصرفی_دستی"].fillna("")
            coef_df = coef_df.drop(columns=["ضریب مصرفی_دستی"])
    coef_df.to_csv(path, index=False, encoding="utf-8-sig")
    matched = (coef_df["سطح تطابق"] != "پیش‌فرض ۱").sum()
    print(f"نگاشت ضریب: {len(coef_df)} ردیف | با ضریب واقعی: {matched} "
          f"(محصول: {(coef_df['سطح تطابق'] == 'محصول').sum()}, "
          f"خانواده: {(coef_df['سطح تطابق'] == 'خانواده').sum()})")

    # --- ۳) نگاشت زیرعملیات یونیک شده -> جدول PPM ----------------------------
    # یونیک‌های با پسوند خط (مثل «تکمیل کاری(کلید)») گروه خود را از
    # SUFFIXED_PPM_GROUPS می‌گیرند؛ نام‌های ساده از DEFAULT_PPM_RULES.
    yunik = sorted(set(zir_df["زیر عملیات یونیک شده"].dropna())
                   | set(C.yunik_base(v) for v in SUFFIXED_PPM_GROUPS)
                   | set(SUFFIXED_PPM_GROUPS))
    fams = sorted(set(perf["خانواده محصول"].dropna()))
    rows = []
    for y in yunik:
        if y in SUFFIXED_PPM_GROUPS:
            grp, desc = SUFFIXED_PPM_GROUPS[y]
            rows.append({"زیر عملیات یونیک شده": y, "خانواده محصول": "",
                         "گروه جدول PPM": grp, "توضیح": desc})
            continue
        base = C.yunik_base(y)
        if base != y and base in SUFFIXED_PPM_GROUPS:
            grp, desc = SUFFIXED_PPM_GROUPS[base]
            rows.append({"زیر عملیات یونیک شده": y, "خانواده محصول": "",
                         "گروه جدول PPM": grp, "توضیح": desc})
            continue
        matched = [(fam, grp, desc) for (zy, fam, grp, desc) in DEFAULT_PPM_RULES if zy == y]
        if matched:
            for fam, grp, desc in matched:
                rows.append({"زیر عملیات یونیک شده": y, "خانواده محصول": fam,
                             "گروه جدول PPM": grp, "توضیح": desc})
        else:
            rows.append({"زیر عملیات یونیک شده": y, "خانواده محصول": "",
                         "گروه جدول PPM": "G1", "توضیح": "پیش‌فرض"})
    ppm_df = pd.DataFrame(rows)
    upsert(CONFIG / "negasht_ppm.csv", ppm_df, ["زیر عملیات یونیک شده", "خانواده محصول"])
    print(f"نگاشت PPM: {len(ppm_df)} ردیف (خانواده‌ها: {len(fams)})")

    # --- ۴) قواعد انتساب خطا ------------------------------------------------
    rules = pd.DataFrame(DEFAULT_DEFECT_RULES,
                         columns=["اولویت", "الگوی محصول", "الگوی فرآیند OPC",
                                  "الگوی شرح عیب", "زیر عملیات هدف", "الگوی خانواده"])
    upsert(CONFIG / "negasht_khata.csv", rules,
           ["اولویت", "الگوی محصول", "الگوی فرآیند OPC", "الگوی شرح عیب", "الگوی خانواده"])
    print(f"قواعد انتساب خطا: {len(rules)} ردیف")

    alias_df = pd.DataFrame(DEFAULT_ALIASES, columns=["زیرعملیات هدف", "جایگزین‌ها"])
    upsert(CONFIG / "alias_zir_amaliat.csv", alias_df, ["زیرعملیات هدف"])
    print(f"جایگزین‌های زیرعملیات: {len(alias_df)} ردیف")

    # --- ۵) خروجی کمکی: خلاصه خانواده‌ها و ایستگاه‌ها -------------------------
    summary = (perf.groupby(["خانواده محصول"], dropna=False)["مقدار سالم"]
               .agg(["sum", "size"]).reset_index()
               .sort_values("sum", ascending=False))
    summary.to_csv(CONFIG / "khanevadeha.csv", index=False, encoding="utf-8-sig")
    print("پایان ساخت نگاشت‌ها")


if __name__ == "__main__":
    main()
