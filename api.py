import os, subprocess, threading
import psutil
import i18n
import system_info as si
import tweaks as tw
import drivers as drv
import cleaner as cl

class Api:
    def __init__(self):
        i18n.LANG = si.load("config.json", {}).get("lang", "ru")
        self._window, self._lock, self._cancel = None, threading.Lock(), threading.Event()
        self._nodes, self._scanned, self._info = [], 0, None

    def _exclusive(self, fn):
        if not self._lock.acquire(blocking=False): raise RuntimeError(i18n.L("Дождитесь окончания текущей задачи.", "Wait for the current task."))
        try: return fn()
        finally: self._lock.release()

    def state(self):
        backup = si.load("backup.json", {})
        items = [{"id": t.id, "name": t.name, "impact": t.impact, "cat": t.category, "level": t.level, "risk": t.risk,
                  "on": t.check(), "backed": t.id in backup} for t in tw.TWEAKS if t.available()]
        ids = {t["id"] for t in items}
        return {"lang": i18n.LANG, "tweaks": items, "cats": {k: i18n.L(*v) for k, v in tw.CATS.items()},
                "presets": [{"key": k, "name": i18n.L(*p["name"]), "desc": i18n.L(*p["desc"]), "ids": [i for i in p["ids"] if i in ids]} for k, p in tw.PRESETS.items()]}

    def set_lang(self, lang):
        i18n.LANG = "en" if lang == "en" else "ru"
        si.save("config.json", {**si.load("config.json", {}), "lang": i18n.LANG})

    def summary(self):
        self._info = self._info or si.summary()
        return self._info

    def live(self):
        d = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + os.sep)
        return {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent, "disk": d.percent, "procs": len(psutil.pids())}

    def restore_point(self): return self._exclusive(si.restore_point)

    def apply(self, ids, restore=False):
        def work():
            before = si.snapshot()
            si.save("snapshot.json", before)
            if restore: si.restore_point()
            todo = [i for i in ids if i in tw.BY_ID and tw.BY_ID[i].available()]
            return {"errors": tw.apply_many(todo), "before": before, "after": si.snapshot()}
        return self._exclusive(work)

    def revert(self, ids):
        def work():
            backup = si.load("backup.json", {})
            todo = [i for i in ids if i in backup]
            return {"errors": tw.revert_many(todo), "count": len(todo)}
        return self._exclusive(work)

    def analyze(self):
        return {"info": self.summary(), "plan": si.plan()[1], "laptop": psutil.sensors_battery() is not None,
                "heavy": [{"mb": round(m), "name": n, "pid": p} for m, n, p in si.heavy()], "now": si.snapshot()}

    def compare(self): return {"before": si.load("snapshot.json", None), "after": si.snapshot()}
    def history(self):
        return {"items": [{"id": i, "name": tw.BY_ID[i].name, "time": e["time"]} for i, e in si.load("backup.json", {}).items() if i in tw.BY_ID], "log": si.read_log()}

    def drivers(self): return self._exclusive(drv.scan)
    def rescan(self): return self._exclusive(drv.rescan)
    def device_manager(self): drv.device_manager()
    def vendor(self, name): drv.open_vendor(name)

    # ---------- disk tree: the page only ever sends node numbers, never paths ----------
    def _pack(self, node, total):
        self._nodes.append(node)
        return {"id": len(self._nodes) - 1, "name": "" if node.other else os.path.basename(node.path) or node.path, "path": node.path,
                "size": node.size, "dir": node.is_dir, "other": node.other, "share": node.size / total if total else 0,
                "kids": bool(node.children), "locked": node.other or cl.protected(node.path, compress=True)}

    def pick_folder(self):
        import webview
        kind = getattr(webview, "FileDialog", None)
        found = self._window.create_file_dialog(kind.FOLDER if kind else webview.FOLDER_DIALOG)
        return os.path.normpath(found[0]) if found else None

    def scan(self, root=None):
        def work():
            self._cancel.clear()
            self._scanned = 0
            tree = cl.scan_tree(root or cl.DRIVE, self._cancel, lambda n: setattr(self, "_scanned", n))
            self._nodes = []
            return self._pack(tree, tree.size)
        return self._exclusive(work)

    def scanned(self): return self._scanned
    def cancel(self): self._cancel.set()
    def children(self, node_id):
        node = self._nodes[node_id]
        return [self._pack(c, node.size) for c in node.children[:300]]

    def explore(self, node_id):
        n = self._nodes[node_id]
        subprocess.Popen(["explorer", n.path] if n.is_dir or n.other else f'explorer /select,"{n.path}"')

    def _paths(self, ids): return sorted({self._nodes[i].path for i in ids if not self._nodes[i].other})
    def estimate(self, mode): return self._exclusive(lambda: cl.estimate(mode))

    def clean(self, mode, ids, confirmed=False):
        if mode not in ("light", "normal", "aggressive"): raise ValueError(mode)
        if mode == "aggressive" and not confirmed: raise RuntimeError(i18n.L("Нужно подтверждение.", "Confirmation required."))
        def work():
            freed, skipped, notes = cl.clean(mode, self._paths(ids) if mode == "aggressive" else ())
            return {"freed": freed, "skipped": skipped, "notes": notes}
        return self._exclusive(work)

    def compress(self, ids, undo=False):
        paths = self._paths(ids)
        paths = [p for p in paths if not any(p != q and p.startswith(q.rstrip("\\/") + os.sep) for q in paths)]
        def work():
            before, after, notes = cl.compress(paths, undo)
            return {"before": before, "after": after, "notes": notes}
        return self._exclusive(work)
