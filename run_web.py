# -*- coding: utf-8 -*-
"""اجرای سرور داشبورد نمره کیفی + باز کردن خودکار مرورگر.

معماری مثل ELANE-KEIFI: یک سرور FastAPI که فرانت‌اند و API را سرو می‌کند.
    python run_web.py                    ← پیش‌فرض: http://localhost:8600
    python run_web.py --port 9000        ← پورت دلخواه
    python run_web.py --host 127.0.0.1   ← فقط همین سیستم (نه شبکه)
"""
from __future__ import annotations

import argparse
import threading
import time
import webbrowser

import uvicorn

from webapp.server import APP_VERSION  # noqa: F401  (بررسی import سالم)


def main() -> None:
    ap = argparse.ArgumentParser(description="داشبورد نمره کیفی")
    ap.add_argument("--host", default="0.0.0.0",
                    help="0.0.0.0 = در شبکه قابل مشاهده | 127.0.0.1 = فقط این سیستم")
    ap.add_argument("--port", type=int, default=8600)
    args = ap.parse_args()

    url = f"http://localhost:{args.port}"
    threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)),
                     daemon=True).start()
    print(f"\n  داشبورد نمره کیفی — نسخه {APP_VERSION}")
    print(f"  آدرس: {url}  (برای توقف، همین پنجره را ببندید)\n")
    uvicorn.run("webapp.server:app", host=args.host, port=args.port,
                log_level="warning")


if __name__ == "__main__":
    main()
