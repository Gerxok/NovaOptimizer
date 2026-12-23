<div align="center">

# NovaOptimizer

**English** · [Русский](README.ru.md)

Windows 10/11 optimizer: reversible tweaks, ready-made presets, PC analysis, drivers, cleanup and NTFS compression.
The interface is built with HTML/CSS (pywebview) in the Arctic Stillness palette.

</div>

> **Warning.** The app changes the registry and services and can permanently delete files. Create a restore point before applying anything. Use at your own risk.

## Features

- **95 tweaks** in 6 categories: FPS and games, input lag, system and services, network, privacy and telemetry, interface. Each one shows its risk level and can be undone.
- **Presets:** Safe, Privacy, Optimization, Gaming, Hardcore, Clean interface. You see the full list of changes before they are applied.
- **PC analysis:** hardware, power plan, heaviest processes, before/after comparison.
- **Drivers:** device scan with status, search and filters, links to NVIDIA, AMD and Intel.
- **Cleanup:** disk usage tree, four modes (light, normal, aggressive, NTFS compression), protection for critical system paths.
- **Updates:** the app checks GitHub releases, shows what changed and installs the new version after verifying its checksum.
- **History and undo:** every change is backed up, so you can revert one tweak or all of them. Actions are logged.
- **Languages:** Russian and English.

## Install

1. Download `NovaOptimizer_Setup.exe` from [Releases](https://github.com/Gerxok/NovaOptimizer/releases).
2. Run it and approve the administrator prompt.

**Requirements:** Windows 10/11 and Microsoft Edge WebView2 Runtime (built into Windows 11, usually present on Windows 10).

The file is not code-signed, so Windows SmartScreen may show a warning: click **More info**, then **Run anyway**. Some antivirus programs flag PyInstaller builds by mistake; you can check the file on virustotal.com or build it yourself.

## Build from source

```powershell
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --onefile --windowed --uac-admin --icon assets\icon.ico --add-data "web;web" --name NovaOptimizer main.py
py -m PyInstaller --noconfirm --onefile --windowed --uac-admin --icon assets\icon.ico --add-data "web;web" --add-data "dist\NovaOptimizer.exe;." --name NovaOptimizer_Setup installer.py
```

The result is `dist\NovaOptimizer_Setup.exe`. To run without building: `py main.py`.

Pushing a tag such as `v1.0.0` starts a build on GitHub Actions and attaches the installer to the release.

## Uninstall

There is no uninstaller yet. Revert your tweaks in the **History** tab first, then delete the install folder. To remove autostart: `schtasks /delete /tn NovaOptimizer /f`.
