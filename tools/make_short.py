#!/usr/bin/env python3
"""Fabrique un Short « 5 faits » à partir d'une config JSON.

Étapes : voix ElevenLabs (API, avec timestamps) -> pauses entre les faits -> musique + whooshs
-> rendu vidéo 1080x1920 -> <dossier>/short.mp4

Usage : python3 make_short.py configs/fourmi.json
"""
import base64, colorsys, json, math, random, subprocess, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

CFG_PATH = Path(sys.argv[1]).resolve()
CFG = json.load(open(CFG_PATH))
OUTDIR = CFG_PATH.parent.parent / CFG["slug"]
OUTDIR.mkdir(parents=True, exist_ok=True)
S = 2 if "--4k" in sys.argv else 1  # facteur d'échelle (2 = 2160x3840)
W, H, FPS, TAIL = 1080 * S, 1920 * S, 30, 1.5
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
EMOJI = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
VOICE_ID = CFG.get("voice_id", "TX3LPaxmHKxFdv7VOQHJ")  # Liam (voix incluse dans le forfait gratuit)
KEYS = CFG["keys"]            # début de chaque fait + CTA dans le texte lu
GAPS = CFG.get("gaps", [1.0, 1.3, 1.3, 1.3, 1.3, 1.0])

def sh(*a): subprocess.run(a, check=True)
def dur_of(p): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))

# ---------- 1. Voix ----------
raw_mp3, raw_json = OUTDIR / "voix_brute.mp3", OUTDIR / "tts_brut.json"
if not raw_mp3.exists():
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps({"text": CFG["voice_text"], "model_id": "eleven_v3"}).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": "proxy-injected"})
    d = json.load(urllib.request.urlopen(req, timeout=180))
    raw_mp3.write_bytes(base64.b64decode(d["audio_base64"]))
    json.dump(d["alignment"], open(raw_json, "w"))
al = json.load(open(raw_json))
txt, st, en = "".join(al["characters"]), al["character_start_times_seconds"], al["character_end_times_seconds"]
for k in KEYS:
    assert k in txt, f"clé introuvable dans la voix : {k!r}"
cuts = [st[txt.index(k)] - 0.08 for k in KEYS]

# ---------- 2. Pauses entre les faits ----------
voix = OUTDIR / "voix.mp3"
bounds = [0.0] + cuts + [None]
filt, seq = [], ""
for i in range(len(bounds) - 1):
    a0, a1 = bounds[i], bounds[i + 1]
    filt.append(f"[0:a]atrim=start={a0}" + (f":end={a1}" if a1 else "") + f",asetpts=PTS-STARTPTS[s{i}]")
    seq += f"[s{i}]"
    if i < len(GAPS):
        filt.append(f"anullsrc=r=44100:cl=mono,atrim=duration={GAPS[i]}[g{i}]")
        seq += f"[g{i}]"
filt.append(f"{seq}concat=n={len(bounds) - 1 + len(GAPS)}:v=0:a=1[out]")
sh("ffmpeg", "-loglevel", "error", "-y", "-i", str(raw_mp3), "-filter_complex", ";".join(filt),
   "-map", "[out]", "-ac", "1", "-ar", "44100", "-b:a", "192k", str(voix))
def shift(t): return t + sum(g for c, g in zip(cuts, GAPS) if t >= c)
B = [0.0] + [max(0.0, shift(st[txt.index(k)]) - 0.25) for k in KEYS] + [999.0]
dur = dur_of(voix) + TAIL

# ---------- 3. Musique + whooshs ----------
mix = OUTDIR / "mix.wav"
chords = CFG.get("chords", [(220, 261.6, 329.6), (174.6, 220, 261.6), (261.6, 329.6, 392), (196, 246.9, 293.7)])
parts = [f"sine=f={a}:d=2[a{i}];sine=f={b}:d=2[b{i}];sine=f={c}:d=2[c{i}];[a{i}][b{i}][c{i}]amix=3,afade=t=in:d=0.3,afade=t=out:st=1.6:d=0.4[ch{i}]"
         for i, (a, b, c) in enumerate(chords)]
music = ";".join(parts) + ";" + "".join(f"[ch{i}]" for i in range(len(chords))) + \
    f"concat=n={len(chords)}:v=0:a=1,aloop=loop=-1:size={88200 * len(chords)},atrim=duration={dur:.2f},volume=0.10,lowpass=f=1800[mus]"
wh = ";".join(f"anoisesrc=d=0.45:c=pink:a=0.6,highpass=f=400,lowpass=f=5000,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.2,volume=0.35,adelay={int(max(0, b - 0.15) * 1000)}|{int(max(0, b - 0.15) * 1000)}[w{i}]"
              for i, b in enumerate(B[1:-1]))
