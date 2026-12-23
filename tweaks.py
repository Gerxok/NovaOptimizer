import re
import time
import winreg
from system_info import load, save, log, run, plan, reg_read
from i18n import L

HKLM, HKCU, W64 = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER, winreg.KEY_WOW64_64KEY


def _exists(hive, path):
    try:
        winreg.CloseKey(winreg.OpenKey(hive, path, 0, winreg.KEY_READ | W64))
        return True
    except FileNotFoundError:
        return False


class Reg:
    def __init__(self, hive, path, name, value):
        self.hive, self.path, self.name, self.value = hive, path, name, value
        self.key = f"{'HKLM' if hive == HKLM else 'HKCU'}\\{path}|{name}"

    def _query(self):
        try:
            with winreg.OpenKey(self.hive, self.path, 0, winreg.KEY_READ | W64) as k:
                return list(winreg.QueryValueEx(k, self.name))
        except FileNotFoundError:
            return [None, None]

    def get(self):
        parts, created = self.path.split("\\"), None
        for i in range(1, len(parts) + 1):
            if not _exists(self.hive, "\\".join(parts[:i])):
                created = i
                break
        value, kind = self._query()
        if isinstance(value, bytes):
            value = value.hex()
        return [value, kind, created]

    def ok(self):
        return self._query()[0] == self.value

    def _write(self, value, kind):
        with winreg.CreateKeyEx(self.hive, self.path, 0, winreg.KEY_SET_VALUE | W64) as k:
            winreg.SetValueEx(k, self.name, 0, kind, value)

    def set(self):
        self._write(self.value, winreg.REG_SZ if isinstance(self.value, str) else winreg.REG_DWORD)

    def restore(self, old):
        value, kind, created = old
        if value is not None:
            if kind == winreg.REG_BINARY:
                value = bytes.fromhex(value)
            return self._write(value, kind)
        try:
            with winreg.OpenKey(self.hive, self.path, 0, winreg.KEY_SET_VALUE | W64) as k:
                winreg.DeleteValue(k, self.name)
        except FileNotFoundError:
            pass
        if created:
            parts = self.path.split("\\")
            for i in range(len(parts), created - 1, -1):
                sub = "\\".join(parts[:i])
                try:
                    with winreg.OpenKey(self.hive, sub, 0, winreg.KEY_READ | W64) as k:
                        subkeys, values, _ = winreg.QueryInfoKey(k)
                    if subkeys or values:
                        break
                    winreg.DeleteKeyEx(self.hive, sub, W64, 0)
                except OSError:
                    break


class Svc(Reg):
    def __init__(self, service):
        super().__init__(HKLM, r"SYSTEM\CurrentControlSet\Services" + "\\" + service, "Start", 4)

    def exists(self):
        return _exists(self.hive, self.path)

    def set(self):
        if self.exists():
            super().set()

    def restore(self, old):
        if self.exists():
            super().restore(old)


class Power:
    key = "power"
    HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
    ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"

    def _own(self):
        return load("config.json", {}).get("power_copy", "")

    def get(self):
        return plan()[0]

    def ok(self):
        return plan()[0] in (self.HIGH, self.ULTIMATE, self._own())

    def _activate(self):
        try:
            run(["powercfg", "/setactive", self.HIGH])
            return
        except RuntimeError:
            pass
        if self._own():
            try:
                run(["powercfg", "/setactive", self._own()])
                return
            except RuntimeError:
                pass
        out = run(["powercfg", "/duplicatescheme", self.HIGH])
        guid = re.search(r"[0-9a-fA-F-]{36}", out)
        if not guid:
            raise RuntimeError(L("Схема питания недоступна на этом ПК", "Power scheme is not available on this PC"))
        config = load("config.json", {})
        config["power_copy"] = guid.group(0).lower()
        save("config.json", config)
        run(["powercfg", "/setactive", config["power_copy"]])

    def set(self):
        self._activate()

    def restore(self, old):
        if old:
            run(["powercfg", "/setactive", old])
        copy = self._own()
        if copy and copy != old:
            run(["powercfg", "/delete", copy], False)
            config = load("config.json", {})
            config.pop("power_copy", None)
            save("config.json", config)


class Hibernate:
    key = "hibernate"

    def get(self):
        return reg_read(r"SYSTEM\CurrentControlSet\Control\Power", "HibernateEnabled", 1)

    def ok(self):
        return self.get() == 0

    def set(self):
        run(["powercfg", "/h", "off"])

    def restore(self, old):
        run(["powercfg", "/h", "on" if old else "off"])


def nagle():
    base, ops = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces", []
    with winreg.OpenKey(HKLM, base, 0, winreg.KEY_READ | W64) as k:
        for i in range(winreg.QueryInfoKey(k)[0]):
            path = base + "\\" + winreg.EnumKey(k, i)
            ops += [Reg(HKLM, path, n, 1) for n in ("TcpAckFrequency", "TCPNoDelay")]
    return ops


