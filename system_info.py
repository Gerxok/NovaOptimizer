import os, re, json, time, platform, subprocess, ctypes, threading, winreg
import psutil

DATA = os.path.join(os.environ.get("ProgramData", os.path.expanduser("~")), "NovaOptimizer")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_lock = threading.Lock()

def load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return default

def save(name, obj):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, name)
    with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)

def log(msg):
    try:
        with _lock:
            os.makedirs(DATA, exist_ok=True)
            with open(os.path.join(DATA, "actions.log"), "a", encoding="utf-8") as f: f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
    except OSError: pass

def read_log(n=300):
    try:
        with open(os.path.join(DATA, "actions.log"), encoding="utf-8") as f: return "".join(f.readlines()[-n:])
    except OSError: return ""

def run(args, check=True, encoding="oem", timeout=3600):
    r = subprocess.run(args, capture_output=True, creationflags=NOWIN, timeout=timeout, stdin=subprocess.DEVNULL)
    out = (r.stdout + r.stderr).decode(encoding, "replace").strip()
    if check and r.returncode: raise RuntimeError(f"{args[0]}: {out[-400:] or r.returncode}")
    return out

def ps(script, check=True):
    head = "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    return run(["powershell", "-NoProfile", "-NonInteractive", "-Command", head + script], check, "utf-8")

def is_admin():
    try: return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError): return False

def reg_read(path, name, default=""):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError: return default

def plan():
    out = run(["powercfg", "/getactivescheme"], False)
    guid, name = re.search(r"[0-9a-fA-F-]{36}", out), re.search(r"\((.+)\)", out)
    return (guid.group(0).lower() if guid else "", name.group(1) if name else "?")

def summary():
    cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    build = int(reg_read(cv, "CurrentBuildNumber", "0") or 0)
    name = reg_read(cv, "ProductName", platform.system())
    if build >= 22000: name = name.replace("Windows 10", "Windows 11")
    try: gpu = ps("(Get-CimInstance Win32_VideoController).Name -join ', '")
    except Exception: gpu = "?"
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + os.sep)
    return {"OS": f"{name} {reg_read(cv, 'DisplayVersion')}", "Build": str(build),
            "CPU": str(reg_read(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", platform.processor())).strip(),
            "GPU": gpu, "RAM": f"{psutil.virtual_memory().total / 2**30:.1f} GB",
            "Disk": f"{disk.free / 2**30:.0f} / {disk.total / 2**30:.0f} GB free"}

def snapshot():
    m = psutil.virtual_memory()
    return {"ram": round((m.total - m.available) / 2**30, 2), "procs": len(psutil.pids()), "plan": plan()[1], "time": time.strftime("%d.%m %H:%M")}

def heavy(n=8):
    items = []
    for p in psutil.process_iter(["name", "memory_info"]):
        if p.info["memory_info"]: items.append((p.info["memory_info"].rss / 2**20, p.info["name"] or "?", p.pid))
    return sorted(items, reverse=True)[:n]

def restore_point():
    drive = os.environ.get("SystemDrive", "C:")
    ps(f"Enable-ComputerRestore -Drive '{drive}\\'; Checkpoint-Computer -Description 'NovaOptimizer' "
       "-RestorePointType MODIFY_SETTINGS -WarningAction Stop")
    log("Restore point created")
