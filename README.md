<p align="center">
  <img src="icon.png" alt="YoinkDL Logo" width="96">
</p>

<h1 align="center">YoinkDL</h1>

<p align="center">
  <b>Портативна програма для завантаження відео, аудіо й галерей під Windows</b>
</p>

<p align="center">
  <a href="https://github.com/Mysterion0713/YoinkDL/releases/latest"><img src="https://img.shields.io/github/v/release/Mysterion0713/YoinkDL?label=Release&color=6366F1" alt="GitHub Release"></a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D4" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB" alt="Python 3.12+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-22C55E" alt="MIT License"></a>
</p>

<p align="center">
  <a href="https://github.com/Mysterion0713/YoinkDL/releases/latest/download/YoinkDL_Portable.zip">
    <img src="https://img.shields.io/badge/%D0%97%D0%B0%D0%B2%D0%B0%D0%BD%D1%82%D0%B0%D0%B6%D0%B8%D1%82%D0%B8%20YoinkDL__Portable.zip%20(Windows%20x64)-6366F1?style=for-the-badge" alt="Завантажити YoinkDL_Portable.zip">
  </a>
</p>

---

**YoinkDL (v11.4.1)** — портативна програма для Windows 10 і 11, яка вміє завантажувати відео, аудіо та фото-галереї з популярних сайтів, обрізати ролики по таймлайну й обробляти локальні медіафайли. Усе відбувається локально на вашому ПК, без реклами та телеметрії.

## Що вміє програма

