import ctypes
import json
import os
import platform
import re
import subprocess
import threading
import time
import winreg
from ctypes import wintypes

import psutil

from i18n import L

HKLM = winreg.HKEY_LOCAL_MACHINE
W64 = winreg.KEY_WOW64_64KEY
DATA = os.path.join(os.environ.get("ProgramData", os.path.expanduser("~")), "NovaOptimizer")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SYSTEM32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
POWERSHELL = os.path.join(SYSTEM32, "WindowsPowerShell", "v1.0", "powershell.exe")
_log_lock = threading.Lock()


def load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(name, obj):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, name)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def log(message):
    try:
        with _log_lock:
            os.makedirs(DATA, exist_ok=True)
            with open(os.path.join(DATA, "actions.log"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {message}\n")
    except OSError:
        pass


def read_log(lines=300):
    try:
        with open(os.path.join(DATA, "actions.log"), encoding="utf-8") as f:
            return "".join(f.readlines()[-lines:])
    except OSError:
        return ""


def _resolve(command):
    if os.path.dirname(command):
        return command
    full = os.path.join(SYSTEM32, command if command.endswith(".exe") else command + ".exe")
    return full if os.path.isfile(full) else command


def run(args, check=True, encoding="oem", timeout=3600, env=None):
    args = [_resolve(args[0])] + list(args[1:])
    try:
        proc = subprocess.run(
            args, capture_output=True, creationflags=NO_WINDOW, timeout=timeout, stdin=subprocess.DEVNULL, env=env
        )
    except FileNotFoundError:
        raise RuntimeError(f"{os.path.basename(args[0])}: " + L("программа не найдена", "program not found"))
    out = (proc.stdout + proc.stderr).decode(encoding, "replace").strip()
    if check and proc.returncode:
        raise RuntimeError(f"{os.path.basename(args[0])}: {out[-400:] or proc.returncode}")
    return out


def ps(script, check=True):
    exe = POWERSHELL if os.path.isfile(POWERSHELL) else "powershell"
    modules = os.pathsep.join(
        [
            os.path.join(os.path.dirname(POWERSHELL), "Modules"),
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WindowsPowerShell", "Modules"),
        ]
    )
    head = (
        "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';"
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    )
    command = [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", head + script]
    return run(command, check, "utf-8", env={**os.environ, "PSModulePath": modules})


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def reg_read(path, name, default=""):
    try:
        with winreg.OpenKey(HKLM, path, 0, winreg.KEY_READ | W64) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def plan():
    out = run(["powercfg", "/getactivescheme"], False)
    guid = re.search(r"[0-9a-fA-F-]{36}", out)
    name = re.search(r"\((.+)\)", out)
    return (guid.group(0).lower() if guid else "", name.group(1) if name else "?")


def gpu_names():
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    names = []
    try:
        with winreg.OpenKey(HKLM, base, 0, winreg.KEY_READ | W64) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                sub = winreg.EnumKey(key, i)
                name = reg_read(base + "\\" + sub, "DriverDesc", "") if sub.isdigit() else ""
                if name and name not in names:
                    names.append(name)
    except OSError:
        pass
    return ", ".join(names) or "?"


def summary():
    cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    build = int(reg_read(cv, "CurrentBuildNumber", "0") or 0)
    name = reg_read(cv, "ProductName", platform.system())
    if build >= 22000:
        name = name.replace("Windows 10", "Windows 11")
    cpu = reg_read(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", platform.processor())
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + os.sep)
    return {
        "OS": f"{name} {reg_read(cv, 'DisplayVersion')}".strip(),
        "Build": str(build),
        "CPU": str(cpu).strip(),
        "GPU": gpu_names(),
        "RAM": f"{psutil.virtual_memory().total / 2**30:.1f} GB",
        "Disk": f"{disk.free / 2**30:.0f} / {disk.total / 2**30:.0f} GB",
    }


def snapshot():
    mem = psutil.virtual_memory()
    return {
        "ram": round((mem.total - mem.available) / 2**30, 2),
        "procs": len(psutil.pids()),
        "plan": plan()[1],
        "time": time.strftime("%d.%m %H:%M"),
    }


def heavy(count=8):
    items = []
    for proc in psutil.process_iter(["name", "memory_info"]):
        if proc.info["memory_info"]:
            items.append((proc.info["memory_info"].rss / 2**20, proc.info["name"] or "?", proc.pid))
    return sorted(items, reverse=True)[:count]


RESTORE_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore"
FREQUENCY = "SystemRestorePointCreationFrequency"


class _PointInfo(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("event", wintypes.DWORD),
        ("kind", wintypes.DWORD),
        ("sequence", ctypes.c_int64),
        ("description", ctypes.c_wchar * 256),
    ]


class _PointStatus(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("status", wintypes.DWORD), ("sequence", ctypes.c_int64)]


def _point_call(event, sequence=0):
    info = _PointInfo(event, 12, sequence, "NovaOptimizer")
    status = _PointStatus()
    ok = ctypes.windll.srclient.SRSetRestorePointW(ctypes.byref(info), ctypes.byref(status))
    return bool(ok), status


def _create_point():
    ok, status = _point_call(100)
    if not ok:
        return status.status or 1
    ok, end = _point_call(101, status.sequence)
    return 0 if ok else end.status or 1


def _frequency(new="keep"):
    access = winreg.KEY_READ | winreg.KEY_SET_VALUE | W64
    with winreg.CreateKeyEx(HKLM, RESTORE_KEY, 0, access) as key:
        try:
            old = winreg.QueryValueEx(key, FREQUENCY)[0]
        except FileNotFoundError:
            old = None
        if new != "keep":
            if new is None:
                if old is not None:
                    winreg.DeleteValue(key, FREQUENCY)
            else:
                winreg.SetValueEx(key, FREQUENCY, 0, winreg.REG_DWORD, new)
    return old


def restore_point():
    previous = _frequency(0)
    try:
        code = _create_point()
        if code:
            try:
                ps(f"Enable-ComputerRestore -Drive '{os.environ.get('SystemDrive', 'C:')}\\'")
            except RuntimeError as error:
                log(f"Enable-ComputerRestore: {error}")
            code = _create_point()
    finally:
        _frequency(previous)
    if code:
        raise RuntimeError(
            L(
                f"Не удалось создать точку восстановления (код {code}). Включите защиту системы: "
                "Свойства системы, вкладка «Защита системы».",
                f"Could not create a restore point (code {code}). Turn on System Protection in System Properties.",
            )
        )
    log("Restore point created")
