<p align="center">
  <img src="static/icon-256.png" width="112" alt="FileKnife logo" />
</p>

<h1 align="center">FileKnife — Convert & Edit Files</h1>

<p align="center">
  <b>A Swiss army knife for your files.</b><br/>
  219 offline tools for Windows, in one small app.<br/>
  PDF · Images · Video · Audio · QR & Barcode · Excel/CSV · Developer · SEO
</p>

<p align="center">
<a href="../../releases/latest">Releases</a> ·
<a href="#installation">Installation</a> ·
<a href="#how-to-use">How to use</a> ·
<a href="#build-from-source">Build from source</a> ·
<a href="README.tr.md">Türkçe</a>
</p>

<p align="center">
<a href="https://github.com/snmustafa/fileknife/releases/latest/download/FileKnife-Setup.exe"><img src="https://img.shields.io/badge/Download-FileKnife--Setup.exe-2ea44f?style=for-the-badge&logo=windows&logoColor=white" alt="Download FileKnife-Setup.exe" /></a>
</p>

<p align="center">
<a href="https://github.com/snmustafa/fileknife/releases/latest"><img src="https://img.shields.io/github/v/release/snmustafa/fileknife?style=flat-square&label=version&color=2ea44f" alt="Latest release" /></a>
<a href="https://github.com/snmustafa/fileknife/releases"><img src="https://img.shields.io/github/downloads/snmustafa/fileknife/total?style=flat-square&color=blue" alt="Downloads" /></a>
<a href="https://github.com/snmustafa/fileknife/stargazers"><img src="https://img.shields.io/github/stars/snmustafa/fileknife?style=flat-square&color=yellow" alt="Stars" /></a>
<img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?style=flat-square&logo=windows&logoColor=white" alt="Windows 10 | 11" />
<img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
<a href="LICENSE"><img src="https://img.shields.io/github/license/snmustafa/fileknife?style=flat-square&color=lightgrey" alt="License" /></a>
<a href="https://buymeacoffee.com/snmustafa"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?style=flat-square&logo=buymeacoffee&logoColor=black" alt="Buy me a coffee" /></a>
</p>

---

<p align="center">
  <img src="docs/home.png" alt="FileKnife home screen" width="100%" />
</p>

## What is FileKnife?

FileKnife is a free, open-source Windows app that converts and edits almost any file you throw at it. Turn a HEIC photo into a JPG, a PDF into Word, a video into an MP3 or a spreadsheet into CSV, compress images, merge PDFs, make QR codes and barcodes — without uploading anything to a website.

- **Shift + click any file** in File Explorer and a small conversion panel opens right next to the cursor. Pick a format; the new file is saved next to the original.
- **Works offline** – everything runs on your computer and your files never leave it. The few tools that need the internet (video download, online translation, SEO page analysis) are clearly marked.
- **One installer** – download `FileKnife-Setup.exe` and run it. No admin rights, no Python, no setup steps.
- **No account needed** – every tool works without signing in. Sign-in is optional and only shows your profile.
- **English / Türkçe** – switch the language instantly with the EN / TR button or in Settings.

## Features

