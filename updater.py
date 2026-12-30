import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

from i18n import L
from version import REPO, VERSION

API = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
SETUP = "NovaOptimizer_Setup.exe"
HEADERS = {"User-Agent": "NovaOptimizer", "Accept": "application/vnd.github+json"}


def parse(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def notes_for_language(body):
    parts = re.split(r"^###\s*(English|Русский)\s*$", body or "", flags=re.M)
    blocks = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    return blocks.get("Русский" if L("ru", "en") == "ru" else "English") or (body or "").strip()


def _get(url, timeout=15):
    request = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(request, timeout=timeout)


def check():
    with _get(API) as response:
        release = json.load(response)
    tag = release.get("tag_name", "")
    assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
    newer = bool(tag) and parse(tag) > parse(VERSION)
    return {
        "current": VERSION,
        "latest": tag.lstrip("v"),
        "available": newer and SETUP in assets,
        "notes": notes_for_language(release.get("body", "")),
        "page": release.get("html_url", ""),
        "url": assets.get(SETUP, ""),
        "sha": assets.get(SETUP + ".sha256", ""),
    }


def download(info, progress):
    if not info["url"].startswith(DOWNLOADS) or not info["sha"].startswith(DOWNLOADS):
        raise RuntimeError(L("Недопустимый адрес обновления", "Invalid update address"))
    with _get(info["sha"]) as response:
        expected = response.read().decode("utf-8-sig", "replace").split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise RuntimeError(L("Нет контрольной суммы обновления", "Update checksum is missing"))
    target = os.path.join(tempfile.mkdtemp(prefix="nova_update_"), SETUP)
    digest = hashlib.sha256()
    with _get(info["url"], 60) as response, open(target, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1 << 20):
            out.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if total:
                progress(done / total)
    if digest.hexdigest() != expected:
        os.remove(target)
        raise RuntimeError(L("Контрольная сумма не совпала", "Checksum mismatch"))
    return target


def launch(setup):
    folder = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else ""
    args = [setup, "--update"] + (["--dir", folder] if folder else [])
    subprocess.Popen(args, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
