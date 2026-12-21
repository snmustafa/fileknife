# FileKnife

**Convert & edit files — a Swiss army knife for your desktop.**
219 tools for PDF, images, video, audio, QR codes and barcodes, Excel/CSV, developer and SEO tasks.
Everything runs locally on your computer; your files never leave your machine.

[Türkçe](README.tr.md) · [Download](../../releases/latest)

![FileKnife home](docs/home.png)

## Highlights

- **Shift + click in Windows File Explorer** opens a small conversion panel next to the cursor — no right-click menu needed.
  Pick a format (or type it and press Enter); the new file is saved next to the original.
- **Universal converter**: 90+ formats and 900+ conversion paths — HEIC→JPG, PDF↔Word, MOV→MP4, MP4→MP3, XLSX↔CSV, XML↔JSON, TTF→WOFF2, SRT↔VTT, RAR→ZIP and more.
- **Batch processing**, drag & drop, Ctrl+V paste, before/after size comparison, one-click download or ZIP.
- **Tool chains**: run several tools in a row and save the chain.
- **English by default, Turkish** one click away (EN / TR button or Settings → Language).
- Light and dark themes, job history, optional GitHub / Google sign-in.
- Works offline. Features that need the internet (YouTube download, online translation, SEO page analysis) are clearly marked.

![Conversion panel](docs/panel.png)

## Download (Windows)

1. Download **`FileKnife-Setup.exe`** from the [latest release](../../releases/latest) and run it.
2. That's it: FileKnife opens in its own window, and Shift + click works in File Explorer.

The installer needs no admin rights. It adds FileKnife to the Start menu (and, if you want, the desktop and the
right-click menu) and can be removed from **Settings → Apps** like any other program.
Your data is kept in `%LOCALAPPDATA%\FileKnife`.

Prefer no installation? Use **`FileKnife-portable.zip`**: extract it anywhere and run `FileKnife.exe`
(data stays next to the exe).

FileKnife uses Microsoft WebView2 for its window, which is built into Windows 10 and 11.

## Tools

| Category | Tools |
|---|---|
| **Converters** | Universal Converter plus 130 ready-made shortcuts (WEBP→PNG, HEIC→JPG/PDF, PNG→SVG, MOV→MP4, MP4→MP3, MP4/MOV/WEBM→GIF, PDF↔EPUB, DOCX↔PDF, XML↔JSON, XLSX↔CSV, YAML/TOML, TTF→WOFF2, SRT↔VTT, RAR→ZIP…) |
| **PDF** | Merge, split, compress, PDF→Word, Word→PDF, PDF→Excel, Excel→PDF, PDF→JPG/PNG, JPG→PDF, OCR, translate, protect, remove password, visual page editor, rotate, page numbers, watermark, extract text, extract images |
| **Images** | Convert (JPG/PNG/WEBP/AVIF/BMP/TIFF/GIF/ICO), TinyPNG-style compression, resize, background removal, enhance / 2x-4x upscale, rotate / mirror / crop to ratio, logo or text watermark, EXIF info, animation convert, GIF from images |
| **Video** | YouTube / video download, convert, compress to a target size, cut, merge, GIF/WEBP/APNG, rotate / speed / mute, capture frames, subtitles convert / shift, media info |
| **Audio** | Convert, cut MP3 (with fades), merge (crossfade), noise reduction, volume / speed / pitch, speech to text (TXT/SRT/VTT) |
| **QR & Barcode** | QR (URL, Wi-Fi, vCard, WhatsApp, email, SMS, location; colors and logo), EAN-13, EAN-8, UPC-A, Code128, Data Matrix, bulk generation, barcodes from Excel + A4 label sheet PDF, EAN check digit / sequences |
| **Excel / CSV** | Merge, clean data, bulk price editing (increase / discount / VAT / rounding), VAT & percentage calculator, split, compare two tables |
| **Developer** | JSON & XML editors (tree view), live HTML/CSS/JS editor, regex tester, Base64, hashes (MD5/SHA/CRC32/HMAC), UUID (v4/v7), password generator, CSS/JS/HTML/SQL beautify & minify, text converter, text diff |
| **SEO / Web** | Meta tag generator (Google preview), sitemap.xml, robots.txt, QR link with UTM, HTML cleaner, URL tools (slug, encode/decode, UTM), page SEO analysis, keyword density |
| **Files** | Extract ZIP/RAR/7Z/TAR (encrypted too), create ZIP/7Z (AES-256), convert archives, bulk rename (preview + undo), file compare, duplicate finder |
| **Extras** | OCR, text / document translation, unit converter, color codes (HEX/RGB/HSL/CMYK, WCAG contrast), time / date converter, serial number generator |

