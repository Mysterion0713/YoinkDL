<p align="center">
  <img src="icon.png" alt="YoinkDL Logo" width="96">
</p>

<h1 align="center">YoinkDL</h1>

<p align="center">
  <b>Портативна графічна оболонка для yt-dlp, FFmpeg та gallery-dl під Windows</b>
</p>

<p align="center">
  <a href="https://github.com/Mysterion0713/YoinkDL/releases/latest"><img src="https://img.shields.io/github/v/release/Mysterion0713/YoinkDL?label=Release&color=6366F1" alt="GitHub Release"></a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D4" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB" alt="Python 3.12+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-22C55E" alt="MIT License"></a>
</p>

<p align="center">
  <a href="https://github.com/Mysterion0713/YoinkDL/releases/latest/download/YoinkDL_Portable.zip">
    <img src="https://img.shields.io/badge/%E2%AC%87%20%D0%97%D0%B0%D0%B2%D0%B0%D0%BD%D1%82%D0%B0%D0%B6%D0%B8%D1%82%D0%B8%20YoinkDL__Portable.zip%20(Windows%20x64)-6366F1?style=for-the-badge" alt="Завантажити YoinkDL_Portable.zip">
  </a>
</p>

---

**YoinkDL (`ver. 11.4.1`)** — портативна графічна оболонка для **Windows 10 / 11** на базі **PyWebView (Edge WebView2)** поверх відкритих CLI-інструментів **yt-dlp**, **FFmpeg / FFplay / FFprobe**, **gallery-dl** та **Deno**.

Дозволяє завантажувати відео, аудіо й фото-галереї, обрізати фрагменти через візуальний таймлайн, обробляти локальні медіафайли, згортати програму в системний трей і запускати фонові завантаження з браузерного плагіна (**Manifest V3 + Native Messaging**) для **Chrome**, **Opera / Opera GX**, **Edge** та **Brave**. Усі операції виконуються локально на ПК користувача без реклами й телеметрії.

---

## Можливості

- **Робота з локальними відео- та аудіофайлами (`📂 Файл` / Drag & Drop)**:
  - Відкриття локальних файлів (`.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`, `.ts`, `.mp3`, `.m4a`, `.wav`, `.flac`, `.ogg`, `.opus`) кнопкою **«📂 Файл»**, перетягуванням або вставкою шляху з буфера.
  - Аналіз метаданих через `ffprobe.exe`, генерація стрічки з 8 кадрів напряму з файлу та перегляд фрагмента через `ffplay.exe`.
  - Обрізка (**точна GPU/CPU** або **швидка по keyframe**), експорт у **GIF (15 fps із палітрою)**, **Стиснення ≤ 10 МБ**, **🔇 Без звуку**, зменшення роздільності (`1080p`/`720p`/`480p`/`360p`) та конвертація в **MP3 (320 / 192 kbps) / M4A** із захистом оригінального файлу від перезапису чи видалення.
- **Завантаження фото-галерей та зображень (`gallery-dl.exe`)**:
  - Підтримка фото-постів TikTok (`/@user/photo/...`), галерей Reddit (`reddit.com/gallery/...`) та автоматичний перехід на `gallery-dl.exe`, коли пост не містить відеопотоку.
  - Ліміт `--range 1-50` за замовчуванням (або без ліміту з увімкненим «Весь плейлист»), підтримка cookies та збереження: **1 фото** — прямо в папку збереження, **2+ фото** — в одну підпапку галереї.
  - Автоматичне докачування `gallery-dl.exe` з GitHub Releases при першому запиті, якщо бінарник відсутній після легкого оновлення.
- **Автономний плагін для браузерів (`browser_extension/` + `yoinkdl_host.exe`)**:
  - Працює навіть коли головне вікно `YoinkDL.exe` закрите (консольний міст `yoinkdl_host.exe` без GUI-імпортів запускається лише на час завантаження — `0 МБ` у простої).
  - **Розпізнавання стрічки TikTok (`tiktok.com/`)**: знаходить активний відео- або фото-пост по центру екрана та формує канонічний URL `/@author/video/<id>` (із захистом від `/404`).
  - Кнопки **«⬇ Завантажити одразу»**, **«Завантажити → В Telegram»**, **«📥 У чергу»** та **«🖥 Відкрити в YoinkDL»**, а також прогрес на бейджі іконки розширення.
