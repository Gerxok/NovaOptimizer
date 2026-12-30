## 1.1.1

### English

**Fixed**
- Updating now installs over the folder the app is running from, so no second copy appears when it was installed outside Program Files.
- Updates from installs made before 1.1.0 keep their original folder.

### Русский

**Исправлено**
- Обновление ставится в ту папку, откуда запущено приложение, поэтому второй копии не появляется, если оно было установлено не в Program Files.
- Обновление установок, сделанных до версии 1.1.0, сохраняет их исходную папку.

## 1.1.0

### English

**Added**
- In-app updates: the app checks GitHub for a new release, shows what changed and installs it after verifying the SHA-256 checksum.
- Undo for tweaks: every application is saved in History and can be undone whole or one tweak at a time. "Undo last" is available on Presets and Tweaks.
- Cleanup is now two tabs: Junk (categories with sizes) and Disk space (drive picker, tree, Delete / Compress / Uncompress).

**Fixed**
- Tweaks that silently did nothing: every change is now verified after it is written and failures are reported with a reason.
- PowerShell commands that were not found: the full path is used and most features no longer need PowerShell at all (restore point, GPU name, Delivery Optimization cache).
- The High performance power plan is created when Windows does not ship it.

**Changed**
- New interface: solid panels, sidebar with status, tick items on the right and act from the bottom bar.
- Removed the "Pick folder" button.

### Русский

**Добавлено**
- Обновление из приложения: программа проверяет релизы на GitHub, показывает список изменений и ставит новую версию после проверки контрольной суммы SHA-256.
- Отмена твиков: каждое применение сохраняется в «Истории» и отменяется целиком или по одному твику. Кнопка «Отменить последнее» есть на страницах «Конфиги» и «Твики».
- Очистка разделена на две вкладки: «Мусор» (категории с размерами) и «Место на диске» (выбор диска, дерево, Удалить / Сжать / Разжать).

**Исправлено**
- Твики, которые молча ничего не делали: после записи каждое изменение проверяется, а при сбое показывается причина.
- Не находились команды PowerShell: используется полный путь, а большинство функций обходится без PowerShell (точка восстановления, имя видеокарты, кэш оптимизации доставки).
- План питания «Высокая производительность» создаётся, если его нет в Windows.

**Изменено**
- Новый интерфейс: сплошные панели, боковая панель со статусом, отметки справа и действия в нижней панели.
- Убрана кнопка «Выбрать папку».
