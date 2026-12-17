import os, sys, glob, time, ctypes, stat
import psutil
from system_info import run, ps, log

E = lambda v, d="": os.environ.get(v, d)
WIN, DRIVE = E("SystemRoot", r"C:\Windows"), E("SystemDrive", "C:") + os.sep
LOCAL, HOME = E("LOCALAPPDATA"), E("USERPROFILE")
MB = 2**20

def is_link(path):
    try: st = os.lstat(path)
    except OSError: return True
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)

def norm(p): return os.path.normcase(os.path.realpath(p)).rstrip("\\/")
def within(p, root): return p == root or p.startswith(root + os.sep)

def protected(path, compress=False):
    p = norm(path)
    if not p or len(os.path.splitdrive(p)[1]) <= 1: return True
    hard = [WIN] + [DRIVE + n for n in ("Boot", "EFI", "Recovery", "System Volume Information", "$Recycle.Bin", "bootmgr", "pagefile.sys", "hiberfil.sys", "swapfile.sys")]
    if not compress: hard += [E("ProgramFiles"), E("ProgramFiles(x86)"), E("ProgramData")]
    if any(h and within(p, norm(h)) for h in hard): return True
    if os.path.dirname(p) == norm(DRIVE + "Users"): return True
    keep = hard + [E("ProgramFiles"), E("ProgramData"), HOME, LOCAL, E("APPDATA"), os.path.dirname(sys.executable)]
    if not compress: keep += [os.path.join(HOME, n) for n in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "AppData", "OneDrive")]
    return any(k and within(norm(k), p) for k in keep)

def targets(mode):
    """(path, pattern, min_age_hours)"""
    t = [(E("TEMP"), "*", 24), (LOCAL + r"\Microsoft\Windows\Explorer", "thumbcache_*.db", 0),
         (LOCAL + r"\CrashDumps", "*", 72), (WIN + r"\Minidump", "*.dmp", 168), (WIN + r"\Logs\CBS", "*.cab", 168),
         (E("ProgramData") + r"\Microsoft\Windows\WER\ReportArchive", "*", 168), (E("ProgramData") + r"\Microsoft\Windows\WER\ReportQueue", "*", 168)]
    if mode != "light":
        t.append((WIN + r"\Temp", "*", 24))
        for base in (r"\Google\Chrome\User Data", r"\Microsoft\Edge\User Data", r"\BraveSoftware\Brave-Browser\User Data"):
            for sub in ("Cache", "Code Cache", "GPUCache"):
                t += [(d, "*", 0) for d in glob.glob(glob.escape(LOCAL) + base + "\\*\\" + sub)]
        t += [(d, "*", 0) for d in glob.glob(glob.escape(LOCAL) + r"\Mozilla\Firefox\Profiles\*\cache2")]
    return [x for x in t if os.path.isabs(x[0]) and os.path.isdir(x[0]) and not is_link(x[0])]

def walk(root):
    try:
        with os.scandir(root) as it: entries = list(it)
    except OSError: return
    for e in entries:
        link = is_link(e.path)
        if not link and e.is_dir(follow_symlinks=False): yield from walk(e.path)
        yield e.path, link

def purge(path, pattern="*", age=0, dry=False):
    import fnmatch
    freed, skipped, limit = 0, 0, time.time() - age * 3600
    own = norm(getattr(sys, "_MEIPASS", "")) if getattr(sys, "_MEIPASS", None) else None
    for p, link in walk(path):
        if link or (own and within(norm(p), own)): continue
        try:
            if os.path.isdir(p):
                if not dry and pattern == "*": os.rmdir(p)
                continue
            st = os.stat(p)
            if not fnmatch.fnmatch(os.path.basename(p), pattern) or st.st_mtime > limit: continue
            if not dry: os.remove(p)
            freed += st.st_size
        except OSError: skipped += os.path.isfile(p)
    return freed, skipped

def estimate(mode): return sum(purge(*t, dry=True)[0] for t in targets(mode))

def clean(mode, selected=()):
    freed, skipped, notes = 0, 0, []
    for t in targets(mode):
        f, s = purge(*t)
        freed, skipped = freed + f, skipped + s
    if mode != "light":
        try: ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        except (AttributeError, OSError) as e: notes.append(str(e))
    if mode == "aggressive":
        cache = WIN + r"\SoftwareDistribution\Download"
        running = []
        for s in ("wuauserv", "bits"):
            if "RUNNING" in run(["sc", "query", s], False): running.append(s)
            run(["net", "stop", s, "/y"], False)
        try:
            f, s = purge(cache)
            freed, skipped = freed + f, skipped + s
        finally:
            for s in running: run(["net", "start", s], False)
        for job in (lambda: ps("Delete-DeliveryOptimizationCache -Force"),
                    lambda: run(["dism", "/Online", "/Cleanup-Image", "/StartComponentCleanup"], timeout=7200)):
            try: job()
            except Exception as e: notes.append(str(e)[:200])
        for p in selected:
            if protected(p) or is_link(p):
                notes.append("PROTECTED: " + p)
                continue
            try:
                if os.path.isfile(p):
                    size = os.path.getsize(p)
                    os.remove(p)
                    freed += size
                else:
                    f, s = purge(p)
                    freed, skipped = freed + f, skipped + s
                    os.rmdir(p)
                log("DELETE " + p)
            except OSError as e: notes.append(f"{p}: {e.strerror}")
    log(f"CLEAN {mode}: {freed / MB:.1f} MB, skipped {skipped}")
    return freed, skipped, notes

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
                    if cancel.is_set(): break
                    try:
                        if is_link(e.path): continue
                        if e.is_dir(follow_symlinks=False): child = visit(e.path)
                        else:
                            size = e.stat(follow_symlinks=False).st_size
                            count[0] += 1
                            if not count[0] % 2000: progress(count[0])
                            if size < MB:
                                rest += size
                                continue
                            child = Node(e.path, size, False)
                        node.children.append(child)
                        node.size += child.size
                    except OSError: pass
        except OSError: pass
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
        if link or not os.path.isfile(p): continue
        high = ctypes.c_ulong(0)
        low = fn(p, ctypes.byref(high))
        if low != 0xFFFFFFFF: total += (high.value << 32) + low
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
            try: run(args + (["/s:" + path] if os.path.isdir(path) else [path]), timeout=None)
            except RuntimeError as e: notes.append(f"{path}: {e}")
            after += disk_size(path)
            log(f"{'UNCOMPRESS' if undo else 'COMPRESS'} {path}")
        except OSError as e: notes.append(f"{path}: {e}")
    return before, after, notes