ws = "".join(f"[w{i}]" for i in range(len(B) - 2))
fc = (f"{music};{wh};[0:a]aresample=44100,pan=stereo|c0=c0|c1=c0,apad=pad_dur={TAIL}[v];[mus]pan=stereo|c0=c0|c1=c0[m];"
      f"{ws}amix={len(B) - 2}:normalize=0,pan=stereo|c0=c0|c1=c0[ws];[v][m][ws]amix=3:normalize=0:duration=first,alimiter=limit=0.95[out]")
sh("ffmpeg", "-loglevel", "error", "-y", "-i", str(voix), "-filter_complex", fc, "-map", "[out]", "-ar", "44100", str(mix))

# ---------- 4. Rendu ----------
SCENES = [(B[i], B[i + 1], s.get("num"), s["title"], s["sub"], s["emoji"], tuple(s["color"]), s.get("fx"))
          for i, s in enumerate(CFG["scenes"])]
TH = CFG["theme"]
MASCOT = CFG["mascot"]

def font(size): return ImageFont.truetype(BOLD, size)
_ec = {}
EMO_DIR = Path(__file__).resolve().parent / "emoji512"; EMO_DIR.mkdir(exist_ok=True)
def emoji_png(ch):
    code = "_".join(f"{ord(c):04x}" for c in ch if ord(c) != 0xFE0F)
    p = EMO_DIR / f"emoji_u{code}.png"
    if not p.exists():
        try:
            p.write_bytes(urllib.request.urlopen(f"https://cdn.jsdelivr.net/gh/googlefonts/noto-emoji@v2.047/png/512/emoji_u{code}.png", timeout=30).read())
        except Exception:
            return None
    return Image.open(p).convert("RGBA")
def emoji(ch, size):
    if (ch, size) not in _ec:
        hd = emoji_png(ch)
        if hd is not None:
            hd = hd.crop(hd.getbbox()); r = size / hd.height
            _ec[(ch, size)] = hd.resize((max(1, int(hd.width * r)), size), Image.LANCZOS)
            return _ec[(ch, size)]
        f = ImageFont.truetype(EMOJI, 109)
        tmp = Image.new("RGBA", (160 * len(ch), 160), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((10, 10), ch, font=f, embedded_color=True)
        tmp = tmp.crop(tmp.getbbox())
        r = size / tmp.height
        _ec[(ch, size)] = tmp.resize((max(1, int(tmp.width * r)), size), Image.LANCZOS)
    return _ec[(ch, size)]
def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3
def pop(x): x = max(0.0, min(1.0, x)); return 1 + 0.25 * math.sin(x * math.pi) * (1 - x)

def make_bg():
    top, bot = TH["top"], TH["bottom"]
    bg = Image.new("RGB", (W, H)); d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[c] * (1 - t) + bot[c] * t) for c in range(3)))
    if TH.get("rays"):
        rays = Image.new("L", (W, H), 0); rd = ImageDraw.Draw(rays)
        for x0 in (150 * S, 420 * S, 700 * S, 950 * S):
            rd.polygon([(x0 - 40 * S, 0), (x0 + 40 * S, 0), (x0 + 260 * S, H), (x0 - 120 * S, H)], fill=38)
        bg = Image.composite(Image.new("RGB", (W, H), tuple(TH.get("ray_color", (170, 220, 255)))), bg,
                             rays.filter(ImageFilter.GaussianBlur(40 * S)))
    if TH.get("ground"):  # sol / herbe en bas
        d = ImageDraw.Draw(bg)
        g = TH["ground"]
        random.seed(3)
        d.rectangle([0, H - 260, W, H], fill=tuple(g))
        for _ in range(260):
            x = random.uniform(0, W); h = random.uniform(40, 150)
            d.line([(x, H - 250), (x + random.uniform(-25, 25), H - 250 - h)],
                   fill=tuple(min(255, c + 30) for c in g), width=6)
    return bg
BG = make_bg()
random.seed(7)
PARTS = [(random.uniform(0, W), random.uniform(0, H), random.uniform(6 * S, 22 * S), random.uniform(60 * S, 180 * S), random.uniform(0, 6.28)) for _ in range(45)]

def text_center(d, y, s, f, fill, stroke=8):
    for i, line in enumerate(s.split("\n")):
        bb = d.textbbox((0, 0), line, font=f, stroke_width=stroke)
        d.text(((W - (bb[2] - bb[0])) / 2, y + i * (bb[3] - bb[1] + 18 * S)), line, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))

