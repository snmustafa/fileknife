"""Video, audio and GIF tools (FFmpeg)."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from ..core import utils
from ..core.registry import P, tool
from ..core.utils import ToolError, fmt_time, media_info, parse_time, run_ffmpeg
from ._common import AUDIO_EXT, IMG_EXT, VIDEO_EXT

MEDIA_EXT = ",".join(sorted(set(VIDEO_EXT.split(",") + AUDIO_EXT.split(","))))

_enc_cache: set | None = None


def encoders() -> set:
    global _enc_cache
    if _enc_cache is None:
        exe = utils.need_ffmpeg()
        r = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, creationflags=utils.NO_WINDOW)
        _enc_cache = {l.split()[1] for l in r.stdout.decode("utf-8", "replace").splitlines()
                      if len(l.split()) > 1 and l.startswith(" ") and l.split()[0][0] in "VAS"}
    return _enc_cache


def acodec(fmt: str, bitrate: str = "192k") -> list:
    e = encoders()
    m = {
        "mp3": ["-c:a", "libmp3lame", "-b:a", bitrate],
        "wav": ["-c:a", "pcm_s16le"],
        "aiff": ["-c:a", "pcm_s16be"],
        "flac": ["-c:a", "flac"],
        "m4a": ["-c:a", "aac", "-b:a", bitrate],
        "aac": ["-c:a", "aac", "-b:a", bitrate],
        "ogg": ["-c:a", "libvorbis", "-b:a", bitrate] if "libvorbis" in e else ["-c:a", "vorbis", "-strict", "-2"],
        "opus": ["-c:a", "libopus", "-b:a", bitrate] if "libopus" in e else ["-c:a", "opus", "-strict", "-2"],
        "wma": ["-c:a", "wmav2", "-b:a", bitrate],
        "mp2": ["-c:a", "mp2", "-b:a", bitrate],
    }
    if fmt not in m:
        raise ToolError(f"Desteklenmeyen ses formatı: {fmt}")
    return m[fmt]


def vcodec(fmt: str, crf: int = 23, preset: str = "medium", audio: bool = True) -> list:
    """Video(+audio) encoder arguments for the target container."""
    args = _vcodec(fmt, crf, preset)
    if audio:
        return args
    out, skip = [], 0
    for a in args:
        if skip:
            skip -= 1
            continue
        if a in ("-c:a", "-b:a", "-ac", "-ar"):
            skip = 1
            continue
        if a == "-strict":
            skip = 1
            continue
        out.append(a)
    return out + ["-an"]


def _vcodec(fmt: str, crf: int = 23, preset: str = "medium") -> list:
    x264 = ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p"]
    aac = ["-c:a", "aac", "-b:a", "160k"]
    if fmt in ("mp4", "m4v", "mov"):
        return x264 + aac + ["-movflags", "+faststart"]
    if fmt in ("mkv", "flv", "ts"):
        return x264 + aac
    if fmt == "3gp":
        return ["-c:v", "libx264", "-profile:v", "baseline", "-crf", str(crf + 3), "-preset", preset,
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-ac", "1", "-ar", "44100"]
    if fmt == "webm":
        a = ["-c:a", "libopus", "-b:a", "128k"] if "libopus" in encoders() else ["-c:a", "libvorbis"]
        return ["-c:v", "libvpx-vp9", "-crf", str(min(63, crf + 10)), "-b:v", "0", "-deadline", "good",
                "-cpu-used", "4", "-row-mt", "1", "-pix_fmt", "yuv420p"] + a
    if fmt == "avi":
        return ["-c:v", "mpeg4", "-vtag", "xvid", "-q:v", "4", "-c:a", "libmp3lame", "-b:a", "192k"]
    if fmt == "wmv":
        return ["-c:v", "wmv2", "-q:v", "4", "-c:a", "wmav2", "-b:a", "192k"]
    if fmt in ("mpg", "mpeg"):
        return ["-c:v", "mpeg2video", "-q:v", "4", "-c:a", "mp2", "-b:a", "192k"]
    raise ToolError(f"Desteklenmeyen video formatı: {fmt}")


VIDEO_FORMATS = [("mp4", "MP4 (H.264)"), ("mkv", "MKV"), ("mov", "MOV"), ("webm", "WEBM (VP9)"), ("avi", "AVI"),
                 ("wmv", "WMV"), ("flv", "FLV"), ("m4v", "M4V"), ("mpg", "MPG"), ("3gp", "3GP"), ("ts", "TS")]
AUDIO_FORMATS = [("mp3", "MP3"), ("wav", "WAV"), ("m4a", "M4A (AAC)"), ("aac", "AAC"), ("ogg", "OGG"), ("opus", "OPUS"),
                 ("flac", "FLAC"), ("wma", "WMA"), ("aiff", "AIFF")]
BITRATES = [("96k", "96 kbps"), ("128k", "128 kbps"), ("192k", "192 kbps"), ("256k", "256 kbps"), ("320k", "320 kbps")]


def seek(sec: float) -> list:
    """Start time (not added when 0: -ss 0 drops the first frames in some containers)."""
    return ["-ss", fmt_time(sec)] if sec and sec > 0.001 else []


def scale_filter(res: str):
    if res in ("", "keep", "0"):
        return None
    h = int(res)
    return f"scale=-2:'min({h},ih)':flags=lanczos"


# ================================================================== VIDEO
@tool(id="yt_download", name="YouTube / Video İndir", category="video", files="none", internet="required",
      desc="İzniniz olan (kendi, lisanslı veya serbest) videoları MP4 veya MP3 olarak indirin.",
      requires=["ytdlp", "ffmpeg"], keywords="youtube indir download mp3 mp4 ytdlp instagram",
      note="Yalnızca indirme hakkına sahip olduğunuz içerikler için kullanın. YouTube sık değişiklik yaptığından "
           "hata alırsanız Ayarlar sayfasından yt-dlp'yi güncelleyin.",
      params=[P("url", "Video adresi (URL)", required=True, placeholder="https://www.youtube.com/watch?v=..."),
              P("kind", "İndirme türü", "select", options=[("mp4", "Video (MP4)"), ("mp3", "Yalnızca ses (MP3)"),
                                                           ("m4a", "Yalnızca ses (M4A)")]),
              P("quality", "Maksimum çözünürlük", "select", default="1080", show_if={"kind": ["mp4"]},
                options=[("2160", "4K"), ("1440", "1440p"), ("1080", "1080p"), ("720", "720p"), ("480", "480p"), ("360", "360p")]),
              P("abr", "Ses kalitesi", "select", default="192", show_if={"kind": ["mp3"]},
                options=[("128", "128 kbps"), ("192", "192 kbps"), ("320", "320 kbps")]),
              P("playlist", "Oynatma listesinin tamamını indir", "checkbox"),
              P("subs", "Altyazıları da indir (varsa)", "checkbox"),
              P("consent", "Bu içeriği indirme hakkım olduğunu onaylıyorum", "checkbox", default=False)])
def yt_download(ctx):
    import yt_dlp
    p = ctx.p
    if not p["consent"]:
        raise ToolError("Devam etmek için indirme hakkınız olduğunu onaylayın.")
    url = p["url"].strip()
    if not re.match(r"^https?://", url):
        raise ToolError("Geçerli bir URL girin (https:// ile başlamalı).")
    state = {"n": 0}

    def hook(d):
        if ctx.cancelled:
            raise yt_dlp.utils.DownloadCancelled("İptal")
        if d.get("status") == "downloading":
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if tot:
                pct = d.get("downloaded_bytes", 0) * 100 / tot
                speed = d.get("speed") or 0
                ctx.progress(min(95, pct * 0.95), f"İndiriliyor %{pct:.0f}  ({speed / 1048576:.1f} MB/sn)")
        elif d.get("status") == "finished":
            ctx.progress(96, "Birleştiriliyor / dönüştürülüyor...")

    opts = {
        "outtmpl": str(ctx.out_dir / "%(title).150B [%(id)s].%(ext)s"),
        "ffmpeg_location": utils.ffmpeg_dir(),
        "noplaylist": not p["playlist"],
        "progress_hooks": [hook],
        "quiet": True, "no_warnings": True, "noprogress": True,
        "windowsfilenames": True,
        "restrictfilenames": False,
        "paths": {"temp": str(ctx.tmp)},
    }
    if p["kind"] == "mp4":
        h = p["quality"]
        opts["format"] = (f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b")
        opts["merge_output_format"] = "mp4"
    else:
        opts["format"] = "ba[ext=m4a]/ba/b"
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": p["kind"],
                                   "preferredquality": p["abr"] if p["kind"] == "mp3" else "0"}]
    if p["subs"]:
        opts.update({"writesubtitles": True, "subtitleslangs": ["tr", "en"], "subtitlesformat": "srt/best"})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = (info or {}).get("title", "")
    except yt_dlp.utils.DownloadCancelled:
        raise utils.Cancelled()
    except Exception as e:
        msg = str(e).replace("\x1b[0;31mERROR:\x1b[0m ", "")
        raise ToolError(f"İndirilemedi: {msg[:500]}")
    for f in ctx.out_dir.glob("*.part"):
        f.unlink(missing_ok=True)
    ctx.log(f"İndirildi: {title}")


@tool(id="video_convert", name="Video Dönüştür", category="video", files="multi", accept=VIDEO_EXT,
      desc="MP4, MKV, MOV, WEBM, AVI, WMV, FLV, MPG, 3GP arasında dönüştürün veya sesi MP3 olarak çıkarın.",
      requires=["ffmpeg"], keywords="convert donustur mov mp4 avi mkv webm wmv",
      params=[P("format", "Hedef format", "select", options=VIDEO_FORMATS + [("mp3", "MP3 (yalnızca ses)"),
                                                                            ("m4a", "M4A (yalnızca ses)"), ("wav", "WAV (yalnızca ses)")]),
              P("quality", "Kalite", "select", default="23", options=[("18", "Çok yüksek"), ("21", "Yüksek"),
                                                                     ("23", "Standart"), ("27", "Düşük (küçük dosya)")]),
              P("res", "Çözünürlük", "select", options=[("keep", "Değiştirme"), ("2160", "4K"), ("1080", "1080p"),
                                                         ("720", "720p"), ("480", "480p"), ("360", "360p")]),
              P("fast", "Mümkünse yeniden kodlamadan kopyala (çok hızlı)", "checkbox", default=False)])
def video_convert(ctx):
    p = ctx.p
    fmt = p["format"]
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        out = ctx.out(f"{f.stem}.{fmt}", src=f)
        if fmt in ("mp3", "m4a", "wav"):
            if not info["has_audio"]:
                raise ToolError(f"{f.name} dosyasında ses yok.")
            args = ["-i", f, "-vn", *acodec(fmt, "192k"), out]
        elif p["fast"] and scale_filter(p["res"]) is None and fmt in ("mp4", "mkv", "mov", "m4v", "ts"):
            args = ["-i", f, "-map", "0:v:0?", "-map", "0:a?", "-c", "copy", *(["-movflags", "+faststart"]
                    if fmt in ("mp4", "mov", "m4v") else []), out]
        else:
            vf = scale_filter(p["res"])
            args = ["-i", f, *(["-vf", vf] if vf else []), *vcodec(fmt, int(p["quality"]), audio=info["has_audio"]), out]
        try:
            run_ffmpeg(args, ctx, info["duration"], i * 100 / n, (i + 1) * 100 / n, f"{f.name} dönüştürülüyor")
        except ToolError:
            if p["fast"]:
                ctx.log(f"{f.name}: hızlı kopyalama uygun değil, yeniden kodlanıyor.")
                run_ffmpeg(["-i", f, *vcodec(fmt, int(p["quality"])), out], ctx, info["duration"],
                           i * 100 / n, (i + 1) * 100 / n)
            else:
                raise


@tool(id="video_compress", name="Video Sıkıştır", category="video", files="multi", accept=VIDEO_EXT,
      desc="Video boyutunu kalite veya hedef dosya boyutuna göre küçültün (WhatsApp, e-posta için ideal).",
      requires=["ffmpeg"], keywords="compress kucult whatsapp boyut",
      params=[P("mode", "Yöntem", "select", options=[("quality", "Kaliteye göre"), ("size", "Hedef dosya boyutuna göre")]),
              P("level", "Sıkıştırma", "select", default="28", show_if={"mode": ["quality"]},
                options=[("24", "Hafif (yüksek kalite)"), ("28", "Önerilen"), ("32", "Güçlü"), ("36", "Çok güçlü")]),
              P("target_mb", "Hedef boyut (MB)", "number", default=16, min=0.5, show_if={"mode": ["size"]}),
              P("res", "Maksimum çözünürlük", "select", default="keep", options=[
                  ("keep", "Değiştirme"), ("1080", "1080p"), ("720", "720p"), ("480", "480p"), ("360", "360p")]),
              P("fps", "Kare hızı sınırı", "select", options=[("keep", "Değiştirme"), ("30", "30 fps"), ("24", "24 fps")]),
              P("codec", "Kodek", "select", options=[("h264", "H.264 (her yerde oynar)"), ("h265", "H.265/HEVC (daha küçük)")]),
              P("mute", "Sesi kaldır", "checkbox")])
def video_compress(ctx):
    p = ctx.p
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        if not info["has_video"]:
            raise ToolError(f"{f.name} bir video değil.")
        vf = []
        if scale_filter(p["res"]):
            vf.append(scale_filter(p["res"]))
        if p["fps"] != "keep":
            vf.append(f"fps='min({p['fps']},source_fps)'")
        codec = "libx265" if p["codec"] == "h265" else "libx264"
        args = ["-i", f, *(["-vf", ",".join(vf)] if vf else []), "-c:v", codec, "-preset", "medium", "-pix_fmt", "yuv420p"]
        if codec == "libx265":
            args += ["-tag:v", "hvc1"]
        abr = 96
        if p["mute"] or not info["has_audio"]:
            args += ["-an"]
            abr = 0
        else:
            args += ["-c:a", "aac", "-b:a", f"{abr}k"]
        if p["mode"] == "size":
            dur = info["duration"] or 1
            total_kbps = p["target_mb"] * 8 * 1024 / dur
            vk = int(total_kbps * 0.96 - abr)
            if vk < 50:
                raise ToolError(f"{f.name}: hedef boyut bu süre için çok küçük ({fmt_time(dur)}). Daha büyük bir değer girin.")
            args += ["-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.4)}k", "-bufsize", f"{vk * 2}k"]
        else:
            crf = int(p["level"]) + (2 if codec == "libx265" else 0)
            args += ["-crf", str(crf)]
        out = ctx.out(f"{f.stem}_sikistirilmis.mp4", src=f)
        args += ["-movflags", "+faststart", out]
        run_ffmpeg(args, ctx, info["duration"], i * 100 / n, (i + 1) * 100 / n, f"{f.name} sıkıştırılıyor")
        if p["mode"] == "quality" and out.stat().st_size > f.stat().st_size and f.suffix.lower() == ".mp4":
            ctx.log(f"{f.name}: video zaten verimli sıkıştırılmış; daha güçlü seviye veya düşük çözünürlük deneyin.")


@tool(id="video_cut", name="Video Kes", category="video", files="single", accept=VIDEO_EXT,
      desc="Videonun istediğiniz bölümünü başlangıç ve bitiş zamanına göre kesin.", requires=["ffmpeg"],
      keywords="cut trim kes kirp bolum",
      params=[P("start", "Başlangıç", default="00:00:00", placeholder="dd:ss veya sa:dd:ss"),
              P("end", "Bitiş (boş = sonuna kadar)", placeholder="00:01:30"),
              P("mode", "Yöntem", "select", options=[("precise", "Hassas (kare doğruluğunda, yeniden kodlar)"),
                                                     ("fast", "Hızlı (kayıpsız, anahtar kareye göre)")])])
def video_cut(ctx):
    p = ctx.p
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        s = parse_time(p["start"])
        e = parse_time(p["end"]) if p["end"].strip() else info["duration"]
        if e <= s:
            raise ToolError("Bitiş zamanı başlangıçtan büyük olmalı.")
        if info["duration"] and s >= info["duration"]:
            raise ToolError(f"Başlangıç zamanı video süresini ({fmt_time(info['duration'])}) aşıyor.")
        ext = f.suffix.lower().lstrip(".") or "mp4"
        out = ctx.out(f"{f.stem}_kesit.{ext}", src=f)
        if p["mode"] == "fast":
            args = [*seek(s), "-i", f, "-t", fmt_time(e - s), "-map", "0", "-c", "copy",
                    "-avoid_negative_ts", "make_zero", out]
        else:
            fmt = ext if ext in dict(VIDEO_FORMATS) else "mp4"
            if fmt != ext:
                out = ctx.out(f"{f.stem}_kesit.mp4", src=f)
            args = [*seek(s), "-i", f, "-t", fmt_time(e - s), *vcodec(fmt, 20, audio=info["has_audio"]), out]
        run_ffmpeg(args, ctx, e - s, 0, 100, "Kesiliyor")


@tool(id="video_merge", name="Video Birleştir", category="video", files="multi", accept=VIDEO_EXT, min_files=2,
      desc="Birden fazla videoyu sırayla tek videoda birleştirin. Farklı boyutlar otomatik uyumlanır.",
      requires=["ffmpeg"], keywords="merge birlestir concat join",
      params=[P("res", "Çıktı çözünürlüğü", "select", options=[("first", "İlk videoya göre"), ("1080", "1080p yatay"),
                                                               ("720", "720p yatay"), ("v1080", "1080x1920 dikey (Reels)")]),
              P("fps", "Kare hızı", "select", default="30", options=[("24", "24"), ("25", "25"), ("30", "30"), ("60", "60")]),
              P("name", "Dosya adı", default="birlesik.mp4")])
def video_merge(ctx):
    p = ctx.p
    infos = [media_info(f) for f in ctx.files]
    for f, inf in zip(ctx.files, infos):
        if not inf["has_video"]:
            raise ToolError(f"{f.name} video içermiyor.")
    if p["res"] == "first":
        W, H = infos[0]["width"] or 1280, infos[0]["height"] or 720
    else:
        W, H = {"1080": (1920, 1080), "720": (1280, 720), "v1080": (1080, 1920)}[p["res"]]
    W, H = W - W % 2, H - H % 2
    args, fparts, n = [], [], len(ctx.files)
    for f in ctx.files:
        args += ["-i", f]
    extra = n
    for i, inf in enumerate(infos):
        fparts.append(f"[{i}:v:0]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                      f"setsar=1,fps={p['fps']},format=yuv420p[v{i}]")
        if inf["has_audio"]:
            fparts.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
        else:
            args += ["-f", "lavfi", "-t", f"{inf['duration']:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            fparts.append(f"[{extra}:a]anull[a{i}]")
            extra += 1
    fparts.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]")
    name = p["name"] or "birlesik.mp4"
    out = ctx.out(name if name.lower().endswith(".mp4") else name + ".mp4")
    args += ["-filter_complex", ";".join(fparts), "-map", "[v]", "-map", "[a]", *vcodec("mp4", 21), out]
    run_ffmpeg(args, ctx, sum(i["duration"] for i in infos), 0, 100, "Birleştiriliyor")


@tool(id="video_gif", name="Videodan GIF", category="video", also=["image"], files="single", accept=VIDEO_EXT,
      desc="Videonun bir bölümünden yüksek kaliteli animasyonlu GIF, WEBP veya APNG oluşturun.", requires=["ffmpeg"],
      keywords="gif video mp4 to gif webm mov animasyon",
      params=[P("start", "Başlangıç", default="0"), P("duration", "Süre (sn)", "number", default=5, min=0.5, max=120),
              P("fps", "Kare hızı", "int", default=12, min=2, max=50),
              P("width", "Genişlik (px)", "int", default=480, min=64, max=1920),
              P("format", "Format", "select", options=[("gif", "GIF"), ("webp", "Animasyonlu WEBP"), ("apng", "APNG")]),
              P("loop", "Sonsuz döngü", "checkbox", default=True)])
def video_gif(ctx):
    p = ctx.p
    for f in ctx.files:
        info = media_info(f)
        s = parse_time(p["start"])
        d = min(p["duration"], max(0.1, (info["duration"] or s + p["duration"]) - s))
        base = f"fps={p['fps']},scale={p['width']}:-1:flags=lanczos"
        fmt = p["format"]
        out = ctx.out(f"{f.stem}.{'png' if fmt == 'apng' else fmt}", src=f)
        loop = "0" if p["loop"] else ("-1" if fmt == "gif" else "1")
        if fmt == "gif":
            fc = f"[0:v]{base},split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a"
            args = [*seek(s), "-t", f"{d:.3f}", "-i", f, "-filter_complex", fc, "-loop", loop, out]
        elif fmt == "webp":
            args = [*seek(s), "-t", f"{d:.3f}", "-i", f, "-vf", base, "-c:v", "libwebp_anim" if "libwebp_anim"
                    in encoders() else "libwebp", "-quality", "80", "-loop", loop, "-an", out]
        else:
            args = [*seek(s), "-t", f"{d:.3f}", "-i", f, "-vf", base, "-c:v", "apng", "-plays",
                    "0" if p["loop"] else "1", "-an", "-f", "apng", out]
        run_ffmpeg(args, ctx, d, 0, 100, "GIF oluşturuluyor")


@tool(id="video_edit", name="Video Düzenle", category="video", files="multi", accept=VIDEO_EXT,
      desc="Videoyu döndürün, aynalayın, hızlandırın/yavaşlatın, sesini kapatın veya ses seviyesini değiştirin.",
      requires=["ffmpeg"], keywords="rotate dondur hiz speed sessiz mute volume ters",
      params=[P("rotate", "Döndür", "select", options=[("0", "Yok"), ("90", "90° sağa"), ("180", "180°"), ("270", "90° sola")]),
              P("flip", "Aynala", "select", options=[("none", "Yok"), ("h", "Yatay"), ("v", "Dikey")]),
              P("speed", "Hız", "select", default="1", options=[("0.25", "0.25x"), ("0.5", "0.5x"), ("0.75", "0.75x"),
                                                               ("1", "Normal"), ("1.25", "1.25x"), ("1.5", "1.5x"),
                                                               ("2", "2x"), ("4", "4x")]),
              P("audio", "Ses", "select", options=[("keep", "Koru"), ("mute", "Kaldır")]),
              P("volume", "Ses seviyesi (%)", "int", default=100, min=0, max=400, show_if={"audio": ["keep"]})])
def video_edit(ctx):
    p = ctx.p
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        vf = []
        r = p["rotate"]
        if r == "90":
            vf.append("transpose=1")
        elif r == "180":
            vf.append("transpose=1,transpose=1")
        elif r == "270":
            vf.append("transpose=2")
        if p["flip"] == "h":
            vf.append("hflip")
        elif p["flip"] == "v":
            vf.append("vflip")
        sp = float(p["speed"])
        if sp != 1:
            vf.append(f"setpts=PTS/{sp}")
        af = []
        if sp != 1:
            x = sp
            while x > 2:
                af.append("atempo=2.0")
                x /= 2
            while x < 0.5:
                af.append("atempo=0.5")
                x /= 0.5
            af.append(f"atempo={x}")
        if p["volume"] != 100:
            af.append(f"volume={p['volume'] / 100}")
        args = ["-i", f]
        if vf:
            args += ["-vf", ",".join(vf)]
        keep_audio = p["audio"] != "mute" and info["has_audio"]
        if keep_audio and af:
            args += ["-af", ",".join(af)]
        out = ctx.out(f"{f.stem}_duzenli.mp4", src=f)
        args += [*vcodec("mp4", 21, audio=keep_audio), out]
        run_ffmpeg(args, ctx, info["duration"] / sp, i * 100 / n, (i + 1) * 100 / n, f"{f.name} işleniyor")


@tool(id="video_frames", name="Videodan Kare Yakala", category="video", also=["image"], files="single", accept=VIDEO_EXT,
      desc="Videodan belirli aralıklarla veya belirli anlarda JPG/PNG kareler çıkarın.", requires=["ffmpeg"],
      keywords="frame screenshot kare resim thumbnail kapak",
      params=[P("mode", "Yöntem", "select", options=[("every", "Her N saniyede bir"), ("times", "Belirli zamanlarda"),
                                                     ("count", "Toplam N kare (eşit aralıklı)")]),
              P("n", "Değer (saniye veya kare sayısı)", "number", default=5, min=0.1, show_if={"mode": ["every", "count"]}),
              P("times", "Zamanlar (virgülle)", default="0:05, 0:30", show_if={"mode": ["times"]}),
              P("format", "Format", "select", options=[("jpg", "JPG"), ("png", "PNG")])])
def video_frames(ctx):
    p = ctx.p
    f = ctx.files[0]
    info = media_info(f)
    dur = info["duration"]
    if p["mode"] == "times":
        times = [parse_time(t) for t in p["times"].split(",") if t.strip()]
    elif p["mode"] == "every":
        times = [t * p["n"] for t in range(int(dur // p["n"]) + 1)][:500]
    else:
        c = max(1, int(p["n"]))
        times = [dur * (k + 0.5) / c for k in range(c)]
    for k, t in enumerate(times):
        ctx.check()
        ctx.progress(k * 100 / len(times), f"Kare {k + 1}/{len(times)}")
        out = ctx.out(f"{f.stem}_{fmt_time(t).replace(':', '-')}.{p['format']}")
        run_ffmpeg([*seek(t), "-i", f, "-frames:v", "1", *(["-q:v", "2"] if p["format"] == "jpg" else []), out])


# ================================================================== GIF / ANIMATION
ANIM_EXT = ".gif,.png,.apng,.webp"


@tool(id="gif_to_video", name="GIF → MP4 / WEBM", category="video", also=["image"], files="multi", accept=".gif,.webp,.apng,.png",
      desc="Animasyonlu GIF/APNG/WEBP dosyalarını çok daha küçük MP4 veya WEBM videoya dönüştürün.",
      requires=["ffmpeg", "pillow"], keywords="gif to mp4 webm video",
      params=[P("format", "Format", "select", options=[("mp4", "MP4"), ("webm", "WEBM")]),
              P("loops", "Tekrar sayısı (video içinde)", "int", default=1, min=1, max=50)])
def gif_to_video(ctx):
    from PIL import Image
    p = ctx.p
    for i, f in ctx.iter(ctx.files, "Dönüştürülüyor"):
        src = f
        if f.suffix.lower() in (".webp", ".png", ".apng"):
            src = ctx.tmp / f"{f.stem}_tmp.gif"
            _anim_save(Image.open(f), src, "gif")
        out = ctx.out(f"{f.stem}.{p['format']}", src=f)
        loop = ["-stream_loop", str(p["loops"] - 1)] if p["loops"] > 1 else []
        run_ffmpeg([*loop, "-i", src, "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
                    *vcodec(p["format"], 22, audio=False), out])


def _frames(im):
    from PIL import ImageSequence
    frames, durs = [], []
    for fr in ImageSequence.Iterator(im):
        frames.append(fr.convert("RGBA"))
        durs.append(fr.info.get("duration", im.info.get("duration", 100)) or 100)
    return frames, durs


def _anim_save(im, out: Path, fmt: str, durs=None, loop=0, quality=80):
    if isinstance(im, list):
        frames = im
    else:
        frames, d0 = _frames(im)
        durs = durs or d0
    durs = durs or [100] * len(frames)
    if fmt == "gif":
        from PIL import Image
        conv = []
        for fr in frames:
            alpha = fr.getchannel("A")
            p = fr.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
            if alpha.getextrema()[0] < 128:
                mask = alpha.point(lambda a: 255 if a < 128 else 0)
                p.paste(255, mask=mask)
                p.info["transparency"] = 255
            conv.append(p)
        conv[0].save(out, "GIF", save_all=True, append_images=conv[1:], duration=durs, loop=loop, disposal=2,
                     optimize=False, transparency=255 if "transparency" in conv[0].info else None) \
            if "transparency" in conv[0].info else \
            conv[0].save(out, "GIF", save_all=True, append_images=conv[1:], duration=durs, loop=loop, optimize=False)
    elif fmt in ("png", "apng"):
        frames[0].save(out, "PNG", save_all=True, append_images=frames[1:], duration=durs, loop=loop, disposal=1,
                       default_image=False)
    elif fmt == "webp":
        frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:], duration=durs, loop=loop,
                       quality=quality, method=4)
    else:
        raise ToolError(f"Desteklenmeyen animasyon formatı: {fmt}")


@tool(id="anim_convert", name="Animasyon Dönüştür (GIF ↔ APNG ↔ WEBP)", category="image", files="multi", accept=ANIM_EXT,
      desc="Animasyonlu GIF, APNG ve WEBP arasında kare ve süreleri koruyarak dönüştürün.", requires=["pillow"],
      keywords="apng gif webp animasyon convert",
      params=[P("format", "Hedef", "select", options=[("gif", "GIF"), ("apng", "APNG"), ("webp", "Animasyonlu WEBP")]),
              P("speed", "Hız çarpanı", "select", default="1", options=[("0.5", "0.5x"), ("1", "Normal"), ("1.5", "1.5x"), ("2", "2x")]),
              P("width", "Genişlik (0 = değiştirme)", "int", default=0, min=0)])
def anim_convert(ctx):
    from PIL import Image
    p = ctx.p
    for i, f in ctx.iter(ctx.files, "Dönüştürülüyor"):
        frames, durs = _frames(Image.open(f))
        if p["width"]:
            w = p["width"]
            frames = [fr.resize((w, max(1, round(fr.height * w / fr.width))), Image.LANCZOS) for fr in frames]
        durs = [max(20, int(d / float(p["speed"]))) for d in durs]
        ext = "png" if p["format"] == "apng" else p["format"]
        _anim_save(frames, ctx.out(f"{f.stem}.{ext}", src=f), p["format"], durs)


@tool(id="images_to_gif", name="Görsellerden GIF / Slayt Video", category="image", also=["video"], files="multi",
      accept=IMG_EXT, min_files=2, desc="Birden fazla görselden animasyonlu GIF, APNG, WEBP veya MP4 slayt oluşturun.",
      requires=["pillow"], optional=["ffmpeg"], keywords="image to gif slideshow slayt animasyon",
      params=[P("format", "Çıktı", "select", options=[("gif", "GIF"), ("apng", "APNG"), ("webp", "WEBP"), ("mp4", "MP4 video")]),
              P("duration", "Kare süresi (sn)", "number", default=1, min=0.02, max=60),
              P("width", "Genişlik (px)", "int", default=800, min=32, max=3840),
              P("fit", "Boyut uyumu", "select", options=[("pad", "Sığdır (kenar boşluklu)"), ("fill", "Doldur (kırp)")]),
              P("bg", "Kenar rengi", "color", default="#ffffff"),
              P("name", "Dosya adı", default="animasyon")])
def images_to_gif(ctx):
    from PIL import Image, ImageOps
    from .image_tools import open_image
    p = ctx.p
    first = open_image(ctx.files[0])
    W = p["width"]
    H = max(1, round(first.height * W / first.width))
    H -= H % 2
    W -= W % 2
    frames = []
    for i, f in ctx.iter(ctx.files, "Hazırlanıyor"):
        im = open_image(f).convert("RGBA")
        if p["fit"] == "fill":
            fr = ImageOps.fit(im, (W, H), Image.LANCZOS)
        else:
            fr = Image.new("RGBA", (W, H), p["bg"])
            t = im.copy()
            t.thumbnail((W, H), Image.LANCZOS)
            fr.alpha_composite(t, ((W - t.width) // 2, (H - t.height) // 2))
        frames.append(fr)
    fmt = p["format"]
    ms = int(p["duration"] * 1000)
    name = utils.safe_name(p["name"] or "animasyon")
    if fmt == "mp4":
        d = ctx.tmp / "kareler"
        d.mkdir()
        for k, fr in enumerate(frames):
            fr.convert("RGB").save(d / f"{k:05d}.png")
        rate = 1 / p["duration"]
        run_ffmpeg(["-framerate", f"{rate:.5f}", "-i", d / "%05d.png", "-r", "30", *vcodec("mp4", 20, audio=False),
                    ctx.out(f"{name}.mp4")], ctx, len(frames) * p["duration"])
    else:
        _anim_save(frames, ctx.out(f"{name}.{'png' if fmt == 'apng' else fmt}"), fmt, [ms] * len(frames))


# ================================================================== AUDIO
@tool(id="audio_convert", name="Ses Dönüştür", category="audio", files="multi", accept=MEDIA_EXT,
      desc="MP3, WAV, M4A, AAC, OGG, OPUS, FLAC, WMA, AIFF arasında dönüştürün; videodan ses çıkarın.",
      requires=["ffmpeg"], keywords="audio convert mp3 wav ogg flac m4a donustur mp4 to mp3",
      params=[P("format", "Hedef format", "select", options=AUDIO_FORMATS),
              P("bitrate", "Bit hızı", "select", default="192k", options=BITRATES,
                show_if={"format": ["mp3", "m4a", "aac", "ogg", "opus", "wma"]}),
              P("rate", "Örnekleme hızı", "select", options=[("keep", "Değiştirme"), ("44100", "44.1 kHz"),
                                                              ("48000", "48 kHz"), ("22050", "22 kHz"), ("16000", "16 kHz")]),
              P("channels", "Kanal", "select", options=[("keep", "Değiştirme"), ("2", "Stereo"), ("1", "Mono")])])
def audio_convert(ctx):
    p = ctx.p
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        if not info["has_audio"]:
            raise ToolError(f"{f.name} dosyasında ses yok.")
        fmt = p["format"]
        args = ["-i", f, "-vn", "-map", "0:a:0", *acodec(fmt, p["bitrate"])]
        if p["rate"] != "keep":
            args += ["-ar", p["rate"]]
        elif fmt == "opus":
            args += ["-ar", "48000"]
        if p["channels"] != "keep":
            args += ["-ac", p["channels"]]
        args.append(ctx.out(f"{f.stem}.{fmt}", src=f))
        run_ffmpeg(args, ctx, info["duration"], i * 100 / n, (i + 1) * 100 / n, f"{f.name} dönüştürülüyor")


@tool(id="audio_cut", name="Ses / MP3 Kes", category="audio", files="single", accept=MEDIA_EXT,
      desc="Ses dosyasından istediğiniz bölümü kesin; zil sesi yapın, giriş/çıkış efekti ekleyin.",
      requires=["ffmpeg"], keywords="mp3 cut kes zil sesi ringtone trim",
      params=[P("start", "Başlangıç", default="0:00"), P("end", "Bitiş (boş = sona kadar)", placeholder="0:30"),
              P("fade_in", "Yavaş giriş (sn)", "number", default=0, min=0, max=30),
              P("fade_out", "Yavaş çıkış (sn)", "number", default=0, min=0, max=30),
              P("format", "Format", "select", options=[("same", "Aynı")] + AUDIO_FORMATS)])
def audio_cut(ctx):
    p = ctx.p
    for f in ctx.files:
        info = media_info(f)
        s = parse_time(p["start"])
        e = parse_time(p["end"]) if p["end"].strip() else info["duration"]
        if e <= s:
            raise ToolError("Bitiş zamanı başlangıçtan büyük olmalı.")
        d = e - s
        af = []
        if p["fade_in"]:
            af.append(f"afade=t=in:st=0:d={p['fade_in']}")
        if p["fade_out"]:
            af.append(f"afade=t=out:st={max(0, d - p['fade_out']):.3f}:d={p['fade_out']}")
        fmt = p["format"] if p["format"] != "same" else f.suffix.lower().lstrip(".")
        if fmt not in dict(AUDIO_FORMATS):
            fmt = "mp3"
        args = [*seek(s), "-t", fmt_time(d), "-i", f, "-vn", *(["-af", ",".join(af)] if af else []),
                *acodec(fmt, "192k"), ctx.out(f"{f.stem}_kesit.{fmt}", src=f)]
        run_ffmpeg(args, ctx, d, 0, 100, "Kesiliyor")


@tool(id="audio_merge", name="Ses Birleştir", category="audio", files="multi", accept=MEDIA_EXT, min_files=2,
      desc="Birden fazla ses dosyasını sırayla birleştirin, isterseniz geçişleri yumuşatın.", requires=["ffmpeg"],
      keywords="merge join birlestir mp3",
      params=[P("crossfade", "Geçiş süresi (sn, 0 = yok)", "number", default=0, min=0, max=15),
              P("format", "Format", "select", options=AUDIO_FORMATS),
              P("name", "Dosya adı", default="birlesik")])
def audio_merge(ctx):
    p = ctx.p
    infos = [media_info(f) for f in ctx.files]
    args, parts = [], []
    for f in ctx.files:
        args += ["-i", f]
    n = len(ctx.files)
    for i in range(n):
        parts.append(f"[{i}:a:0]aresample=44100,aformat=channel_layouts=stereo[a{i}]")
    cf = p["crossfade"]
    if cf > 0:
        prev = "a0"
        for i in range(1, n):
            parts.append(f"[{prev}][a{i}]acrossfade=d={cf}:c1=tri:c2=tri[x{i}]")
            prev = f"x{i}"
        last = prev
    else:
        parts.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[out]")
        last = "out"
    fmt = p["format"]
    out = ctx.out(f"{utils.safe_name(p['name'] or 'birlesik')}.{fmt}")
    args += ["-filter_complex", ";".join(parts), "-map", f"[{last}]", *acodec(fmt, "192k"), out]
    run_ffmpeg(args, ctx, sum(i["duration"] for i in infos), 0, 100, "Birleştiriliyor")


@tool(id="audio_clean", name="Ses Temizle / Gürültü Azalt", category="audio", files="multi", accept=MEDIA_EXT,
      desc="Arka plan uğultusunu ve gürültüyü azaltın, sesi netleştirin, seviyeyi dengeleyin, sessizlikleri kırpın.",
      requires=["ffmpeg"], keywords="noise gurultu temizle denoise ugultu podcast",
      params=[P("noise", "Gürültü azaltma", "select", default="mid", options=[("off", "Kapalı"), ("low", "Hafif"),
                                                                             ("mid", "Orta"), ("high", "Güçlü")]),
              P("hum", "Uğultu filtresi (50 Hz şebeke)", "checkbox", default=True),
              P("highpass", "Bas temizleme (80 Hz altını kes)", "checkbox", default=True),
              P("voice", "Konuşmayı öne çıkar", "checkbox", default=False),
              P("declick", "Tıkırtı / cızırtı temizle", "checkbox"),
              P("normalize", "Ses seviyesini dengele (loudnorm)", "checkbox", default=True),
              P("silence", "Uzun sessizlikleri kaldır", "checkbox"),
              P("format", "Format", "select", options=[("same", "Aynı")] + AUDIO_FORMATS)])
def audio_clean(ctx):
    p = ctx.p
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        af = []
        if p["highpass"]:
            af.append("highpass=f=80")
        if p["hum"]:
            af.append("bandreject=f=50:width_type=h:w=4,bandreject=f=100:width_type=h:w=4")
        nr = {"low": 8, "mid": 14, "high": 22}.get(p["noise"])
        if nr:
            af.append(f"afftdn=nr={nr}:nf=-40:tn=1")
        if p["declick"]:
            af.append("adeclick")
        if p["voice"]:
            af.append("equalizer=f=3000:t=q:w=1.2:g=4,equalizer=f=250:t=q:w=1:g=-3,lowpass=f=12000")
        if p["silence"]:
            af.append("silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.8:"
                      "stop_threshold=-45dB")
        if p["normalize"]:
            af.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        fmt = p["format"] if p["format"] != "same" else f.suffix.lower().lstrip(".")
        if fmt not in dict(AUDIO_FORMATS):
            fmt = "mp3"
        args = ["-i", f, "-vn", *(["-af", ",".join(af)] if af else []), *acodec(fmt, "192k"),
                *(["-ar", "48000"] if p["normalize"] or fmt == "opus" else []),
                ctx.out(f"{f.stem}_temiz.{fmt}", src=f)]
        run_ffmpeg(args, ctx, info["duration"], i * 100 / n, (i + 1) * 100 / n, f"{f.name} temizleniyor")


@tool(id="audio_volume", name="Ses Seviyesi / Hız / Ton", category="audio", files="multi", accept=MEDIA_EXT,
      desc="Sesi yükseltin/alçaltın, hızını veya tonunu değiştirin, stereo/mono yapın.", requires=["ffmpeg"],
      keywords="volume ses yukselt hiz pitch ton bass",
      params=[P("gain", "Ses kazancı (dB)", "number", default=0, min=-30, max=30),
              P("speed", "Hız", "select", default="1", options=[("0.5", "0.5x"), ("0.75", "0.75x"), ("1", "Normal"),
                                                               ("1.25", "1.25x"), ("1.5", "1.5x"), ("2", "2x")]),
              P("pitch", "Ton (yarım ses)", "int", default=0, min=-12, max=12),
              P("bass", "Bas güçlendirme (dB)", "int", default=0, min=0, max=20),
              P("format", "Format", "select", options=[("same", "Aynı")] + AUDIO_FORMATS)])
def audio_volume(ctx):
    p = ctx.p
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        info = media_info(f)
        af = []
        if p["pitch"]:
            r = 2 ** (p["pitch"] / 12)
            af += ["aresample=44100", f"asetrate={44100 * r:.0f}", "aresample=44100", f"atempo={1 / r:.5f}"]
        sp = float(p["speed"])
        if sp != 1:
            af.append(f"atempo={sp}")
        if p["bass"]:
            af.append(f"bass=g={p['bass']}")
        if p["gain"]:
            af.append(f"volume={p['gain']}dB")
        af.append("alimiter=limit=0.98")
        fmt = p["format"] if p["format"] != "same" else f.suffix.lower().lstrip(".")
        if fmt not in dict(AUDIO_FORMATS):
            fmt = "mp3"
        run_ffmpeg(["-i", f, "-vn", "-af", ",".join(af), *acodec(fmt, "192k"), ctx.out(f"{f.stem}_ayarli.{fmt}", src=f)],
                   ctx, info["duration"] / sp, i * 100 / n, (i + 1) * 100 / n)


_whisper_models = {}


def _srt_time(t, sep=","):
    h, m = int(t // 3600), int(t % 3600 // 60)
    s = t - h * 3600 - m * 60
    return f"{h:02d}:{m:02d}:{int(s):02d}{sep}{int((s - int(s)) * 1000):03d}"


@tool(id="speech_to_text", name="Konuşmayı Metne Çevir", category="audio", also=["video", "extra"], files="single",
      accept=MEDIA_EXT, output="mixed",
      desc="Ses veya videodaki konuşmayı yazıya dökün; TXT, SRT ve VTT altyazı dosyası alın.",
      requires=["whisper", "ffmpeg"], keywords="transcribe speech text altyazi subtitle whisper deşifre",
      note="Yerel yapay zekâ (Whisper) kullanılır. Model ilk kullanımda bir kez indirilir (internet gerekir), "
           "sonra tamamen çevrimdışı çalışır. 'small' model Türkçe için iyi bir dengedir.",
      params=[P("model", "Model", "select", default="small", options=[("tiny", "Tiny (en hızlı, ~75 MB)"),
                                                                        ("base", "Base (~145 MB)"), ("small", "Small (önerilen, ~480 MB)"),
                                                                        ("medium", "Medium (en iyi, yavaş, ~1.5 GB)")]),
              P("lang", "Dil", "select", default="tr", options=[("auto", "Otomatik"), ("tr", "Türkçe"), ("en", "İngilizce"),
                                                               ("de", "Almanca"), ("ar", "Arapça"), ("ru", "Rusça"),
                                                               ("fr", "Fransızca"), ("es", "İspanyolca"), ("az", "Azerbaycanca")]),
              P("task", "İşlem", "select", options=[("transcribe", "Yazıya dök"), ("translate", "İngilizceye çevirerek yazıya dök")])])
def speech_to_text(ctx):
    import os
    from ..core.utils import MODELS
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise ToolError("Konuşma tanıma modülü (faster-whisper) kurulu değil. Ayarlar sayfasından kurun.")
    p = ctx.p
    f = ctx.files[0]
    info = media_info(f)
    wav = ctx.tmp / "ses.wav"
    run_ffmpeg(["-i", f, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav], ctx, info["duration"], 0, 8, "Ses hazırlanıyor")
    ctx.progress(9, "Model yükleniyor (ilk seferde indirilir)...")
    key = p["model"]
    try:
        model = _whisper_models.get(key) or WhisperModel(key, device="cpu", compute_type="int8",
                                                         download_root=str(MODELS / "whisper"),
                                                         cpu_threads=max(1, (os.cpu_count() or 2) - 1))
    except Exception as e:
        raise ToolError(f"Model yüklenemedi (ilk kullanımda internet gerekir): {e}")
    _whisper_models[key] = model
    segs, inf = model.transcribe(str(wav), language=None if p["lang"] == "auto" else p["lang"], task=p["task"],
                                 vad_filter=True, beam_size=5)
    dur = inf.duration or info["duration"] or 1
    lines, srt, vtt = [], [], ["WEBVTT", ""]
    for k, s in enumerate(segs, 1):
        ctx.check()
        ctx.progress(10 + 89 * min(1, s.end / dur), f"Yazıya dökülüyor... {fmt_time(s.end)[:8]} / {fmt_time(dur)[:8]}")
        t = s.text.strip()
        lines.append(t)
        srt += [str(k), f"{_srt_time(s.start)} --> {_srt_time(s.end)}", t, ""]
        vtt += [f"{_srt_time(s.start, '.')} --> {_srt_time(s.end, '.')}", t, ""]
    text = "\n".join(lines)
    ctx.out(f"{f.stem}.txt").write_text(text, encoding="utf-8-sig")
    ctx.out(f"{f.stem}.srt").write_text("\n".join(srt), encoding="utf-8-sig")
    ctx.out(f"{f.stem}.vtt").write_text("\n".join(vtt), encoding="utf-8")
    ctx.text = f"[Algılanan dil: {inf.language}]\n\n" + text


@tool(id="media_info", name="Medya Bilgisi", category="video", also=["audio"], files="multi", accept=MEDIA_EXT,
      output="text", desc="Video/ses dosyasının süre, çözünürlük, kodek ve bit hızı bilgilerini görün.",
      requires=["ffmpeg"], keywords="info bilgi codec kodek sure")
def media_info_tool(ctx):
    for f in ctx.files:
        code, out, err = utils.run_cmd([utils.need_ffmpeg(), "-hide_banner", "-i", f])
        lines = [l for l in err.splitlines() if l.strip().startswith(("Duration", "Stream", "Input")) or "title" in l]
        ctx.log(f"■ {f.name}  ({f.stat().st_size / 1048576:.2f} MB)")
        for l in lines:
            ctx.log("  " + l.strip().replace(str(f), f.name))
        ctx.log("")
