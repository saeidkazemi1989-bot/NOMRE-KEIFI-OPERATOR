# -*- coding: utf-8 -*-
"""محاسبه نمره کیفی ماهانه اپراتورها.

روش اجرا:
    python3 quality_score/calculate.py            # همه ماه‌های موجود
    python3 quality_score/calculate.py 1405/03    # فقط یک ماه

خروجی:
    output/نمره کیفی.xlsx
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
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


def _print_progress(msg, pct=None):
    """پیش‌فرضِ گزارش پیشرفت: فقط چاپ پیام (برای خط فرمان)."""
    print(msg)
OUTPUT = ROOT / "output"
OUTPUT.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# خواندن نگاشت‌ها
# ---------------------------------------------------------------------------
def load_config() -> dict:
    cfg = {}
    required = ["negasht_mahsul.csv", "negasht_zir_amaliat.csv", "negasht_zarib.csv",
                "negasht_ppm.csv", "negasht_khata.csv", "ppm_bands.csv", "ppm_groups.csv"]

    def ensure_config() -> None:
        """اگر فایل‌های نگاشت ساخته نشده باشند، خودکار ساخته می‌شوند."""
        if all((CONFIG / name).exists() for name in required):
            return
        print("فایل‌های نگاشت پیدا نشد؛ در حال ساخت خودکار آن‌ها ...")
        import build_mappings  # noqa: E402
        build_mappings.main()

    ensure_config()

    def read(name: str) -> pd.DataFrame:
        path = CONFIG / name
        if not path.exists():
            raise FileNotFoundError(
                f"فایل نگاشت {path} وجود ندارد و ساخت خودکار هم ناموفق بود.\n"
                f"دستی اجرا کنید:  python run.py")
        return pd.read_csv(path, dtype=str).fillna("")

    cfg["mahsul"] = read("negasht_mahsul.csv")
    cfg["zir"] = read("negasht_zir_amaliat.csv")
    cfg["zarib"] = read("negasht_zarib.csv")
    cfg["ppm_map"] = read("negasht_ppm.csv")
    cfg["khata"] = read("negasht_khata.csv")
    cfg["bands"] = pd.read_csv(CONFIG / "ppm_bands.csv")
    cfg["groups"] = pd.read_csv(CONFIG / "ppm_groups.csv", dtype=str).fillna("")
    return cfg


# ---------------------------------------------------------------------------
# مرحله ۱: آماده‌سازی تولید
# ---------------------------------------------------------------------------
def prepare_production(perf: pd.DataFrame, groups: pd.DataFrame,
                       cfg: dict, coef: "pd.DataFrame | None" = None,
                       zir_maps: "dict | None" = None,
                       family: "tuple | None" = None) -> pd.DataFrame:
    df = perf.merge(groups[["کد", "نام محصول", "خانواده محصول", "گروه محصول نهایی", "برنچ"]],
                    on="کد", how="left")
    for c in ("خانواده محصول", "گروه محصول نهایی", "برنچ"):
        if c not in df.columns:
            df[c] = ""

    # تکمیل محصولات حل‌نشده از فایل نگاشت دستی
    manual = cfg["mahsul"]
    manual = manual[manual["نام محصول"].str.strip() != ""]
    if not manual.empty:
        mmap = dict(zip(manual["کد"], manual["نام محصول"]))
        fmap = dict(zip(manual["کد"], manual["خانواده محصول"]))
        df["نام محصول"] = df["نام محصول"].fillna(df["کد"].map(mmap))
        df["خانواده محصول"] = df["خانواده محصول"].fillna(df["کد"].map(fmap))
    df["نام محصول"] = df["نام محصول"].fillna("نامشخص")
    df["خانواده محصول"] = df["خانواده محصول"].fillna("نامشخص")

    # خانواده بر اساس شیت نگاشت زیرعملیات (مبنای پسوندِ خط)
    by_code, by_name = family or ({}, {})
    df["خانواده زیرعملیات"] = [C.resolve_family(r["کد"], r.get("خانواده محصول"),
                                               r.get("نام محصول"), by_code, by_name)
                              for _, r in df.iterrows()]

    # --- زیرعملیات یونیک شده با پسوندِ خط (فایل «زیر عملیات یونیک شده») ---
    # ۱) تطبیق (زیرعملیات، کد کالا)   ۲) تطبیق (زیرعملیات، خانواده)
    # ۳) پسوندِ خط بر اساس خانواده   ۴) نگاشت نامی ساده (بدون پسوند)
    zmap = cfg["zir"]
    key_name = {(r["زیر عملیات"]): r["زیر عملیات یونیک شده"] for _, r in zmap.iterrows()}
    sfx_for = (zir_maps or {}).get("suffixed_for", {})
    by_zcode = (zir_maps or {}).get("by_code", {})
    by_zfam = (zir_maps or {}).get("by_name_fam", {})

    def pick_yunik(zir, code, fam):
        v = by_zcode.get((str(zir).strip(), str(code).strip()))
        if v:
            return v
        v = by_zfam.get((str(zir).strip(), fam))
        if v:
            return v
        base = key_name.get(zir)
        if not base:
            return zir
        m = sfx_for.get(base)
        if m:
            v = m.get(fam) or (m.get("") if len(set(m.values())) == 1 else None)
            if v:
                return v
        return base

    df["زیر عملیات یونیک شده"] = [pick_yunik(z, c, f) for z, c, f in
                                 zip(df["زیر عملیات"], df["کد"], df["خانواده زیرعملیات"])]
    # ردیف‌های بدون زیرعملیات یا بدون کد پرسنلی نباید در گروه‌بندی حذف شوند
    df["زیر عملیات یونیک شده"] = (df["زیر عملیات یونیک شده"].fillna("تعیین‌نشده")
                                  .replace("", "تعیین‌نشده"))
    df["کد پرسنلی"] = df["کد پرسنلی"].fillna("")

    # --- ضریب: دستی -> (محصول، زیرعملیات) -> (خانواده، زیرعملیات) -> پیش‌فرض ۱ ---
    resolve = build_coef_resolver(cfg, coef)
    res = [resolve(p, ff, fk, z) for p, ff, fk, z in
           zip(df["نام محصول"], df.get("گروه محصول نهایی", ""),
               df.get("خانواده محصول", ""), df["زیر عملیات"])]
    df["ضریب"] = [r[0] for r in res]
    df["منبع ضریب"] = [r[1] for r in res]
    df["ضریب از فایل"] = [r[1] != "پیش‌فرض ۱" for r in res]
    df["تولید همسنگ"] = df["مقدار سالم"] * df["ضریب"]
    return df


def build_coef_resolver(cfg: dict, coef: "pd.DataFrame | None" = None):
    """تابعی برای تعیین ضریب هر ردیف تولید.

    ترتیب: اصلاح دستی کاربر <- تطبیق (محصول، زیرعملیات) <- تطبیق
    (خانواده محصول، زیرعملیات) <- پیش‌فرض ۱
    """
    if coef is None:
        coef = C.load_coefficients(C.data_path(ROOT, "coef"))
    manual = {}
    for _, r in cfg["zarib"].iterrows():
        v = str(r.get("ضریب مصرفی", "")).strip()
        if v:
            try:
                manual[(C.norm(r["محصول"]), C.norm(r["زیر عملیات"]))] = float(v)
            except ValueError:
                pass
    by_prod, by_fam = C.coef_maps(coef) if not coef.empty else ({}, {})

    def resolve(product, fam_final, fam_kind, zir):
        k = (C.norm(product), C.norm(zir))
        if k in manual:
            return manual[k], "اصلاح دستی"
        v, how = C.find_coef(by_prod, C.norm(product), zir)
        if v is not None:
            return float(v), f"محصول ({how})"
        for fam in (fam_final, fam_kind):
            if isinstance(fam, str) and fam.strip():
                v, how = C.find_coef(by_fam, C.norm(fam), zir)
                if v is not None:
                    return float(v), f"خانواده ({how})"
        return 1.0, "پیش‌فرض ۱"

    return resolve


# ---------------------------------------------------------------------------
# مرحله ۲: انتخاب گروه جدول PPM
# ---------------------------------------------------------------------------
def build_ppm_lookup(cfg: dict) -> dict:
    """{(زیرعملیات یونیک شده، خانواده محصول): گروه}  +  پیش‌فرض هر زیرعملیات"""
    exact, fallback = {}, {}
    for _, r in cfg["ppm_map"].iterrows():
        if not r["گروه جدول PPM"]:
            continue
        if r["خانواده محصول"]:
            exact[(r["زیر عملیات یونیک شده"], r["خانواده محصول"])] = r["گروه جدول PPM"]
        else:
            fallback[r["زیر عملیات یونیک شده"]] = r["گروه جدول PPM"]
    return {"exact": exact, "fallback": fallback}


def ppm_group_for(yunik: str, family: str, lookup: dict) -> str | None:
    return lookup["exact"].get((yunik, family)) or lookup["fallback"].get(yunik)


# ---------------------------------------------------------------------------
# مرحله ۳: انتساب خطا به زیرعملیات
# ---------------------------------------------------------------------------
# اولویتِ قاعدهٔ قطعات SMD در برابر سایر قوانین:
#   "top"  -> قطعه مقدم بر همه (پیش‌فرضِ درخواستی)
#   "after"-> فقط اگر قاعدهٔ دیگری پیدا نشد
PART_RULE_MODE = "top"
PART_TARGET = "قطعه گذاری ماشینی"   # زیرعملیاتِ خط SMD


def suffix_with_family(target, fam, zir_maps: "dict | None") -> str:
    """افزودن پسوندِ خط به هدفِ قاعده بر اساس خانواده.

    مثال: هدف «تکمیل کاری» + خانواده Switch → «تکمیل کاری(کلید)».
    اگر پسوندی برای آن خانواده تعریف نشده باشد، همان نام پایه برمی‌گردد.
    """
    if not target or not zir_maps:
        return target
    m = zir_maps.get("suffixed_for", {}).get(str(target).strip())
    if not m:
        return target
    v = m.get(fam) or (m.get("") if len(set(m.values())) == 1 else None)
    return v or target


def prepare_defects(qual: pd.DataFrame, groups: pd.DataFrame, cfg: dict,
                   insp: "pd.DataFrame | None" = None,
                   family: "dict | None" = None,
                   parts: "set | None" = None,
                   zir_maps: "dict | None" = None) -> pd.DataFrame:
    # هر ردیفی که در ستون «اپراتور مسبب ایراد» نام دارد به نامِ همان نفر حساب
    # می‌شود — فارغ از اینکه عامل مسبب چه چیزی قید شده باشد (ممکن است عامل
    # «تجهیزات» یا «مواد اولیه» باشد ولی نام اپراتور هم درج شده باشد)
    d = qual[qual["اپراتور"].notna()].copy()
    # --- کدهای 120* (خروجی مونتاژ ماشینی / خط SMD): قاعدتاً ایراد اپراتوری ندارند ---
    # دستور کارفرما: «توی کدهای فرآیند که با 120 شروع میشه ایراد اپراتوری قاعدتا
    # نداریم» — چنین ردیف‌هایی (اگر روزی ثبت شوند) به عنوان خطای اپراتور حساب نمی‌شوند.
    _code = d["کد محصول"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    _is120 = _code.str.startswith("120")
    if _is120.any():
        print(f"توجه: {int(_is120.sum())} ردیف با نام اپراتور روی کد محصول 120* "
              f"(مونتاژ ماشینی — قاعدتاً بدون خطای اپراتوری) از محاسبه کنار گذاشته شد")
        d = d[~_is120].copy()
    # ستون «نام محصول» خود گزارش کیفیت را نگه می‌داریم و از گروه‌بندی استفاده می‌کنیم
    if "نام محصول" in d.columns:
        d = d.rename(columns={"نام محصول": "نام محصول (گزارش کیفیت)"})
    d = d.merge(groups[["کد", "نام محصول", "خانواده محصول",
                        "گروه محصول نهایی", "برنچ"]], on="کد", how="left")
    manual = cfg["mahsul"]
    manual = manual[manual["نام محصول"].str.strip() != ""]
    if not manual.empty:
        mmap = dict(zip(manual["کد"], manual["نام محصول"]))
        d["نام محصول"] = d["نام محصول"].fillna(d["کد"].map(mmap))
    d["نام محصول"] = d["نام محصول"].fillna("نامشخص")
    d["خانواده محصول"] = d["خانواده محصول"].fillna("")
    d["گروه محصول نهایی"] = d.get("گروه محصول نهایی", "").fillna("")
    d["برنچ"] = d.get("برنچ", "").fillna("")
    # خانواده بر اساس شیت نگاشت زیرعملیات (مبنای تفکیک CLUSTER / NODE)
    by_code, by_name = family or ({}, {})
    d["خانواده زیرعملیات"] = [C.resolve_family(r["کد"], r.get("خانواده محصول"),
                                               r.get("نام محصول"), by_code, by_name)
                              for _, r in d.iterrows()]

    # خط و فرآیند از فایل اسامی بازرس:
    #   ۱) اگر نامی در ستون «بازرس مسبب ایراد» هست، خط/فرآیند همان بازرس
    #   ۲) وگرنه اگر خودِ اپراتورِ مسبب در فایل اسامی بازرس هست، خط/فرآیند خودش
    d["خط (از فایل بازرس)"] = ""
    d["فرآیند (از فایل بازرس)"] = ""
    d["منبع تشخیص خط"] = ""
    if insp is not None and not insp.empty:
        insp_map = insp.set_index("نام")
        line_b = d["بازرس"].map(insp_map["خط بازرس"]).fillna("")
        proc_b = d["بازرس"].map(insp_map["فرآیند بازرس"]).fillna("")
        line_o = d["اپراتور"].map(insp_map["خط بازرس"]).fillna("")
        proc_o = d["اپراتور"].map(insp_map["فرآیند بازرس"]).fillna("")
        d["خط (از فایل بازرس)"] = line_b.where(line_b.astype(str).str.strip() != "", line_o)
        d["فرآیند (از فایل بازرس)"] = proc_b.where(proc_b.astype(str).str.strip() != "", proc_o)
        d["منبع تشخیص خط"] = np.where(line_b.astype(str).str.strip() != "", "ستون بازرس",
                                      np.where(line_o.astype(str).str.strip() != "",
                                               "نام اپراتور در فایل بازرس", "نامشخص"))
        d["خط (از فایل بازرس)"] = d["خط (از فایل بازرس)"].replace("", "نامشخص")
        d["فرآیند (از فایل بازرس)"] = d["فرآیند (از فایل بازرس)"].replace("", "نامشخص")

    rules = cfg["khata"].copy()
    rules["اولویت"] = pd.to_numeric(rules["اولویت"], errors="coerce").fillna(999)
    rules = rules.sort_values("اولویت")

    def match(row):
        # خانوادهٔ CLUSTER/NODE از شیت زیرعملیات؛ در نبود آن از گروه‌بندی محصول
        family = str(row.get("خانواده زیرعملیات") or "") or str(row.get("خانواده محصول") or "")
        for _, rule in rules.iterrows():
            fam = str(rule.get("الگوی خانواده") or "").strip()
            if fam and fam not in family:          # قاعده مخصوص یک خانواده
                continue
            if rule["الگوی محصول"] and rule["الگوی محصول"] not in str(row["نام محصول"]):
                continue
            opc = str(row["فرآیند OPC"] or "")
            if rule["الگوی فرآیند OPC"] and rule["الگوی فرآیند OPC"] not in opc:
                continue
            desc = str(row["شرح عیب"] or "")
            if rule["الگوی شرح عیب"] and rule["الگوی شرح عیب"] not in desc:
                continue
            return rule["زیر عملیات هدف"], f"قاعده {int(rule['اولویت'])}"
        return None, "بدون قاعده"

    targets = d.apply(match, axis=1, result_type="expand")
    d["زیر عملیات هدف"] = targets[0]
    d["روش انتساب"] = targets[1]
    # --- قاعدهٔ فایل قطعات: عیبِ این قطعات عمدتاً در خط SMD است ---
    d["قطعه SMD؟"] = ""
    if parts:
        pc = d["کد قطعه"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True) \
            if "کد قطعه" in d.columns else pd.Series("", index=d.index)
        is_smd = pc.isin(parts)
        d["قطعه SMD؟"] = np.where(is_smd, "بله", "")
        if PART_RULE_MODE == "top":
            d.loc[is_smd, "زیر عملیات هدف"] = PART_TARGET
            d.loc[is_smd, "روش انتساب"] = "فایل قطعات (خط SMD)"
        else:
            no_rule = d["زیر عملیات هدف"].isna() | (d["زیر عملیات هدف"].astype(str).str.strip() == "")
            sel = is_smd & no_rule
            d.loc[sel, "زیر عملیات هدف"] = PART_TARGET
            d.loc[sel, "روش انتساب"] = "فایل قطعات (خط SMD)"

    # پسوندِ خط (مثل «تکمیل کاری(کلید)») بر اساس خانوادهٔ همان ردیف
    if zir_maps:
        d["زیر عملیات هدف"] = [suffix_with_family(t, f, zir_maps)
                              for t, f in zip(d["زیر عملیات هدف"], d["خانواده زیرعملیات"])]

    d["نقش در خطا"] = "اپراتور مسبب"
    d["استفاده از فایل بازرس"] = False   # انتسابِ خطای اپراتور فقط از محصول/نوع عیب
    return d


def prepare_inspector_defects(qual: pd.DataFrame, groups: pd.DataFrame, cfg: dict,
                              insp: "pd.DataFrame",
                              family: "dict | None" = None,
                              zir_maps: "dict | None" = None) -> pd.DataFrame:
    """خطاهایی که در ستون «بازرس مسبب ایراد» نام دارند.

    این خطاها یک‌بار هم به نامِ بازرس ثبت می‌شوند و زیرعملیات‌شان از فایل
    «اسامی بازرس» (خط/فرآیند همان بازرس) گرفته می‌شود — نه از محصول یا نوع عیب.

    حتی اگر نامِ بازرس با نامِ اپراتورِ همان ردیف یکسان باشد باز هم ثبت می‌شود،
    چون هر ردیف دو بار حساب می‌شود: یک‌بار برای اپراتور، یک‌بار برای بازرس.
    """
    if insp is None or insp.empty:
        return pd.DataFrame()
    d = qual[qual["بازرس"].notna()].copy()
    if d.empty:
        return d
    # نکته: اگر نامِ بازرس با نامِ اپراتورِ همان ردیف یکسان باشد، خطا همچنان
    # دو بار ثبت می‌شود — یک‌بار در نقشِ اپراتور و یک‌بار در نقشِ بازرس
    # (زیرعملیاتِ این دو می‌تواند متفاوت باشد)
    d = d.copy()
    if "نام محصول" in d.columns:
        d = d.rename(columns={"نام محصول": "نام محصول (گزارش کیفیت)"})
    d = d.merge(groups[["کد", "نام محصول", "خانواده محصول",
                        "گروه محصول نهایی", "برنچ"]], on="کد", how="left")
    d["نام محصول"] = d["نام محصول"].fillna("نامشخص")
    d["خانواده محصول"] = d["خانواده محصول"].fillna("").astype(str)
    d["گروه محصول نهایی"] = d.get("گروه محصول نهایی", "").fillna("")
    d["برنچ"] = d.get("برنچ", "").fillna("")
    # خانواده بر اساس شیت نگاشت زیرعملیات (مبنای تفکیک CLUSTER / NODE)
    by_code, by_name = family or ({}, {})
    d["خانواده زیرعملیات"] = [C.resolve_family(r["کد"], r.get("خانواده محصول"),
                                               r.get("نام محصول"), by_code, by_name)
                              for _, r in d.iterrows()]

    imap = insp.set_index("نام")
    d["خط (از فایل بازرس)"] = d["بازرس"].map(imap["خط بازرس"]).fillna("نامشخص")
    d["فرآیند (از فایل بازرس)"] = d["بازرس"].map(imap["فرآیند بازرس"]).fillna("نامشخص")
    d["منبع تشخیص خط"] = "ستون بازرس"
    # زیرعملیات هدف: مبنای اصلی «خط» فایل اسامی بازرس است (SMD / کنترل چشمی)؛
    # اگر خط در جدول نبود، از «فرآیند» همان فایل استفاده می‌شود
    d["زیر عملیات هدف"] = [
        INSPECTOR_LINE.get(str(l).strip())
        or (INSPECTOR_PROC.get(str(f).strip()) or [""])[0]
        for l, f in zip(d["خط (از فایل بازرس)"], d["فرآیند (از فایل بازرس)"])
    ]
    # پسوندِ خط برای هدفِ بازرس هم بر اساس خانوادهٔ محصول اعمال می‌شود
    if zir_maps:
        d["زیر عملیات هدف"] = [suffix_with_family(t, f, zir_maps)
                              for t, f in zip(d["زیر عملیات هدف"], d["خانواده زیرعملیات"])]
    d["روش انتساب"] = "فایل اسامی بازرس (خط/فرآیند بازرس)"
    # نقشِ بازرس جایگزین نقشِ اپراتور می‌شود تا به نامِ خودِ بازرس ثبت شود
    d["اپراتور"] = d["بازرس"]
    d["نقش در خطا"] = "بازرس مسبب"
    d["استفاده از فایل بازرس"] = True
    return d


def attribute_unnamed(unnamed: pd.DataFrame, groups: pd.DataFrame, cfg: dict,
                      family: "tuple | None" = None,
                      parts: "set | None" = None,
                      zir_maps: "dict | None" = None) -> pd.DataFrame:
    """انتساب خطاهای بدون نام (عامل مسبب=اپراتور، بدون اسم اپراتور/بازرس) به زیرعملیات.

    فقط از قواعد انتساب (محصول/فرآیند OPC/شرح عیب/خانواده + فایل قطعات SMD)
    استفاده می‌شود — چون شخصی برای انتسابِ «ایستگاه غالب» وجود ندارد.
    نتیجه در ستون‌های «زیر عملیات یونیک شده» و «روش انتساب» برمی‌گردد
    (ردیف‌های بدون قاعده خالی می‌مانند و در PPM لحاظ نمی‌شوند).
    """
    d = unnamed.copy()
    if d.empty:
        d["زیر عملیات یونیک شده"] = pd.Series(dtype=object)
        d["روش انتساب"] = pd.Series(dtype=object)
        return d
    if "نام محصول" in d.columns:
        d = d.rename(columns={"نام محصول": "نام محصول (گزارش کیفیت)"})
    d = d.merge(groups[["کد", "نام محصول", "خانواده محصول"]], on="کد", how="left")
    manual = cfg["mahsul"]
    manual = manual[manual["نام محصول"].str.strip() != ""]
    if not manual.empty:
        mmap = dict(zip(manual["کد"], manual["نام محصول"]))
        d["نام محصول"] = d["نام محصول"].fillna(d["کد"].map(mmap))
    d["نام محصول"] = d["نام محصول"].fillna("نامشخص")
    by_code, by_name = family or ({}, {})
    d["خانواده زیرعملیات"] = [C.resolve_family(r["کد"], r.get("خانواده محصول"),
                                               r.get("نام محصول"), by_code, by_name)
                              for _, r in d.iterrows()]

    rules = cfg["khata"].copy()
    rules["اولویت"] = pd.to_numeric(rules["اولویت"], errors="coerce").fillna(999)
    rules = rules.sort_values("اولویت")

    def match(row):
        fam_ = str(row.get("خانواده زیرعملیات") or "") or str(row.get("خانواده محصول") or "")
        for _, rule in rules.iterrows():
            fam = str(rule.get("الگوی خانواده") or "").strip()
            if fam and fam not in fam_:
                continue
            if rule["الگوی محصول"] and rule["الگوی محصول"] not in str(row["نام محصول"]):
                continue
            opc = str(row["فرآیند OPC"] or "")
            if rule["الگوی فرآیند OPC"] and rule["الگوی فرآیند OPC"] not in opc:
                continue
            desc = str(row["شرح عیب"] or "")
            if rule["الگوی شرح عیب"] and rule["الگوی شرح عیب"] not in desc:
                continue
            return rule["زیر عملیات هدف"], f"قاعده {int(rule['اولویت'])}"
        return None, "بدون قاعده"

    targets = d.apply(match, axis=1, result_type="expand")
    d["زیر عملیات هدف"] = targets[0]
    d["روش انتساب"] = targets[1]
    # قاعدهٔ فایل قطعات SMD (همانند خطاهای نام‌دار)
    if parts:
        pc = d["کد قطعه"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True) \
            if "کد قطعه" in d.columns else pd.Series("", index=d.index)
        is_smd = pc.isin(parts)
        if PART_RULE_MODE == "top":
            d.loc[is_smd, "زیر عملیات هدف"] = PART_TARGET
            d.loc[is_smd, "روش انتساب"] = "فایل قطعات (خط SMD)"
        else:
            no_rule = d["زیر عملیات هدف"].isna() | (d["زیر عملیات هدف"].astype(str).str.strip() == "")
            sel = is_smd & no_rule
            d.loc[sel, "زیر عملیات هدف"] = PART_TARGET
            d.loc[sel, "روش انتساب"] = "فایل قطعات (خط SMD)"
    # پسوندِ خط بر اساس خانواده
    if zir_maps:
        d["زیر عملیات هدف"] = [suffix_with_family(t, f, zir_maps)
                              for t, f in zip(d["زیر عملیات هدف"], d["خانواده زیرعملیات"])]
    d = d.rename(columns={"زیر عملیات هدف": "زیر عملیات یونیک شده"})
    return d


# تبدیل «فرآیند» فایل اسامی بازرس به زیرعملیات یونیک‌شده
INSPECTOR_PROC = {
    "تکمیل کاری": ["تکمیل کاری"],
    "قطعه گذاری و شارژ دستی": ["قطعه گذاری و شارژ دستی", "قطعه گذاری و لحیم کاری دستی"],
    "SMD": ["قطعه گذاری ماشینی"],
    # بازرس‌های SMD (AOI): خطای آن‌ها برای «خط SMD» حساب می‌شود (دستور کارفرما)
    "AOI": ["قطعه گذاری ماشینی"],
    "کنترل چشمی": ["کنترل چشمی"],
    "سرشیفت": [],
    "نفر کمکی": [],
}

# نگاشت «خط» فایل اسامی بازرس به زیرعملیات یونیک‌شده — مبنای انتساب خطای بازرس:
# «اگه اسم بازرسهای کنترل چشمی توی بازرس مسبب هست بعنوان ایراد کنترل چشمی درنظر بگیر
#  و اگه اسم بازرسهای SMD هست برای خط SMD در نظر بگیر»
INSPECTOR_LINE = {
    "SMD": "قطعه گذاری ماشینی",
    "کنترل چشمی": "کنترل چشمی",
}


def inspector_hint(row) -> list:
    """زیرعملیات‌های مجازِ یک ردیف بازرس بر اساس خط/فرآیند فایل اسامی بازرس."""
    line = str(row.get("خط (از فایل بازرس)") or "").strip()
    if line in INSPECTOR_LINE:
        return [INSPECTOR_LINE[line]]
    return INSPECTOR_PROC.get(str(row.get("فرآیند (از فایل بازرس)") or "").strip(), [])


def load_aliases(cfg: dict) -> dict:
    """زنجیره جایگزین زیرعملیات‌ها: {هدف: [جایگزین‌ها]}"""
    path = CONFIG / "alias_zir_amaliat.csv"
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str).fillna("")
    return {r["زیرعملیات هدف"]: [x.strip() for x in str(r["جایگزین‌ها"]).split("|") if x.strip()]
            for _, r in df.iterrows()}


def load_name_aliases() -> dict:
    """نگاشت نام‌های اشتباهِ ثبت‌شده به نام درست: config/alias_names.csv.

    نمونه: «سمیه رحیمی کرد خوردی» که بچه‌ها اشتباه ثبت کرده‌اند و همان
    «سمیه رحیمی» است (بازرس SMD/AOI).
    """
    path = CONFIG / "alias_names.csv"
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str).fillna("")
    out = {}
    for _, r in df.iterrows():
        bad, good = C.norm(r.get("نام ثبت‌شده")), C.norm(r.get("نام درست"))
        if bad and good:
            out[bad] = good
    return out


def load_corrections() -> dict:
    """اصلاحات دستی ثبت‌شده از اپ وب: config/corrections.json.

    سه نگاشت: «زیرعملیات» (ادغام نام‌های یکسان)، «کد پرسنلی» (ادغام دو کد یک
    نفر) و «نام» (نام‌های غلط ثبت‌شده). ماندگار است و در هر اجرا اعمال می‌شود.
    """
    path = ROOT / "config" / "corrections.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return {}
    out = {}
    for key in ("زیرعملیات", "کد پرسنلی", "نام"):
        m = data.get(key) or {}
        out[key] = {str(k).strip(): str(v).strip() for k, v in m.items()
                    if str(k).strip() and str(v).strip() and str(k) != str(v)}
    return out


def apply_name_aliases(qual: pd.DataFrame, aliases: dict) -> pd.DataFrame:
    """اعمال نگاشت نام‌ها روی ستون‌های «اپراتور» و «بازرس» فایل کیفیت.

    ردیف‌های اصلاح‌شده در ستون «اصلاح نام (alias)» ثبت می‌شوند تا در برگه
    «ریز خطاها» قابل ردیابی باشند.
    """
    if not aliases:
        return qual
    qual = qual.copy()
    tag_col = "اصلاح نام (alias)"
    qual[tag_col] = ""
    n_fixed = 0
    for col in ("اپراتور", "بازرس"):
        m = qual[col].notna() & qual[col].isin(aliases)
        if not m.any():
            continue
        for i in qual.index[m]:
            old = qual.at[i, col]
            tag = f"{col}: {old} → {aliases[old]}"
            prev = str(qual.at[i, tag_col]).strip()
            qual.at[i, tag_col] = f"{prev} | {tag}" if prev else tag
            qual.at[i, col] = aliases[old]
            n_fixed += 1
    if n_fixed:
        print(f"اصلاح نام‌های اشتباه ثبت‌شده (alias_names.csv): {n_fixed} ردیف")
    return qual


def attribute_defects(defects: pd.DataFrame, prod_index: pd.DataFrame,
                      aliases: dict) -> pd.DataFrame:
    """انتساب هر خطا به یکی از زیرعملیات‌های واقعی اپراتور در همان ماه.

    اگر زیرعملیات هدفِ قاعده در میان زیرعملیات‌های اپراتور (برای همان محصول)
    نباشد، ابتدا در کل ماهِ اپراتور جستجو می‌شود و در نهایت به زیرعملیات با
    بیشترین تولید همسنگ نسبت داده می‌شود.
    """
    d = defects.copy()
    # شاخص تولید: (ماه، اپراتور، محصول، یونیک) -> همسنگ
    by_prod = {}
    by_month = {}
    for (mo, op, prod, yun), qty in prod_index.items():
        by_prod.setdefault((mo, op, prod), {})[yun] = qty
        by_month.setdefault((mo, op), {})[yun] = by_month.setdefault((mo, op), {}).get(yun, 0) + qty

        assigned, methods, fallback_flag = [], [], []
        for _, r in d.iterrows():
            target = r["زیر عملیات هدف"]
            key_prod = (r["ماه"], r["اپراتور"], r["نام محصول"])
            key_month = (r["ماه"], r["اپراتور"])
            cand_prod = by_prod.get(key_prod, {})
            cand_month = by_month.get(key_month, {})
            method = r["روش انتساب"]
            chosen = None

            def _variant(t, cand):
                """تطبیق هدف با نام پسوندی/پایه (مثلاً «تکمیل کاری» ↔ «تکمیل کاری(کلید)»)."""
                if not t or not cand:
                    return None
                if t in cand:
                    return t
                pref = str(t) + "("
                v = {k for k in cand if str(k).startswith(pref)}
                if len(v) == 1:
                    return next(iter(v))
                if "(" in t and str(t).endswith(")"):
                    base = str(t)[: str(t).rfind("(")].strip()
                    if base in cand:
                        return base
                return None

            if bool(r.get("استفاده از فایل بازرس", False)) and target:
                # دستور کارفرما: خطای بازرس همیشه به زیرعملیاتِ خطِ خودِ بازرس
                # منتسب می‌شود (بازرس کنترل چشمی → کنترل چشمی، بازرس SMD → خط SMD)
                # و جابه‌جا شدن آن به «ایستگاه غالب» ممنوع است.
                chosen = _variant(target, cand_prod) or _variant(target, cand_month) or target
                if chosen != target:
                    method += f" ({chosen})"
            elif target and cand_prod and _variant(target, cand_prod):
                chosen = _variant(target, cand_prod)
            elif target and cand_month and _variant(target, cand_month):
                chosen = _variant(target, cand_month)
                method += " (از کل ماه)"
            else:
                # زنجیره جایگزین‌ها
                for alt in aliases.get(target, []):
                    if cand_prod and alt in cand_prod:
                        chosen, method = alt, method + f" -> جایگزین ({alt})"
                        break
                    if cand_month and alt in cand_month:
                        chosen, method = alt, method + f" -> جایگزین ({alt}) از کل ماه"
                        break
            # راهنمایی از فایل اسامی بازرس: فقط برای خودِ ردیف‌های بازرس
            # (انتسابِ خطای اپراتور نباید از فایل اسامی بازرس استفاده کند)
            if chosen is None and bool(r.get("استفاده از فایل بازرس", False)):
                for alt in inspector_hint(r):
                    if cand_prod and alt in cand_prod:
                        chosen = alt
                        method += f" -> خط/فرآیند فایل بازرس ({alt})"
                        break
                    if cand_month and alt in cand_month:
                        chosen = alt
                        method += f" -> خط/فرآیند فایل بازرس ({alt}) از کل ماه"
                        break
            if chosen is None and cand_prod:
                chosen = max(cand_prod, key=cand_prod.get)
                method += " -> ایستگاه غالب همان محصول"
            elif chosen is None and cand_month:
                chosen = max(cand_month, key=cand_month.get)
                method += " -> ایستگاه غالب ماه"
            elif chosen is None:
                chosen = target
                method += " (تولیدی برای اپراتور ثبت نشده)"
            assigned.append(chosen)
            methods.append(method)
            fallback_flag.append(chosen != target)
    d["زیر عملیات"] = assigned
    d["روش انتساب"] = methods
    d["انطباق مستقیم با قاعده"] = np.where(fallback_flag, "خیر", "بله")
    # اعتبارسنجی: آیا زیرعملیات انتخاب‌شده با خط/فرآیند فایل اسامی بازرس هم‌خوان است؟
    checks = []
    for _, r in d.iterrows():
        hint = inspector_hint(r)
        if not hint:
            checks.append("نامشخص")
        elif r["زیر عملیات"] in hint:
            checks.append("بله")
        else:
            checks.append("خیر")
    d["تطابق با خط بازرس"] = checks
    return d



def snap5(value):
    """گرد کردن به نزدیک‌ترین مضرب ۵ (مطابق گام‌های جدول امتیاز PPM)."""
    if value is None:
        return np.nan
    try:
        v = float(value)
    except (TypeError, ValueError):
        return np.nan
    if np.isnan(v):
        return np.nan
    return float(int(np.floor(v / 5.0 + 0.5)) * 5)


# ---------------------------------------------------------------------------
# مرحله ۴: تجمیع و امتیازدهی
# ---------------------------------------------------------------------------
def score_table(df: pd.DataFrame, lookup: dict, bands: pd.DataFrame,
                groups: pd.DataFrame) -> pd.DataFrame:
    """اضافه کردن ستون‌های گروه جدول PPM، PPM و امتیاز."""
    df = df.copy()
    df["گروه جدول PPM"] = [ppm_group_for(y, f, lookup) for y, f in
                           zip(df["زیر عملیات یونیک شده"], df["خانواده محصول"])]
    ginfo = groups.set_index("گروه")
    df["عنوان گروه PPM"] = df["گروه جدول PPM"].map(ginfo["عنوان ایستگاه"]).fillna("")
    df["سهم امتیاز PPM"] = pd.to_numeric(
        df["گروه جدول PPM"].map(ginfo["سهم امتیاز PPM"]), errors="coerce").fillna(0)
    df["سهم امتیاز الزامات کیفی"] = pd.to_numeric(
        df["گروه جدول PPM"].map(ginfo["سهم امتیاز الزامات کیفی"]), errors="coerce").fillna(0)
    # PPM: اگر تولید همسنگ صفر باشد (ضریب صفر ایستگاه)، خطا نداشته باشد => صفر،
    # در غیر این صورت بی‌نهایت (بدون امتیاز)
    df["PPM"] = np.where(
        df["تولید همسنگ"] > 0,
        df["تعداد خطا"] / df["تولید همسنگ"].replace(0, np.nan) * 1_000_000,
        np.where(df["تعداد خطا"] > 0, np.inf, 0.0))
    df["PPM"] = df["PPM"].round(1)

    scores = []
    for _, r in df.iterrows():
        grp = r["گروه جدول PPM"]
        sub = bands[bands["گروه"] == grp] if grp else bands.iloc[0:0]
        if grp and r["سهم امتیاز PPM"] == 0:
            scores.append(np.nan)  # ایستگاه بدون سهم PPM (فقط الزامات کیفی)
            continue
        if (r["PPM"] is not None) and (not pd.isna(r["PPM"])) and r["PPM"] <= 0:
            scores.append(float(r["سهم امتیاز PPM"]))  # بدون خطا => امتیاز کامل PPM
            continue
        scores.append(C.ppm_score(r["PPM"], sub))
    df["امتیاز PPM"] = [snap5(v) for v in scores]
    df["میانگین PPM خط (مبنا)"] = df["گروه جدول PPM"].map(
        ginfo["میانگین PPM مبنا"]) if "میانگین PPM مبنا" in ginfo.columns else np.nan
    # داده الزامات کیفی در فایل‌ها نیست؛ فرض: تخلفی ثبت نشده => امتیاز کامل
    df["امتیاز الزامات کیفی (مفروض)"] = df["سهم امتیاز الزامات کیفی"]
    # ایستگاه‌هایی که سهم PPM ندارند (فقط الزامات کیفی) => نمره قابل محاسبه نیست
    computable = df["سهم امتیاز PPM"] > 0
    df["نمره نهایی"] = np.where(computable & df["امتیاز PPM"].notna(),
                                df["امتیاز PPM"] + df["سهم امتیاز الزامات کیفی"], np.nan)
    df["درصد امتیاز PPM"] = np.where(
        computable & df["امتیاز PPM"].notna(),
        (df["امتیاز PPM"] / df["سهم امتیاز PPM"] * 100).round(1), np.nan)
    df["ملاحظات"] = np.where(computable, "",
                             "این ایستگاه فقط امتیاز الزامات کیفی دارد و داده آن در فایل‌ها نیست")
    return df



# ---------------------------------------------------------------------------
# برگه جامع: همه اپراتورها × همه ماه‌ها × همه زیرعملیات‌ها در یک جدول
# ---------------------------------------------------------------------------
def build_master(summary: pd.DataFrame, detail: pd.DataFrame) -> pd.DataFrame:
    """ساخت جدول جامع با سه سطح: زیرعملیات / جمع ماه / جمع کل دوره اپراتور."""
    det = detail.copy()
    det["ضریب (وزنی)"] = np.where(det["تولید سالم"] > 0,
                                  det["تولید همسنگ"] / det["تولید سالم"], np.nan).round(2)
    det = det.rename(columns={
        "نام پرسنل": "نام اپراتور",
        "زیر عملیات یونیک شده": "زیرعملیات",
        "محصولات": "محصول / خانواده",
        "خطوط": "خطوط / ایستگاه‌ها",
        "امتیاز PPM": "امتیاز PPM (از ۵۰)",
    })

    cols = ["ردیف", "ماه", "کد پرسنلی", "نام اپراتور", "سطح", "زیرعملیات",
            "محصول / خانواده", "خطوط / ایستگاه‌ها", "تولید سالم", "ضریب (وزنی)",
            "جزئیات ضرایب (ضریب×تعداد)", "درصد تولید با ضریب واقعی",
            "تولید همسنگ", "تعداد خطا", "تعداد رخداد خطا", "PPM",
            "گروه جدول PPM", "امتیاز PPM (از ۵۰)", "درصد امتیاز PPM",
            "امتیاز الزامات کیفی (مفروض)", "نمره نهایی (از ۱۰۰)",
            "رتبه در ماه", "ملاحظات"]

    def fmt_code(v):
        """کد پرسنلی را به عددِ بدون اعشار تبدیل می‌کند (در اکسل تمیز نمایش داده شود)."""
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return np.nan
        try:
            return int(float(v))
        except (ValueError, TypeError):
            return v

    def blank_row(mo, code, name, level, zir, note=""):
        r = {c: np.nan for c in cols}
        r.update({"ماه": mo, "کد پرسنلی": code, "نام اپراتور": name,
                  "سطح": level, "زیرعملیات": zir, "ملاحظات": note})
        return r

    # رتبه‌بندی اپراتورها در هر ماه بر اساس نمره نهایی
    ranks = {}
    for mo, g in summary.groupby("ماه"):
        gg = g.dropna(subset=["نمره نهایی (با فرض امتیاز کامل الزامات)"]).copy()
        gg["PPM کل"] = gg["PPM کل"].fillna(0.0)
        for _, row in gg.iterrows():
            score = row["نمره نهایی (با فرض امتیاز کامل الزامات)"]
            ppm = row["PPM کل"]
            better = ((gg["نمره نهایی (با فرض امتیاز کامل الزامات)"] > score) |
                      ((gg["نمره نهایی (با فرض امتیاز کامل الزامات)"] == score) &
                       (gg["PPM کل"] < ppm))).sum()
            ranks[(mo, row["کد پرسنلی"], row["نام اپراتور"])] = int(better) + 1

    rows = []
    counter = 0
    # نام‌های تکراری (چند کد پرسنلی) جداگانه می‌آیند
    dup_names = (summary.groupby("نام اپراتور")["کد پرسنلی"].nunique())
    dup_names = set(dup_names[dup_names > 1].index)
    def norm_code(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return ""
        t = str(v).strip()
        if t.replace(".", "").isdigit() and t:
            try:
                return str(int(float(t)))
            except ValueError:
                return t
        return t

    det["کد پرسنلی"] = [norm_code(v) for v in det["کد پرسنلی"]]
    keys = sorted({(str(n), norm_code(c)) for n, c in
                   zip(summary["نام اپراتور"], summary["کد پرسنلی"])
                   if isinstance(n, str) and n.strip()})
    for name, code_str_v in keys:
        sub_s = summary[(summary["نام اپراتور"] == name) &
                        (summary["کد پرسنلی"].astype(str) == code_str_v)]
        code = fmt_code(code_str_v)
        months = sorted(sub_s["ماه"].unique())
        for mo in months:
            ms = sub_s[sub_s["ماه"] == mo].iloc[0]
            md = det[(det["نام اپراتور"] == name) & (det["ماه"] == mo) &
                     (det["کد پرسنلی"].astype(str) == str(code_str_v))]
            for _, r in md.iterrows():
                counter += 1
                rows.append({
                    "ردیف": counter, "ماه": mo, "کد پرسنلی": fmt_code(r["کد پرسنلی"]),
                    "نام اپراتور": name,
                    "سطح": "زیرعملیات", "زیرعملیات": r["زیرعملیات"],
                    "محصول / خانواده": r["محصول / خانواده"],
                    "خطوط / ایستگاه‌ها": r["خطوط / ایستگاه‌ها"],
                    "تولید سالم": r["تولید سالم"], "ضریب (وزنی)": r["ضریب (وزنی)"],
                    "جزئیات ضرایب (ضریب×تعداد)": r.get("جزئیات ضرایب (ضریب×تعداد)"),
                    "درصد تولید با ضریب واقعی": r.get("درصد تولید با ضریب واقعی"),
                    "تولید همسنگ": r["تولید همسنگ"], "تعداد خطا": r["تعداد خطا"],
                    "تعداد رخداد خطا": r["تعداد رخداد خطا"], "PPM": r["PPM"],
                    "گروه جدول PPM": r["گروه جدول PPM"],
                    "امتیاز PPM (از ۵۰)": r["امتیاز PPM (از ۵۰)"],
                    "درصد امتیاز PPM": r["درصد امتیاز PPM"],
                    "امتیاز الزامات کیفی (مفروض)": r["امتیاز الزامات کیفی (مفروض)"],
                    "نمره نهایی (از ۱۰۰)": r["نمره نهایی"],
                    "رتبه در ماه": np.nan,
                    "ملاحظات": r["ملاحظات"] if str(r.get("خطای هم‌نام", "")).strip() == ""
                    else (str(r["ملاحظات"]) + " | " + str(r["خطای هم‌نام"])).strip(" |"),
                })
            # ردیف جمع ماهانه
            counter += 1
            tot = blank_row(mo, code, name, "جمع ماهانه اپراتور",
                            f"جمع {mo}", ms["ملاحظات"])
            tot.update({
                "تولید سالم": ms["تولید سالم"], "تولید همسنگ": ms["تولید همسنگ"],
                "تعداد خطا": ms["تعداد خطا"], "تعداد رخداد خطا": ms["تعداد رخداد خطا"],
                "PPM": ms["PPM کل"],
                "گروه جدول PPM": ms["گروه جدول PPM (غالب)"],
                "امتیاز PPM (از ۵۰)": ms["امتیاز PPM (میانگین وزنی زیرعملیات‌ها)"],
                "درصد امتیاز PPM": ms["درصد امتیاز PPM (میانگین وزنی)"],
                "امتیاز الزامات کیفی (مفروض)": ms["امتیاز الزامات کیفی (مفروض)"],
                "نمره نهایی (از ۱۰۰)": ms["نمره نهایی (با فرض امتیاز کامل الزامات)"],
                "رتبه در ماه": ranks.get((mo, code_str_v, name)),
                "زیرعملیات‌ها": None,
            })
            rows.append(tot)

        # ردیف جمع کل دوره اپراتور
        counter += 1
        allm = det[(det["نام اپراتور"] == name) &
                   (det["کد پرسنلی"].astype(str) == str(code_str_v))]
        ham = allm["تولید همسنگ"].sum()
        err = allm["تعداد خطا"].sum()
        nz = allm[allm["درصد امتیاز PPM"].notna()]
        wham = nz["تولید همسنگ"].sum()
        pct_raw = float((nz["درصد امتیاز PPM"] * nz["تولید همسنگ"]).sum() / wham) if wham > 0 else np.nan
        pct = snap5(pct_raw / 100 * 50) / 50 * 100 if pct_raw == pct_raw else np.nan
        vn = allm[allm["نمره نهایی"].notna()]
        wham2 = vn["تولید همسنگ"].sum()
        fin = float((vn["نمره نهایی"] * vn["تولید همسنگ"]).sum() / wham2) if wham2 > 0 else np.nan
        warn = ""
        if not str(code_str_v).strip():
            warn = "کد پرسنلی این نفر در فایل کارایی ثبت نشده است"
        elif name in dup_names:
            codes = sorted(set(summary.loc[summary["نام اپراتور"] == name, "کد پرسنلی"]
                               .astype(str))) 
            warn = ("هشدار: این نام با چند کد پرسنلی ثبت شده ("
                    + "، ".join(c for c in codes if c) + ")؛ "
                    "خطاهای فایل کیفیت فقط با نام ثبت شده‌اند و ممکن است "
                    "between این دو نفر جابه‌جا شده باشد".replace("between", "بین"))
        tot_all = blank_row("کل دوره", code, name,
                            "جمع کل دوره اپراتور", "جمع کل دوره", warn)
        tot_all.update({
            "تولید سالم": allm["تولید سالم"].sum(), "تولید همسنگ": ham,
            "تعداد خطا": err, "تعداد رخداد خطا": allm["تعداد رخداد خطا"].sum(),
            "PPM": round(err / ham * 1_000_000, 1) if ham > 0 else np.nan,
            "گروه جدول PPM": " | ".join(sorted(set(allm["گروه جدول PPM"].dropna()))),
            "امتیاز PPM (از ۵۰)": snap5(pct / 100 * 50) if pct == pct else np.nan,
            "درصد امتیاز PPM": round(pct, 1) if pct == pct else np.nan,
            "نمره نهایی (از ۱۰۰)": snap5(fin),
        })
        rows.append(tot_all)

    out = pd.DataFrame(rows)[cols]
    out["کد پرسنلی"] = [fmt_code(v) for v in out["کد پرسنلی"]]
    return out

def build_report(prod: pd.DataFrame, defects: pd.DataFrame, lookup: dict,
                 cfg: dict, progress=None) -> dict:
    bands = cfg["bands"]
    groups = cfg["groups"]

    # --- تولید تجمیعی در سطح (ماه، اپراتور، زیرعملیات یونیک شده) -------------
    prod_agg = (prod.groupby(["ماه", "کد پرسنلی", "نام پرسنل", "زیر عملیات یونیک شده"],
                            dropna=False)
                .agg(تولید_سالم=("مقدار سالم", "sum"),
                     تولید_همسنگ=("تولید همسنگ", "sum"),
                     تعداد_ردیف=("مقدار سالم", "size"),
                     خطوط=("مرکز کاری", lambda s: " | ".join(sorted(set(s.dropna()))[:4])),
                     خانواده_غالب=("خانواده محصول",
                                   lambda s: s.value_counts().idxmax() if len(s) else ""),
                     محصولات=("نام محصول",
                              lambda s: " | ".join(list(dict.fromkeys(s.dropna()))[:5])))
                .reset_index())

    # --- خطاها در همان سطح --------------------------------------------------
    def_agg = (defects.groupby(["ماه", "اپراتور", "زیر عملیات"])
               .agg(تعداد_خطا=("تعداد خطا", "sum"), تعداد_رخداد=("تعداد خطا", "size"))
               .reset_index()
               .rename(columns={"اپراتور": "نام پرسنل", "زیر عملیات": "زیر عملیات یونیک شده"}))

    detail = prod_agg.merge(def_agg, on=["ماه", "نام پرسنل", "زیر عملیات یونیک شده"], how="outer")
    detail["تولید_سالم"] = detail["تولید_سالم"].fillna(0)
    detail["تولید_همسنگ"] = detail["تولید_همسنگ"].fillna(0)
    detail["تعداد_خطا"] = detail["تعداد_خطا"].fillna(0)
    detail["تعداد_رخداد"] = detail["تعداد_رخداد"].fillna(0)
    detail = detail.rename(columns={"تولید_همسنگ": "تولید همسنگ",
                                    "تولید_سالم": "تولید سالم",
                                    "تعداد_خطا": "تعداد خطا",
                                    "تعداد_رخداد": "تعداد رخداد خطا"})
    # کد پرسنلیِ ردیف‌هایی که فقط خطا دارند (تولیدی در آن ماه ندارند) از
    # کدِ همان نفر در ماه‌های دیگر پر می‌شود تا دو ردیف جدا ساخته نشود
    code_by_name = (prod[prod["کد پرسنلی"].astype(str).str.strip() != ""]
                    .groupby("نام پرسنل")["کد پرسنلی"]
                    .agg(lambda v: v.value_counts().idxmax()))
    detail["کد پرسنلی"] = (detail["کد پرسنلی"]
                           .fillna(detail["نام پرسنل"].map(code_by_name))
                           .fillna(""))
    detail["کد پرسنلی"] = [str(int(float(c))) if str(c).replace(".", "").isdigit() and str(c).strip()
                           else "" for c in detail["کد پرسنلی"]]

    # هم‌نام‌ها: خطا فقط یک‌بار حساب می‌شود (به کدِ با تولید بیشتر همان ماه)
    detail["خطای هم‌نام"] = ""
    dup_key = ["ماه", "نام پرسنل", "زیر عملیات یونیک شده"]
    for _, idx in detail[detail.duplicated(subset=dup_key, keep=False)].groupby(dup_key).groups.items():
        g = detail.loc[list(idx)]
        if g["تعداد خطا"].sum() <= 0:
            continue
        keep = g["تولید همسنگ"].idxmax() if g["تولید همسنگ"].max() > 0 else g.index[0]
        for i in g.index:
            if i != keep:
                detail.loc[i, "تعداد خطا"] = 0
                detail.loc[i, "تعداد رخداد خطا"] = 0
        detail.loc[keep, "خطای هم‌نام"] = "بله (نام تکراری؛ خطا فقط یک‌بار لحاظ شده)"
    # خانواده محصول برای انتخاب جدول PPM
    fam_month = (prod.groupby(["ماه", "نام پرسنل", "زیر عملیات یونیک شده"], dropna=False)["خانواده محصول"]
                 .agg(lambda s: s.value_counts().idxmax() if len(s) else "نامشخص")
                 .reset_index().rename(columns={"خانواده محصول": "خانواده محصول"}))
    detail = detail.merge(fam_month, on=["ماه", "نام پرسنل", "زیر عملیات یونیک شده"], how="left")
    detail["خانواده محصول"] = detail["خانواده محصول"].fillna(detail["خانواده_غالب"]).fillna("نامشخص")

    # ریزِ ضرایبِ به‌کاررفته در هر ردیف (چرا ضریب میانگین اعشاری می‌شود)
    keys = ["ماه", "کد پرسنلی", "نام پرسنل", "زیر عملیات یونیک شده"]

    def coef_break(d):
        b = d.groupby("ضریب")["مقدار سالم"].sum().sort_values(ascending=False)
        return " | ".join(
            f"{int(k) if float(k).is_integer() else round(k, 2)}×{v:,.0f}"
            for k, v in b.items())

    def coef_cover(d):
        tot = d["مقدار سالم"].sum()
        return round(float(d.loc[d["ضریب از فایل"], "مقدار سالم"].sum()) / tot * 100, 1) \
            if tot > 0 else np.nan

    extra = (prod.groupby(keys)
             .apply(lambda d: pd.Series({"جزئیات ضرایب (ضریب×تعداد)": coef_break(d),
                                         "درصد تولید با ضریب واقعی": coef_cover(d)}),
                    include_groups=False)
             .reset_index())
    # کلید باید شامل کد پرسنلی باشد وگرنه دو نفرِ هم‌نام با هم ادغام می‌شوند
    detail = detail.merge(extra, on=keys, how="left")

    detail = score_table(detail, lookup, bands, groups)

    # --- خلاصه ماهانه هر اپراتور -------------------------------------------
    rows = []
    _grp_keys = ["ماه", "کد پرسنلی", "نام پرسنل"]
    _ops_total = detail.groupby(_grp_keys, dropna=False).ngroups
    _i = 0
    for (mo, code_v, op), g in detail.groupby(_grp_keys,
                                              dropna=False):  # نام‌های تکراری جدا می‌مانند
        _i += 1
        if progress is not None and _i % 25 == 0:
            progress(f"امتیازدهی اپراتورها: {_i:,} از {_ops_total:,}",
                     40 + int(50 * _i / max(_ops_total, 1)))
        tot_salim = g["تولید سالم"].sum()
        tot_ham = g["تولید همسنگ"].sum()
        tot_err = g["تعداد خطا"].sum()
        if tot_ham > 0:
            ppm_total = tot_err / tot_ham * 1_000_000
        else:
            ppm_total = np.nan if tot_err > 0 else 0.0
        # گروه غالب = بیشترین تولید همسنگ
        if tot_ham > 0:
            dom = g.loc[g["تولید همسنگ"].idxmax()]
            grp = dom["گروه جدول PPM"]
            fam = dom["خانواده محصول"]
            sub = bands[bands["گروه"] == grp]
            share_dom = float(pd.to_numeric(
                groups.set_index("گروه").loc[grp, "سهم امتیاز PPM"], errors="coerce")) \
                if grp in set(groups["گروه"]) else 0.0
            if share_dom == 0:
                ppm_score_total = None
            elif ppm_total <= 0:
                ppm_score_total = share_dom
            else:
                ppm_score_total = C.ppm_score(round(ppm_total, 1), sub) if sub is not None else None
        else:
            grp, fam, ppm_score_total = None, "", None
        # میانگین وزنیِ «درصد امتیاز PPM» زیرعملیات‌ها (مبنای نمره نهایی)
        valid = g[g["درصد امتیاز PPM"].notna()]
        wvalid = valid["تولید همسنگ"].sum()
        wavg_pct = float((valid["درصد امتیاز PPM"] * valid["تولید همسنگ"]).sum() / wvalid) \
            if wvalid > 0 else np.nan
        # امتیاز میانگین وزنی (از ۵۰) — گرد شده به نزدیک‌ترین مضرب ۵
        wavg = snap5(wavg_pct / 100 * 50) if wavg_pct == wavg_pct else np.nan
        # نمره نهایی میانگین وزنی
        vn = g[g["نمره نهایی"].notna()]
        wn = vn["تولید همسنگ"].sum()
        final_score = float((vn["نمره نهایی"] * vn["تولید همسنگ"]).sum() / wn) if wn > 0 else np.nan
        # سهمی از تولید که در ایستگاه‌های فقط-الزامات بوده و محاسبه نشده
        lost_ham = float(g[g["درصد امتیاز PPM"].isna()]["تولید همسنگ"].sum())
        share_ppm = float(pd.to_numeric(groups.set_index("گروه").loc[grp, "سهم امتیاز PPM"],
                                        errors="coerce")) if grp in set(groups["گروه"]) else np.nan
        if tot_ham == 0 and tot_err > 0:
            note = "خطا ثبت شده اما تولیدی برای این اپراتور در این ماه یافت نشد"
        elif tot_ham == 0:
            note = "تولیدی ثبت نشده"
        elif not share_ppm:  # ایستگاه‌هایی که فقط امتیاز الزامات کیفی دارند
            note = "این ایستگاه فقط امتیاز الزامات کیفی دارد و داده آن در فایل‌ها نیست"
        elif not grp:
            note = "گروه جدول PPM مشخص نشده"
        elif lost_ham > 0:
            note = (f"{lost_ham:,.0f} واحد از تولید همسنگ در ایستگاه‌های «فقط الزامات کیفی» "
                    f"بوده و در نمره نیامده است")
        else:
            note = ""
        share_req = float(pd.to_numeric(
            groups.set_index("گروه").loc[grp, "سهم امتیاز الزامات کیفی"], errors="coerce")) \
            if grp in set(groups["گروه"]) else np.nan
        base_ppm = (pd.to_numeric(groups.set_index("گروه").loc[grp, "میانگین PPM مبنا"],
                                  errors="coerce")
                    if (grp in set(groups["گروه"])
                        and "میانگین PPM مبنا" in groups.columns) else np.nan)
        rows.append({
            "ماه": mo,
            "نام اپراتور": op,
            "کد پرسنلی": code_v if pd.notna(code_v) else "",
            "تعداد زیرعملیات": int(g["زیر عملیات یونیک شده"].nunique()),
            "زیرعملیات‌ها": " | ".join(sorted(set(g["زیر عملیات یونیک شده"].dropna()))),
            "خطوط/ایستگاه‌ها": " | ".join(
                dict.fromkeys([y.strip() for x in g["خطوط"].dropna()
                               for y in str(x).split("|") if y.strip()]))[:250],
            "تولید سالم": tot_salim,
            "تولید همسنگ": tot_ham,
            "تعداد خطا": tot_err,
            "PPM کل": round(ppm_total, 1) if ppm_total == ppm_total else np.nan,
            "تعداد رخداد خطا": int(g["تعداد رخداد خطا"].sum()),
            "حجم تولید کافی (≥۵۰۰ همسنگ)": "بله" if tot_ham >= 500 else "خیر",
            "گروه جدول PPM (غالب)": grp,
            "خانواده محصول (غالب)": fam,
            "سهم امتیاز PPM": share_ppm,
            "میانگین PPM خط (مبنا)": base_ppm,
            # --- نمره مبنا: میانگین وزنی امتیاز زیرعملیات‌ها (طبق درخواست شما) ---
            "امتیاز PPM (میانگین وزنی زیرعملیات‌ها)": wavg,
            "درصد امتیاز PPM (میانگین وزنی)":
                round(wavg / share_ppm * 100, 1)
                if (wavg == wavg and share_ppm and share_ppm > 0) else np.nan,
            "نمره نهایی (با فرض امتیاز کامل الزامات)": snap5(final_score),
            # --- نمره کمکی: بر اساس PPM تجمیعی کل ماه ---
            "امتیاز PPM (از PPM تجمیعی)": ppm_score_total,
            "درصد امتیاز PPM (تجمیعی)":
                round(ppm_score_total / share_ppm * 100, 1)
                if (ppm_score_total is not None and share_ppm and share_ppm > 0) else np.nan,
            "سهم امتیاز الزامات کیفی": share_req,
            "امتیاز الزامات کیفی (مفروض)": share_req if share_req else np.nan,
            "ملاحظات": note,
        })
    summary = pd.DataFrame(rows).sort_values(["ماه", "نام اپراتور"])
    return {"detail": detail, "summary": summary}


# ---------------------------------------------------------------------------
# مرحله ۵: خروجی اکسل
# ---------------------------------------------------------------------------
def autosize(ws, df, max_width=60):
    from openpyxl.utils import get_column_letter
    for i, col in enumerate(df.columns, start=1):
        try:
            values = df[col].astype(str).head(300)
            width = max([len(str(col))] + [len(v) for v in values]) + 2
        except Exception:
            width = 18
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), max_width)


GUIDE_ROWS = [
    ("فرمول محاسبه", "PPM = (تعداد خطای منتسب به اپراتور ÷ تولید همسنگ) × ۱,۰۰۰,۰۰۰"),
    ("تولید همسنگ", "جمع(تعداد تولید سالم هر ردیف × ضریب ایستگاه/زیرعملیات از فایل ضریب)"),
    ("تعیین ضریب", "۱) اصلاح دستی شما در فایل نگاشت  ۲) تطبیق (محصول، زیرعملیات) در فایل ضریب  "
                 " ۳) تطبیق (خانواده محصول، زیرعملیات)  ۴) در غیر این صورت ضریب ۱"),
    ("تعداد خطا", "فقط ستون «تعداد عیب مربوطه» از فایل اطلاعات جامع کیفیت؛ اگر خالی باشد صفر لحاظ می‌شود"),
    ("خطای بازرس", "اگر در یک ردیف هم «اپراتور مسبب ایراد» نام داشته باشد و هم «بازرس مسبب ایراد»، "
                 "آن خطا یک‌بار برای اپراتور (با زیرعملیاتِ برآمده از محصول/نوع عیب) و یک‌بار هم "
                 "برای بازرس ثبت می‌شود. زیرعملیاتِ خطای بازرس فقط از فایل «اسامی بازرس» "
                 "(خط/فرآیند همان بازرس) می‌آید و فایل بازرس در انتسابِ خطای اپراتور اصلاً "
                 "استفاده نمی‌شود. حتی اگر نام بازرس و اپراتور یکسان باشد، خطا دو بار "
                 "حساب می‌شود (یک‌بار در نقش اپراتور، یک‌بار در نقش بازرس)"),
    ("قاعده خانواده‌محور", "«پاشش قلع» در خانواده CLUSTER به «قطعه گذاری و لحیم کاری دستی» "
                     "و در خانواده NODE به «وان قلع» نسبت داده می‌شود "
                     "(ستون «الگوی خانواده» در جدول قواعد)"),
    ("تشخیص خطِ عیب", "از فایل اسامی بازرس: اگر نامی در ستون «بازرس مسبب ایراد» باشد، خط و فرآیند همان بازرس؛ "
                   "وگرنه اگر خود اپراتورِ مسبب در فایل اسامی بازرس باشد، خط و فرآیند خودش. "
                   "ستون «تطابق با خط بازرس» نشان می‌دهد انتساب خطا با این خط هم‌خوان است یا نه"),
    ("امتیاز PPM", "از جدول PPM با توجه به گروه ایستگاه (۵۰ امتیاز سهم PPM)"),
    ("امتیاز الزامات کیفی", "داده‌ای در فایل‌ها نیست؛ در ستون‌های «مفروض» امتیاز کامل در نظر گرفته شده"),
    ("نمره نهایی", "میانگین وزنی امتیاز PPM زیرعملیات‌ها + امتیاز الزامات کیفی "
                  "(تا زمان ثبت داده الزامات، کامل فرض شده)؛ وزن هر زیرعملیات = تولید همسنگ آن"),
    ("امتیاز PPM (از PPM تجمیعی)", "فقط برای مقایسه: امتیاز حاصل از PPM کل ماه با جدول ایستگاه غالب"),
    ("درصد امتیاز PPM", "امتیاز PPM ÷ سهم امتیاز PPM × ۱۰۰ (برای مقایسه ایستگاه‌های مختلف)"),
    ("انتساب خطا", "هر خطا با توجه به محصول و نوع خطا/فرآیند OPC به یک زیرعملیات نسبت داده می‌شود؛ "
                   "ستون «روش انتساب» در برگه ریز خطاها علت هر انتخاب را نشان می‌دهد"),
    ("نکته ۱", "فقط خطاهایی با عامل مسبب «اپراتور» و دارای نام اپراتور محاسبه شده‌اند"),
    ("قاعده نام", "هر ردیفی که در ستون «اپراتور مسبب ایراد» نام داشته باشد، به نام همان نفر حساب "
                "می‌شود — حتی اگر عامل مسبب آن «تجهیزات»، «روش» یا «مواد اولیه» باشد. "
                "همین‌طور هر ردیفی که در ستون «بازرس مسبب ایراد» نام داشته باشد به نام آن بازرس. "
                "ستون «عامل مسبب» در برگه «ریز خطاها» برای شفافیت آمده است"),
    ("نکته ۲", "برگه «خطاهای بدون نام اپراتور» فقط ردیف‌هایی را می‌آورد که عامل مسبب‌شان "
               "«اپراتور» است ولی نه نام اپراتور دارند و نه نام بازرس. ردیف‌هایی که نام بازرس "
               "دارند (به نام بازرس ثبت شده) و ردیف‌های تجهیزات/روش/فرآیند/مواد اولیه "
               "در این برگه نمی‌آیند"),
    ("ثبت تکراری", "ردیف‌هایی از فایل کیفیت که همه ستون‌هایشان عیناً با ردیف دیگری یکسان است، "
                 "ثبت تکراری (باگ) در نظر گرفته شده و از محاسبات حذف شده‌اند؛ "
                 "فهرست آن‌ها در برگه «تکراری‌های فایل کیفیت» است"),
    ("نکته ۳", "ضریب فقط برای محصول/زیرعملیات‌هایی اعمال شده که در فایل ضریب پیدا شده باشند؛ "
               "بقیه ضریب ۱ گرفته‌اند (برگه بازبینی نگاشت ضریب)"),
    ("نکته ۴", "کدهای کالای بدون گروه‌بندی در برگه «کدهای بدون گروه‌بندی» آمده است"),
]


def build_ppm_sheet(detail: pd.DataFrame, defects: pd.DataFrame,
                    unnamed: "pd.DataFrame | None") -> pd.DataFrame:
    """جدول «میانگین PPM زیرعملیات»: یک ردیف برای هر زیرعملیات در هر ماه
    + ردیف «کل دوره» برای هر زیرعملیات — فقط از داده‌ها (بدون مبنا/امتیاز).
    """
    # --- میانگین PPM به تفکیک زیرعملیات (فقط از داده‌ها؛ بدون گروه/مبنا/امتیاز) ---
    # یک ردیف برای هر زیرعملیات یونیک‌شده در هر ماه + ردیف «کل دوره» برای هر زیرعملیات
    agg = (detail.groupby(["ماه", "زیر عملیات یونیک شده"])
           .agg(تعداد_اپراتور=("نام پرسنل", "nunique"),
                تولید_سالم=("تولید سالم", "sum"),
                تولید_همسنگ=("تولید همسنگ", "sum"),
                تعداد_خطا=("تعداد خطا", "sum"))
           .reset_index())
    agg["PPM میانگین"] = np.where(agg["تولید_همسنگ"] > 0,
                                  (agg["تعداد_خطا"] / agg["تولید_همسنگ"] * 1_000_000).round(1),
                                  np.nan)

    # --- تفکیک ایرادهای نام‌دار: عامل اپراتور در برابر نام‌دار با عامل دیگر ---
    _op_col = "عامل مسبب"
    if _op_col in defects.columns:
        _c = defects.copy()
        _c["_بخش"] = np.where(_c[_op_col].astype(str).str.strip() == "اپراتور",
                             "op", "other")
        _cm = (_c.groupby(["ماه", "زیر عملیات", "_بخش"])["تعداد خطا"].sum()
               .unstack("_بخش", fill_value=0.0).reset_index()
               .rename(columns={"زیر عملیات": "زیر عملیات یونیک شده"}))
        for _k in ("op", "other"):
            if _k not in _cm.columns:
                _cm[_k] = 0.0
        agg = agg.merge(_cm[["ماه", "زیر عملیات یونیک شده", "op", "other"]],
                        on=["ماه", "زیر عملیات یونیک شده"], how="left")
        agg["op"] = agg["op"].fillna(0.0)
        agg["other"] = agg["other"].fillna(0.0)
        agg = agg.rename(columns={"op": "تعداد خطا (عامل اپراتور)",
                                  "other": "تعداد خطا (نام‌دار، عامل دیگر)"})
    agg = agg.rename(columns={"تعداد_خطا": "تعداد خطا (کل نام‌دار)"})

    # --- خطاهای بدون نام (عامل=اپراتور، بدون اسم) به تفکیک زیرعملیات ---
    if unnamed is not None and "زیر عملیات یونیک شده" in unnamed.columns:
        _uu = unnamed[unnamed["زیر عملیات یونیک شده"].notna()
                      & (unnamed["زیر عملیات یونیک شده"].astype(str).str.strip() != "")]
        if len(_uu):
            _um = (_uu.groupby(["ماه", "زیر عملیات یونیک شده"])["تعداد خطا"].sum()
                   .reset_index())
            _known = set(zip(agg["ماه"], agg["زیر عملیات یونیک شده"]))
            _extra = _um[[(m, z) not in _known for m, z in
                          zip(_um["ماه"], _um["زیر عملیات یونیک شده"])]]
            agg = agg.merge(_um, on=["ماه", "زیر عملیات یونیک شده"], how="left")
            agg["تعداد خطا"] = agg["تعداد خطا"].fillna(0.0)
            agg = agg.rename(columns={"تعداد خطا": "تعداد خطا (بدون اسم)"})
            if len(_extra):
                _blank = _extra[["ماه", "زیر عملیات یونیک شده"]].copy()
                for _c in agg.columns:
                    if _c not in ("ماه", "زیر عملیات یونیک شده", "تعداد خطا (بدون اسم)"):
                        _blank[_c] = np.nan
                _blank["تعداد خطا (بدون اسم)"] = _extra["تعداد خطا"].values
                agg = pd.concat([agg, _blank], ignore_index=True)
        else:
            agg["تعداد خطا (بدون اسم)"] = 0.0
    else:
        agg["تعداد خطا (بدون اسم)"] = 0.0

    # --- کل دوره: میانگین PPM هر زیرعملیات در مجموعِ ماه‌ها ---
    # PPM دوره = مجموع خطاهای نام‌دارِ آن زیرعملیات ÷ مجموع تولید همسنگِ همان زیرعملیات
    tot = (detail.groupby(["زیر عملیات یونیک شده"])
           .agg(تعداد_ماه=("ماه", "nunique"),
                تعداد_اپراتور=("نام پرسنل", "nunique"),
                تولید_سالم=("تولید سالم", "sum"),
                تولید_همسنگ=("تولید همسنگ", "sum"),
                تعداد_خطا=("تعداد خطا", "sum")).reset_index())
    tot["PPM میانگین"] = np.where(tot["تولید_همسنگ"] > 0,
                                  (tot["تعداد_خطا"] / tot["تولید_همسنگ"] * 1_000_000).round(1),
                                  np.nan)
    if "عامل مسبب" in defects.columns:
        _ct = (_c.groupby(["زیر عملیات", "_بخش"])["تعداد خطا"].sum()
               .unstack("_بخش", fill_value=0.0).reset_index()
               .rename(columns={"زیر عملیات": "زیر عملیات یونیک شده"}))
        for _k in ("op", "other"):
            if _k not in _ct.columns:
                _ct[_k] = 0.0
        tot = tot.merge(_ct[["زیر عملیات یونیک شده", "op", "other"]],
                        on="زیر عملیات یونیک شده", how="left")
        tot["op"] = tot["op"].fillna(0.0)
        tot["other"] = tot["other"].fillna(0.0)
        tot = tot.rename(columns={"op": "تعداد خطا (عامل اپراتور)",
                                  "other": "تعداد خطا (نام‌دار، عامل دیگر)"})
    tot = tot.rename(columns={"تعداد_خطا": "تعداد خطا (کل نام‌دار)"})
    if unnamed is not None and "زیر عملیات یونیک شده" in unnamed.columns:
        _ut = (_uu.groupby(["زیر عملیات یونیک شده"])["تعداد خطا"].sum()
               .reset_index()) if len(_uu) else None
        if _ut is not None:
            _known_t = set(tot["زیر عملیات یونیک شده"])
            _extra_t = _ut[~_ut["زیر عملیات یونیک شده"].isin(_known_t)]
            tot = tot.merge(_ut, on="زیر عملیات یونیک شده", how="left")
            tot["تعداد خطا"] = tot["تعداد خطا"].fillna(0.0)
            tot = tot.rename(columns={"تعداد خطا": "تعداد خطا (بدون اسم)"})
            if len(_extra_t):
                _blank = _extra_t[["زیر عملیات یونیک شده"]].copy()
                for _c in tot.columns:
                    if _c not in ("زیر عملیات یونیک شده", "تعداد خطا (بدون اسم)"):
                        _blank[_c] = np.nan
                _blank["تعداد خطا (بدون اسم)"] = _extra_t["تعداد خطا"].values
                tot = pd.concat([tot, _blank], ignore_index=True)
        else:
            tot["تعداد خطا (بدون اسم)"] = 0.0
    else:
        tot["تعداد خطا (بدون اسم)"] = 0.0
    # PPM با احتساب خطاهای بدون اسم (کل نام‌دار + بدون اسم)
    _tot_all = (pd.to_numeric(tot.get("تعداد خطا (کل نام‌دار)"), errors="coerce").fillna(0)
                + pd.to_numeric(tot.get("تعداد خطا (بدون اسم)"), errors="coerce").fillna(0))
    tot["PPM میانگین (با خطاهای بدون اسم)"] = np.where(
        tot["تولید_همسنگ"] > 0, (_tot_all / tot["تولید_همسنگ"] * 1_000_000).round(1), np.nan)
    # (بدون مقایسه با میانگینِ اعلامی و بدون امتیازدهی — فقط اعداد واقعی داده‌ها)
    _agg_all = (pd.to_numeric(agg.get("تعداد خطا (کل نام‌دار)"), errors="coerce").fillna(0)
                + pd.to_numeric(agg.get("تعداد خطا (بدون اسم)"), errors="coerce").fillna(0))
    agg["PPM میانگین (با خطاهای بدون اسم)"] = np.where(
        agg["تولید_همسنگ"] > 0, (_agg_all / agg["تولید_همسنگ"] * 1_000_000).round(1), np.nan)
    tot.insert(0, "ماه", "کل دوره")
    agg["تعداد_ماه"] = np.nan

    # ترتیب تمیز ستون‌ها
    _col_order = ["ماه", "زیر عملیات یونیک شده", "تعداد_ماه", "تعداد_اپراتور",
                  "تولید_سالم", "تولید_همسنگ", "تعداد خطا (کل نام‌دار)",
                  "تعداد خطا (عامل اپراتور)", "تعداد خطا (نام‌دار، عامل دیگر)",
                  "تعداد خطا (بدون اسم)", "PPM میانگین",
                  "PPM میانگین (با خطاهای بدون اسم)"]
    tot = tot[[c for c in _col_order if c in tot.columns]]
    agg = agg[[c for c in _col_order if c in agg.columns]]
    agg = pd.concat([tot, agg], ignore_index=True)
    agg = agg.sort_values(["ماه", "زیر عملیات یونیک شده"],
                          key=lambda c: c.map(
                              lambda v: 0 if v == "کل دوره" else 1) if c.name == "ماه" else c)

    return agg


def write_output(report: dict, defects: pd.DataFrame, unnamed: pd.DataFrame,
                 prod: pd.DataFrame, cfg: dict, months: list, path: Path,
                 dup_report: "pd.DataFrame | None" = None,
                 progress=_print_progress) -> None:
    detail = report["detail"]
    summary = report["summary"]

    def style_sheet(ws, df, highlight_col=None, pct_col=None, bold_rows_of=None):
        from openpyxl.formatting.rule import CellIsRule
        from openpyxl.styles import Alignment, Font, PatternFill
        header_fill = PatternFill("solid", fgColor="DDEBF7")
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        if highlight_col and highlight_col in list(df.columns):
            from openpyxl.utils import get_column_letter
            idx = list(df.columns).index(highlight_col) + 1
            col = get_column_letter(idx)
            rng = f"{col}2:{col}{ws.max_row}"
            ws.conditional_formatting.add(
                rng, CellIsRule(operator="lessThan", formula=["60"],
                                fill=PatternFill("solid", fgColor="FFC7CE"),
                                font=Font(color="9C0006")))
            ws.conditional_formatting.add(
                rng, CellIsRule(operator="between", formula=["60", "89.99"],
                                fill=PatternFill("solid", fgColor="FFEB9C"),
                                font=Font(color="9C6500")))
        # پررنگ کردن ردیف‌های جمع
        if bold_rows_of and bold_rows_of in list(df.columns):
            bold_fill = PatternFill("solid", fgColor="EAF1DD")
            bold_font = Font(bold=True)
            j = list(df.columns).index(bold_rows_of) + 1
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
                v = row[j - 1].value
                if isinstance(v, str) and ("جمع" in v):
                    for cell in row:
                        cell.font = bold_font
                        cell.fill = bold_fill
        # قالب عددی هزارگان
        for i, c in enumerate(df.columns, start=1):
            from openpyxl.utils import get_column_letter
            if pd.api.types.is_numeric_dtype(df[c]):
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    for cell in row:
                        if c in ("کد پرسنلی", "ردیف", "رتبه در ماه", "تعداد زیرعملیات"):
                            cell.number_format = "0"
                        elif c.startswith(("PPM", "درصد", "میانگین وزنی", "ضریب")):
                            cell.number_format = "#,##0.0"
                        else:
                            cell.number_format = "#,##0"

    progress(f"در حال نوشتن فایل اکسل ({path.name}) — ۱۷ برگه", 0)
    _sheet_no = [0]

    def _sheet_done(name: str) -> None:
        """گزارش پیشرفت برگه‌به‌برگه تا معلوم باشد برنامه زنده است."""
        _sheet_no[0] += 1
        progress(f"برگه {_sheet_no[0]}/۱۷: {name}", int(_sheet_no[0] / 17 * 100))

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        # --- برگه جامع (اصلی و اول) ---
        master = build_master(summary, detail)
        _sheet_done("نمره کیفی جامع")
        master.to_excel(writer, sheet_name="نمره کیفی جامع", index=False)
        autosize(writer.sheets["نمره کیفی جامع"], master, max_width=45)
        style_sheet(writer.sheets["نمره کیفی جامع"], master,
                    highlight_col="درصد امتیاز PPM", bold_rows_of="سطح")

        # --- خلاصه یک‌خطی هر اپراتور در هر ماه ---
        _sheet_done("خلاصه کل دوره")
        summary.to_excel(writer, sheet_name="خلاصه کل دوره", index=False)
        autosize(writer.sheets["خلاصه کل دوره"], summary)
        style_sheet(writer.sheets["خلاصه کل دوره"], summary,
                    highlight_col="درصد امتیاز PPM (میانگین وزنی)")

        # --- ریز خطاها ---
        dcols = ["ردیف", "ماه", "نقش در خطا", "عامل مسبب", "تاریخ سفارش", "اپراتور", "بازرس",
                 "اصلاح نام (alias)",
                 "خط (از فایل بازرس)",
                 "فرآیند (از فایل بازرس)", "منبع تشخیص خط", "نام محصول", "خانواده محصول",
                 "گروه محصول نهایی", "برنچ", "شرح عیب", "توضیحات تعمیرات", "فرآیند OPC",
                 "تعداد عیب",
                 "تعداد عیب مربوطه", "تعداد خطا", "ایستگاه", "زیر عملیات هدف",
                 "زیر عملیات", "روش انتساب", "انطباق مستقیم با قاعده",
                 "تطابق با خط بازرس", "کد قطعه", "نام قطعه", "قطعه SMD؟", "شماره سفارش تولید"]
        dcols = [c for c in dcols if c in defects.columns]
        _sheet_done("ریز خطاها")
        defects[dcols].to_excel(writer, sheet_name="ریز خطاها", index=False)
        autosize(writer.sheets["ریز خطاها"], defects[dcols])

        # --- ردیف‌های تکراریِ فایل کیفیت (ثبت تکراری) ---
        if dup_report is not None and len(dup_report):
            rep = dup_report.copy()
            rep["وضعیت"] = np.where(rep["تکراری_اضافی"], "حذف‌شده (ثبت تکراری)",
                                    "نگه‌داشته‌شده (اولین مورد)")
            cols = ["ردیف", "وضعیت", "تعداد_در_گروه", "ماه", "تاریخ سفارش", "شماره سفارش تولید",
                    "نام محصول", "کد محصول", "شرح عیب", "تعداد عیب", "تعداد عیب مربوطه",
                    "Mعامل مسبب 6", "اپراتور مسبب ایراد", "بازرس مسبب ایراد", "ایستگاه"]
            cols = [c for c in cols if c in rep.columns]
            rep = rep[cols].sort_values(["شماره سفارش تولید", "شرح عیب", "ردیف"]
                                        if "شماره سفارش تولید" in rep.columns else ["ردیف"])
            _sheet_done("تکراری‌های فایل کیفیت")
            rep.to_excel(writer, sheet_name="تکراری‌های فایل کیفیت", index=False)
            autosize(writer.sheets["تکراری‌های فایل کیفیت"], rep, max_width=40)
            style_sheet(writer.sheets["تکراری‌های فایل کیفیت"], rep)

        # --- خلاصه عیوب بازرسان (از ستون بازرس مسبب ایراد) ---
        if "نقش در خطا" in defects.columns:
            bz = defects[defects["نقش در خطا"] == "بازرس مسبب"]
            if len(bz):
                g = (bz.groupby(["ماه", "اپراتور", "خط (از فایل بازرس)", "فرآیند (از فایل بازرس)",
                                 "زیر عملیات"], dropna=False)
                     .agg(**{"تعداد رخداد": ("تعداد خطا", "size"),
                             "تعداد خطا": ("تعداد خطا", "sum")}).reset_index()
                     .rename(columns={"اپراتور": "نام بازرس", "زیر عملیات": "زیرعملیات منتسب‌شده"}))
                tot_b = (bz.groupby(["نام بازرس"] if "نام بازرس" in bz.columns else ["اپراتور"])
                         .agg(**{"تعداد رخداد": ("تعداد خطا", "size"),
                                 "تعداد خطا": ("تعداد خطا", "sum")}).reset_index())
                _sheet_done("عیوب بازرسان")
                g.to_excel(writer, sheet_name="عیوب بازرسان", index=False)
                autosize(writer.sheets["عیوب بازرسان"], g, max_width=38)
                style_sheet(writer.sheets["عیوب بازرسان"], g)

        # --- خطاهای اپراتوری بدون نام ---
        ucols = ["ردیف", "ماه", "تاریخ سفارش", "شرح عیب", "فرآیند OPC", "تعداد خطا",
                 "ایستگاه", "نام محصول", "کد محصول", "شماره سفارش تولید",
                 "زیر عملیات یونیک شده", "روش انتساب"]
        ucols = [c for c in ucols if c in unnamed.columns]
        _sheet_done("خطاهای بدون نام اپراتور")
        unnamed[ucols].to_excel(writer, sheet_name="خطاهای بدون نام اپراتور", index=False)
        autosize(writer.sheets["خطاهای بدون نام اپراتور"], unnamed[ucols])

        # --- خلاصه عیوب بر اساس خط (از فایل اسامی بازرس) ---
        if "خط (از فایل بازرس)" in defects.columns:
            # تفکیک نقش: خطای ثبت‌شده برای نفر بعنوان اپراتور یا بعنوان بازرس
            _role = (defects.assign(**{"خط": defects["خط (از فایل بازرس)"].replace("", "نامشخص")})
                     .groupby(["ماه", "خط", "فرآیند (از فایل بازرس)", "نقش در خطا"])["تعداد خطا"]
                     .sum().unstack("نقش در خطا", fill_value=0.0).reset_index())
            for _rc in ("اپراتور مسبب", "بازرس مسبب"):
                if _rc not in _role.columns:
                    _role[_rc] = 0.0
            lg = (defects.assign(**{"خط": defects["خط (از فایل بازرس)"].replace("", "نامشخص")})
                  .groupby(["ماه", "خط", "فرآیند (از فایل بازرس)"])
                  .agg(تعداد_رخداد=("تعداد خطا", "size"),
                       جمع_خطا=("تعداد خطا", "sum"),
                       تعداد_اپراتور=("اپراتور", "nunique"))
                  .reset_index())
            lg = lg.merge(_role[["ماه", "خط", "فرآیند (از فایل بازرس)",
                                 "اپراتور مسبب", "بازرس مسبب"]],
                          on=["ماه", "خط", "فرآیند (از فایل بازرس)"], how="left").fillna(0.0)
            lg = lg.rename(columns={"اپراتور مسبب": "جمع خطا (نقش اپراتور)",
                                    "بازرس مسبب": "جمع خطا (نقش بازرس)"})
            lg["جمع_خطا"] = lg["جمع_خطا"].astype(float)
            _role_t = (_role.groupby(["خط", "فرآیند (از فایل بازرس)"])[["اپراتور مسبب", "بازرس مسبب"]]
                       .sum().reset_index())
            tot_line = (defects.assign(**{"خط": defects["خط (از فایل بازرس)"].replace("", "نامشخص")})
                        .groupby(["خط", "فرآیند (از فایل بازرس)"])
                        .agg(تعداد_رخداد=("تعداد خطا", "size"),
                             جمع_خطا=("تعداد خطا", "sum")).reset_index())
            tot_line = tot_line.merge(_role_t, on=["خط", "فرآیند (از فایل بازرس)"], how="left").fillna(0.0)
            tot_line = tot_line.rename(columns={"اپراتور مسبب": "جمع خطا (نقش اپراتور)",
                                                "بازرس مسبب": "جمع خطا (نقش بازرس)"})
            tot_line.insert(0, "ماه", "کل دوره")
            tot_line["تعداد_اپراتور"] = np.nan
            lg = pd.concat([tot_line, lg], ignore_index=True)
            lg = lg.sort_values(["ماه", "جمع_خطا"], ascending=[True, False])
            _sheet_done("عیوب بر اساس خط")
            lg.to_excel(writer, sheet_name="عیوب بر اساس خط", index=False)
            autosize(writer.sheets["عیوب بر اساس خط"], lg)

        agg = build_ppm_sheet(detail, defects, unnamed)
        _sheet_done("میانگین PPM زیرعملیات")
        agg.to_excel(writer, sheet_name="میانگین PPM زیرعملیات", index=False)
        autosize(writer.sheets["میانگین PPM زیرعملیات"], agg)

        # --- فهرست زیرعملیات‌های فایل کارایی (برای تکمیل توسط کاربر) ---
        zmap = cfg["zir"].copy()
        pz = (prod.groupby(["زیر عملیات", "زیر عملیات یونیک شده"])
              .agg(تعداد_ردیف=("مقدار سالم", "size"),
                   جمع_تولید=("مقدار سالم", "sum"),
                   تعداد_نفر=("نام پرسنل", "nunique"),
                   مراکز_کاری=("مرکز کاری", lambda v: " | ".join(list(dict.fromkeys(v.dropna()))[:4])),
                   محصولات=("نام محصول", lambda v: " | ".join(list(dict.fromkeys(v.dropna()))[:4])))
              .reset_index().sort_values("جمع_تولید", ascending=False))
        pz = pz.merge(zmap[["زیر عملیات", "منبع"]], on="زیر عملیات", how="left")
        pz["زیر عملیات یونیک شده (اصلاحی - اختیاری)"] = ""
        pz = pz[["زیر عملیات", "زیر عملیات یونیک شده", "زیر عملیات یونیک شده (اصلاحی - اختیاری)",
                 "منبع", "تعداد_ردیف", "تعداد_نفر", "جمع_تولید", "مراکز_کاری", "محصولات"]]
        _sheet_done("فهرست زیرعملیات‌ها")
        pz.to_excel(writer, sheet_name="فهرست زیرعملیات‌ها", index=False)
        autosize(writer.sheets["فهرست زیرعملیات‌ها"], pz, max_width=45)
        style_sheet(writer.sheets["فهرست زیرعملیات‌ها"], pz)

        # --- بازبینی نگاشت ضریب ---
        zarib = cfg["zarib"].copy()
        zarib = zarib.sort_values("مقدار تولید", ascending=False)
        _sheet_done("بازبینی نگاشت ضریب")
        zarib.to_excel(writer, sheet_name="بازبینی نگاشت ضریب", index=False)
        autosize(writer.sheets["بازبینی نگاشت ضریب"], zarib)

        # --- بازبینی نگاشت زیرعملیات ---
        _sheet_done("بازبینی نگاشت زیرعملیات")
        cfg["zir"].to_excel(writer, sheet_name="بازبینی نگاشت زیرعملیات", index=False)
        autosize(writer.sheets["بازبینی نگاشت زیرعملیات"], cfg["zir"])

        # --- قواعد انتساب خطا و بازبینی عملکرد قواعد ---
        rule_review = (defects.groupby(["نام محصول", "فرآیند OPC", "شرح عیب",
                                        "زیر عملیات هدف", "زیر عملیات", "انطباق مستقیم با قاعده"])
                       .agg(تعداد_رخداد=("تعداد خطا", "size"),
                            جمع_خطا=("تعداد خطا", "sum"))
                       .reset_index().sort_values("جمع_خطا", ascending=False))
        _sheet_done("بازبینی انتساب خطا")
        rule_review.to_excel(writer, sheet_name="بازبینی انتساب خطا", index=False)
        autosize(writer.sheets["بازبینی انتساب خطا"], rule_review)

        _sheet_done("قواعد انتساب خطا")
        cfg["khata"].to_excel(writer, sheet_name="قواعد انتساب خطا", index=False)
        autosize(writer.sheets["قواعد انتساب خطا"], cfg["khata"])

        _sheet_done("نگاشت جدول PPM")
        cfg["ppm_map"].to_excel(writer, sheet_name="نگاشت جدول PPM", index=False)
        _sheet_done("گروه‌های جدول PPM")
        cfg["groups"].to_excel(writer, sheet_name="گروه‌های جدول PPM", index=False)
        _sheet_done("بازه‌های PPM")
        cfg["bands"].to_excel(writer, sheet_name="بازه‌های PPM", index=False)
        autosize(writer.sheets["بازه‌های PPM"], cfg["bands"])

        # --- کدهای کالای بدون گروه‌بندی ---
        _sheet_done("کدهای بدون گروه‌بندی")
        cfg["mahsul"].to_excel(writer, sheet_name="کدهای بدون گروه‌بندی", index=False)
        autosize(writer.sheets["کدهای بدون گروه‌بندی"], cfg["mahsul"])

        for ws in writer.book.worksheets:
            ws.sheet_view.rightToLeft = True
            ws.freeze_panes = "A2"

    progress("فایل اکسل ذخیره شد ✓", 100)



# ---------------------------------------------------------------------------
# فایل‌های قابل تکمیل برای کاربر (زیرعملیات و ضریب)
# ---------------------------------------------------------------------------
FILL_GUIDE_ZIR = [
    ("هدف", "تبدیل همه «زیر عملیات»های فایل کارایی پرسنل به «زیر عملیات یونیک شده»"),
    ("ستون‌های پرشده", "زیر عملیات | زیر عملیات یونیک شده (پیشنهاد فعلی) | منبع تشخیص | حجم تولید"),
    ("کاری که شما می‌کنید", "ستون «یونیک‌شده اصلاحی» را فقط جایی پر کنید که پیشنهاد فعلی اشتباه است؛ "
                        "اگر خالی بماند همان پیشنهاد فعلی استفاده می‌شود"),
    ("منابع تشخیص", "فایل زیرعملیات = از فایل «زیر عملیات یونیک شده» شما | "
                 "قاعده اکتشافی = حدس برنامه بر اساس نام (حتماً بازبینی شود)"),
    ("فهرست مجاز", "تکمیل کاری | قطعه گذاری و لحیم کاری دستی | قطعه گذاری و شارژ دستی | "
                "قطعه گذاری ماشینی | وان قلع | فرمینگ | کنترل چشمی | ICT | پروگرام | کنترل نهایی | شارژ دستی"),
]

FILL_GUIDE_ZARIB = [
    ("هدف", "تعیین ضریب (تعداد حالت‌های خرابی PFMEA) برای هر ترکیب محصول × زیرعملیات"),
    ("ستون‌های پرشده", "محصول (از گروه‌بندی) | زیر عملیات | زیرعملیات یونیک‌شده | حجم تولید | "
                    "نزدیک‌ترین فرآیند در فایل ضریب | ضریب پیشنهادی | اطمینان"),
    ("کاری که شما می‌کنید", "ستون «ضریب قطعی» را پر کنید (مثلاً ۲، ۴، ۶، ۱۰). "
                        "اگر محصول در فایل ضریب نیست، نام معادل آن را در ستون «محصول معادل در فایل ضریب» بنویسید"),
    ("نکته مهم", "حدود ۲۴٪ حجم تولید ضریب واقعی دارد (محصول یا خانواده در فایل ضریب پیدا شده)؛ "
               "بقیه ضریب ۱ گرفته‌اند. برای بقیه محصولات باید یا فایل ضریب را تکمیل کنید "
               "یا در همین فایل ضریب قطعی را وارد کنید"),
    ("ضریب صفر", "ضریب ۰ یعنی ایستگاه هیچ حالت خرابی اپراتوری ندارد (مثل مونتاژ عقربه‌ها)؛ "
                "در این صورت تولید همسنگ آن ایستگاه صفر می‌شود"),
]


def write_fill_templates(prod: pd.DataFrame, cfg: dict, out_dir: Path) -> None:
    """ساخت دو فایل اکسل که کاربر آن‌ها را تکمیل و برمی‌گرداند."""
    # ---------- ۱) زیرعملیات ----------
    zmap = cfg["zir"].copy()
    z = (prod.groupby(["زیر عملیات", "زیر عملیات یونیک شده"])
         .agg(تعداد_ردیف=("مقدار سالم", "size"),
              جمع_تولید=("مقدار سالم", "sum"),
              تعداد_نفر=("نام پرسنل", "nunique"),
              مراکز_کاری=("مرکز کاری", lambda v: " | ".join(list(dict.fromkeys(v.dropna()))[:4])),
              محصولات=("نام محصول", lambda v: " | ".join(list(dict.fromkeys(v.dropna()))[:4])))
         .reset_index().sort_values("جمع_تولید", ascending=False))
    z = z.merge(zmap[["زیر عملیات", "منبع"]], on="زیر عملیات", how="left")
    z = z.rename(columns={"زیر عملیات یونیک شده": "زیر عملیات یونیک شده (پیشنهاد فعلی)"})
    z["یونیک‌شده اصلاحی (فقط اگر اشتباه است پر کنید)"] = ""
    z["توضیح شما"] = ""
    z = z[["زیر عملیات", "زیر عملیات یونیک شده (پیشنهاد فعلی)",
           "یونیک‌شده اصلاحی (فقط اگر اشتباه است پر کنید)", "منبع",
           "تعداد_ردیف", "تعداد_نفر", "جمع_تولید", "مراکز_کاری", "محصولات", "توضیح شما"]]

    # ---------- ۲) ضریب ----------
    zar = cfg["zarib"].copy()
    zar = zar.sort_values("مقدار تولید", ascending=False)
    keep = [c for c in ["محصول", "زیر عملیات", "خانواده محصول", "گروه محصول نهایی",
                        "سطح تطابق", "ضریب از فایل", "توضیح", "مقدار تولید",
                        "تعداد ردیف", "ضریب مصرفی"] if c in zar.columns]
    zar = zar[keep].rename(columns={"ضریب از فایل": "ضریب تشخیص‌داده‌شده",
                                   "ضریب مصرفی": "ضریب مصرفی (فعلی)"})
    zar["ضریب قطعی (شما وارد کنید)"] = ""
    zar["محصول معادل در فایل ضریب (اگر نام فرق دارد)"] = ""
    zar["فرآیند در فایل ضریب (اگر می‌دانید)"] = ""

    guide_z = pd.DataFrame(FILL_GUIDE_ZIR, columns=["موضوع", "توضیح"])
    guide_r = pd.DataFrame(FILL_GUIDE_ZARIB, columns=["موضوع", "توضیح"])

    with pd.ExcelWriter(out_dir / "تکمیل زیرعملیات.xlsx", engine="openpyxl") as w:
        guide_z.to_excel(w, sheet_name="راهنما", index=False)
        z.to_excel(w, sheet_name="زیرعملیات‌ها", index=False)
        for ws in w.book.worksheets:
            ws.sheet_view.rightToLeft = True
            ws.freeze_panes = "A2"
            from openpyxl.styles import Font, PatternFill
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="DDEBF7")
        autosize(w.sheets["زیرعملیات‌ها"], z, max_width=50)
        autosize(w.sheets["راهنما"], guide_z, max_width=95)

    with pd.ExcelWriter(out_dir / "تکمیل ضریب.xlsx", engine="openpyxl") as w:
        guide_r.to_excel(w, sheet_name="راهنما", index=False)
        zar.to_excel(w, sheet_name="ضریب‌ها", index=False)
        for ws in w.book.worksheets:
            ws.sheet_view.rightToLeft = True
            ws.freeze_panes = "A2"
            from openpyxl.styles import Font, PatternFill
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="DDEBF7")
        autosize(w.sheets["ضریب‌ها"], zar, max_width=50)
        autosize(w.sheets["راهنما"], guide_r, max_width=95)

    print(f"فایل تکمیل زیرعملیات: {out_dir / 'تکمیل زیرعملیات.xlsx'}")
    print(f"فایل تکمیل ضریب: {out_dir / 'تکمیل ضریب.xlsx'}")


# ---------------------------------------------------------------------------
def compute(month_filter: str | None = None, root: "Path | None" = None,
            progress=None) -> dict:
    if progress is None:
        progress = _print_progress
    """اجرای کامل محاسبه (بدون نوشتن فایل اکسل).

    خروجی: دیکشنری با report (summary/detail)، defects، unnamed، prod، cfg،
    months و dup_rows — برای اپ گرافیکی و خط فرمان.
    """
    global ROOT, OUTPUT
    if root is not None:
        ROOT = Path(root)
        OUTPUT = ROOT / "output"
        OUTPUT.mkdir(parents=True, exist_ok=True)

    progress("در حال خواندن داده‌ها ...", 3)
    perf = C.load_performance(C.data_path(ROOT, "perf"))
    qual_raw = C.load_quality(C.data_path(ROOT, "quality"))

    # --- بررسی ردیف‌های کاملاً تکراریِ فایل کیفیت (ثبت تکراری = باگ) ---
    dup_extra = int(qual_raw["تکراری_اضافی"].sum())
    dup_rows = qual_raw[qual_raw["در_گروه_تکراری"]].copy()
    progress(f"ردیف‌های تکراریِ فایل کیفیت: {len(dup_rows):,} ردیف درگیر | "
             f"{dup_extra:,} ردیف اضافی حذف شد", 6)
    qual = qual_raw[~qual_raw["تکراری_اضافی"]].copy()
    # اصلاح نام‌های اشتباه ثبت‌شده (مثل «سمیه رحیمی کرد خوردی» → «سمیه رحیمی»)
    qual = apply_name_aliases(qual, load_name_aliases())
    # اصلاحات دستیِ اپ (config/corrections.json) — کد پرسنلی و نام پرسنل
    corr = load_corrections()
    if corr:
        if corr["کد پرسنلی"]:
            perf["کد پرسنلی"] = perf["کد پرسنلی"].map(
                lambda v: corr["کد پرسنلی"].get(str(v).strip(), v))
        if corr["نام"]:
            perf["نام پرسنل"] = perf["نام پرسنل"].map(
                lambda v: corr["نام"].get(str(v).strip(), v))
            qual = apply_name_aliases(qual, corr["نام"])
        n_corr = sum(len(v) for v in corr.values())
        progress(f"اعمال اصلاحات دستی اپ (corrections.json): {n_corr} قاعده", 8)
    groups, dup_groups = C.load_product_groups(C.data_path(ROOT, "group"))
    ppm_groups, ppm_bands = C.parse_ppm_table(C.data_path(ROOT, "ppm"))
    insp = C.load_inspectors(C.data_path(ROOT, "insp"))
    progress(f"اسامی بازرس: {len(insp)} نفر", 9)
    cfg = load_config()
    cfg["bands"] = ppm_bands
    cfg["groups"] = ppm_groups
    lookup = build_ppm_lookup(cfg)

    coef_raw = C.load_coefficients(C.data_path(ROOT, "coef"))
    fam_by_code = C.load_family_maps(C.data_path(ROOT, "zir"))
    zir_map_df = C.load_zir_map(C.data_path(ROOT, "zir"))
    zir_maps = C.zir_resolution_maps(zir_map_df)
    prod = prepare_production(perf, groups, cfg, coef_raw,
                              zir_maps=zir_maps, family=fam_by_code)
    if corr and corr["زیرعملیات"]:
        prod["زیر عملیات یونیک شده"] = prod["زیر عملیات یونیک شده"].replace(
            corr["زیرعملیات"])
    parts_smd = C.load_parts(C.data_path(ROOT, "part"))
    if parts_smd:
        progress(f"قطعاتِ خط SMD: {len(parts_smd):,} کد قطعه", 14)
    defects = prepare_defects(qual, groups, cfg, insp, fam_by_code, parts_smd,
                              zir_maps=zir_maps)
    insp_defects = prepare_inspector_defects(qual, groups, cfg, insp,
                                             zir_maps=zir_maps)
    n_insp_def = len(insp_defects)
    n_insp_units = float(insp_defects["تعداد خطا"].sum()) if n_insp_def else 0.0
    if n_insp_def:
        keep = [c for c in defects.columns if c in insp_defects.columns]
        defects = pd.concat([defects, insp_defects[keep]], ignore_index=True)
        progress(f"خطاهای بازرس (ثبت‌شده به نام بازرس): {n_insp_def:,} ردیف "
                 f"(جمع {n_insp_units:.0f})", 24)

    if month_filter:
        prod = prod[prod["ماه"] == month_filter]
        defects = defects[defects["ماه"] == month_filter]

    # شاخص تولید برای انتساب خطا
    progress("انتساب خطاها به زیرعملیات‌ها ...", 34)
    prod_index = (prod.groupby(["ماه", "نام پرسنل", "نام محصول", "زیر عملیات یونیک شده"],
                               dropna=False)["تولید همسنگ"].sum())
    defects = attribute_defects(defects, prod_index.to_dict(), load_aliases(cfg))
    if corr and corr["زیرعملیات"]:
        defects["زیر عملیات"] = defects["زیر عملیات"].replace(corr["زیرعملیات"])

    progress("محاسبه گزارش و امتیازها ...", 40)
    report = build_report(prod, defects, lookup, cfg, progress=progress)

    # خطاهای بدون نام: عامل مسبب = اپراتور و بدون نام اپراتور/بازرس
    unnamed = qual[(qual["عامل مسبب"] == "اپراتور") &
                   qual["اپراتور"].isna() & qual["بازرس"].isna()].copy()
    if month_filter:
        unnamed = unnamed[unnamed["ماه"] == month_filter]
    unnamed = attribute_unnamed(unnamed, groups, cfg, fam_by_code, parts_smd, zir_maps)
    if corr and corr["زیرعملیات"]:
        unnamed["زیر عملیات یونیک شده"] = unnamed["زیر عملیات یونیک شده"].replace(
            corr["زیرعملیات"])
    _has_rule = (unnamed["زیر عملیات یونیک شده"].notna()
                 & (unnamed["زیر عملیات یونیک شده"].astype(str).str.strip() != ""))
    _u_att = float(unnamed.loc[_has_rule, "تعداد خطا"].sum()) if len(unnamed) else 0.0
    _u_free = float(unnamed.loc[~_has_rule, "تعداد خطا"].sum()) if len(unnamed) else 0.0
    progress(f"خطاهای بدون نام: {_u_att:.0f} واحد به زیرعملیات منتسب شد | "
             f"{_u_free:.0f} واحد بدون قاعده ماند", 90)

    months = sorted(report["summary"]["ماه"].dropna().unique())
    progress(f"ماه‌ها: {months}", 93)
    progress(f"تعداد ردیف تولید: {len(prod):,}", 95)
    progress(f"تعداد خطاهای منتسب به اپراتور: {len(defects):,} "
             f"(جمع {defects['تعداد خطا'].sum():.0f})", 97)
    progress(f"خطاهای اپراتوری بدون نام (نه اپراتور دارد نه بازرس): {len(unnamed):,} ردیف", 99)

    return {"report": report, "defects": defects, "unnamed": unnamed, "prod": prod,
            "cfg": cfg, "months": months, "dup_rows": dup_rows}


def main() -> None:
    month_filter = sys.argv[1] if len(sys.argv) > 1 else None
    res = compute(month_filter)
    report = res["report"]
    defects = res["defects"]
    unnamed = res["unnamed"]
    prod = res["prod"]
    cfg = res["cfg"]
    months = res["months"]
    dup_rows = res["dup_rows"]
    out_path = OUTPUT / ("نمره کیفی.xlsx" if not month_filter
                         else f"نمره کیفی {month_filter.replace('/', '-')}.xlsx")
    write_output(report, defects, unnamed, prod, cfg, months, out_path, dup_rows)
    write_fill_templates(prod, cfg, OUTPUT)
    print(f"خروجی: {out_path}")


if __name__ == "__main__":
    main()
