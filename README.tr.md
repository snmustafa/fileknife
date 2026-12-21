# FileKnife (Türkçe)

[English](README.md)

Dosya dönüştür ve düzenle. İsviçre çakısı gibi çok amaçlı, **tamamen bilgisayarınızda çalışan** Windows programı.
PDF, görsel, video, ses, QR/barkod, Excel/CSV, yazılım, SEO, dosya yönetimi ve dönüştürme araçları tek pencerede.

- Dosyalarınız bilgisayarınızdan çıkmaz. Hesap / giriş gerekmez.
- Teknoloji: Python (FastAPI + pywebview) + HTML/CSS/JavaScript; pencere Microsoft WebView2 ile açılır (Windows 10/11'de hazır gelir).

## İndir ve kur (önerilen)
1. [Son sürüm](../../releases/latest) sayfasından **`FileKnife-Setup.exe`** dosyasını indirip çalıştırın.
2. Hepsi bu: FileKnife kendi penceresinde açılır, Gezgin'de Shift + tık çalışır.

Kurulum yönetici izni istemez; Başlat menüsüne (isterseniz masaüstüne ve sağ tık menüsüne) ekler ve
**Ayarlar → Uygulamalar** bölümünden diğer programlar gibi kaldırılır. Verileriniz `%LOCALAPPDATA%\FileKnife` klasöründe tutulur.
Kurulum istemiyorsanız **`FileKnife-portable.zip`** dosyasını açıp `FileKnife.exe`'yi çalıştırın (veriler exe'nin yanında kalır).

---

## Kaynak koddan kurulum (geliştiriciler için)

1. **Python 3.12** kurun → https://www.python.org/downloads/windows/
   Kurulum ekranında **"Add python.exe to PATH"** kutusunu işaretleyin. (3.10 – 3.14 arası çalışır; 3.12 önerilir.)
2. **`install.bat`** dosyasına çift tıklayın. Kurulum:
   - sanal ortamı (`.venv`) oluşturur ve kütüphaneleri internetten kurar (ilk seferde birkaç dakika),
   - **masaüstüne ve Başlat menüsüne "FileKnife"** kısayolunu ekler,
   - **Shift + tık** dinleyicisini kurar (Windows açılışında arka planda başlar) ve **Gönder → FileKnife ile Dönüştür** seçeneğini ekler,
   - isterseniz sağ tık menüsüne **"FileKnife ile Dönüştür"** seçeneğini de ekler,
   - uygulamayı açar.
3. Sonraki kullanımlarda masaüstündeki **FileKnife** simgesine tıklamanız yeterli. Uygulama kendi penceresinde açılır
   (konsol penceresi görünmez); pencereyi kapatınca arka plandaki sunucu da kapanır.

Yönetici izni gerekmez. Kaldırmak için **`uninstall.bat`** (kısayolları, Shift + tık dinleyicisini ve sağ tık menüsünü siler), sonra klasörü silebilirsiniz.
> `start.bat` paneli konsol penceresiyle başlatır (sorun giderme için kullanışlıdır).

### Shift + tık ile dönüştürme paneli
Gezginde veya masaüstünde **Shift tuşunu basılı tutup bir dosyaya tıklayın**. İmlecin yanında dönüştürme paneli açılır:

- Üstte dosyanın türü, adı ve boyutu; altında dosyanın dönüşebileceği formatlar.
- Bir formata tıklayın (veya ok tuşlarıyla seçip **Enter**). Yeni dosya **orijinalin yanına** kaydedilir
  (aynı ad varsa `(2)` eklenir). Birden çok sayfa/dosya çıkan dönüşümlerde (ör. PDF → JPG) dosyanın yanında bir klasör açılır.
- Klavyeden format adı yazarak süzebilirsiniz (`pd` → PDF). **Esc** önce aramayı temizler, sonra paneli kapatır.
- Dönüşüm bitince **Klasörde göster**, **Aç** veya **Başka format** seçebilirsiniz; boyut farkı da gösterilir.
- **Panelde aç** dosyaları uygulamanın **Evrensel Dönüştürücü** sayfasına aktarır (tüm seçenekler ve ayarlar).
- Birden çok dosya için: dosyaları seçin, sonra Shift basılıyken seçili dosyalardan birine tıklayın.
  Tek dosyaya Shift + tıklarsanız yalnızca o dosya açılır; Gezgin'in aralık seçimi geri alınır.
- Klasörlere, desteklenmeyen dosya türlerine ve dosya listesi dışındaki tıklamalara dokunulmaz.
- Panel Windows'un açık/koyu temasına uyar.

