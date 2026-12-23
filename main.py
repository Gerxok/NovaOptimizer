import ctypes
from webhost import elevate, show


def main():
    if elevate():
        return
    ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\NovaOptimizer")
    if ctypes.windll.kernel32.GetLastError() == 183:
        return
    from api import Api

    show("NovaOptimizer", "index.html", Api(), width=1220, height=780, min_size=(980, 640))


if __name__ == "__main__":
    main()
