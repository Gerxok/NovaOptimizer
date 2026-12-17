# NovaOptimizer

Оптимизатор для Windows 10/11: твики с откатом, готовые конфиги, анализ ПК, драйверы, очистка и NTFS-сжатие. Интерфейс на HTML/CSS (pywebview), палитра Arctic Stillness.

> Программа меняет реестр и службы и умеет безвозвратно удалять файлы. Перед применением создайте точку восстановления. Используете на свой риск.

## Установка
Скачайте `NovaOptimizer_Setup.exe` из раздела **Releases**. Нужны права администратора и Microsoft Edge WebView2 Runtime (в Windows 11 встроен). Файл не подписан, поэтому SmartScreen может показать предупреждение.

## Сборка
```powershell
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --onefile --windowed --uac-admin --icon assets\icon.ico --add-data "web;web" --name NovaOptimizer main.py
py -m PyInstaller --noconfirm --onefile --windowed --uac-admin --icon assets\icon.ico --add-data "web;web" --add-data "dist\NovaOptimizer.exe;." --name NovaOptimizer_Setup installer.py
```
Тег вида `v1.0.0` запускает сборку на GitHub Actions и создаёт релиз с установщиком.