- **Відео, аудіо та фото-галереї.** Завантажує контент із YouTube, TikTok (у тому числі фото-пости `/@user/photo/...`), Reddit (`reddit.com/gallery/...`), публічних сторінок Suno (`suno.com/s/...`, `suno.com/song/...`) та інших сайтів. Якщо за посиланням немає відеопотоку, програма сама перемикається на `gallery-dl`. Одне фото зберігається прямо в обрану папку, два і більше складаються в окрему підпапку галереї (за замовчуванням діє ліміт `--range 1-50`, який можна зняти перемикачем «Весь плейлист»).
- **Робота з локальними файлами.** Приймає `.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`, `.ts`, `.mp3`, `.m4a`, `.wav`, `.flac`, `.ogg`, `.opus` через кнопку «Файл», перетягування у вікно або вставку шляху з буфера. Можна переглянути фрагмент, обрізати відео (швидко по keyframe або точно з перекодуванням), стиснути файл до 10 МБ, зробити GIF (15 fps), прибрати звукову доріжку, зменшити роздільність (`1080p`/`720p`/`480p`/`360p`) або перегнати в MP3 (320 / 192 kbps) чи M4A. Оригінальний файл при цьому не перезаписується.
- **Таймлайн обрізки.** Точність до десятих секунди (`00:00:12.4`) і стрічка прев'ю-кадрів із YouTube storyboards або локального відео. Для точного перекодування та стиснення підхоплюється апаратне прискорення відеокарти (NVIDIA NVENC, AMD AMF або Intel QSV), а якщо його немає — працює CPU (`libx264`).
- **Швидка відправка в Telegram і кеш-режим.** До MP4 додається `-movflags +faststart`, готовий файл копіюється в буфер обміну Windows (`CF_HDROP`), після чого активується вікно Telegram (навіть якщо воно було згорнуте в трей), тож залишається натиснути `Ctrl+V`. У режимі «У кеш» файли зберігаються в `%TEMP%\YoinkDL_cache` з автокопіюванням у буфер і поступовим автоочищенням старих файлів; за потреби ролик можна перенести на диск кнопкою «Зберегти в папку».
- **Браузерне розширення.** Працює в Chrome, Opera / Opera GX, Edge та Brave, навіть коли основне вікно YoinkDL закрите (фоновий хост запускається лише на час завантаження і не висить у пам'яті). У стрічці TikTok знаходить активний ролик або фото по центру екрана та дозволяє одразу завантажити його, кинути в Telegram, поставити в чергу чи відкрити в головному вікні.
- **Системний трей та оновлення.** Програма згортається в трей і сама перевіряє нові версії на GitHub Releases. Легкий пакет `YoinkDL_Update.zip` (~21 МБ) оновлює лише саму оболонку й не затирає `config.json`, `history.json`, `yt-dlp.exe`, `gallery-dl.exe`, `ffmpeg.exe` чи `deno.exe`. Окремо в інтерфейсі є кнопка оновлення `yt-dlp`, а `gallery-dl.exe` докачується при першому зверненні, якщо його немає поруч.

## Встановлення

> [!NOTE]
> - Для першого запуску качайте саме [**`YoinkDL_Portable.zip`**](https://github.com/Mysterion0713/YoinkDL/releases/latest/download/YoinkDL_Portable.zip), а не `Source code` чи `YoinkDL_Update.zip` (останній потрібен для вбудованого автооновлення).
> - Краще розпакувати папку `YoinkDL` у звичайну локальну директорію на кшталт `C:\Apps\YoinkDL` або `D:\Apps\YoinkDL`, а не в OneDrive: синхронізація інколи блокує `.dll` і `.exe` під час оновлення.
> - На новому ПК Windows SmartScreen може попередити про непідписаний `.exe` — натисніть «Докладніше» -> «Виконати в будь-якому разі».

1. Завантажте [**`YoinkDL_Portable.zip`**](https://github.com/Mysterion0713/YoinkDL/releases/latest/download/YoinkDL_Portable.zip) зі сторінки [**Releases**](https://github.com/Mysterion0713/YoinkDL/releases/latest).
2. Розпакуйте архів у вибрану папку та запустіть `YoinkDL.exe`.
3. Далі програма оновлюватиметься сама через `YoinkDL_Update.zip`, а `yt-dlp` можна оновити окремою кнопкою в меню.

## Підключення плагіна для браузера

Права адміністратора не потрібні — реєстрація Native Host пишеться в `HKEY_CURRENT_USER`.

1. Відкрийте `YoinkDL.exe`, натисніть «Плагін» у верхній панелі та виберіть «Підключити Native Host» (статус зміниться на зелений).
2. Перейдіть на сторінку розширень свого браузера:
   - Chrome / Brave: `chrome://extensions`
   - Opera / Opera GX: `opera://extensions` (`Ctrl + Shift + E`)
   - Edge: `edge://extensions`
3. Увімкніть «Режим розробника» (*Developer mode*), натисніть «Завантажити розпаковане» (*Load unpacked*) і вкажіть папку `browser_extension` поруч із `YoinkDL.exe`.
4. Закріпіть іконку YoinkDL на панелі браузера.

Після оновлення програми достатньо натиснути «Оновити» на картці розширення — фіксований ID `jlbboiacdkdmghgmnhkkjabilhlkdnjh` не змінюється.

## Як це працює і структура проєкту

Інтерфейс зібраний на Python 3.12+ і PyWebView (Edge WebView2) поверх консольних утиліт `yt-dlp`, `FFmpeg` / `FFprobe` / `FFplay`, `gallery-dl` і `Deno`. Трей (`Shell_NotifyIconW`) та перевірка єдиного екземпляра (локальний IPC на `127.0.0.1`) працюють напряму через Win32 API. Розширення написане під Manifest V3 і спілкується з програмою через окремий Native Messaging Host (`yoinkdl_host.exe`) на стандартній бібліотеці Python без GUI-залежностей.

```text
YoinkDL/
├── yoinkdl.py                 # Вікно PyWebView (Edge WebView2), трей, IPC, Drag & Drop
├── yoinkdl_core.py            # Оркестратор YoinkEngine (стан, черга, потоки, події)
├── yoinkdl_shared.py          # Спільна логіка для GUI та host (бінарники, cookies, Suno, config/history, Telegram)
├── yoinkdl_media.py           # Пайплайн yt-dlp, FFmpeg/GPU/<=10 МБ, локальні файли, storyboards
├── yoinkdl_win32.py           # Win32-трей, IPC 127.0.0.1, реєстрація Native Host у HKCU
├── yoinkdl_updater.py         # Перевірка релізів GitHub, SHA-256, оновлення YoinkDL, yt-dlp і gallery-dl
├── yoinkdl_host.py            # Окремий Native Messaging Host (лише stdlib + yoinkdl_shared)
├── ui/                        # Фронтенд WebView2 (index.html, style.css, app.js)
├── tests/                     # Юніт-тести (unittest)
├── browser_extension/         # Розширення Manifest V3 (background.js, tiktok_detector.js, popup)
├── YoinkDL.spec               # Спека PyInstaller для YoinkDL.exe та yoinkdl_host.exe
├── pack_releases.py           # Пакування YoinkDL_Portable.zip і YoinkDL_Update.zip
├── build_exe.bat              # Повна локальна збірка й створення архівів
├── YoinkDL.bat                # Запуск із вихідного коду
├── requirements.txt           # Залежності Python (pywebview, pillow)
├── LICENSE                    # MIT License
└── ЯК_ВСТАНОВИТИ_ПЛАГІН.txt   # Текстова інструкція до плагіна
```

## Запуск і збірка з вихідного коду

Потрібен Python 3.12+ на Windows 10/11 і бінарники `yt-dlp.exe`, `gallery-dl.exe`, `ffmpeg.exe`, `ffprobe.exe`, `ffplay.exe`, `deno.exe` у `PATH` або в папці проєкту.

```powershell
pip install -r requirements.txt
python yoinkdl.py
```

Збірка портативної версії у `dist\YoinkDL\` та обох ZIP-архівів (`YoinkDL_Portable.zip` і `YoinkDL_Update.zip`):

```powershell
pip install pyinstaller
.\build_exe.bat
```

## Ліцензія

Проєкт відкритий під [MIT License](LICENSE) для некомерційного особистого використання.
