# -*- coding: utf-8 -*-
"""اجرای یک‌مرحله‌ای محاسبه نمره کیفی.

در خط فرمان (ویندوز)، در پوشه‌ای که این فایل هست:

    python run.py              # محاسبه همه ماه‌ها
    python run.py 1405/03      # فقط یک ماه

این فایل خودش مسیر پوشه quality_score و پوشه داده‌ها را پیدا می‌کند،
فایل‌های نگاشت را می‌سازد و خروجی را در پوشه output می‌نویسد.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _find_quality_score_dir() -> Path:
    """پیدا کردن پوشه‌ای که common.py در آن است (حتی اگر تو در تو کپی شده باشد)."""
    for d in [HERE / "quality_score", HERE, *HERE.rglob("quality_score")]:
        if (d / "common.py").exists() and (d / "calculate.py").exists():
            return d
    raise SystemExit("پوشه quality_score پیدا نشد. فایل run.py باید کنار آن باشد.")


QS = _find_quality_score_dir()
sys.path.insert(0, str(QS))

# نکته: ایمپورت‌های زیر داینامیک هستند (پوشه quality_score بالا به sys.path
# اضافه شده)؛ Pylance آن‌ها را با «python.analysis.extraPaths» در
# .vscode/settings.json پیدا می‌کند و # type: ignore هم برای حالت بدون
# تنظیمات است. این فقط هشدار ویرایشگر است و اجرا را خراب نمی‌کند.
import common as C  # type: ignore  # noqa: E402

C.setup_utf8_console()

ROOT = C.find_root()
missing = C.missing_data_files(ROOT)
if missing:
    print("پوشه داده‌ها:", ROOT)
    print("این فایل‌های ورودی پیدا نشدند:")
    for name in missing:
        print("  -", name)
    print("لطفاً فایل run.py را در همان پوشه‌ای بگذارید که فایل‌های اکسل هستند.")
    raise SystemExit(1)

month = sys.argv[1] if len(sys.argv) > 1 else None

print("=" * 60)
print("پوشه داده:", ROOT)
print("مرحله ۱ از ۲: ساخت/به‌روزرسانی فایل‌های نگاشت ...")
import build_mappings  # type: ignore  # noqa: E402

try:
    build_mappings.main()
except SystemExit:
    raise
except Exception as exc:  # نمایش خطا به فارسی و ادامه
    print("  هشدار در ساخت نگاشت‌ها:", exc)

print("-" * 60)
print("مرحله ۲ از ۲: محاسبه نمره کیفی ...")
if month:
    sys.argv = ["calculate.py", month]
else:
    sys.argv = ["calculate.py"]
import calculate  # type: ignore  # noqa: E402

calculate.main()
print("=" * 60)
print("پایان. خروجی در پوشه output است.")
