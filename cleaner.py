import ctypes
import fnmatch
import glob
import os
import stat
import sys
import time

import psutil

from i18n import L
from system_info import log, run

E = lambda v, d="": os.environ.get(v, d)
WIN, DRIVE = E("SystemRoot", r"C:\Windows"), E("SystemDrive", "C:") + os.sep
LOCAL, HOME = E("LOCALAPPDATA"), E("USERPROFILE")
MB = 2**20


def is_link(path):
    try:
        st = os.lstat(path)
    except OSError:
        return True
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def norm(p):
    return os.path.normcase(os.path.realpath(p)).rstrip("\\/")


def within(p, root):
    return p == root or p.startswith(root + os.sep)


def protected(path, compress=False):
    p = norm(path)
    if not p or len(os.path.splitdrive(p)[1]) <= 1:
        return True
    hard = [WIN] + [
        DRIVE + n
        for n in (
            "Boot",
            "EFI",
            "Recovery",
            "System Volume Information",
            "$Recycle.Bin",
            "bootmgr",
            "pagefile.sys",
            "hiberfil.sys",
            "swapfile.sys",
        )
    ]
    if not compress:
        hard += [E("ProgramFiles"), E("ProgramFiles(x86)"), E("ProgramData")]
    if any(h and within(p, norm(h)) for h in hard):
        return True
    if os.path.dirname(p) == norm(DRIVE + "Users"):
        return True
    keep = hard + [E("ProgramFiles"), E("ProgramData"), HOME, LOCAL, E("APPDATA"), os.path.dirname(sys.executable)]
    if not compress:
        keep += [
            os.path.join(HOME, n)
            for n in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "AppData", "OneDrive")
        ]
    return any(k and within(norm(k), p) for k in keep)


def _browsers():
    found = []
    for base in (r"\Google\Chrome\User Data", r"\Microsoft\Edge\User Data", r"\BraveSoftware\Brave-Browser\User Data"):
        for sub in ("Cache", "Code Cache", "GPUCache"):
            found += [(d, "*", 0) for d in glob.glob(glob.escape(LOCAL) + base + "\\*\\" + sub)]
    found += [(d, "*", 0) for d in glob.glob(glob.escape(LOCAL) + r"\Mozilla\Firefox\Profiles\*\cache2")]
    return found


def _wu_cache():
    return [(WIN + r"\SoftwareDistribution\Download", "*", 0)]


def _delivery():
    return [
        (WIN + r"\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache", "*", 0)
    ]


# id, name (ru, en), risk level, folders, services to stop
JUNK = [
    ("temp", ("Временные файлы пользователя", "User temporary files"), 0, lambda: [(E("TEMP"), "*", 24)], ()),
    (
        "thumbs",
        ("Кэш эскизов", "Thumbnail cache"),
        0,
        lambda: [(LOCAL + r"\Microsoft\Windows\Explorer", "thumbcache_*.db", 0)],
        (),
    ),
    (
        "dumps",
        ("Дампы и отчёты об ошибках", "Crash dumps and error reports"),
        0,
        lambda: [
            (LOCAL + r"\CrashDumps", "*", 72),
            (WIN + r"\Minidump", "*.dmp", 168),
            (E("ProgramData") + r"\Microsoft\Windows\WER\ReportArchive", "*", 168),
            (E("ProgramData") + r"\Microsoft\Windows\WER\ReportQueue", "*", 168),
        ],
        (),
    ),
    (
        "logs",
        ("Журналы обслуживания Windows", "Windows servicing logs"),
        0,
        lambda: [(WIN + r"\Logs\CBS", "*.cab", 168)],
        (),
    ),
    ("wintemp", ("Системная папка Temp", "System Temp folder"), 1, lambda: [(WIN + r"\Temp", "*", 24)], ()),
    ("browsers", ("Кэш браузеров", "Browser caches"), 1, _browsers, ()),
    ("recycle", ("Корзина", "Recycle Bin"), 1, None, ()),
    ("wu", ("Кэш Центра обновления", "Windows Update download cache"), 2, _wu_cache, ("wuauserv", "bits")),
    ("delivery", ("Оптимизация доставки", "Delivery Optimization cache"), 2, _delivery, ("dosvc",)),
    ("component", ("Очистка компонентов WinSxS", "WinSxS component cleanup"), 2, None, ()),
]
BY_JUNK = {j[0]: j for j in JUNK}
LEVELS = {"light": (0,), "normal": (0, 1), "aggressive": (0, 1, 2)}


def _usable(folders):
    return [x for x in folders if os.path.isabs(x[0]) and os.path.isdir(x[0]) and not is_link(x[0])]


def walk(root):
    try:
        with os.scandir(root) as it:
            entries = list(it)
    except OSError:
        return
    for e in entries:
        link = is_link(e.path)
        if not link and e.is_dir(follow_symlinks=False):
            yield from walk(e.path)
        yield e.path, link


