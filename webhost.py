import os, sys, ctypes, subprocess
from system_info import is_admin, reg_read

WEB = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "web")
GUID = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def elevate():
    if is_admin():
        return False
    args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, subprocess.list2cmdline(args), None, 1)
    return True


def has_webview2():
    import winreg

    if any(reg_read(base + GUID, "pv") for base in ("SOFTWARE\\WOW6432Node\\", "SOFTWARE\\")):
        return True
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software\\" + GUID) as k:
            return bool(winreg.QueryValueEx(k, "pv")[0])
    except OSError:
        return False


def show(title, page, api, **size):
    if not has_webview2():
        if (
            ctypes.windll.user32.MessageBoxW(
                None,
                "Нужен компонент Microsoft Edge WebView2 Runtime. Открыть страницу загрузки?\n\n"
                "Microsoft Edge WebView2 Runtime is required. Open the download page?",
                title,
                0x34,
            )
            == 6
        ):
            os.startfile("https://developer.microsoft.com/microsoft-edge/webview2/")
        return
    import webview

    api._window = webview.create_window(title, os.path.join(WEB, page), js_api=api, background_color="#081622", **size)
    webview.start(gui="edgechromium")