def frame(i):
    t = i / FPS
    t0, t1, num, title, sub, emo, acc, fx = next(s for s in SCENES if s[0] <= t < s[1])
    lt = t - t0
    img = BG.copy(); d = ImageDraw.Draw(img, "RGBA")
    for bx, by, r, sp, ph in PARTS:  # bulles qui montent ou poussières qui flottent
        if TH.get("particles") == "bubbles":
            y = (by - sp * t) % (H + 60 * S) - 30 * S; x = bx + 18 * S * math.sin(t * 1.5 + ph)
            d.ellipse([x - r, y - r, x + r, y + r], outline=(200, 235, 255, 150), width=3 * S)
            d.ellipse([x - r * .45, y - r * .55, x - r * .1, y - r * .2], fill=(255, 255, 255, 120))
        else:
            y = (by + sp * 0.35 * t) % (H + 60 * S) - 30 * S; x = bx + 30 * S * math.sin(t * 0.8 + ph)
            rr = r * 0.35
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 240, 200, 110))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    gr = (330 + 20 * math.sin(t * 3)) * S
    gd.ellipse([W / 2 - gr, 820 * S - gr, W / 2 + gr, 820 * S + gr], fill=acc + (110,))
    glow = glow.filter(ImageFilter.GaussianBlur(70 * S)); img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img, "RGBA")
    size = int(S * (380 if len(emo.replace("\ufe0f", "").replace("\u200d", "")) == 1 else 230) * pop(lt * 2.2) * (0.3 + 0.7 * ease(lt * 3)))
    if size > 4:
        e = emoji(emo, size)
        if fx == "grow":   # l'emoji grossit pendant la scène
            e = emoji(emo, int(size * (1 + 0.25 * ease(lt / 3))))
        e = e.rotate(6 * math.sin(t * 2.5), resample=Image.BICUBIC, expand=True)
        y = int(820 * S - e.height / 2 + 25 * S * math.sin(t * 2))
        if fx == "shake": y += int(8 * S * math.sin(t * 40))
        img.paste(e, (int(W / 2 - e.width / 2), y), e)
    if num:
        m = emoji(MASCOT, 150 * S).rotate(10 * math.sin(t * 3), expand=True)
        img.paste(m, (W - 220 * S, 1600 * S + int(15 * S * math.sin(t * 4))), m)
        k = ease(lt * 4); cx, cy, rr = W / 2, 300 * S, 105 * S * k
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=acc + (255,), outline=(255, 255, 255), width=8 * S)
        if k > 0.5:
            f = font(130 * S); bb = d.textbbox((0, 0), str(num), font=f)
            d.text((cx - (bb[2] - bb[0]) / 2, cy - (bb[3] - bb[1]) / 2 - bb[1]), str(num), font=f, fill=(255, 255, 255), stroke_width=5 * S, stroke_fill=(0, 0, 0))
    elif t0 == 0:
        text_center(d, 170 * S, CFG["header"], font(84 * S), (255, 255, 255), 8 * S)
    off = int(120 * S * (1 - ease(lt * 3.5)))
    longest = max(len(l) for l in title.split("\n"))
    text_center(d, (1180 - 40 * title.count("\n")) * S + off, title, font(S * (118 if longest <= 10 else 84 if longest <= 16 else 70)), acc, 10 * S)
    text_center(d, (1340 + 95 * title.count("\n")) * S + int(60 * S * (1 - ease(lt * 3))), sub, font(60 * S), (255, 255, 255), 6 * S)
    p = min(1.0, t / dur)
    d.rounded_rectangle([60 * S, H - 90 * S, W - 60 * S, H - 66 * S], 12 * S, fill=(255, 255, 255, 60))
    d.rounded_rectangle([60 * S, H - 90 * S, 60 * S + (W - 120 * S) * p, H - 66 * S], 12 * S, fill=acc + (255,))
    if lt < 0.12 and t0 > 0:
        img = Image.blend(Image.new("RGB", (W, H), (255, 255, 255)), img, 0.4 + 5 * lt)
    return img

if "--preview" in sys.argv:
    for k, s in enumerate(SCENES):
        frame(int((s[0] + 1.2) * FPS)).resize((270, 480)).save(OUTDIR / f"preview_{k}.png")
    sh("ffmpeg", "-loglevel", "error", "-y", *sum([["-i", str(OUTDIR / f"preview_{k}.png")] for k in range(len(SCENES))], []),
       "-filter_complex", f"hstack={len(SCENES)}", str(OUTDIR / "preview.png"))
    print("preview ->", OUTDIR / "preview.png"); sys.exit()

out = OUTDIR / "short.mp4"
N = int(dur * FPS)
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                       "-i", "-", "-i", str(mix), "-c:v", "libx264", "-preset", "medium", "-crf", "18" if S > 1 else "20", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
try:
    for i in range(N):
        ff.stdin.write(frame(i).tobytes())
except BrokenPipeError:
    pass
ff.stdin.close(); ff.wait()
print("OK ->", out, round(dur_of(out), 2), "s")
