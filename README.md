<p align="center">
  <img src="icon.png" alt="YoinkDL Logo" width="96">
</p>

<h1 align="center">YoinkDL</h1>

<p align="center">
  <b>Портативний завантажувач відео та аудіо для Windows із покадровою обрізкою, системним треєм і плагіном для браузерів</b>
</p>

<p align="center">
  <a href="https://github.com/Mysterion0713/YoinkDL/releases/latest"><img src="https://img.shields.io/github/v/release/Mysterion0713/YoinkDL?label=Release&color=6366F1" alt="GitHub Release"></a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D4" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB" alt="Python 3.12+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-22C55E" alt="MIT License"></a>
</p>

---

**YoinkDL** — сучасний десктопний застосунок для **Windows 10 / 11** із темним інтерфейсом на базі **CustomTkinter**, візуальним таймлайном обрізки у стилі Telegram, роботою в системному треї та автономним плагіном (**Manifest V3 + Native Messaging**) для **Chrome**, **Opera / Opera GX**, **Edge** і **Brave**.

Працює на **100% локально** на комп'ютері користувача (без реклами, телеметрії чи сторонніх серверів) поверх відкритих інструментів **yt-dlp**, **FFmpeg / FFplay / FFprobe** та **Deno**. Підтримує **YouTube**, **TikTok**, **Suno** та понад **1000 інших сайтів**.

---

## Основні можливості

- **Автономний плагін для браузерів (`browser_extension/` + `yoinkdl_host.exe`)**:
  - Працює навіть коли головне вікно `YoinkDL.exe` повністю закрите (легкий консольний міст `yoinkdl_host.exe` без GUI-імпортів запускається лише на час завантаження — `0 МБ` у простої).
  - **Авторозпізнавання стрічки TikTok (`tiktok.com/`)**: знаходить активний ролик або фото-пост по центру екрана та формує канонічний URL `/@author/video/<id>` (із захистом від редиректу на `/404`).
  - Кнопки **«⬇ Завантажити одразу»**, **«Завантажити → В Telegram»**, **«📥 У чергу»** та **«🖥 Відкрити в YoinkDL»**, а також живий прогрес на бейджі іконки розширення.
- **Швидка відправка в Telegram Desktop**:
  - Автоматично додає `-movflags +faststart` до MP4, копіює готовий файл у буфер обміну Windows (`CF_HDROP`) і пробуджує вікно **Telegram** на передній план (навіть якщо клієнт згорнутий у системний трей) для миттєвої вставки через `Ctrl+V`.
- **Візуальний таймлайн обрізки у стилі Telegram (`TelegramFilmstripTimeline`)**:
  - Підтримка десятих часток секунди (`00:00:12.4`), стрічка кадрів із YouTube `storyboards` або локального кешу `ffmpeg.exe`.
  - Точне прев'ю вибраного фрагмента через пайп `ffmpeg.exe → ffplay.exe` без похибки на keyframe.
  - Перемикач **«🎯 Точна (до кадру)»** ↔ **«⚡ Швидка (keyframe)»**, режими **MP4**, **GIF (15 fps з палітрою)** або **Стиснути ≤ 10 МБ** із автовизначенням GPU (**NVIDIA NVENC**, **AMD AMF**, **Intel QSV**).
  - Коректні метадані тривалості обрізаних MP4/MP3/M4A кліпів без «хвостів» розділів повного відео та зі збереженням вшитої обкладинки.
- **Підтримка публічних треків Suno (`suno.com/s/...`, `suno.com/song/...`)**:
  - Пряме витягування аудіо, обкладинки та тегів у **MP3 (320 / 192 kbps)**, **M4A** або **MP4**.
- **Системний трей Windows та Single-Instance**:
  - Нативна Win32-іконка в області сповіщень (`Shell_NotifyIconW`), локальний IPC-міст (`127.0.0.1`) та захист від дублювання вікон.
- **Автооновлення з GitHub Releases (`v8.3+`)**:
  - Тиха перевірка нових релізів на старті (компактний зелений бейдж `⬆ vX.Y` у шапці) та ручна перевірка у вікні `(i)` **«Про програму»**.
  - Завантаження легкого пакета `YoinkDL_Update.zip` (`~32 МБ`) із перевіркою цілісності ZIP та безпечним оновленням поверх папки програми **без затирання** `config.json`, `history.json`, `yt-dlp.exe`, `ffmpeg.exe`, `ffprobe.exe`, `ffplay.exe` та `deno.exe`.

---

## Встановлення (Портативна версія)

> [!NOTE]
> - Для першого запуску завантажуйте саме **`YoinkDL_Portable.zip`** (а не `Source code` і не `YoinkDL_Update.zip` — останній програма скачує сама при автооновленні).
> - При першому запуску на новому ПК Windows SmartScreen може показати попередження для непідписаного `.exe` — натисніть **«Докладніше» → «Виконати в будь-якому разі»**.

1. Відкрийте сторінку [**Releases**](https://github.com/Mysterion0713/YoinkDL/releases/latest) та завантажте **`YoinkDL_Portable.zip`** (повний автономний архів з усіма необхідними утилітами).
2. Розпакуйте папку `YoinkDL` у зручне місце на диску та запустіть **`YoinkDL.exe`**.
3. Наступні оновлення програми встановлюються автоматично в 1 клік через легкий пакет **`YoinkDL_Update.zip`** (`~32 МБ`) прямо з інтерфейсу YoinkDL (або кнопку **«↻ Оновлення yt-dlp»** для нічних збірок `yt-dlp.exe`).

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
├── yoinkdl.py                 # Головний десктопний застосунок (CustomTkinter, таймлайн, трей, автооновлення)
├── yoinkdl_host.py            # Автономний Native Messaging Host (stdlib-only, холодний старт < 0.1 с)
├── browser_extension/         # Розширення Manifest V3 для Chrome / Opera / Opera GX / Edge
│   ├── manifest.json
│   ├── background.js          # Фоновий Service Worker завантажень та бейджа прогресу
│   ├── tiktok_detector.js     # Детектор активного ролика в стрічці TikTok
│   ├── popup.html / css / js  # Інтерфейс спливаючого вікна плагіна
│   └── icons/
├── YoinkDL.spec               # Конфігурація збірки PyInstaller (YoinkDL.exe + yoinkdl_host.exe)
├── pack_releases.py           # Пакувальник YoinkDL_Portable.zip та легкого YoinkDL_Update.zip
├── build_exe.bat              # Повний цикл локальної збірки та створення обох ZIP-архівів
├── YoinkDL.bat                # Запуск із вихідного коду Python
├── requirements.txt           # Залежності Python (customtkinter, pillow)
├── LICENSE                    # Ліцензія MIT
└── ЯК_ВСТАНОВИТИ_ПЛАГІН.txt   # Покрокова текстова інструкція підключення плагіна
```

---

## Запуск та збірка з вихідного коду

Вимоги: **Python 3.12+** на Windows 10 / 11, а також бінарні утиліти `yt-dlp.exe`, `ffmpeg.exe`, `ffprobe.exe`, `ffplay.exe`, `deno.exe` у `PATH` або в папці проєкту.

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
