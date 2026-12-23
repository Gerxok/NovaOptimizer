import os
import subprocess
import threading
import time
import psutil
import i18n
import system_info as si
import tweaks as tw
import drivers as drv
import cleaner as cl
import updater
from version import REPO, VERSION


class Api:
    def __init__(self):
        i18n.LANG = si.load("config.json", {}).get("lang", "ru")
        self._window, self._lock, self._cancel = None, threading.Lock(), threading.Event()
        self._nodes, self._scanned, self._info = [], 0, None

    def _exclusive(self, fn):
        if not self._lock.acquire(blocking=False):
            raise RuntimeError(i18n.L("Дождитесь окончания текущей задачи.", "Wait for the current task."))
        try:
            return fn()
        finally:
            self._lock.release()

    def state(self):
        backup = si.load("backup.json", {})
        items = [
            {
                "id": t.id,
                "name": t.name,
                "impact": t.impact,
                "cat": t.category,
                "level": t.level,
                "risk": t.risk,
                "on": t.check(),
                "backed": t.id in backup,
            }
            for t in tw.TWEAKS
            if t.available()
        ]
        ids = {t["id"] for t in items}
        return {
            "lang": i18n.LANG,
            "tweaks": items,
            "cats": {k: i18n.L(*v) for k, v in tw.CATS.items()},
            "presets": [
                {
                    "key": k,
                    "name": i18n.L(*p["name"]),
                    "desc": i18n.L(*p["desc"]),
                    "ids": [i for i in p["ids"] if i in ids],
                }
                for k, p in tw.PRESETS.items()
            ],
        }

    def set_lang(self, lang):
        i18n.LANG = "en" if lang == "en" else "ru"
        si.save("config.json", {**si.load("config.json", {}), "lang": i18n.LANG})

    def summary(self):
        self._info = self._info or si.summary()
        return self._info

    def live(self):
        d = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + os.sep)
        return {
            "cpu": psutil.cpu_percent(),
            "ram": psutil.virtual_memory().percent,
            "disk": d.percent,
            "procs": len(psutil.pids()),
        }

    def restore_point(self):
        return self._exclusive(si.restore_point)

    def apply(self, ids, label="", restore=False):
        def work():
            before = si.snapshot()
            si.save("snapshot.json", before)
            if restore:
                si.restore_point()
            todo = [i for i in ids if i in tw.BY_ID and tw.BY_ID[i].available() and not tw.BY_ID[i].check()]
            backup_before = set(si.load("backup.json", {}))
            errors = tw.apply_many(todo)
            done = [i for i in todo if i not in errors and i not in backup_before]
            if done:
                batches = si.load("history.json", [])
                batches.append(
                    {"id": int(time.time() * 1000), "name": label, "time": time.strftime("%Y-%m-%d %H:%M"), "ids": done}
                )
                si.save("history.json", batches)
            return {
                "errors": {tw.BY_ID[i].name: e for i, e in errors.items()},
                "applied": len(todo) - len(errors),
                "skipped": len(ids) - len(todo),
                "before": before,
                "after": si.snapshot(),
            }

        return self._exclusive(work)

    def revert(self, ids):
        def work():
            backup = si.load("backup.json", {})
            todo = [i for i in ids if i in backup]
            errors = tw.revert_many(todo)
            left = set(si.load("backup.json", {}))
            batches = []
            for batch in si.load("history.json", []):
                batch["ids"] = [i for i in batch["ids"] if i in left]
                if batch["ids"]:
                    batches.append(batch)
            si.save("history.json", batches)
            return {"errors": {tw.BY_ID[i].name: e for i, e in errors.items()}, "count": len(todo) - len(errors)}

        return self._exclusive(work)

    def revert_batch(self, batch_id):
        batch = next((b for b in si.load("history.json", []) if b["id"] == batch_id), None)
        return self.revert(batch["ids"] if batch else [])

    def revert_last(self):
        batches = si.load("history.json", [])
        return self.revert(batches[-1]["ids"] if batches else [])

    def analyze(self):
        return {
            "info": self.summary(),
            "plan": si.plan()[1],
            "laptop": psutil.sensors_battery() is not None,
            "heavy": [{"mb": round(m), "name": n, "pid": p} for m, n, p in si.heavy()],
            "now": si.snapshot(),
        }

    def compare(self):
        return {"before": si.load("snapshot.json", None), "after": si.snapshot()}

    def history(self):
        backup = si.load("backup.json", {})
        batches = []
        for batch in reversed(si.load("history.json", [])):
            ids = [i for i in batch["ids"] if i in tw.BY_ID and i in backup]
            if ids:
                batches.append(
                    {
                        "id": batch["id"],
                        "name": batch["name"],
                        "time": batch["time"],
                        "items": [{"id": i, "name": tw.BY_ID[i].name} for i in ids],
                    }
                )
        tracked = {i for b in batches for i in [x["id"] for x in b["items"]]}
        extra = [
            {"id": i, "name": tw.BY_ID[i].name, "time": e["time"]}
            for i, e in backup.items()
            if i in tw.BY_ID and i not in tracked
        ]
        return {"batches": batches, "other": extra, "log": si.read_log()}

    def drivers(self):
        return self._exclusive(drv.scan)

    def rescan(self):
        return self._exclusive(drv.rescan)

    def device_manager(self):
        drv.device_manager()

    def vendor(self, name):
        drv.open_vendor(name)

    def drives(self):
        found = []
        for p in psutil.disk_partitions():
            if p.fstype != "NTFS":
                continue
            try:
                usage = psutil.disk_usage(p.mountpoint)
            except OSError:
                continue
            found.append({"path": p.mountpoint, "total": usage.total, "free": usage.free})
        return found

    def junk(self):
        return self._exclusive(cl.junk_list)

    def clean(self, ids, confirmed=False):
        ids = [i for i in ids if i in cl.BY_JUNK]
        if any(cl.BY_JUNK[i][2] == 2 for i in ids) and not confirmed:
            raise RuntimeError(i18n.L("Нужно подтверждение.", "Confirmation required."))

        def work():
            freed, skipped, notes = cl.clean_junk(ids)
            return {"freed": freed, "skipped": skipped, "notes": notes}

        return self._exclusive(work)

    def _pack(self, node, total):
        self._nodes.append(node)
        return {
            "id": len(self._nodes) - 1,
            "name": "" if node.other else os.path.basename(node.path) or node.path,
            "path": node.path,
            "size": node.size,
            "dir": node.is_dir,
            "other": node.other,
            "share": node.size / total if total else 0,
            "kids": bool(node.children),
            "locked": node.other or cl.protected(node.path, compress=True),
            "nodelete": node.other or cl.protected(node.path),
        }

    def scan(self, root):
        if root not in {d["path"] for d in self.drives()}:
            raise ValueError(root)

        def work():
            self._cancel.clear()
            self._scanned = 0
            tree = cl.scan_tree(root, self._cancel, lambda n: setattr(self, "_scanned", n))
            self._nodes = []
            return self._pack(tree, tree.size)

        return self._exclusive(work)

    def scanned(self):
        return self._scanned

    def cancel(self):
        self._cancel.set()

    def children(self, node_id):
        node = self._nodes[node_id]
        return [self._pack(c, node.size) for c in node.children[:300]]

    def explore(self, node_id):
        n = self._nodes[node_id]
        subprocess.Popen(["explorer", n.path] if n.is_dir or n.other else f'explorer /select,"{n.path}"')

    def _paths(self, ids):
        return sorted({self._nodes[i].path for i in ids if not self._nodes[i].other})

    def delete(self, ids, confirmed=False):
        if not confirmed:
            raise RuntimeError(i18n.L("Нужно подтверждение.", "Confirmation required."))
        paths = self._paths(ids)
        paths = [p for p in paths if not any(p != q and p.startswith(q.rstrip("\\/") + os.sep) for q in paths)]

        def work():
            freed, notes = cl.delete_paths(paths)
            return {"freed": freed, "notes": notes}

        return self._exclusive(work)

    def compress(self, ids, undo=False):
        paths = self._paths(ids)
        paths = [p for p in paths if not any(p != q and p.startswith(q.rstrip("\\/") + os.sep) for q in paths)]

        def work():
            before, after, notes = cl.compress(paths, undo)
            return {"before": before, "after": after, "notes": notes}

        return self._exclusive(work)

    def admin(self):
        return si.is_admin()

    def version(self):
        return VERSION

    def check_update(self):
        info = updater.check()
        self._update = info
        return info

    def install_update(self):
        info = getattr(self, "_update", None)
        if not info or not info["available"]:
            raise RuntimeError(i18n.L("Обновление не найдено", "No update found"))
        setup = updater.download(info, lambda p: setattr(self, "_progress", p))
        updater.launch(setup)
        threading.Timer(0.5, self._window.destroy).start()

    def update_progress(self):
        return getattr(self, "_progress", 0)

    def open_page(self, url):
        if url.startswith(f"https://github.com/{REPO}/"):
            os.startfile(url)