## Run from source

Requirements: Windows 10/11 and **Python 3.10–3.14** (3.12 recommended, with "Add python.exe to PATH" ticked).

1. Run **`install.bat`**. It creates a virtual environment (`.venv`), installs the packages, adds the desktop and Start menu
   shortcuts, turns on Shift + click (and optionally the right-click menu), then opens the app.
2. Next time, use the **FileKnife** desktop shortcut. `start.bat` runs the panel with a console, which helps with troubleshooting.
3. `uninstall.bat` removes the shortcuts, Shift + click and the right-click menu; then you can delete the folder.

The app opens in its own window (pywebview + Microsoft WebView2).

### Optional modules
Install with `extra_modules.bat` or from **Settings → Install** in the panel:

| Module | Purpose | Size |
|---|---|---|
| rembg | AI background removal | ~200 MB + model |
| faster-whisper | Speech to text, SRT subtitles | ~300 MB + model |
| Argos Translate | Offline translation | ~1-2 GB |
| vtracer | Better PNG/JPG → SVG vectorizing | small |

### External programs (free, optional)

| Program | Needed for | Download |
|---|---|---|
| **Tesseract OCR** | OCR, searchable PDF (tick the languages you need) | https://github.com/UB-Mannheim/tesseract/wiki |
| **LibreOffice** or **Microsoft Office** | Exact Word/Excel/PowerPoint → PDF; DOC/ODT/RTF/PPT conversions | https://www.libreoffice.org/download/ |
| **7-Zip** or **WinRAR** | Opening RAR archives | https://www.7-zip.org/ |
| **Calibre** | MOBI / AZW3 / FB2 e-books | https://calibre-ebook.com/download_windows |

FFmpeg comes with the `imageio-ffmpeg` package; no separate install is needed.

## Build the exe yourself