Aç/kapat: panelde **Ayarlar → Gezgin ile kullanım**. Aynı yerden sağ tık menüsünü de ekleyebilirsiniz
(Windows 11'de klasik menü için Shift + sağ tık). Dinleyicinin günlüğü `data\shift_click.log` dosyasındadır.

### İsteğe bağlı ek modüller
`extra_modules.bat` ile (veya panelde **Ayarlar → Kur** butonlarıyla) kurulur:

| Modül | Ne işe yarar | Boyut |
|---|---|---|
| rembg | Görselden arka plan kaldırma (yapay zekâ) | ~200 MB + model |
| faster-whisper | Ses/videodaki konuşmayı yazıya dökme, SRT altyazı | ~300 MB + model |
| Argos Translate | İnternetsiz çeviri | ~1-2 GB |
| vtracer | Daha kaliteli PNG/JPG → SVG vektörleştirme | küçük |

Modeller ilk kullanımda **bir kez** indirilir, sonra internetsiz çalışır.

### Harici programlar (ücretsiz, isteğe bağlı)

| Program | Gerektiği yer | İndirme |
|---|---|---|
| **Tesseract OCR** | OCR (görsel/PDF'ten metin), aranabilir PDF. Kurulumda *Turkish* dil paketini işaretleyin. | https://github.com/UB-Mannheim/tesseract/wiki |
| **LibreOffice** veya **Microsoft Office** | Word/Excel/PowerPoint → PDF birebir düzen; DOC/ODT/RTF/PPT dönüşümleri. Yoksa DOCX/XLSX için dahili basit dönüştürücü kullanılır. | https://tr.libreoffice.org/indir/ |
| **7-Zip** veya **WinRAR** | RAR arşivlerini açma | https://www.7-zip.org/ |
| **Calibre** | MOBI / AZW3 / FB2 e-kitap dönüşümleri (EPUB ↔ PDF/Word için gerekmez) | https://calibre-ebook.com/download_windows |

FFmpeg (video/ses) ayrıca kurulmaz; `imageio-ffmpeg` paketiyle otomatik gelir.

### İnternet gerektiren özellikler (açıkça işaretlidir)
- **YouTube / video indirme** (yt-dlp) — yalnızca indirme hakkınız olan içerikler için.
- **Çevrimiçi çeviri** (Google) — çevrimdışı alternatif: Argos Translate.
- **Sayfa SEO analizi** ve **sitemap için site tarama** — URL listesinden sitemap çevrimdışıdır.
- Paket / yapay zekâ modeli **ilk kurulumu**.

Diğer tüm işlemler internet olmadan çalışır.

---

## Araçlar

| Kategori | Araçlar |
|---|---|
| **Dönüştürücüler** | Evrensel Dönüştürücü (94 format, 900+ dönüşüm yolu) + 130 hazır kısayol: WEBP→PNG, JFIF→PNG, HEIC→JPG/PNG/PDF, PNG→SVG, SVG→PNG, MOV→MP4, MP4→MP3, MP3→OGG, MP4/MOV/WEBM→GIF, GIF→MP4, GIF↔APNG, PDF↔EPUB, DOCX↔PDF, XML↔JSON, XLSX↔CSV, YAML/TOML, TTF→WOFF2, SRT↔VTT, RAR→ZIP… |
| **PDF** | Birleştir, böl, sıkıştır, PDF→Word, Word→PDF, PDF→Excel, Excel→PDF, PDF→JPG/PNG, JPG→PDF, OCR, çeviri, şifrele, şifre kaldır, görsel sayfa düzenleyici (sürükle-sırala/döndür/sil/boş sayfa), döndür, sayfa numarası, filigran, metin çıkar, görselleri çıkar |
| **Görsel** | JPG/PNG/WEBP/AVIF/BMP/TIFF/GIF/ICO dönüştür, TinyPNG tarzı sıkıştırma, boyutlandır, arka plan kaldır, kalite iyileştir/2x-4x büyüt, döndür/aynala/oran kırp, logo/yazı filigranı, EXIF bilgisi, animasyon dönüştür, görsellerden GIF |
| **Video** | YouTube/video indir, dönüştür (MP4, MKV, MOV, WEBM, AVI, WMV…), sıkıştır (hedef MB), kes, birleştir, GIF/WEBP/APNG oluştur, döndür/hız/sessiz, kare yakala, altyazı dönüştür/kaydır, medya bilgisi |
| **Ses** | Format dönüştür, MP3 kes (fade), birleştir (crossfade), gürültü azalt/temizle, ses seviyesi/hız/ton, konuşmayı metne çevir (TXT/SRT/VTT) |
| **QR ve Barkod** | QR (URL, Wi-Fi, vCard, WhatsApp, e-posta, SMS, konum; renkli, logolu), EAN-13, EAN-8, UPC-A, Code128, Data Matrix, toplu üretim, Excel'den barkod + A4 etiket sayfası PDF, EAN kontrol hanesi / sıralı EAN üretimi |
| **Excel / CSV** | Birleştir, veri temizle, toplu fiyat düzenle (zam/indirim/KDV/yuvarlama ,90 ,99), KDV & yüzde hesaplama, böl, iki tabloyu karşılaştır |
| **Yazılım** | JSON & XML düzenleyici (ağaç görünümü), HTML/CSS/JS canlı düzenleyici, regex test, Base64, hash (MD5/SHA/CRC32/HMAC), UUID (v4/v7), şifre üretici, CSS/JS/HTML/SQL biçimlendir-küçült, metin dönüştürücü, metin karşılaştır |
| **SEO / Web** | Meta etiket oluşturucu (Google önizlemeli), sitemap.xml, robots.txt, UTM'li QR link, HTML temizleyici, URL araçları (slug, encode/decode, UTM), sayfa SEO analizi, anahtar kelime yoğunluğu |
| **Dosya Yönetimi** | ZIP/RAR/7Z/TAR açma (şifreli), ZIP/7Z oluşturma (AES-256 şifre), arşiv dönüştürme, toplu isim değiştirme (klasörde, önizleme + geri al), dosya karşılaştırma, kopya dosya bulucu |
| **Ekstra** | OCR, metin/belge çevirisi, birim dönüştürücü (tork, basınç, yakıt dahil), renk kodları (HEX/RGB/HSL/CMYK, WCAG kontrast), zaman/tarih dönüştürücü, seri numarası üretici |

### Panel özellikleri
- **Dil**: varsayılan İngilizce. Üst çubuktaki **EN / TR** düğmesinden veya **Ayarlar → Dil / Language** kartından Türkçeye geçilir; dönüştürme penceresi de aynı dili kullanır. Çeviriler `app/i18n/en.json` dosyasındadır.
- Sol menüde kategoriler, üstte anlık araç arama (**Ctrl+K**). Aramaya `xml json`, `heic pdf` gibi iki format yazınca doğrudan dönüşüm önerilir.
- **Favoriler** (☆) ve **son kullanılanlar**
- **Sürükle-bırak** ve **Ctrl+V** ile dosya ekleme; dosyalar seçildiği anda arka planda yüklenir
- **Toplu işlem**: araçların çoğu birden fazla dosyayı tek seferde işler
- **İlerleme çubuğu** (yükleme + işlem yüzdesi), iptal butonu
- **Öncesi / sonrası boyut karşılaştırması** (dosya başına ve toplam)
- **Tek tıkla indirme**, çoklu sonuçta **ZIP** olarak indirme, **Klasörde Aç**
- **Karanlık / aydınlık tema**
- **İşlem geçmişi** (eski çıktıları yeniden indirme)
- **Zincirleme işlem**: birden çok aracı sırayla çalıştırma, zincirleri kaydetme; ayrıca her sonuçta "Sonucu başka araçla işle"
- Ana sayfada **akıllı dosya bırakma**: dosyayı bırakın, uygun araçlar ve dönüşümler listelensin
- **Ayarlar**: eksik bileşenleri gösterir, tek tıkla kurar, paneli yeniden başlatır, otomatik temizlik ayarı

---

## Hakkımda ve isteğe bağlı giriş
Sol menüdeki **Hakkımda** sayfasında geliştirici bilgileri, Buy Me a Coffee, GitHub, Instagram ve e-posta bağlantıları var.
Bu bilgiler `app/about.json` dosyasından okunur; değiştirmek için yalnızca o dosyayı düzenleyin.

Giriş zorunlu değildir. GitHub veya Google ile giriş yapan kullanıcının adı ve fotoğrafı panelde görünür;
GitHub Sponsors üzerinden destek olanlara **Destekçi** rozeti verilir. Erişim anahtarı saklanmaz, yalnızca profil
bilgisi `data/account.json` dosyasına yazılır. Çıkış yapınca silinir.

Girişin çalışması için uygulama kimlikleri bir kez oluşturulup `app/oauth.json` dosyasına yazılır:

**GitHub** → https://github.com/settings/developers → *New OAuth App*
- Application name: `FileKnife`, Homepage URL: GitHub sayfanız, Authorization callback URL: `http://127.0.0.1:8000`
- Oluşturduktan sonra **Enable Device Flow** kutusunu işaretleyin.
- *Client ID* değerini `github_client_id` alanına yazın. (Client secret gerekmez.)

**Google** → https://console.cloud.google.com/ → yeni proje → *APIs & Services*
- *OAuth consent screen*: User type **External**, uygulama adı `FileKnife`, kapsamlar `openid`, `email`, `profile`.
  Herkese açmak için *Publish app* deyin (test modunda yalnızca eklediğiniz test kullanıcıları girebilir).
- *Credentials → Create credentials → OAuth client ID → Application type: Desktop app*.
- *Client ID* ve *Client secret* değerlerini `google_client_id` ve `google_client_secret` alanlarına yazın.
  Masaüstü uygulamalarında bu değerler gizli sayılmaz; Google bu tür istemcilerde güvenliği PKCE ile sağlar.

## Exe oluşturma (Windows)
Kaynak koddan tek klasörlük bir `FileKnife.exe` üretmek için **`build_exe.bat`** dosyasına çift tıklayın
(önce `install.bat` ile kurulum yapılmış olmalı). Sonuç: `dist\FileKnife\FileKnife.exe` ve `dist\FileKnife-windows.zip`.
[Inno Setup 6](https://jrsoftware.org/isinfo.php) kuruluysa `iscc installer.iss` komutu `dist\FileKnife-Setup.exe` kurulum dosyasını üretir.
GitHub'da her yayınlanan sürümde kurulum dosyası ve taşınabilir zip otomatik derlenip sürüme eklenir.

Exe sürümünde Python gerekmez. Komutlar:

| Komut | Ne yapar |
|---|---|
| `FileKnife.exe` | Uygulamayı açar |
| `FileKnife.exe --install --context-menu` | Kısayollar + Shift + tık + sağ tık menüsü |
| `FileKnife.exe --uninstall` | Hepsini kaldırır |

Ek yapay zekâ modülleri (rembg, whisper, Argos) exe sürümüne panelden kurulamaz; bunlar için kaynak koddan kurulum gerekir.

## GitHub'a yükleme
- `.venv`, `data`, `build`, `dist` klasörleri `.gitignore` ile dışarıda bırakılır; exe'yi depoya değil **Releases** bölümüne yükleyin.
- Depoda `v` ile başlayan bir etiket (ör. `v2.0.0`) yayınlandığında `.github/workflows/build.yml` Windows'ta exe'yi derleyip
  sürüme `FileKnife-windows.zip` olarak ekler. *Actions* sekmesinden elle de çalıştırılabilir.

## Yeni araç eklemek (modüler yapı)

`app/tools/` klasörüne yeni bir `.py` dosyası koyun. Panel açılışta otomatik yükler; form, menü, arama, geçmiş ve zincirleme kendiliğinden çalışır.

```python
# app/tools/benim_araclarim.py
from ..core.registry import P, tool

@tool(id="buyuk_harf_dosya", name="Metin Dosyasını Büyük Harf Yap", category="extra",
      files="multi", accept=".txt", desc="TXT dosyalarındaki metni büyük harfe çevirir.",
      params=[P("tr", "Türkçe kurallarını kullan", "checkbox", default=True)])
def buyuk_harf(ctx):
    for i, f in ctx.iter(ctx.files, "Çevriliyor"):      # ilerleme otomatik
        metin = f.read_text(encoding="utf-8")
        if ctx.p["tr"]:
            metin = metin.replace("i", "İ").replace("ı", "I")
        ctx.out(f"{f.stem}_BUYUK.txt", src=f).write_text(metin.upper(), encoding="utf-8")
```

- `ctx.files` girdi dosyaları, `ctx.p` form değerleri, `ctx.out(ad)` çıktı yolu, `ctx.progress(%, mesaj)` ilerleme, `ctx.text` / `ctx.html` ekranda gösterilecek sonuç.
- Parametre türleri: `text, textarea, number, int, range, select, checkbox, color, password, column (Excel sütunu), sheet, file`.
- `show_if={"alan": ["değer"]}` ile alanları koşullu gösterebilirsiniz.
- `requires=[...]` ile gereken bileşenleri belirtirseniz panel eksikse kullanıcıyı uyarır.

Yeni dönüşüm formatı eklemek için `app/tools/convert_hub.py` içindeki format listelerine ve `convert_one()` fonksiyonuna bakın.

## Klasör yapısı

```
arac-paneli/
├─ install.bat               ← ilk kurulum (kısayollar + sağ tık menüsü)
├─ uninstall.bat            ← kısayolları ve sağ tık menüsünü kaldırır
├─ start.bat            ← konsollu başlatma (sorun giderme)
├─ shift_click.pyw         ← Shift + tık dinleyicisi (Windows açılışında başlar)
├─ context_menu.pyw           ← sağ tık / Gönder "FileKnife ile Dönüştür"
├─ extra_modules.bat       ← isteğe bağlı yapay zekâ modülleri
├─ setup_deps.py            ← bağımlılık kurulumu (otomatik)
├─ requirements.txt
├─ tests/               ← otomatik testler (python -m pytest tests)
├─ build_exe.bat      ← FileKnife.exe derler (dist\\FileKnife)
├─ fileknife.spec       ← exe derleme ayarı (PyInstaller)
├─ app/
│  ├─ main.py            ← FastAPI sunucusu ve API
│  ├─ desktop.py         ← masaüstü uygulaması (pencere + sunucu yönetimi)
│  ├─ shell.py           ← dönüştürme paneli (Shift + tık ve sağ tık ortak)
│  ├─ shift_click.py     ← Gezgin'de Shift + tık algılama
│  ├─ install.py         ← kısayollar, açılış kaydı ve sağ tık kaydı
│  ├─ core/              ← araç kaydı, iş kuyruğu, geçmiş, yardımcılar
│  └─ tools/             ← araç modülleri (pdf, image, media, barcode, excel, dev, seo, file, extra, convert_hub)
├─ static/               ← arayüz (index.html, app.css, app.js, widgets.js, icons.js, fonts/ Inter yazı tipi — OFL lisanslı)
└─ data/                 ← yüklemeler, çıktılar, geçmiş (otomatik oluşur)
```

## Başka bilgisayara kurma
Klasörü kopyalarken **`.venv`** ve **`data`** klasörlerini kopyalamayın (`.venv` o bilgisayardaki Python'a bağlıdır).
Kopyalasanız bile `start.bat` bozuk sanal ortamı algılayıp otomatik yeniden oluşturur. Yeni bilgisayarda Python kurulu olmalıdır.

## Güvenlik
Sunucu yalnızca `127.0.0.1` adresini dinler ve yalnızca panelin kendi sayfasından gelen işlem isteklerini kabul eder;
başka bir web sitesi arka planda panele komut gönderemez. Klasördeki `.htaccess`, klasör WAMP/Apache `www` içinde dursa bile
dosyalara web üzerinden erişilmesini engeller.

## Sorun giderme
- **"...pythoncore-3.xx-64\\python.exe: Sistem belirtilen yolu bulamıyor"**: Klasör başka bilgisayardan `.venv` ile birlikte kopyalanmış. `.venv` klasörünü silin ve `start.bat`'ı tekrar çalıştırın (güncel start.bat bunu kendisi yapar).
- **Uygulama açılmıyor**: `data\app.log` ve `data\server.log` dosyalarına bakın; `start.bat` ile açıp konsoldaki hatayı görebilirsiniz.
- **Shift + tık panel açmıyor**: Ayarlar → Gezgin ile kullanım bölümünde "Dinleyici çalışıyor" yazmalı; yazmıyorsa kutuyu kapatıp açın. Sorunlar `data\shift_click.log` dosyasına yazılır. Panel yalnızca dosya listesindeki dosyalarda açılır (Win 11 "Giriş" sayfasında açılmaz).
- **Sağ tık menüsünde çıkmıyor**: Windows 11'de Shift + sağ tık kullanın; yine yoksa Ayarlar → Gezgin ile kullanım → Sağ tık menüsüne de ekle. Sorunlar `data\panel.log` dosyasına yazılır.
- **"Python bulunamadı"**: Python'u "Add to PATH" seçeneğiyle yeniden kurun.
- **Bir araç "eksik bileşen" diyor**: Ayarlar sayfasında **Kur** butonuna basın, ardından **Paneli yeniden başlat**.
- **Kurulumu baştan yapmak**: `.venv` klasörünü silip `start.bat`'ı çalıştırın (veya `extra_modules.bat` → 6).
- **YouTube indirme hata veriyor**: Ayarlar → yt-dlp **Güncelle**.
- **Port 8000 dolu**: `set ARAC_PORT=8010` yazıp `start.bat`'ı aynı pencereden çalıştırın.
- **Disk doluyor**: Ayarlar → otomatik temizlik süresini ayarlayın veya geçmişi temizleyin.
