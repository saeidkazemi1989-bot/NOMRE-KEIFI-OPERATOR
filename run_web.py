# -*- coding: utf-8 -*-
"""اجرای سرور داشبورد نمره کیفی + باز کردن خودکار مرورگر.

معماری مثل ELANE-KEIFI: یک سرور FastAPI که فرانت‌اند و API را سرو می‌کند.
    python run_web.py                    ← پیش‌فرض: http://localhost:8600
    python run_web.py --port 9000        ← پورت دلخواه
    python run_web.py --host 127.0.0.1   ← فقط همین سیستم (نه شبکه)

اگر پورت اشغال باشد:
  • اگر نمونهٔ قبلیِ همین داشبورد باشد → خودکار بسته می‌شود و نسخهٔ جدید
    جای آن اجرا می‌شود (عامل خطای «صفحهٔ قدیمی می‌آید» همین بود).
  • اگر چیز دیگری روی آن پورت باشد → اولین پورت خالی بعدی انتخاب می‌شود.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from webapp.server import APP_VERSION  # noqa: F401  (بررسی import سالم)


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_our_app(port: int) -> bool:
    """آیا آن‌چه روی این پورت است، خودِ داشبورد نمره کیفی است؟"""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            return json.load(r).get("ok") is True
    except Exception:                                   # noqa: BLE001
        return False


def kill_port_owner(port: int) -> bool:
    """بستن فرآیندی که روی این پورت گوش می‌دهد (ویندوز: netstat+taskkill)."""
    try:
        if os.name == "nt":
            out = subprocess.run(["netstat", "-ano"], capture_output=True,
                                 text=True, timeout=15).stdout or ""
            pids = {line.split()[-1] for line in out.splitlines()
                    if f":{port} " in line and "LISTENING" in line}
            for pid in pids:
                subprocess.run(["taskkill", "/F", "/PID", pid],
                               capture_output=True, timeout=15)
        else:
            subprocess.run(["fuser", "-k", f"{port}/tcp"],
                           capture_output=True, timeout=15)
        return True
    except Exception:                                   # noqa: BLE001
        return False


def resolve_port(preferred: int) -> int:
    """پورت نهایی: اگر آزاد بود همان؛ وگرنه نمونهٔ قبلی را ببند یا پورت بعدی."""
    if not port_in_use(preferred):
        return preferred
    if is_our_app(preferred):
        print(f"  ⚠ نمونهٔ قبلی داشبورد روی پورت {preferred} در حال اجراست؛")
        print("    برای اجرای نسخهٔ جدید، همان نمونه بسته می‌شود ...")
        kill_port_owner(preferred)
        for _ in range(10):                     # چند لحظه صبر تا پورت آزاد شود
            time.sleep(0.5)
            if not port_in_use(preferred):
                return preferred
    # پورت اشغال ماند یا متعلق به برنامهٔ دیگری بود → اولین پورت خالی
    for p in range(preferred + 1, preferred + 20):
        if not port_in_use(p):
            print(f"  ⚠ پورت {preferred} اشغال است؛ از پورت {p} استفاده می‌شود.")
            return p
    print(f"  ✖ هیچ پورت خالی‌ای از {preferred} تا {preferred + 19} پیدا نشد.")
    sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="داشبورد نمره کیفی")
    ap.add_argument("--host", default="0.0.0.0",
                    help="0.0.0.0 = در شبکه قابل مشاهده | 127.0.0.1 = فقط این سیستم")
    ap.add_argument("--port", type=int, default=8600)
    args = ap.parse_args()

    port = resolve_port(args.port)
    url = f"http://localhost:{port}"
    threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)),
                     daemon=True).start()
    print(f"\n  داشبورد نمره کیفی — نسخه {APP_VERSION}")
    print(f"  آدرس: {url}  (برای توقف، همین پنجره را ببندید)\n")
    uvicorn.run("webapp.server:app", host=args.host, port=port,
                log_level="warning")


if __name__ == "__main__":
    main()
