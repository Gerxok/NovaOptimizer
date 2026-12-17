import os, sys, shutil, threading, subprocess, ctypes
import psutil
import i18n
import system_info as si
from webhost import elevate, show

APP, EXE = "NovaOptimizer", "NovaOptimizer.exe"
PAYLOAD = os.path.join(getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")), EXE)
PF = os.environ.get("ProgramFiles", r"C:\Program Files")

def q(s): return "'" + s.replace("'", "''") + "'"

def shortcut(folder, exe):
    si.ps(f"$p=Join-Path ([Environment]::GetFolderPath('{folder}')) '{APP}.lnk';$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);"
          f"$s.TargetPath={q(exe)};$s.WorkingDirectory={q(os.path.dirname(exe))};$s.IconLocation={q(exe + ',0')};$s.Save()")

class SetupApi:
    def __init__(self):
        self._window, self._exe = None, ""
        self._status = {"step": "", "progress": 0, "done": False, "error": ""}

    def defaults(self): return {"path": os.path.join(PF, APP)}

    def browse(self):
        import webview
        kind = getattr(webview, "FileDialog", None)
        found = self._window.create_file_dialog(kind.FOLDER if kind else webview.FOLDER_DIALOG)
        return os.path.join(os.path.normpath(found[0]), APP) if found else None

    def space(self, path):
        p = os.path.abspath(path)
        while not os.path.exists(p) and os.path.dirname(p) != p: p = os.path.dirname(p)
        need = os.path.getsize(PAYLOAD) * 2 if os.path.isfile(PAYLOAD) else 100 * 2**20
        try: free = psutil.disk_usage(p).free
        except OSError: free = 0
        return {"free": free, "need": need}

    def install(self, path, opts, lang):
        i18n.LANG = lang
        L = i18n.L
        path = os.path.abspath(path.strip())
        if not os.path.isfile(PAYLOAD): raise RuntimeError(L("В установщике нет NovaOptimizer.exe", "NovaOptimizer.exe is missing from setup"))
        space = self.space(path)
        if space["free"] < space["need"]: raise RuntimeError(L("Недостаточно места на диске", "Not enough disk space"))
        safe = os.path.normcase(path).startswith(os.path.normcase(PF) + os.sep)
        exe = self._exe = os.path.join(path, EXE)

        def copy():
            os.makedirs(path, exist_ok=True)
            shutil.copyfile(PAYLOAD, exe)

        def autostart():
            if opts.get("auto") and safe: si.run(["schtasks", "/create", "/tn", APP, "/tr", f'"{exe}"', "/sc", "onlogon", "/rl", "highest", "/f"])
            else: si.run(["schtasks", "/delete", "/tn", APP, "/f"], False)

        steps = [(L("Копирование файлов", "Copying files"), copy),
                 (L("Сохранение языка", "Saving language"), lambda: si.save("config.json", {**si.load("config.json", {}), "lang": lang}))]
        if opts.get("desktop"): steps.append((L("Ярлык на Рабочем столе", "Desktop shortcut"), lambda: shortcut("CommonDesktopDirectory", exe)))
        if opts.get("start"): steps.append((L("Ярлык в меню «Пуск»", "Start menu shortcut"), lambda: shortcut("CommonPrograms", exe)))
        steps.append((L("Автозагрузка", "Autostart"), autostart))
        steps.append((L("Обновление значков", "Refreshing icons"), lambda: ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)))
        self._status = {"step": "", "progress": 0, "done": False, "error": ""}

        def work():
            try:
                for i, (name, fn) in enumerate(steps):
                    self._status.update(step=name, progress=i / len(steps))
                    fn()
                self._status.update(progress=1, done=True)
            except Exception as e:
                self._status["error"] = L("Закройте NovaOptimizer и повторите. ", "Close NovaOptimizer and retry. ") + str(e)
        threading.Thread(target=work, daemon=True).start()

    def status(self): return self._status

    def finish(self, launch):
        if launch and self._exe: subprocess.Popen([self._exe], env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        threading.Timer(0.2, self._window.destroy).start()

if __name__ == "__main__":
    if not elevate(): show("NovaOptimizer Setup", "setup.html", SetupApi(), width=760, height=540, resizable=False)