Run **`build_exe.bat`** (after `install.bat`). The result is `dist\FileKnife\FileKnife.exe` and
`dist\FileKnife-windows.zip`. With [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed,
`iscc installer.iss` also builds `dist\FileKnife-Setup.exe`.
GitHub Actions builds both the installer and the portable zip for every published release
(`.github/workflows/build.yml`) and attaches them to the release.

## Sign-in (optional)

Signing in is never required. With GitHub or Google sign-in, your name and photo appear in the panel, and
GitHub Sponsors supporters get a **Supporter** badge. No tokens are stored; only the profile is written to `data/account.json`.

To enable it, put your OAuth client IDs into `app/oauth.json` (or `data/oauth.json`):

- **GitHub** → Settings → Developer settings → *New OAuth App* (callback URL `http://127.0.0.1:8000`), then tick
  **Enable Device Flow** and copy the *Client ID* into `github_client_id`.
- **Google** → Cloud Console → *APIs & Services* → OAuth consent screen (External; scopes `openid`, `email`, `profile`),
  then *Credentials → OAuth client ID → Desktop app*. Copy the *Client ID* and *Client secret* into
  `google_client_id` and `google_client_secret` (desktop clients use PKCE; this secret is not confidential).

## Adding a tool

Drop a new `.py` file into `app/tools/` (and add its name to `BUILTIN_TOOL_MODULES` in `app/core/registry.py`).
The form, menu, search, history and chaining work automatically.

```python
# app/tools/my_tools.py
from ..core.registry import P, tool

@tool(id="upper_txt", name="Upper-case Text Files", category="extra",
      files="multi", accept=".txt", desc="Turns the text in TXT files into upper case.",
      params=[P("keep_lines", "Keep line breaks", "checkbox", default=True)])
def upper_txt(ctx):
    for i, f in ctx.iter(ctx.files, "Converting"):        # progress is automatic
        text = f.read_text(encoding="utf-8")
        ctx.out(f"{f.stem}_UPPER.txt", src=f).write_text(text.upper(), encoding="utf-8")
```

- `ctx.files` input files, `ctx.p` form values, `ctx.out(name)` output path, `ctx.progress(%, message)`,
  `ctx.text` / `ctx.html` result shown on screen.
- Parameter types: `text, textarea, number, int, range, select, checkbox, color, password, column, sheet, file`.
- `show_if={"field": ["value"]}` shows a field conditionally; `requires=[...]` warns when a component is missing.
- UI strings are written in Turkish and translated through `app/i18n/en.json`; add an English entry there for new text.

## Project structure

```
fileknife/
├─ install.bat          ← first-time setup (shortcuts, Shift + click, optional right-click menu)
├─ uninstall.bat        ← removes shortcuts, Shift + click and the right-click menu
├─ start.bat            ← run with a console (troubleshooting)
├─ build_exe.bat        ← builds FileKnife.exe (dist\FileKnife)
├─ extra_modules.bat    ← optional AI modules
├─ setup_deps.py        ← dependency installer (automatic)
├─ shift_click.pyw      ← Shift + click listener (starts with Windows)
├─ context_menu.pyw     ← right-click / Send To "Convert with FileKnife"
├─ fileknife.spec       ← PyInstaller build config
├─ installer.iss        ← Inno Setup installer (FileKnife-Setup.exe)
├─ app/
│  ├─ main.py           ← FastAPI server and API
│  ├─ desktop.py        ← desktop app (native window + embedded server)
│  ├─ shell.py          ← conversion panel (shared by Shift + click and right-click)
│  ├─ shift_click.py    ← Shift + click detection in File Explorer
│  ├─ install.py        ← shortcuts, startup entry, right-click registration
│  ├─ entry.py          ← FileKnife.exe entry point
│  ├─ account.py        ← optional GitHub / Google sign-in
│  ├─ i18n/             ← English dictionary (en.json) and translator
│  ├─ core/             ← tool registry, job queue, history, helpers
│  └─ tools/            ← tool modules (pdf, image, media, barcode, excel, dev, seo, file, extra, convert_hub)
├─ static/              ← UI (index.html, app.css, app.js, widgets.js, i18n.js, icons.js, Inter font — OFL)
├─ tests/               ← pytest suite (python -m pytest tests)
└─ data/                ← uploads, outputs, history, settings (created automatically, not in git)
```

## Security

The app's internal server is part of the app window: it only listens on `127.0.0.1` and only accepts action requests
from the app's own page, so other websites cannot send commands to it in the background. The `.htaccess` file blocks web access to the folder even if it
sits inside a WAMP/Apache `www` directory.

## Troubleshooting

- **Shift + click doesn't open the panel**: Settings → *Use with File Explorer* should say "Listener running"; if not,
  turn the switch off and on. Problems are logged to `data\shift_click.log`. The panel only opens on files in the file
  list (not on the Windows 11 *Home* page).
- **The app doesn't open**: check `app.log` in `%LOCALAPPDATA%\FileKnife` (or `data\` when running from source).
- **"Python was not found"**: reinstall Python with "Add to PATH".
- **A tool says a component is missing**: Settings → **Install**, then **Restart**.
- **YouTube download fails**: Settings → yt-dlp → **Update**.
- **Port 8000 is in use** (only when running `start.bat` from source): `set ARAC_PORT=8010` and run `start.bat` from the same console.
- **Copied to another computer**: don't copy `.venv` and `data`; `start.bat` recreates a broken `.venv` automatically.

## Support

FileKnife is free and open source ([MIT](LICENSE)). If it's useful to you, you can
[buy me a coffee](https://buymeacoffee.com/snmustafa) ☕. Follow along on [GitHub](https://github.com/snmustafa) and
[Instagram](https://instagram.com/snmustafa01), or get in touch at mustafagehan01@gmail.com — happy to build a project together.