- **Передача файлів у Telegram Desktop та Кеш-режим (`У папку` / `У кеш`)**:
  - Додає `-movflags +faststart` до MP4, копіює готовий файл у буфер обміну Windows (`CF_HDROP`) і виводить вікно **Telegram** на передній план (навіть якщо клієнт згорнутий у системний трей) для вставки через `Ctrl+V`.
  - У режимі **«⚡ У кеш»** файли зберігаються в `%TEMP%\YoinkDL_cache` з автокопіюванням у буфер, кнопкою **«💾 Зберегти в папку»** та 4-рівневим автоочищенням (TTL + LRU, із захистом поточного файлу в буфері `CF_HDROP`).
- **Таймлайн обрізки та GPU-прискорення**:
  - Підтримка десятих часток секунди (`00:00:12.4`), стрічка кадрів із YouTube `storyboards` або локального кешу `ffmpeg.exe`.
  - Автовизначення апаратного кодування (**NVIDIA NVENC**, **AMD AMF**, **Intel QSV**) для точної обрізки відео (`--force-keyframes-at-cuts`), стиснення `≤ 10 МБ` та локальних файлів із автоматичним fallback на `libx264` (CPU).
- **Підтримка публічних треків Suno (`suno.com/s/...`, `suno.com/song/...`)**:
  - Витягування аудіо, обкладинки та тегів у **MP3 (320 / 192 kbps)**, **M4A** або **MP4**.
- **Системний трей Windows, Single-Instance та Автооновлення**:
  - Нативна Win32-іконка в треї (`Shell_NotifyIconW`), локальний IPC-міст (`127.0.0.1`) та перевірка релізів на GitHub із завантаженням пакета `YoinkDL_Update.zip` (`~21 МБ`) без затирання `config.json`, `history.json`, `yt-dlp.exe`, `gallery-dl.exe`, `ffmpeg.exe`, FFmpeg DLL та `deno.exe`.

---

## Встановлення (Портативна версія)

