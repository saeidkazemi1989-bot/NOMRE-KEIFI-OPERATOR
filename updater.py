# -*- coding: utf-8 -*-
"""بروزرسانی خودکار کد اپ از گیت‌هاب (مخزن خصوصی).

مخزن گیت‌هاب **خصوصی** است؛ دانلود مستقیمِ بدون ورود، خطای 404 می‌دهد.
بروزرسانی به یکی از این روش‌ها انجام می‌شود (به‌ترتیب امتحان می‌شود):

  ۱) پوشه کلون گیت باشد              → git fetch + checkout فقط مسیرهای کد
  ۲) توکن در config/github_token.txt  → دانلود مستقیم zip با توکن (بدون مرورگر)
  ۳) دانلود مستقیم بدون توکن         → فقط اگر مخزن عمومی باشد
  ۴) فایل zip شاخه کنار برنامه باشد  → همان اعمال و سپس پاک می‌شود
  ۵) مرورگر روی لینک دانلود باز می‌شود (مرورگری که به گیت‌هاب login کرده‌اید)؛
     بعد از «ذخیره»، فایل خودکار پیدا و اعمال می‌شود.

در همهٔ حالت‌ها فقط فایل‌های «کد» جایگزین می‌شوند: quality_score، app.py،
run.py، requirements.txt، run_app.bat، updater.py و .vscode.
فایل‌های داده (اکسل‌ها)، پوشهٔ config و خروجی‌ها هرگز دست نمی‌خورند.

توکن اختیاری (بروزرسانی بدون مرورگر): در گیت‌هاب
Settings → Developer settings → Personal access tokens یک توکن
«Fine-grained» با دسترسی فقط‌خواندنیِ Contents برای همین مخزن بسازید و
متن آن را در فایل config/github_token.txt ذخیره کنید.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

REPO = "saeidkazemi1989-bot/NOMRE-KEIFI-OPERATOR"
BRANCH = "arena/01a07be6-nomre-keifi-operator"
CODE_PATHS = ["quality_score", "app.py", "run.py", "requirements.txt",
              "run_app.bat", "updater.py", ".vscode"]

ZIP_URL = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
TOKEN_URL = f"https://api.github.com/repos/{REPO}/zipball/{BRANCH}"
BROWSER_URL = f"https://github.com/{REPO}/archive/refs/heads/{BRANCH}.zip"
TREE_URL = f"https://github.com/{REPO}/tree/{BRANCH}"
ZIP_PREFIX = REPO.split("/")[-1] + "-"     # ابتدای نام فایل zip دانلودی
TOKEN_FILE = Path("config") / "github_token.txt"
WAIT_SECONDS = 240                         # حداکثر انتظار برای دانلود مرورگر


def _git(args: list, cwd: Path):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=300)


def _update_git(app_dir: Path, progress):
    """بروزرسانی با git — فقط مسیرهای کد از شاخهٔ ریموت."""
    progress("روش git: دریافت از ریموت ...", 10)
    r = _git(["fetch", "origin"], app_dir)
    if r.returncode != 0:
        return None, (r.stderr.strip() or "git fetch ناموفق بود")
    tree = f"origin/{BRANCH}"
    r = _git(["checkout", tree, "--", *CODE_PATHS], app_dir)
    if r.returncode == 0:
        return list(CODE_PATHS), None
    # شاید بعضی مسیرها در شاخه نباشند → تک‌به‌تک
    ok, err = [], r.stderr.strip()
    for p in CODE_PATHS:
        rr = _git(["checkout", tree, "--", p], app_dir)
        if rr.returncode == 0:
            ok.append(p)
    if ok:
        return ok, None
    return None, err


def _apply_zip(zip_path: Path, app_dir: Path, progress):
    """اعمال فقط مسیرهای کد از یک فایل zip شاخهٔ گیت‌هاب."""
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(zip_path) as zf:   # zip ناقص → BadZipFile
            zf.extractall(td)
        roots = [d for d in Path(td).iterdir() if d.is_dir()]
        if not roots:
            return None, "محتوای zip خالی بود"
        src = roots[0]
        copied = []
        for p in CODE_PATHS:
            s = src / p
            if not s.exists():
                continue
            d = app_dir / p
            if s.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                shutil.copytree(s, d)
            else:
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s, d)
            copied.append(p)
        if not copied:
            return None, "هیچ فایل کدی در zip پیدا نشد"
        progress("فایل‌های کد جایگزین شدند", 98)
        return copied, None


def _download(url: str, dest: Path, token: str = "", timeout: int = 60):
    req = urllib.request.Request(url, headers={"User-Agent": "nomre-keifi-updater"})
    if token:
        req.add_header("Authorization", "Bearer " + token.strip())
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def _read_token(app_dir: Path) -> str:
    try:
        t = (app_dir / TOKEN_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return t if len(t) >= 20 else ""


def _find_zip(app_dir: Path, after_ts: float, downloads: bool = True):
    """جدیدترین فایل zip شاخه (در پوشهٔ برنامه و Downloads) جدیدتر از after_ts."""
    dirs = [app_dir] + ([Path.home() / "Downloads"] if downloads else [])
    best = None
    for d in dirs:
        try:
            candidates = list(d.glob(ZIP_PREFIX + "*.zip"))
        except OSError:
            continue
        for f in candidates:
            try:
                m = f.stat().st_mtime
            except OSError:
                continue
            if m >= after_ts and (best is None or m > best[0]):
                best = (m, f)
    return best[1] if best else None


def _update_browser(app_dir: Path, progress):
    """باز کردن لینک دانلود در مرورگر و انتظار برای تکمیل دانلود."""
    progress("مرورگر برای دانلود بروزرسانی باز شد؛ اگر پنجرهٔ ذخیره ظاهر شد"
             " «Save/ذخیره» را بزنید (فایل حدود ۱ مگابایت است).", 3)
    try:
        webbrowser.open(BROWSER_URL)
    except Exception:  # noqa: BLE001
        pass
    start = time.time()
    deadline = start + WAIT_SECONDS
    i = 0
    while time.time() < deadline:
        z = _find_zip(app_dir, start - 30)
        if z is not None:
            try:
                progress(f"فایل دانلودشده پیدا شد: {z.name}", 90)
                copied, err = _apply_zip(z, app_dir, progress)
                if copied:
                    try:
                        z.unlink()          # فایل zip مصرف‌شده پاک شود
                    except OSError:
                        pass
                    return copied, None
            except zipfile.BadZipFile:      # شاید هنوز در حال دانلود است
                pass
        if i % 2 == 0:
            left = max(0, int(deadline - time.time()))
            pct = int(3 + 85 * (time.time() - start) / WAIT_SECONDS)
            progress(f"در انتظار پایان دانلود … {left // 60:02d}:{left % 60:02d}"
                     " باقی‌مانده — اگر صفحهٔ 404 دیدید یعنی در این مرورگر به"
                     " گیت‌هاب login نیستید؛ login کنید و دوباره اجرا کنید"
                     f" (یا از {TREE_URL} دکمهٔ سبز Code ← Download ZIP).", pct)
        i += 1
        time.sleep(2)
    return None, ("مهلت انتظار برای دانلود تمام شد. از " + TREE_URL +
                  " دکمهٔ سبز Code ← Download ZIP را دانلود کنید، فایل zip را"
                  " کنار برنامه بگذارید و دوباره بروزرسانی را اجرا کنید.")


def update_code(app_dir=None, progress=None):
    """(موفق؟, پیام, خطا) — فقط کد؛ داده و config و output دست نمی‌خورند."""
    app_dir = Path(app_dir or Path(__file__).resolve().parent)
    pg = progress or (lambda msg, pct=None: None)

    # ۱) git
    git_err = None
    if (app_dir / ".git").exists():
        try:
            copied, err = _update_git(app_dir, pg)
            if copied:
                return True, "git: " + "، ".join(copied), None
            git_err = err
        except Exception as exc:  # noqa: BLE001
            git_err = str(exc)
    else:
        git_err = "پوشه کلون گیت نیست"

    # ۲ و ۳) دانلود مستقیم (با توکن اگر هست؛ وگرنه بی‌توکن برای مخزن عمومی)
    token = _read_token(app_dir)
    if token:
        pg("دانلود مستقیم با توکن ...", 20)
    else:
        pg("دانلود مستقیم بدون توکن ...", 20)
    try:
        with tempfile.TemporaryDirectory() as td:
            z = Path(td) / "repo.zip"
            _download(TOKEN_URL if token else ZIP_URL, z, token=token, timeout=60)
            copied, err = _apply_zip(z, app_dir, pg)
            if copied:
                how = "با توکن: " if token else "مستقیم: "
                return True, "دانلود " + how + "، ".join(copied), None
    except Exception:  # noqa: BLE001  — مخزن خصوصی بدون توکن 404 می‌دهد
        pass

    # ۴) فایل zip که کاربر کنار برنامه گذاشته (مثلاً دانلود دستی)
    z = _find_zip(app_dir, after_ts=0, downloads=False)
    if z is not None:
        try:
            when = time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(z.stat().st_mtime))
        except OSError:
            when = ""
        pg(f"اعمال فایل zip موجود کنار برنامه: {z.name} ({when})", 40)
        try:
            copied, err = _apply_zip(z, app_dir, pg)
            if copied:
                try:
                    z.unlink()              # مصرف شد؛ دفعهٔ بعد zip تازه می‌خواهد
                except OSError:
                    pass
                return True, f"از zip موجود ({when}): " + "، ".join(copied), None
        except zipfile.BadZipFile:
            pg("آن فایل zip معتبر نبود؛ ادامه ...", 45)

    # ۵) مرورگر
    try:
        copied, err = _update_browser(app_dir, pg)
        if copied:
            return True, "دانلود مرورگر: " + "، ".join(copied), None
        return False, None, f"{err} | {git_err}"
    except Exception as exc:  # noqa: BLE001
        return False, None, f"{git_err} | {exc}"


if __name__ == "__main__":
    print("در حال بروزرسانی کد از گیت‌هاب ...")
    print("(داده‌ها، پوشهٔ config و خروجی‌ها دست نمی‌خورند)")

    def _pr(msg, pct=None):
        print("  •", str(msg).replace("\n", " "))

    t0 = time.time()
    ok, msg, err = update_code(progress=_pr)
    print()
    if ok:
        print("بروز شد ✓ ", msg, f"({time.time() - t0:.0f} ثانیه)")
        print("اپ را ببندید و دوباره run_app.bat را اجرا کنید.")
    else:
        print("خطا در بروزرسانی:", err)