CATS = {
    "all": ("Все", "All"),
    "fps": ("FPS и Игры", "FPS & Games"),
    "input": ("Задержка ввода (Input Lag)", "Input Lag"),
    "system": ("Система и Службы", "System & Services"),
    "net": ("Сеть", "Network"),
    "privacy": ("Приватность и Телеметрия", "Privacy & Telemetry"),
    "ui": ("Интерфейс", "Interface"),
}
RISKS = [("Безопасно", "Safe"), ("Умеренно", "Moderate"), ("Осторожно", "Caution")]


class Tweak:
    def __init__(self, tid, cat, risk, ru, en, iru, ien, ops):
        self.id, self.category, self.level, self._n, self._i, self._ops = tid, cat, risk, (ru, en), (iru, ien), ops

    name = property(lambda s: L(*s._n))
    impact = property(lambda s: L(*s._i))
    risk = property(lambda s: L(*RISKS[s.level]))

    def ops(self):
        return self._ops() if callable(self._ops) else self._ops

    def available(self):
        if self.id in WIN11 and build() < 22000:
            return False
        ops = self.ops() if not callable(self._ops) else []
        return not ops or all(not isinstance(o, Svc) or o.exists() for o in ops)

    def check(self):
        try:
            ops = self.ops()
            return bool(ops) and all(o.ok() for o in ops)
        except Exception:
            return False

    def apply(self):
        if self.check():
            return
        backup, ops = load("backup.json", {}), self.ops()
        fresh = self.id not in backup
        entry = backup.setdefault(self.id, {"time": time.strftime("%Y-%m-%d %H:%M"), "values": {}})
        for o in ops:
            entry["values"].setdefault(o.key, o.get())
        save("backup.json", backup)
        try:
            for o in ops:
                o.set()
        except Exception:
            if fresh:
                self.revert()
            raise
        if not self.check():
            if fresh:
                self.revert()
            raise RuntimeError(L("значение не изменилось", "the value did not change"))
        log(f"APPLY {self.id}")

    def revert(self):
        backup = load("backup.json", {})
        if self.id not in backup:
            return False
        values = backup[self.id]["values"]
        for o in reversed(self.ops()):
            if o.key in values:
                o.restore(values[o.key])
        del backup[self.id]
        save("backup.json", backup)
        log(f"REVERT {self.id}")
        return True


CV = r"Software\Microsoft\Windows\CurrentVersion"
ADV = CV + r"\Explorer\Advanced"
MM = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"
POL = r"SOFTWARE\Policies\Microsoft"
CCS = r"SYSTEM\CurrentControlSet"


def svc(name):
    return Svc(name)


def acc(name, flags):
    return Reg(HKCU, "Control Panel\\Accessibility\\" + name, "Flags", flags)


T = Tweak