| Section | What it does |
|---|---|
| **Shift + click panel** | Hold Shift and click a file in File Explorer: a compact panel shows the file type and size and every format it can become. Click a format (or type it and press Enter). Shows the size difference when done, with *Open*, *Show in folder* and *Another format*. Works with several selected files too. |
| **Universal Converter** | 90+ formats and 900+ conversion paths — HEIC→JPG, PDF↔Word, MOV→MP4, MP4→MP3, XLSX↔CSV, XML↔JSON, TTF→WOFF2, SRT↔VTT, RAR→ZIP and more, plus 130 one-click shortcuts. |
| **PDF** | Merge, split, compress, PDF↔Word, PDF↔Excel, PDF↔JPG/PNG, OCR, translate, protect / unlock, visual page editor, rotate, page numbers, watermark, extract text and images. |
| **Images** | Convert (JPG/PNG/WEBP/AVIF/BMP/TIFF/GIF/ICO), TinyPNG-style compression, resize, background removal, 2×/4× upscale, crop to ratio, watermark, EXIF info, GIF from images. |
| **Video** | Download, convert, compress to a target size, cut, merge, make GIF/WEBP, rotate / speed / mute, capture frames, convert or shift subtitles. |
| **Audio** | Convert, cut with fades, merge with crossfade, noise reduction, volume / speed / pitch, speech to text (TXT/SRT/VTT). |
| **QR & Barcode** | QR for URL, Wi-Fi, vCard, WhatsApp, email, location (colors and logo); EAN-13/8, UPC-A, Code128, Data Matrix; bulk generation and A4 label sheets from Excel. |
| **Excel / CSV** | Merge, clean, bulk price editing (increase, discount, VAT, rounding), split, compare two tables. |
| **Developer** | JSON / XML editors with tree view, live HTML/CSS/JS editor, regex tester, Base64, hashes, UUID, password generator, beautify / minify, text diff. |
| **SEO / Web** | Meta tags with Google preview, sitemap.xml, robots.txt, UTM links, URL tools, page SEO analysis, keyword density. |
| **Files** | Extract ZIP/RAR/7Z/TAR (encrypted too), create ZIP/7Z with AES-256, bulk rename with preview and undo, duplicate finder, file compare. |
| **Workflow** | Batch processing, drag & drop, Ctrl+V paste, before/after size, download all as ZIP, tool chains you can save, job history, light and dark themes. |

## Screenshots

| Shift + click panel | Tool page |
|---|---|
| <img src="docs/panel.png" alt="Shift + click conversion panel" /> | <img src="docs/tool.png" alt="A tool page" /> |
| **Dark theme** | **Home** |
| <img src="docs/home-dark.png" alt="Home screen in dark theme" /> | <img src="docs/home.png" alt="Home screen" /> |

## Installation

1. **Download** `FileKnife-Setup.exe` from the [latest release](../../releases/latest).
2. **Run it.** No administrator permission is needed — FileKnife installs for your user only.
3. **SmartScreen warning?** If you see *"Windows protected your PC"*, click **More info → Run anyway**. This appears because the installer is not code-signed yet.
4. **That's it.** The installer:
   - adds FileKnife to the Start menu (and, if you tick it, the desktop and the right-click menu),
   - turns on **Shift + click** in File Explorer, which starts quietly with Windows,
   - opens FileKnife in its own window.

**Requirements:** Windows 10 or 11 (64-bit). The window uses Microsoft WebView2, which is built into Windows 10 and 11.

> **Prefer no installation?** Download `FileKnife-portable.zip`, extract it anywhere and run `FileKnife.exe`. Its data stays next to the exe.

## How to use

### Shift + click
In File Explorer or on the desktop, **hold Shift and click a file**. The conversion panel opens next to the cursor.
- Click a format, or use the arrow keys and **Enter**. Type to filter (`pd` → PDF). **Esc** clears the filter, then closes the panel.
- The new file is saved **next to the original** (`(2)` is added if the name exists). Conversions that produce many files (e.g. PDF → JPG) create a folder.
- **Open in app** sends the files to the Universal Converter page for every option.
- For several files: select them first, then Shift + click one of the selected files.

### The app window
Open **FileKnife** from the Start menu. Search for a tool at the top, or browse the categories on the left. Drop files on a tool, set the options and press **Start**. Results can be downloaded one by one or as a ZIP, or passed straight into another tool.

### Settings
| Setting | What it does |
|---|---|
| **Language** | English / Türkçe, applied instantly. The theme (light / dark) is switched from the top bar. |
| **Use with File Explorer** | Turn Shift + click and the right-click menu on or off, and see whether the listener is running. |
| **Automatic cleanup** | How long converted files are kept in the app before they are removed. |
| **Data folder** | Where FileKnife keeps its settings, history and logs. |
| **App** | Restart or close FileKnife. |

### Sign-in (optional)
Open **About** and choose **Sign in with GitHub** or **Sign in with Google**. Your name and photo appear in the app, and GitHub Sponsors supporters get a **Supporter** badge. Nothing else changes: every tool works the same without an account, and your files are never sent anywhere. Only your public profile is saved, in `%LOCALAPPDATA%\FileKnife\account.json`; sign out removes it. See the [privacy policy](PRIVACY.md).