> [!NOTE]
> - Для першого запуску завантажуйте саме [**`YoinkDL_Portable.zip`**](https://github.com/Mysterion0713/YoinkDL/releases/latest/download/YoinkDL_Portable.zip) (а не `Source code` і не `YoinkDL_Update.zip` — останній програма скачує сама при автооновленні).
> - **Порада:** розпаковуйте портативну папку `YoinkDL` у звичайну локальну директорію (наприклад, `C:\Apps\YoinkDL` або `D:\Apps\YoinkDL`), **не всередину OneDrive** — фонова хмарна синхронізація може тимчасово блокувати `.dll`/`.exe` під час автооновлення та кешування.
> - При першому запуску на новому ПК Windows SmartScreen може показати попередження для непідписаного `.exe` — натисніть **«Докладніше» → «Виконати в будь-якому разі»**.

1. Завантажте [**`YoinkDL_Portable.zip`**](https://github.com/Mysterion0713/YoinkDL/releases/latest/download/YoinkDL_Portable.zip) зі сторінки [**Releases**](https://github.com/Mysterion0713/YoinkDL/releases/latest) (повний автономний архів з усіма необхідними утилітами).
2. Розпакуйте папку `YoinkDL` у зручне місце на диску та запустіть **`YoinkDL.exe`**.
3. Наступні оновлення програми встановлюються автоматично в 1 клік через легкий пакет **`YoinkDL_Update.zip`** (`~21 МБ`) прямо з інтерфейсу YoinkDL (або кнопку **«↻ Оновити yt-dlp»** для свіжих збірок `yt-dlp.exe`).

---

## Підключення плагіна для Chrome, Opera / Opera GX, Edge та Brave

Права адміністратора **не потрібні** (реєстрація виконується в `HKEY_CURRENT_USER`).

1. Запустіть **`YoinkDL.exe`** → натисніть **«🧩 Плагін»** у верхній панелі → натисніть **«🔗 Підключити Native Host»** (статус стане зеленим: `✓ Native Host підключено`).
2. Відкрийте сторінку розширень у браузері:
   - Chrome / Brave: `chrome://extensions`
   - Opera / Opera GX: `opera://extensions` (`Ctrl + Shift + E`)
   - Edge: `edge://extensions`
3. Увімкніть **«Режим розробника»** (*Developer mode*) → натисніть **«Завантажити розпаковане»** (*Load unpacked*) → оберіть папку **`browser_extension`** поруч із `YoinkDL.exe`.
4. Закріпіть іконку **YoinkDL** шпилькою (📌) на панелі браузера.
   *(Після оновлення програми достатньо натиснути значок **↻ Оновити** на картці розширення — фіксований ID `jlbboiacdkdmghgmnhkkjabilhlkdnjh` залишається незмінним).*

---

## Структура проєкту

```text
YoinkDL/
├── yoinkdl.py                 # Легка PyWebView-оболонка (Edge WebView2, трей, IPC, Drag & Drop, ASCII/MotW-бутстрап)
├── yoinkdl_core.py            # Фасад-оркестратор YoinkEngine (стан, черги, потоки, події; 0 GUI-імпортів)
├── yoinkdl_shared.py          # Спільне stdlib-ядро для GUI та host (бінарники, cookies, Suno, gallery-dl, config/history, Telegram)
├── yoinkdl_media.py           # Медіа-пайплайн (yt-dlp 4K-сортування, FFmpeg/GPU/≤10 МБ, локальні файли, storyboards)
├── yoinkdl_win32.py           # Нативний Win32-трей, локальний 127.0.0.1 IPC, реєстрація HKCU Native Host
├── yoinkdl_updater.py         # Автооновлення з GitHub Releases (SHA-256, тихий .bat, оновлення yt-dlp + gallery-dl)
├── yoinkdl_host.py            # Автономний Native Messaging Host (stdlib-only + yoinkdl_shared, холодний старт < 0.1 с)
├── ui/                        # Веб-інтерфейс Edge WebView2 (index.html, style.css, app.js, таймлайн обрізки)
├── tests/                     # Автоматизований набір unittest-тестів (shared, media, updater, architecture)
├── browser_extension/         # Розширення Manifest V3 для Chrome / Opera / Opera GX / Edge
│   ├── manifest.json
│   ├── background.js          # Фоновий Service Worker завантажень та бейджа прогресу
│   ├── tiktok_detector.js     # Детектор активного ролика в стрічці TikTok
│   ├── popup.html / css / js  # Інтерфейс спливаючого вікна плагіна
│   └── icons/
├── YoinkDL.spec               # Конфігурація збірки PyInstaller (YoinkDL.exe + yoinkdl_host.exe)
├── pack_releases.py           # Пакувальник YoinkDL_Portable.zip (FFmpeg shared) та легкого YoinkDL_Update.zip
├── build_exe.bat              # Повний цикл локальної збірки та створення обох ZIP-архівів
├── YoinkDL.bat                # Запуск із вихідного коду Python
├── requirements.txt           # Залежності Python (pywebview, pillow)
├── LICENSE                    # Ліцензія MIT
└── ЯК_ВСТАНОВИТИ_ПЛАГІН.txt   # Покрокова текстова інструкція підключення плагіна
```

---

## Запуск та збірка з вихідного коду

Вимоги: **Python 3.12+** на Windows 10 / 11, а також бінарні утиліти `yt-dlp.exe`, `gallery-dl.exe`, `ffmpeg.exe`, `ffprobe.exe`, `ffplay.exe`, `deno.exe` у `PATH` або в папці проєкту.

```powershell
pip install -r requirements.txt
python yoinkdl.py
```

Для самостійної збірки портативної папки `dist\YoinkDL\` та обох релізних архівів (`YoinkDL_Portable.zip` і `YoinkDL_Update.zip`):

```powershell
pip install pyinstaller
.\build_exe.bat
```

---

## Ліцензія та примітка

Проєкт поширюється за ліцензією [**MIT License**](LICENSE). Програма є **некомерційною** та створена для особистого використання; усі медіаоперації виконуються локально на пристрої користувача.
