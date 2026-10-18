# -*- coding: utf-8 -*-
"""بروزرسانی خودکار کد اپ از گیت‌هاب.

فقط فایل‌های «کد» به‌روز می‌شوند (quality_score، app.py، run.py،
requirements.txt، run_app.bat و updater.py). فایل‌های داده (اکسل‌ها)،
پوشه config و خروجی‌ها هرگز دست نمی‌خورند.

دو روش:
  ۱) اگر پوشه، کلون گیت باشد:  git fetch + checkout فقط مسیرهای کد
  ۲) وگرنه: دانلود zip شاخه از codeload.github.com و کپی همان مسیرها
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

REPO = "saeidkazemi1989-bot/NOMRE-KEIFI-OPERATOR"
BRANCH = "arena/01a07be6-nomre-keifi-operator"
CODE_PATHS = ["quality_score", "webapp", "app.py", "run.py", "run_web.py",
              "requirements.txt", "run_app.bat", "updater.py", ".vscode"]


def _git(args: list, cwd: Path):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=300)


def _update_git(app_dir: Path):
    """بروزرسانی با git — فقط مسیرهای کد از شاخهٔ ریموت."""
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


def _update_zip(app_dir: Path):
    """دانلود zip شاخه از گیت‌هاب و کپی فقط مسیرهای کد."""
    url = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
    with tempfile.TemporaryDirectory() as td:
        z = Path(td) / "repo.zip"
        urllib.request.urlretrieve(url, z)
        with zipfile.ZipFile(z) as zf:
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
        return copied, None


def update_code(app_dir=None):
    """(موفق؟, پیام, خطا) — اول git، در صورت خطا zip."""
    app_dir = Path(app_dir or Path(__file__).resolve().parent)
    git_err = None
    if (app_dir / ".git").exists():
        try:
            copied, err = _update_git(app_dir)
            if copied:
                return True, "git: " + "، ".join(copied), None
            git_err = err
        except Exception as exc:  # noqa: BLE001
            git_err = str(exc)
    else:
        git_err = "این پوشه کلون گیت نیست"
    try:
        copied, err = _update_zip(app_dir)
        if copied:
            return True, "دانلود zip: " + "، ".join(copied), None
        return False, None, f"{err or ''} | {git_err}"
    except Exception as exc:  # noqa: BLE001
        return False, None, f"{git_err} | {exc}"


if __name__ == "__main__":
    print("در حال بروزرسانی کد از گیت‌هاب ...")
    ok, msg, err = update_code()
    if ok:
        print("بروز شد ✓  ", msg)
        print("اپ را ببندید و دوباره run_app.bat را اجرا کنید.")
    else:
        print("خطا در بروزرسانی:", err)