def purge(path, pattern="*", age=0, dry=False):
    freed, skipped, limit = 0, 0, time.time() - age * 3600
    own = norm(sys._MEIPASS) if getattr(sys, "_MEIPASS", None) else None
    for p, link in walk(path):
        if link or (own and within(norm(p), own)):
            continue
        try:
            if os.path.isdir(p):
                if not dry and pattern == "*":
                    try:
                        os.rmdir(p)
                    except OSError:
                        pass
                continue
            st = os.stat(p)
            if not fnmatch.fnmatch(os.path.basename(p), pattern) or st.st_mtime > limit:
                continue
            if not dry:
                os.remove(p)
            freed += st.st_size
        except OSError:
            skipped += 1
    return freed, skipped


class _BinInfo(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("bytes", ctypes.c_longlong), ("items", ctypes.c_longlong)]


def recycle_size():
    info = _BinInfo(ctypes.sizeof(_BinInfo), 0, 0)
    try:
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) == 0:
            return info.bytes
    except (AttributeError, OSError):
        pass
    return 0


def junk_size(jid):
    _, _, _, folders, _ = BY_JUNK[jid]
    if jid == "recycle":
        return recycle_size()
    if folders is None:
        return None
    return sum(purge(*t, dry=True)[0] for t in _usable(folders()))


def junk_list():
    return [{"id": j[0], "name": L(*j[1]), "level": j[2], "size": junk_size(j[0])} for j in JUNK]


def _service_running(name):
    return "RUNNING" in run(["sc", "query", name], False)


def clean_junk(ids):
    freed, skipped, notes = 0, 0, []
    for jid in ids:
        if jid not in BY_JUNK:
            continue
        _, name, _, folders, services = BY_JUNK[jid]
        label = L(*name)
        if jid == "recycle":
            before = recycle_size()
            try:
                ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
                freed += before
            except (AttributeError, OSError) as e:
                notes.append(f"{label}: {e}")
            continue
        if jid == "component":
            try:
                run(["dism", "/Online", "/Cleanup-Image", "/StartComponentCleanup"], timeout=7200)
            except RuntimeError as e:
                notes.append(f"{label}: {e}")
            continue
        stopped = []
        for service in services:
            if _service_running(service):
                stopped.append(service)
                run(["net", "stop", service, "/y"], False)
        try:
            for t in _usable(folders()):
                f, s = purge(*t)
                freed, skipped = freed + f, skipped + s
        finally:
            for service in stopped:
                run(["net", "start", service], False)
    log(f"CLEAN {','.join(ids)}: {freed / MB:.1f} MB, skipped {skipped}")
    return freed, skipped, notes


def delete_paths(paths):
    freed, notes = 0, []
    for p in paths:
        if protected(p) or is_link(p):
            notes.append(L("Защищено: ", "Protected: ") + p)
            continue
        try:
            if os.path.isfile(p):
                size = os.path.getsize(p)
                os.remove(p)
                freed += size
            else:
                f, _ = purge(p)
                freed += f
                os.rmdir(p)
            log("DELETE " + p)
        except OSError as e:
            notes.append(f"{p}: {e.strerror}")
    return freed, notes


class Node:
    def __init__(self, path, size=0, is_dir=True, other=False):
        self.path, self.size, self.is_dir, self.other, self.children = path, size, is_dir, other, []


def scan_tree(root, cancel, progress):
    count = [0]

    def visit(path):
        node, rest = Node(path), 0
        try:
            with os.scandir(path) as it:
                for e in it:
                    if cancel.is_set():
                        break
                    try:
                        if is_link(e.path):
                            continue
                        if e.is_dir(follow_symlinks=False):
                            child = visit(e.path)
                        else:
                            size = e.stat(follow_symlinks=False).st_size
                            count[0] += 1
                            if not count[0] % 2000:
                                progress(count[0])
                            if size < MB:
                                rest += size
                                continue
                            child = Node(e.path, size, False)
                        node.children.append(child)
                        node.size += child.size
                    except OSError:
                        pass
        except OSError:
            pass
        if rest:
            node.children.append(Node(path, rest, False, True))
            node.size += rest
        node.children.sort(key=lambda n: n.size, reverse=True)
        return node

    return visit(root)


def disk_size(path):
    fn = ctypes.windll.kernel32.GetCompressedFileSizeW
    fn.restype = ctypes.c_ulong
    total = 0
    files = [(path, False)] if os.path.isfile(path) else walk(path)
    for p, link in files:
        if link or not os.path.isfile(p):
            continue
        high = ctypes.c_ulong(0)
        low = fn(p, ctypes.byref(high))
        if low != 0xFFFFFFFF:
            total += (high.value << 32) + low
    return total


def compress(paths, undo=False):
    before = after = 0
    notes = []
    ntfs = {p.mountpoint[:2].upper() for p in psutil.disk_partitions() if p.fstype == "NTFS"}
    for path in paths:
        if protected(path, compress=True) or is_link(path) or path[:2].upper() not in ntfs:
            notes.append("SKIP: " + path)
            continue
        try:
            before += disk_size(path)
            args = ["compact", "/u" if undo else "/c", "/a", "/i", "/q"]
            try:
                run(args + (["/s:" + path] if os.path.isdir(path) else [path]), timeout=None)
            except RuntimeError as e:
                notes.append(f"{path}: {e}")
            after += disk_size(path)
            log(f"{'UNCOMPRESS' if undo else 'COMPRESS'} {path}")
        except OSError as e:
            notes.append(f"{path}: {e}")
    return before, after, notes