### FAQ
- **Shift + click doesn't open the panel.** In Settings → *Use with File Explorer* it should say "Listener running"; if not, turn the switch off and on. The panel opens on files in a file list (not on the Windows 11 *Home* page).
- **A tool says a component is missing.** Some tools use free external programs: [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) for OCR, [LibreOffice](https://www.libreoffice.org/download/) for exact Office → PDF, [7-Zip](https://www.7-zip.org/) for RAR, [Calibre](https://calibre-ebook.com/download_windows) for MOBI/AZW3. FFmpeg is already included.
- **My antivirus warned me.** New, unsigned apps sometimes trigger false positives. The full source code is in this repository, so you can review it and build it yourself.
- **Where are my settings and logs?** In `%LOCALAPPDATA%\FileKnife`. Attach the `.log` files there when you report a problem.

### Uninstall
Open **Windows Settings → Apps**, find **FileKnife** and click **Uninstall**. This also removes Shift + click and the right-click menu. You can then delete `%LOCALAPPDATA%\FileKnife` to remove your settings.

## Build from source

Requires Windows 10/11 and **Python 3.10–3.14** (3.12 recommended, with *Add python.exe to PATH* ticked):

```bat
git clone https://github.com/snmustafa/fileknife.git
cd fileknife
install.bat
```

`install.bat` creates a virtual environment, installs the packages, adds shortcuts, turns on Shift + click and opens the app. `build_exe.bat` builds `dist\FileKnife\FileKnife.exe`; with [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed, `iscc installer.iss` builds `dist\FileKnife-Setup.exe`. GitHub Actions builds the installer and the portable zip for every published release. Run the tests with `python -m pytest tests`.

Sign-in uses the public app ids in `app/oauth.json`. Google sign-in also needs the client secret: releases get it from the `GOOGLE_CLIENT_SECRET` repository secret; for your own build, put it in `data/oauth.json` (copy `app/oauth.json` and fill in `google_client_secret`). GitHub sign-in works as is.

Optional AI modules (background removal, speech to text, offline translation) can be added with `extra_modules.bat` when running from source.

### Adding a tool

Drop a new `.py` file into `app/tools/` and add its name to `BUILTIN_TOOL_MODULES` in `app/core/registry.py`. The form, menu, search, history and chaining work automatically.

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

UI strings are written in Turkish and translated through `app/i18n/en.json`; add an English entry there for new text.

### Project structure

```
fileknife/
├─ install.bat / uninstall.bat   Set up or remove a source install
├─ build_exe.bat                 Builds dist\FileKnife\FileKnife.exe
├─ installer.iss                 Inno Setup script (FileKnife-Setup.exe)
├─ fileknife.spec                PyInstaller build config
├─ shift_click.pyw               Shift + click listener (starts with Windows)
├─ context_menu.pyw              Right-click / Send To "Convert with FileKnife"
├─ app/
│  ├─ desktop.py                 App window (WebView2) and embedded engine
│  ├─ main.py                    API used by the window
│  ├─ shell.py                   Shift + click conversion panel
│  ├─ shift_click.py             Shift + click detection in File Explorer
│  ├─ install.py                 Shortcuts, startup entry, right-click menu
│  ├─ account.py                 Optional GitHub / Google sign-in
│  ├─ i18n/                      English dictionary and translator
│  ├─ core/                      Tool registry, job queue, history, helpers
│  └─ tools/                     Tool modules (pdf, image, media, barcode, excel, dev, seo, file…)
├─ static/                       Interface (HTML, CSS, JS, icons, Inter font — OFL)
└─ tests/                        pytest suite
```

## Contributing

Found a bug or have an idea? Open an [issue](../../issues). Pull requests are welcome. When reporting a bug, attaching the `.log` files from `%LOCALAPPDATA%\FileKnife` helps a lot.

## License

FileKnife is released under the [MIT License](LICENSE).

## Support

FileKnife is free and open source. If it's useful to you, you can support its development:

<a href="https://buymeacoffee.com/snmustafa"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy me a coffee" /></a>

## Author

**Mustafa** — I built FileKnife so converting a file never means uploading it to a random website, and I keep working on new projects.

- GitHub: [@snmustafa](https://github.com/snmustafa)
- Instagram: [@snmustafa01](https://instagram.com/snmustafa01)
- Have a project idea? Let's build it together: **mustafagehan01@gmail.com**