TWEAKS = [
    T(
        "game_mode",
        "fps",
        0,
        "Включить Game Mode",
        "Enable Game Mode",
        "Приоритет ресурсов для игры",
        "Prioritizes the running game",
        [Reg(HKCU, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1)],
    ),
    T(
        "game_dvr",
        "fps",
        0,
        "Отключить фоновую запись Game DVR",
        "Disable Game DVR recording",
        "Снижает нагрузку в играх; запись клипов перестанет работать",
        "Less overhead; clip recording stops",
        [
            Reg(HKCU, r"System\GameConfigStore", "GameDVR_Enabled", 0),
            Reg(HKCU, CV + r"\GameDVR", "AppCaptureEnabled", 0),
        ],
    ),
    T(
        "dvr_policy",
        "fps",
        1,
        "Запретить Game DVR политикой",
        "Block Game DVR by policy",
        "Отключает захват для всех пользователей",
        "Disables capture for all users",
        [Reg(HKLM, POL + r"\Windows\GameDVR", "AllowGameDVR", 0)],
    ),
    T(
        "hags",
        "fps",
        1,
        "Аппаратное планирование GPU",
        "Hardware GPU scheduling",
        "Эффект зависит от GPU; нужна перезагрузка",
        "GPU dependent; reboot required",
        [Reg(HKLM, CCS + r"\Control\GraphicsDrivers", "HwSchMode", 2)],
    ),
    T(
        "games_prio",
        "fps",
        1,
        "Приоритет игровых потоков MMCSS",
        "MMCSS game priority",
        "Небольшой эффект в играх с MMCSS",
        "Small effect in MMCSS games",
        [
            Reg(HKLM, MM + r"\Tasks\Games", "GPU Priority", 8),
            Reg(HKLM, MM + r"\Tasks\Games", "Priority", 6),
            Reg(HKLM, MM + r"\Tasks\Games", "Scheduling Category", "High"),
        ],
    ),
    T(
        "responsiveness",
        "fps",
        1,
        "Меньше резерва CPU для фона",
        "Lower background CPU reserve",
        "SystemResponsiveness = 10",
        "SystemResponsiveness = 10",
        [Reg(HKLM, MM, "SystemResponsiveness", 10)],
    ),
    T(
        "power_high",
        "fps",
        1,
        "План «Высокая производительность»",
        "High performance power plan",
        "Выше частоты, но больше расход энергии",
        "Higher clocks, more power draw",
        [Power()],
    ),
    T(
        "power_throttle",
        "fps",
        2,
        "Отключить Power Throttling",
        "Disable Power Throttling",
        "Расходует батарею ноутбука",
        "Drains laptop battery",
        [Reg(HKLM, CCS + r"\Control\Power\PowerThrottling", "PowerThrottlingOff", 1)],
    ),
    T(
        "mouse_accel",
        "input",
        0,
        "Отключить ускорение мыши",
        "Disable mouse acceleration",
        "Предсказуемое прицеливание; после перезахода",
        "Consistent aim; after sign-out",
        [Reg(HKCU, r"Control Panel\Mouse", n, "0") for n in ("MouseSpeed", "MouseThreshold1", "MouseThreshold2")],
    ),
    T(
        "kbd_repeat",
        "input",
        0,
        "Быстрый автоповтор клавиш",
        "Fast key repeat",
        "Минимальная задержка повтора",
        "Shortest repeat delay",
        [
            Reg(HKCU, r"Control Panel\Keyboard", "KeyboardDelay", "0"),
            Reg(HKCU, r"Control Panel\Keyboard", "KeyboardSpeed", "31"),
        ],
    ),
    T(
        "sticky",
        "input",
        0,
        "Отключить залипание по горячей клавише",
        "Disable Sticky Keys shortcut",
        "Нет всплывающих окон в играх",
        "No popups in games",
        [acc("StickyKeys", "506")],
    ),
    T(
        "filterkeys",
        "input",
        0,
        "Отключить фильтрацию по горячей клавише",
        "Disable Filter Keys shortcut",
        "Нет случайной задержки клавиш",
        "No accidental key delay",
        [acc("Keyboard Response", "122")],
    ),
    T(
        "togglekeys",
        "input",
        0,
        "Отключить озвучку переключателей",
        "Disable Toggle Keys shortcut",
        "Нет лишних сигналов",
        "No extra beeps",
        [acc("ToggleKeys", "58")],
    ),
    T(
        "win32prio",
        "input",
        1,
        "Приоритет активного окна",
        "Foreground priority boost",
        "Win32PrioritySeparation = 0x26",
        "Win32PrioritySeparation = 0x26",
        [Reg(HKLM, CCS + r"\Control\PriorityControl", "Win32PrioritySeparation", 38)],
    ),
    T(
        "menu_delay",
        "input",
        0,
        "Мгновенные меню",
        "Instant menus",
        "Меню открываются быстрее",
        "Menus open faster",
        [Reg(HKCU, r"Control Panel\Desktop", "MenuShowDelay", "20")],
    ),
    T(
        "startup_delay",
        "system",
        0,
        "Без задержки автозагрузки",
        "No startup delay",
        "Программы стартуют сразу после входа",
        "Startup apps launch at once",
        [Reg(HKCU, CV + r"\Explorer\Serialize", "StartupDelayInMSec", 0)],
    ),
    T(
        "bg_apps",
        "system",
        1,
        "Отключить фоновые UWP-приложения",
        "Disable background UWP apps",
        "Меньше фона; возможны пропуски уведомлений (в основном Win10)",
        "May miss notifications (mostly Win10)",
        [Reg(HKCU, CV + r"\BackgroundAccessApplications", "GlobalUserDisabled", 1)],
    ),
    T(
        "hibernate",
        "system",
        2,
        "Отключить гибернацию",
        "Disable hibernation",
        "Освобождает место; пропадёт быстрый запуск",
        "Frees space; no Fast Startup",
        [Hibernate()],
    ),
    T(
        "sysmain",
        "system",
        2,
        "Отключить SysMain",
        "Disable SysMain",
        "Только если грузит диск; после перезагрузки",
        "Only if it hogs disk; after reboot",
        [svc("SysMain")],
    ),
    T(
        "wsearch",
        "system",
        2,
        "Отключить индексацию поиска",
        "Disable search indexing",
        "Поиск файлов станет медленным",
        "File search gets slow",
        [svc("WSearch")],
    ),
    T(
        "maps",
        "system",
        0,
        "Отключить службу карт",
        "Disable Maps service",
        "Не нужна без офлайн-карт",
        "Unneeded without offline maps",
        [svc("MapsBroker")],
    ),
    T(
        "longpaths",
        "system",
        0,
        "Длинные пути NTFS",
        "Enable long paths",
        "Пути длиннее 260 символов",
        "Paths over 260 characters",
        [Reg(HKLM, CCS + r"\Control\FileSystem", "LongPathsEnabled", 1)],
    ),
    T(
        "net_throttle",
        "net",
        1,
        "Отключить сетевой троттлинг",
        "Disable network throttling",
        "Может помочь при мультимедиа-нагрузке",
        "May help under media load",
        [Reg(HKLM, MM, "NetworkThrottlingIndex", 0xFFFFFFFF)],
    ),
    T(
        "nagle",
        "net",
        2,
        "Отключить алгоритм Нейгла",
        "Disable Nagle algorithm",
        "Только для части TCP-игр; больше мелких пакетов",
        "Some TCP games only; more small packets",
        nagle,
    ),
    T(
        "p2p",
        "net",
        0,
        "Не раздавать обновления (P2P)",
        "No P2P update sharing",
        "Экономит исходящий трафик",
        "Saves upload bandwidth",
        [Reg(HKLM, POL + r"\Windows\DeliveryOptimization", "DODownloadMode", 0)],
    ),
    T(
        "llmnr",
        "net",
        1,
        "Отключить LLMNR",
        "Disable LLMNR",
        "Безопаснее; имена в старых LAN могут не находиться",
        "Safer; old LAN names may fail",
        [Reg(HKLM, POL + r"\Windows NT\DNSClient", "EnableMulticast", 0)],
    ),
    T(
        "telemetry",
        "privacy",
        1,
        "Минимум телеметрии",
        "Minimize telemetry",
        "Home/Pro сохраняют обязательные данные",
        "Home/Pro still send required data",
        [Reg(HKLM, POL + r"\Windows\DataCollection", "AllowTelemetry", 0)],
    ),
    T(
        "diagtrack",
        "privacy",
        1,
        "Отключить службу DiagTrack",
        "Disable DiagTrack service",
        "После перезагрузки",
        "After reboot",
        [svc("DiagTrack")],
    ),
    T(
        "adid",
        "privacy",
        0,
        "Отключить рекламный ID",
        "Disable advertising ID",
        "Меньше персональной рекламы",
        "Fewer targeted ads",
        [Reg(HKCU, CV + r"\AdvertisingInfo", "Enabled", 0)],
    ),
    T(
        "tips",
        "privacy",
        0,
        "Отключить советы и рекламу",
        "Disable tips and suggestions",
        "Без навязанных приложений",
        "No pushed apps",
        [
            Reg(HKCU, CV + r"\ContentDeliveryManager", n, 0)
            for n in ("SubscribedContent-338389Enabled", "SystemPaneSuggestionsEnabled", "SilentInstalledAppsEnabled")
        ],
    ),
    T(
        "activity",
        "privacy",
        0,
        "Отключить историю действий",
        "Disable activity history",
        "Активность не публикуется",
        "Activity is not published",
        [Reg(HKLM, POL + r"\Windows\System", n, 0) for n in ("EnableActivityFeed", "PublishUserActivities")],
    ),
    T(
        "bing",
        "privacy",
        0,
        "Убрать веб-результаты из поиска",
        "No web results in Search",
        "Только локальный поиск",
        "Local search only",
        [Reg(HKCU, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 1)],
    ),
    T(
        "tailored",
        "privacy",
        0,
        "Отключить персональные предложения",
        "Disable tailored experiences",
        "Диагностика не идёт на рекламу",
        "No diagnostic-based offers",
        [Reg(HKCU, CV + r"\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 0)],
    ),
    T(
        "extensions",
        "ui",
        0,
        "Показывать расширения файлов",
        "Show file extensions",
        "Проще заметить подделку",
        "Easier to spot fakes",
        [Reg(HKCU, ADV, "HideFileExt", 0)],
    ),
    T(
        "thispc",
        "ui",
        0,
        "Проводник открывает «Этот компьютер»",
        "Explorer opens This PC",
        "Удобная навигация",
        "Easier navigation",
        [Reg(HKCU, ADV, "LaunchTo", 1)],
    ),
    T(
        "transparency",
        "ui",
        0,
        "Отключить прозрачность",
        "Disable transparency",
        "Чуть меньше нагрузка на GPU",
        "Slightly less GPU load",
        [Reg(HKCU, CV + r"\Themes\Personalize", "EnableTransparency", 0)],
    ),
    T(
        "animations",
        "ui",
        0,
        "Отключить анимации окон",
        "Disable window animations",
        "После перезахода",
        "After sign-out",
        [Reg(HKCU, r"Control Panel\Desktop\WindowMetrics", "MinAnimate", "0"), Reg(HKCU, ADV, "TaskbarAnimations", 0)],
    ),
    T(
        "classic_menu",
        "ui",
        1,
        "Классическое контекстное меню (Win11)",
        "Classic context menu (Win11)",
        "После перезапуска Проводника",
        "After Explorer restart",
        [Reg(HKCU, r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32", "", "")],
    ),
    T(
        "widgets",
        "ui",
        0,
        "Отключить виджеты",
        "Disable widgets",
        "Меньше фоновых процессов",
        "Fewer background processes",
        [Reg(HKLM, POL + r"\Dsh", "AllowNewsAndInterests", 0)],
    ),
]


def R(path, name, value, hive=HKCU):
    return Reg(hive, path, name, value)


def M(path, name, value):
    return Reg(HKLM, path, name, value)


def CDM(*names):
    return [R(CV + r"\ContentDeliveryManager", n, 0) for n in names]


MOUSE, DESK = r"Control Panel\Mouse", r"Control Panel\Desktop"
EXP, SEARCH, PERS = CV + r"\Explorer", CV + r"\SearchSettings", CV + r"\Themes\Personalize"
WPOL = POL + r"\Windows"

TWEAKS += [
    T(
        "cortana",
        "privacy",
        0,
        "Отключить Cortana",
        "Disable Cortana",
        "Политика поиска, действует на старых сборках",
        "Search policy, older builds",
        [M(WPOL + r"\Windows Search", "AllowCortana", 0)],
    ),
    T(
        "location",
        "privacy",
        1,
        "Отключить геолокацию",
        "Disable location",
        "Карты и погода не узнают, где вы",
        "Maps and weather lose your location",
        [M(WPOL + r"\LocationAndSensors", "DisableLocation", 1)],
    ),
    T(
        "feedback",
        "privacy",
        0,
        "Не спрашивать отзывы",
        "No feedback prompts",
        "Windows не будет просить оценку",
        "Windows stops asking for ratings",
        [
            R(r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 0),
            M(WPOL + r"\DataCollection", "DoNotShowFeedbackNotifications", 1),
        ],
    ),
    T(
        "inking",
        "privacy",
        0,
        "Не собирать ввод и рукописный текст",
        "No typing and inking collection",
        "Личный словарь не пополняется из набора",
        "Stops building a dictionary from typing",
        [
            R(r"Software\Microsoft\InputPersonalization", n, 1)
            for n in ("RestrictImplicitInkCollection", "RestrictImplicitTextCollection")
        ],
    ),
    T(
        "typing_insights",
        "privacy",
        0,
        "Отключить анализ набора",
        "Disable typing insights",
        "Данные о наборе не отправляются",
        "Typing data is not sent",
        [R(r"Software\Microsoft\Input\TIPC", "Enabled", 0)],
    ),
    T(
        "speech",
        "privacy",
        0,
        "Отключить онлайн-распознавание речи",
        "Disable online speech",
        "Голос не уходит на серверы; диктовка ограничена",
        "Voice stays local; dictation is limited",
        [R(r"Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy", "HasAccepted", 0)],
    ),
    T(
        "lang_list",
        "privacy",
        0,
        "Скрыть список языков от сайтов",
        "Hide language list from sites",
        "Меньше данных для отслеживания",
        "Less fingerprinting data",
        [R(r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", 1)],
    ),
    T(
        "track_progs",
        "privacy",
        0,
        "Не отслеживать запуск программ",
        "Don't track app launches",
        "Пропадёт список «часто используемые»",
        "Removes the most used list",
        [R(ADV, "Start_TrackProgs", 0)],
    ),
    T(
        "copilot",
        "privacy",
        0,
        "Отключить Windows Copilot",
        "Disable Windows Copilot",
        "Для встроенной боковой панели старых сборок",
        "For the built-in sidebar on older builds",
        [R(r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", 1)],
    ),
    T(
        "recall",
        "privacy",
        0,
        "Запретить снимки Recall",
        "Block Recall snapshots",
        "Windows не сохраняет снимки экрана",
        "Windows keeps no screen snapshots",
        [M(WPOL + r"\WindowsAI", "DisableAIDataAnalysis", 1)],
    ),
    T(
        "cloud_clip",
        "privacy",
        0,
        "Не синхронизировать буфер обмена",
        "No clipboard sync",
        "Буфер остаётся на этом ПК",
        "Clipboard stays on this PC",
        [M(WPOL + r"\System", "AllowCrossDeviceClipboard", 0)],
    ),
    T(
        "lock_ads",
        "privacy",
        0,
        "Убрать рекламу с экрана блокировки",
        "No lock screen ads",
        "Без подсказок поверх обоев",
        "No tips over the wallpaper",
        CDM("RotatingLockScreenOverlayEnabled", "SubscribedContent-338387Enabled"),
    ),
    T(
        "settings_ads",
        "privacy",
        0,
        "Убрать предложения в Параметрах",
        "No suggestions in Settings",
        "Без рекомендаций Microsoft",
        "No Microsoft promos",
        CDM("SubscribedContent-338393Enabled", "SubscribedContent-353694Enabled", "SubscribedContent-353696Enabled"),
    ),
    T(
        "ceip",
        "privacy",
        0,
        "Выйти из программы улучшения",
        "Opt out of CEIP",
        "Статистика использования не собирается",
        "No usage statistics",
        [M(POL + r"\SQMClient\Windows", "CEIPEnable", 0)],
    ),
    T(
        "appcompat",
        "privacy",
        0,
        "Отключить телеметрию совместимости",
        "Disable app telemetry",
        "Меньше фоновых отчётов",
        "Fewer background reports",
        [M(WPOL + r"\AppCompat", "AITEnable", 0)],
    ),
    T(
        "wer",
        "privacy",
        1,
        "Не отправлять отчёты об ошибках",
        "Disable error reporting",
        "Сбои не уходят в Microsoft",
        "Crashes are not reported",
        [M(r"SOFTWARE\Microsoft\Windows\Windows Error Reporting", "Disabled", 1)],
    ),
    T(
        "search_history",
        "privacy",
        0,
        "Не хранить историю поиска",
        "No search history",
        "Поиск не запоминает запросы",
        "Searches are not remembered",
        [R(SEARCH, "IsDeviceSearchHistoryEnabled", 0)],
    ),
    T(
        "cloud_search",
        "privacy",
        0,
        "Отключить облачный поиск",
        "Disable cloud search",
        "Без результатов из OneDrive и почты",
        "No OneDrive or mail results",
        [R(SEARCH, n, 0) for n in ("IsMSACloudSearchEnabled", "IsAADCloudSearchEnabled")],
    ),
    T(
        "dmwap",
        "privacy",
        1,
        "Отключить службу WAP Push",
        "Disable WAP Push service",
        "Часть телеметрии; после перезагрузки",
        "Telemetry helper; after reboot",
        [svc("dmwappushservice")],
    ),
    T(
        "fse",
        "fps",
        1,
        "Классический полный экран",
        "Classic fullscreen",
        "Отключает оптимизации полноэкранного режима",
        "Turns off fullscreen optimizations",
        [
            R(r"System\GameConfigStore", "GameDVR_FSEBehaviorMode", 2),
            R(r"System\GameConfigStore", "GameDVR_HonorUserFSEBehaviorMode", 1),
        ],
    ),
    T(
        "gamebar",
        "fps",
        0,
        "Убрать всплытие Game Bar",
        "No Game Bar popups",
        "Кнопка геймпада не открывает панель",
        "Controller button stays in game",
        [R(r"Software\Microsoft\GameBar", n, 0) for n in ("ShowStartupPanel", "UseNexusForGameBarEnabled")],
    ),
    T(
        "games_sfio",
        "fps",
        1,
        "Высокий приоритет диска для игр",
        "High disk priority for games",
        "Профиль MMCSS Games",
        "MMCSS Games profile",
        [M(MM + r"\Tasks\Games", "SFIO Priority", "High")],
    ),
    T(
        "timer_res",
        "fps",
        2,
        "Глобальное разрешение таймера",
        "Global timer resolution",
        "Windows 11; выше расход энергии",
        "Windows 11; more power draw",
        [M(CCS + r"\Control\Session Manager\kernel", "GlobalTimerResolutionRequests", 1)],
    ),
    T(
        "edge_boost",
        "fps",
        1,
        "Не держать Edge в фоне",
        "Keep Edge out of background",
        "Edge покажет «управляется организацией»",
        "Edge will say it is managed",
        [M(POL + r"\Edge", n, 0) for n in ("StartupBoostEnabled", "BackgroundModeEnabled")],
    ),
    T(
        "hover",
        "input",
        0,
        "Быстрые всплывающие подсказки",
        "Faster hover",
        "Наведение срабатывает за 100 мс",
        "Hover reacts in 100 ms",
        [R(MOUSE, "MouseHoverTime", "100")],
    ),
    T(
        "mousekeys",
        "input",
        0,
        "Отключить управление мышью с клавиатуры",
        "Disable Mouse Keys shortcut",
        "Нет случайного включения",
        "No accidental activation",
        [acc("MouseKeys", "58")],
    ),
    T(
        "contrast_key",
        "input",
        0,
        "Отключить клавиши высокой контрастности",
        "Disable High Contrast shortcut",
        "Alt+Shift+PrtScn не мешает",
        "Alt+Shift+PrtScn does nothing",
        [acc("HighContrast", "4194")],
    ),
    T(
        "lang_hotkey",
        "input",
        1,
        "Отключить смену раскладки Ctrl+Shift",
        "Disable layout hotkeys",
        "Раскладка меняется через Win+Пробел",
        "Switch layouts with Win+Space",
        [R(r"Keyboard Layout\Toggle", n, "3") for n in ("Hotkey", "Language Hotkey", "Layout Hotkey")],
    ),
    T(
        "restart_apps",
        "system",
        0,
        "Не открывать программы после перезагрузки",
        "Don't reopen apps after reboot",
        "Чистый старт системы",
        "A clean start",
        [R(r"Software\Microsoft\Windows NT\CurrentVersion\Winlogon", "RestartApps", 0)],
    ),
    T(
        "verbose",
        "system",
        0,
        "Подробные сообщения при запуске",
        "Verbose boot messages",
        "Видно, что именно тормозит вход",
        "Shows what slows sign-in",
        [M(CV + r"\Policies\System", "VerboseStatus", 1)],
    ),
    T(
        "bsod",
        "system",
        1,
        "Не перезагружаться при синем экране",
        "No auto reboot on BSOD",
        "Код ошибки можно прочитать",
        "Lets you read the error code",
        [M(CCS + r"\Control\CrashControl", "AutoReboot", 0)],
    ),
    T(
        "shutdown",
        "system",
        1,
        "Быстрее завершать зависшее",
        "Close hung apps faster",
        "Несохранённое может пропасть",
        "Unsaved work may be lost",
        [R(DESK, "WaitToKillAppTimeout", "5000"), R(DESK, "HungAppTimeout", "3000")],
    ),
    T(
        "last_access",
        "system",
        1,
        "Не писать время доступа NTFS",
        "No NTFS last access time",
        "Чуть меньше записей на диск",
        "Slightly fewer disk writes",
        [M(CCS + r"\Control\FileSystem", "NtfsDisableLastAccessUpdate", 0x80000001)],
    ),
    T(
        "autoplay",
        "system",
        0,
        "Отключить автозапуск носителей",
        "Disable AutoPlay",
        "Флешки не открываются сами",
        "Drives don't open by themselves",
        [R(EXP + r"\AutoplayHandlers", "DisableAutoplay", 1)],
    ),
    T(
        "ducking",
        "system",
        0,
        "Не приглушать звук при звонках",
        "No volume ducking",
        "Игры не стихают во время связи",
        "Games stay loud during calls",
        [R(r"Software\Microsoft\Multimedia\Audio", "UserDuckingPreference", 3)],
    ),
    T(
        "storage_sense",
        "system",
        0,
        "Включить контроль памяти",
        "Enable Storage Sense",
        "Windows сама убирает временные файлы",
        "Windows cleans temp files",
        [R(CV + r"\StorageSense\Parameters\StoragePolicy", "01", 1)],
    ),
    T(
        "retail",
        "system",
        0,
        "Отключить демо-режим магазина",
        "Disable Retail Demo",
        "Нужен только витринным ПК",
        "Only for store displays",
        [svc("RetailDemo")],
    ),
    T(
        "fax",
        "system",
        0,
        "Отключить факс",
        "Disable Fax",
        "Если не отправляете факсы",
        "If you never fax",
        [svc("Fax")],
    ),
    T(
        "remote_reg",
        "system",
        0,
        "Отключить удалённый реестр",
        "Disable Remote Registry",
        "Закрывает лишний доступ по сети",
        "Closes a network door",
        [svc("RemoteRegistry")],
    ),
    T(
        "xbox",
        "system",
        2,
        "Отключить службы Xbox",
        "Disable Xbox services",
        "Game Pass и облачные сохранения сломаются",
        "Breaks Game Pass and cloud saves",
        [svc(n) for n in ("XblAuthManager", "XblGameSave", "XboxNetApiSvc", "XboxGipSvc")],
    ),
    T(
        "remote_assist",
        "net",
        0,
        "Отключить удалённый помощник",
        "Disable Remote Assistance",
        "К ПК нельзя подключиться по приглашению",
        "No assistance invitations",
        [M(CCS + r"\Control\Remote Assistance", "fAllowToGetHelp", 0)],
    ),
    T(
        "smb1",
        "net",
        1,
        "Отключить сервер SMB1",
        "Disable SMB1 server",
        "Старый уязвимый протокол",
        "Old vulnerable protocol",
        [M(CCS + r"\Services\LanmanServer\Parameters", "SMB1", 0)],
    ),
    T(
        "mdns",
        "net",
        2,
        "Отключить mDNS",
        "Disable mDNS",
        "Могут пропасть сетевые принтеры и трансляция",
        "Network printers and casting may vanish",
        [M(CCS + r"\Services\Dnscache\Parameters", "EnableMDNS", 0)],
    ),
    T(
        "dark",
        "ui",
        0,
        "Тёмная тема",
        "Dark theme",
        "Для приложений и системы",
        "Apps and system",
        [R(PERS, n, 0) for n in ("AppsUseLightTheme", "SystemUsesLightTheme")],
    ),
    T(
        "hidden",
        "ui",
        0,
        "Показывать скрытые файлы",
        "Show hidden files",
        "Видно всё содержимое папок",
        "See everything in folders",
        [R(ADV, "Hidden", 1)],
    ),
    T(
        "taskview",
        "ui",
        0,
        "Убрать «Представление задач»",
        "Hide Task View button",
        "Win+Tab работает как прежде",
        "Win+Tab still works",
        [R(ADV, "ShowTaskViewButton", 0)],
    ),
    T(
        "searchbox",
        "ui",
        0,
        "Убрать поиск с панели задач",
        "Hide taskbar search",
        "Поиск открывается из «Пуска»",
        "Search from Start",
        [R(CV + r"\Search", "SearchboxTaskbarMode", 0)],
    ),
    T(
        "task_left",
        "ui",
        0,
        "«Пуск» слева (Win11)",
        "Left aligned Start (Win11)",
        "Как в Windows 10",
        "Like Windows 10",
        [R(ADV, "TaskbarAl", 0)],
    ),
    T(
        "chat",
        "ui",
        0,
        "Убрать значок чата (Win11)",
        "Hide Chat icon (Win11)",
        "Чище панель задач",
        "Cleaner taskbar",
        [R(ADV, "TaskbarMn", 0)],
    ),
    T(
        "end_task",
        "ui",
        0,
        "«Снять задачу» на панели (Win11)",
        "End task on taskbar (Win11)",
        "Закрытие зависших программ из меню",
        "Kill hung apps from the menu",
        [R(ADV + r"\TaskbarDeveloperSettings", "TaskbarEndTask", 1)],
    ),
    T(
        "seconds",
        "ui",
        0,
        "Секунды на часах",
        "Seconds on clock",
        "Зависит от сборки Windows",
        "Depends on Windows build",
        [R(ADV, "ShowSecondsInSystemClock", 1)],
    ),
    T(
        "shake",
        "ui",
        0,
        "Отключить сворачивание встряхиванием",
        "Disable Aero Shake",
        "Окна не пропадают случайно",
        "Windows stay put",
        [R(ADV, "DisallowShaking", 1)],
    ),
    T(
        "snap_flyout",
        "ui",
        0,
        "Без подсказок прикрепления",
        "No Snap Assist",
        "Не предлагает соседнее окно",
        "No second window picker",
        [R(ADV, "EnableSnapAssistFlyout", 0), R(ADV, "SnapAssist", 0)],
    ),
    T(
        "recent",
        "ui",
        0,
        "Не показывать недавние файлы",
        "Hide recent files",
        "Проводник без истории",
        "Explorer without history",
        [R(EXP, "ShowRecent", 0), R(EXP, "ShowFrequent", 0)],
    ),
    T(
        "compact",
        "ui",
        0,
        "Компактный Проводник (Win11)",
        "Compact Explorer (Win11)",
        "Меньше отступы между файлами",
        "Tighter file rows",
        [R(ADV, "UseCompactMode", 1)],
    ),
    T(
        "logon_blur",
        "ui",
        0,
        "Без размытия на экране входа",
        "No logon blur",
        "Чёткие обои",
        "Sharp wallpaper",
        [M(WPOL + r"\System", "DisableAcrylicBackgroundOnLogon", 1)],
    ),
]
BY_ID = {t.id: t for t in TWEAKS}
WIN11 = set("timer_res task_left chat end_task compact classic_menu".split())
_build = []


def build():
    if not _build:
        _build.append(int(reg_read(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuildNumber", "0") or 0))
    return _build[0]


_SAFE = "game_mode game_dvr gamebar sticky filterkeys togglekeys mousekeys startup_delay maps retail adid tips activity bing tailored feedback lock_ads settings_ads extensions".split()
_PRIVACY = [t.id for t in TWEAKS if t.category == "privacy" and t.id != "location"] + ["p2p"]
_OPT = (
    _SAFE
    + "hags games_prio games_sfio responsiveness power_high win32prio menu_delay hover p2p restart_apps edge_boost ceip typing_insights appcompat diagtrack".split()
)
_GAME = (
    _SAFE
    + "hags games_prio games_sfio responsiveness power_high fse dvr_policy mouse_accel win32prio p2p edge_boost ducking lang_hotkey contrast_key".split()
)
_HARD = [
    t.id for t in TWEAKS if t.category != "ui" and t.id not in ("location", "longpaths", "verbose", "nagle", "mdns")
] + ["animations", "transparency"]
_CLEAN = "extensions thispc dark taskview searchbox chat widgets tips lock_ads settings_ads bing classic_menu shake recent end_task".split()


def _preset(ids, ru, en, dru, den):
    return {"ids": list(dict.fromkeys(ids)), "name": (ru, en), "desc": (dru, den)}


PRESETS = {
    "safe": _preset(
        _SAFE,
        "Безопасный",
        "Safe",
        "Только проверенное и легко обратимое. С него стоит начать.",
        "Only mild, easily reversible changes. Start here.",
    ),
    "privacy": _preset(
        _PRIVACY,
        "Приватность",
        "Privacy",
        "Телеметрия, реклама, история и облачная синхронизация.",
        "Telemetry, ads, history and cloud sync.",
    ),
    "optimize": _preset(
        _OPT,
        "Оптимизация",
        "Optimization",
        "Меньше фона и задержек без заметных потерь функций.",
        "Less background load, no notable feature loss.",
    ),
    "game": _preset(
        _GAME,
        "Игровой",
        "Gaming",
        "Приоритет играм, без записи и случайных всплывающих окон.",
        "Games first, no recording or surprise popups.",
    ),
    "hard": _preset(
        _HARD,
        "Жёсткая оптимизация",
        "Hardcore",
        "Всё ради скорости. Отключает поиск, гибернацию, Xbox и фоновые приложения.",
        "Speed above all. Disables search indexing, hibernation, Xbox and background apps.",
    ),
    "clean": _preset(
        _CLEAN,
        "Чистый интерфейс",
        "Clean interface",
        "Тёмная тема и пустая панель задач без лишних значков.",
        "Dark theme and an uncluttered taskbar.",
    ),
}


def apply_many(ids):
    errors = {}
    for i in ids:
        try:
            BY_ID[i].apply()
        except Exception as e:
            errors[i] = str(e)
            log(f"ERROR {i}: {e}")
    return errors


def revert_many(ids):
    errors, order = {}, list(load("backup.json", {}))
    for i in sorted(ids, key=lambda x: order.index(x) if x in order else -1, reverse=True):
        try:
            BY_ID[i].revert()
        except Exception as e:
            errors[i] = str(e)
            log(f"ERROR revert {i}: {e}")
    return errors
