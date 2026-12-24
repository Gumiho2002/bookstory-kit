r"""
intro_v3_render.py - Intro cho tung video trong bo 3 video (12/2026). Giu dung phong cach Intro da duyet
(can mat khach, chu go may tung ky tu + tieng phim co, chu do lon troi len sau mat na + tieng click chuot,
chi cau cao trao cuoi co gach chan do + swoosh, vignette dien anh) nhung:
  * 4-5 cau dat NAM TRONG chinh video do (kich ban dung), dai 40-50 s,
  * CAT THEO NHIP NHAC: moi cau bat dau dung phach (nua phach) cua nhac nen lay tu thu muc nhac,
    nhac ket thuc tu nhien dung luc vao Ident,
  * logo goc chi co chu BookStory, KHONG co the tieu de cuoi (Ident 8 s rieng do v3_build ve).

Dau vao (thu muc _render_tmp\intro):  intro_cuts.json + c*_slim.mp4 + c*_warm.wav (buoc 2),
                                       intro_v1.json (chon doan, chu, moc chu theo giay CUA CAU = giay may Khach - t0)
  python intro_v3_render.py --config <cfg> --intro intro_v1.json [--audio-only] [--preview]
Ket qua: intro_v1.mp4 + intro_v1.wav (+ qa_intro_v1.jpg)
"""
import os, sys, json, wave, argparse, subprocess
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bookstory_brand import Brand
from bookstory_series import Series

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--intro", required=True)
ap.add_argument("--audio-only", action="store_true")
ap.add_argument("--layout-only", action="store_true", help="chi in bo cuc (moc cat, nhac) - khong render")
A = ap.parse_args()
CFG = json.load(open(A.config, encoding="utf-8"))
TMP = os.path.join(CFG["episode_dir"], "_render_tmp")
IDIR = os.path.join(TMP, "intro")
IJ = json.load(open(A.intro if os.path.isabs(A.intro) else os.path.join(IDIR, A.intro), encoding="utf-8"))
CUTS = {c["name"]: c for c in json.load(open(os.path.join(IDIR, "intro_cuts.json"), encoding="utf-8"))["cuts"]}
NAME = IJ["name"]
B = Brand(); SER = Series()
FPS, W, H, SW, SH, SR = 25, 1920, 1080, 2112, 1188, 48000
CRIMSON = B.color("crimson_text"); WHITE = B.color("white"); SOFT = B.color("soft_highlight"); BRAND_RED = B.color("brand_red")


def movavg(x, w):
    """Trung binh truot nhanh (cumsum) - np.convolve voi cua so lon rat cham tren hang chuc trieu mau."""
    w = max(1, int(w)); c = np.cumsum(np.r_[0.0, np.asarray(x, np.float64)])
    h = w // 2; i0 = np.clip(np.arange(len(x)) - h, 0, len(x)); i1 = np.clip(np.arange(len(x)) - h + w, 0, len(x))
    return ((c[i1] - c[i0]) / np.maximum(1, i1 - i0)).astype(np.float32)


# ---------------- audio ----------------
def rd(path, ss=0.0, dur=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{ss:.3f}"] + (["-t", f"{dur:.3f}"] if dur else []) + \
          ["-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


def speech_bounds(x, thr_db=-38):
    """(dau, cuoi) giong noi trong file c*_warm.wav (giay)."""
    m = np.sqrt((x ** 2).mean(1)); hop = 480
    e = 20 * np.log10(np.sqrt(np.convolve(m[:len(m) // hop * hop].reshape(-1, hop).mean(1) ** 2, np.ones(3) / 3, "same")) + 1e-9)
    on = np.where(e > max(thr_db, e.max() - 30))[0]
    return (on[0] * hop / SR, (on[-1] + 1) * hop / SR) if len(on) else (0.0, len(x) / SR)


def beat_grid(mus, sr=SR):
    """Phach cua doan nhac (giay): toc do tu tu tuong quan + pha tu dinh onset."""
    m = mus.mean(1); hop = 512; n = len(m) // hop
    X = np.abs(np.fft.rfft(m[:n * hop].reshape(n, hop) * np.hanning(hop), axis=1))
    fl = np.r_[0, np.maximum(0, np.diff(np.log1p(X), axis=0)).sum(1)]
    o = np.maximum(0, fl - np.convolve(fl, np.ones(16) / 16, "same"))
    ac = np.correlate(o, o, "full")[n - 1:]; lag = np.arange(len(ac)) * hop / sr
    sel = (lag > 0.4) & (lag < 1.0); T = lag[sel][ac[sel].argmax()]
    per = int(round(T * sr / hop)); best = max(range(per), key=lambda p: o[p::per].sum())
    return T, best * hop / sr


# ---------------- layout: cau bat dau dung nua phach ----------------
MUS = IJ["music"]
_mus_file = os.path.expandvars(MUS["file"])
if not os.path.exists(_mus_file) and os.environ.get("BOOKSTORY_MUSIC_DIR"):
    _bn = os.path.basename(_mus_file)
    for _root, _dirs, _files in os.walk(os.environ["BOOKSTORY_MUSIC_DIR"]):
        if _bn in _files:
            _mus_file = os.path.join(_root, _bn)
            break
mus_full = rd(_mus_file)
T_BEAT, PH = beat_grid(mus_full)
HB = T_BEAT / 2
clips = []
for c in IJ["cuts"]:
    src = c.get("clip", c["name"])          # 12/2026: nhieu manh (cat nhay) lay tu cung mot cau goc
    cut = CUTS[src]
    x = rd(os.path.join(IDIR, f"{src}_warm.wav"))
    s0, s1 = speech_bounds(x)
    a = c.get("in", max(0.0, s0 - 0.12)); b = c.get("out", min(len(x) / SR, s1 + 0.22))
    # cau cua KHACH: bo tieng Host lot vao dau/cuoi cau (talk map) - cat gon, khong de "tieng anh Binh xen vao"
    tmp_ = os.path.join(TMP, "talk_map.npz")
    if os.path.exists(tmp_) and c.get("who", "GUEST") == "GUEST":
        tm_ = np.load(tmp_); Hh, Gg = tm_["host"], tm_["guest"]; f0 = int(round(cut["t0"] * FPS))
        k = int(a * FPS)
        while k < int(b * FPS) - 10 and Hh[f0 + k] and not Gg[f0 + k]: k += 1
        if k > int(a * FPS): a = k / FPS + 0.04
        k = int(b * FPS) - 1
        while k > int(a * FPS) + 10 and Hh[f0 + k] and not Gg[f0 + k]: k -= 1
        if k < int(b * FPS) - 1: b = (k + 1) / FPS + 0.12
    if IJ.get("trim_silence", True):                 # 14/12: bo khoang lang dau/cuoi moi cau (khong de "keo dai" 1-2 s)
        m_ = x[int(a * SR):int(b * SR)].mean(1); hop_ = int(0.01 * SR)
        n_ = len(m_) // hop_
        if n_ > 10:
            e_ = 20 * np.log10(np.sqrt((m_[:n_ * hop_].reshape(n_, hop_) ** 2).mean(1)) + 1e-7)
            on_ = np.where(e_ > np.percentile(e_, 95) - 28)[0]
            if len(on_):
                a0_ = a
                a = a0_ + max(0.0, on_[0] * 0.01 - 0.06)
                b = min(b, a0_ + (on_[-1] + 1) * 0.01 + 0.14)
    clips.append(dict(c, src=src, warm=x, a=a, b=b, nfr=int(round((cut["t1"] - cut["t0"]) * FPS))))


def layout(ss):
    """Moi cau bat dau dung nua phach (thoi gian intro t = thoi gian nhac - ss). Khoang thieu den phach:
    keo dai duoi cau truoc (neu con hinh) hoac lay them dau cau sau (neu con khoang lang). Tra ve [(t_start, a, b)]."""
    out, t = [], 0.0
    for k, c in enumerate(clips):
        a, b = c["a"], c["b"]
        if k:
            g0 = PH - ss
            g = g0 + HB * np.ceil((t - g0) / HB - 1e-6)
            sh = g - t
            if sh > IJ.get("max_gap", 0.15): sh = 0.0      # 12/2026: khong cho khoang lang dai de khop phach - vao cau sau ngay
            pt, pa, pb = out[-1]
            ext = min(sh, max(0.0, clips[k - 1]["nfr"] / FPS - pb))
            out[-1] = (pt, pa, pb + ext); t += ext; sh -= ext
            if sh > 0.01:
                take = min(sh, a); a -= take; t += 0      # dau cau sau dai them -> chu dau van rơi dung phach
                out[-1] = (pt, pa, out[-1][2]); t_k = t
                t = t                                      # (t khong doi: cau k bat dau som hon phach 'take' s, giong vao dung phach)
        out.append((t, a, b)); t += b - a
    return out, t


ss = 0.0; SKIP = None
for _ in range(4):
    L, total = layout(ss)
    ss = max(0.0, MUS["end_at"] - total)                # nhac ket thuc tu nhien (end_at = giay ket cua ban nhac) dung luc vao Ident
    if MUS.get("start_min") is not None and ss < MUS["start_min"]:
        # 12/2026: nhac DON DAP NGAY TU DAU - bat dau >= start_min (doan manh), bo bot tron o nhip giua de van ket dung end_at
        bar = 4 * T_BEAT
        nb = int(np.ceil((MUS["start_min"] - ss) / bar - 1e-9))
        ss = ss + nb * bar
        a_ = PH + bar * round((MUS.get("splice_at", 36.0) - PH) / bar)
        SKIP = (a_, a_ + nb * bar)
L, total = layout(ss)
NF = int(round(total * FPS)); N = NF * (SR // FPS)
total = NF / FPS
print(f"Intro {NAME}: {total:.2f}s, nhac {os.path.basename(MUS['file'])} tu {ss:.2f}s (phach {T_BEAT:.3f}s)")
for c, (t, a, b) in zip(clips, L):
    print(f"  {t:6.2f}s  {c['name']:16s} cau [{a:.2f}..{b:.2f}] ({b - a:.2f}s)")
json.dump({"total": total, "music_ss": ss, "clips": [[c["name"], t, a, b] for c, (t, a, b) in zip(clips, L)]},
          open(os.path.join(IDIR, f"{NAME}_layout.json"), "w"), indent=1)
if A.layout_only:
    sys.exit(0)

# ---------------- text events (giay intro) ----------------
EV = []
for c, (t, a, b) in zip(clips, L):
    for ln in c.get("lines", []):
        EV.append(dict(ln, T=t + (ln["t"] - a), zone=c.get("zone", "left"), clip=c["name"], cend=t + min(b, c["b"]) - a))


# ---------------- AUDIO ----------------
def put(buf, sig, t0, pan=0.5, g=1.0):
    i = int(round(t0 * SR))
    if i >= len(buf) or i + len(sig) <= 0: return
    s = sig[max(0, -i):]; i = max(0, i); L_ = min(len(s), len(buf) - i)
    buf[i:i + L_, 0] += s[:L_] * (1 - pan) * 2 * g; buf[i:i + L_, 1] += s[:L_] * pan * 2 * g


rng = np.random.default_rng(123)
def bp(x, lo, hi):
    f = np.fft.rfftfreq(len(x), 1 / SR); Xf = np.fft.rfft(x)
    Xf *= (1 / np.sqrt(1 + (lo / (f + 1e-6)) ** 4)) * (1 / np.sqrt(1 + (f / hi) ** 4)); return np.fft.irfft(Xf, len(x))
def dn(L_, lo, hi, tau):
    n = bp(rng.standard_normal(L_), lo, hi); n /= np.abs(n).max() + 1e-6; return n * np.exp(-np.arange(L_) / SR / tau)
def ring(L_, f, tau): t_ = np.arange(L_) / SR; return np.sin(2 * np.pi * f * t_) * np.exp(-t_ / tau)
def key(gain=0.10, space=False):
    L_ = int(0.09 * SR); p = rng.uniform(0.93, 1.07); s = dn(L_, 2800 * p, 9000, 0.0022) * 0.85 + ring(L_, 4100 * p, 0.003) * 0.25
    o = int(rng.uniform(0.010, 0.014) * SR); s[o:] += dn(L_ - o, 250, 1600, 0.009) * 0.75 + ring(L_ - o, (210 if space else 300) * p, 0.012) * 0.55
    return s * gain * rng.uniform(0.8, 1.15)
def click(gain=0.16):
    L_ = int(0.03 * SR); one = lambda lv, f: (dn(L_, 1800, 7500, 0.0016) * 0.7 + ring(L_, f, 0.0028) * 0.45) * lv
    s = np.zeros(int(0.11 * SR)); s[:L_] += one(1.0, 3200); s[int(0.072 * SR):int(0.072 * SR) + L_] += one(0.45, 3600); return s * gain
def swoosh(dur=0.42, gain=0.15):
    L_ = int(dur * SR); tw = np.linspace(0, 1, L_)
    lo = bp(rng.standard_normal(L_), 500, 2200); hi = bp(rng.standard_normal(L_), 2200, 9000)
    sw = lo / np.abs(lo).max() * (1 - tw) + hi / np.abs(hi).max() * tw; env = tw ** 0.5 * np.exp(-tw * 3.6); return sw * env / env.max() * gain

# 14/12: chu go (typewriter) phai GO XONG truoc khi cat sang cau sau (it nhat 0.15 s) - tu rut ngan thoi gian go
for e in EV:
    if e["style"] in ("white", "italic", "climax_white"):
        d0 = e.get("dur", max(0.3, 0.04 * len(e["text"])))
        if e["T"] > e["cend"] - 0.45: e["T"] = max(0.0, e["cend"] - 0.45)
        e["dur"] = max(0.25, min(d0, e["cend"] - e["T"] - 0.15))
voice = np.zeros((N, 2), np.float32)
for c, (t, a, b) in zip(clips, L):
    seg = c["warm"][int(a * SR):int(min(b, c["b"] + 0.06) * SR)].copy()   # keo dai cho khop phach: chi keo HINH, khong lot tieng cau sau
    fl = min(int(0.02 * SR), len(seg) // 4); r = np.linspace(0, 1, fl)[:, None]
    seg[:fl] *= r; seg[-fl:] *= r[::-1]
    i = int(round(t * SR)); voice[i:i + len(seg)] += seg[:len(voice) - i]
if SKIP:                                                # noi hai doan nhac dung nhip (crossfade 40 ms)
    a_, b_ = int(SKIP[0] * SR), int(SKIP[1] * SR); xf = int(0.04 * SR); r_ = np.linspace(0, 1, xf)[:, None]
    head = mus_full[int(ss * SR):a_].copy(); tail = mus_full[b_:].copy()
    head[-xf:] = head[-xf:] * (1 - r_) + tail[:xf] * r_
    mus = np.concatenate([head, tail[xf:]])[:len(voice)]
    print(f"Nhac: tu {ss:.2f}s, bo {SKIP[0]:.2f}-{SKIP[1]:.2f}s (dung nhip), ket {MUS['end_at']}s")
else:
    mus = mus_full[int(ss * SR):int(ss * SR) + len(voice)]
mus = np.concatenate([mus, np.zeros((len(voice) - len(mus), 2), np.float32)])
env_v = movavg(np.sqrt((voice ** 2).mean(1)), 0.15 * SR)
if MUS.get("level") is not None:                        # 12/2026: nhac 1 muc DEU (khong nho khi co giong, to khi khong giong)
    duck = np.full(len(voice), 10 ** (MUS["level"] / 20), np.float32)
else:
    duck = movavg(np.where(env_v > 0.012, 10 ** (MUS.get("under", -15) / 20), 10 ** (MUS.get("gap", -6) / 20)), 0.2 * SR)
_fi = int(MUS.get("fade_in", 0.3) * SR)
if _fi > 0: duck[:_fi] *= np.linspace(0, 1, _fi)
sfx = np.zeros_like(voice)
GAIN = IJ.get("text_sfx_gain", 1.5)
for e in EV:
    pan = 0.38 if e["zone"] == "left" else (0.64 if e["zone"] == "right" else 0.5)
    if e["style"] in ("white", "italic"):
        d = e.get("dur", max(0.3, 0.04 * len(e["text"]))); prev = 0
        for f in range(int(np.ceil(e["T"] * FPS)), int(np.ceil(e["T"] * FPS)) + int(d * FPS) + 3):
            n_ch = max(1, min(len(e["text"]), int(round(min(1.0, (f / FPS - e["T"]) / d) * len(e["text"])))))
            if f / FPS > e["T"] and n_ch > prev:
                put(sfx, key(space=e["text"][prev:n_ch].strip() == ""), f / FPS, pan, GAIN); prev = n_ch
            if n_ch >= len(e["text"]): break
    else:
        put(sfx, click(), e["T"], pan, GAIN)
    if e.get("underline"):
        put(sfx, swoosh(), e["T"] + 0.04, 0.5, GAIN)
mix = voice * 1.05 + mus * duck[:, None] + sfx * 0.85
fo = int(0.25 * SR); mix[-fo:] *= np.linspace(1, 0.6, fo)[:, None]
pk = np.abs(mix).max()
if pk > 0.9: mix = np.tanh(mix / pk * 1.1) * 0.88
raw = os.path.join(IDIR, f"{NAME}_rawmix.wav")
with wave.open(raw, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
WAV = os.path.join(IDIR, f"{NAME}.wav")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", "loudnorm=I=-16:TP=-1.5:LRA=10", "-ar", str(SR), "-ac", "2",
                "-c:a", "pcm_s16le", WAV], check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", WAV, "-b:a", "160k", WAV.replace(".wav", ".mp3")], check=True)
print(f"[OK] {WAV}")
if A.audio_only:
    sys.exit(0)


# ---------------- VIDEO ----------------
def F(fn, size): return ImageFont.truetype(B.font_path(fn), size)
def eo(x): x = min(1, max(0, x)); return 1 - (1 - x) ** 3
def eio(x): x = min(1, max(0, x)); return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


STY = {"white": ("BeVietnamPro-SemiBold.ttf", 42, WHITE), "italic": ("BeVietnamPro-MediumItalic.ttf", 36, SOFT),
       "white_big": ("BeVietnamPro-ExtraBold.ttf", 62, WHITE), "red_big": ("BeVietnamPro-Black.ttf", 66, CRIMSON),
       "climax": ("BeVietnamPro-Black.ttf", 84, CRIMSON), "climax_white": ("BeVietnamPro-SemiBold.ttf", 46, WHITE)}


def sprite(text, style, size=None):
    fn, sz, col = STY[style]; sz = size or sz; f = F(fn, sz); pad = 24
    bb = ImageDraw.Draw(Image.new("RGBA", (8, 8))).textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    shd = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0)); sd = ImageDraw.Draw(shd)
    sd.text((pad - bb[0] + 3, pad - bb[1] + 5), text, font=f, fill=(0, 0, 0, 235)); sd.text((pad - bb[0], pad - bb[1] + 2), text, font=f, fill=(0, 0, 0, 195))
    shd = shd.filter(ImageFilter.GaussianBlur(8)); fg = Image.new("RGBA", shd.size, (0, 0, 0, 0))
    ImageDraw.Draw(fg).text((pad - bb[0], pad - bb[1]), text, font=f, fill=col)
    return Image.alpha_composite(shd, fg), pad, tw, th


def paste(cv, sp, x, y, alpha=1.0):
    if alpha < 0.99:
        sp = sp.copy(); sp.putalpha(sp.getchannel("A").point(lambda p: int(p * alpha)))
    cv.alpha_composite(sp, (int(round(x)), int(round(y))))


def reveal_up(cv, info, x, y, prog, center=False):
    sp, pad, tw, th = info; p = eo(prog)
    if p <= 0: return
    x0 = x - pad - (tw // 2 if center else 0); y0 = y - pad
    off = int(round((1 - p) * (th + 18)))
    lay = Image.new("RGBA", sp.size, (0, 0, 0, 0)); lay.alpha_composite(sp, (0, off))
    m = Image.new("L", sp.size, 0); ImageDraw.Draw(m).rectangle([0, 0, sp.width, pad + th + 14], fill=255)
    lay.putalpha(Image.fromarray(np.minimum(np.array(lay.getchannel("A")), np.array(m))))
    paste(cv, lay, x0, y0, min(1, prog * 2.5))


def typew(cv, text, style, x, y, prog, cursor_t, center=False, size=None):
    n = max(0, min(len(text), int(round(min(1, prog) * len(text)))))
    if n <= 0: return
    sp, pad, tw, th = sprite(text[:n], style, size); full_w = sprite(text, style, size)[2]
    x0 = x - pad - (full_w // 2 if center else 0)
    paste(cv, sp, x0, y - pad)
    if prog < 1.0 or cursor_t < 0.5:
        if int(cursor_t * 4) % 2 == 0 or prog < 1:
            ImageDraw.Draw(cv).rectangle([x0 + pad + tw + 6, y + 4, x0 + pad + tw + 10, y + th + 2], fill=BRAND_RED)


def settle(cv, text, style, x, y, prog, center=False, size=None):
    p = eo(prog)
    if p <= 0: return
    fn, sz, col = STY[style]; sz = size or sz; f = F(fn, sz); extra = 14 * (1 - p)
    ws = [f.getlength(ch) for ch in text]; tot = sum(ws) + extra * (len(text) - 1)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    xx = x - (tot / 2 if center else 0)
    for ch, w_ in zip(text, ws):
        d.text((xx + 2, y + 4), ch, font=f, fill=(0, 0, 0, int(200 * p))); d.text((xx, y), ch, font=f, fill=col[:3] + (int(255 * p),)); xx += w_ + extra
    cv.alpha_composite(lay)


# Vung chu: hai ben nguoi noi (nguoi o giua khung) - KHONG de chu len nguoi. Chu tu thu nho cho vua be rong vung.
# "bottom" = cau cao trao cuoi (CHU KY cua Intro): giua, sat duoi khung, co lop toi + gach chan do - giu nguyen vi tri.
ZONE = IJ.get("zones", {"left": [64, 260], "right": [1856, 260], "bottom": [960, 812]})
ZMAXW = IJ.get("zone_max_w", 520)


def fit_size(text, style, zone="left"):
    fn, sz, _ = STY[style]
    mw = 1600 if zone == "bottom" else ZMAXW
    while sz > 22 and F(fn, sz).getlength(text) + (14 if style.startswith("climax") else 0) > mw:
        sz -= 2
    return sz
LINE_GAP = {"white": 66, "italic": 58, "white_big": 92, "red_big": 96, "climax_white": 74, "climax": 110}

yy, xx_ = np.mgrid[0:H, 0:W]
vd = np.sqrt(((xx_ - W * 0.5) / (W * 0.44)) ** 2 + ((yy - H * 0.38) / (H * 0.56)) ** 2)
va = (145 * np.clip((vd - 0.5) / 0.86, 0, 1) ** 1.6).astype(np.uint8)
vig = np.zeros((H, W, 4), np.uint8); vig[..., :3] = (5, 7, 11); vig[..., 3] = va; VIG = Image.fromarray(vig, "RGBA")
scr = np.zeros((H, W, 4), np.uint8)
for py in range(620, H): scr[py, :, 3] = int(182 * ((py - 620) / (H - 620)) ** 1.5)
SCRIM = Image.fromarray(scr, "RGBA")
LOGO = SER.logo_bug()
FL_A, FL_N = IJ.get("flash", [38, 2])[0], IJ.get("flash", [38, 2])[1]
FADE_IN = IJ.get("fade_in", 0.24)
ZP = [(1.00, 1.07), (1.09, 1.01), (1.00, 1.05), (1.08, 1.01), (1.01, 1.07)]


def decode(name, a, nf):
    """Doc tung khung (khong nap ca doan vao RAM). Thieu khung -> lap khung cuoi."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-i", os.path.join(IDIR, f"{name}_slim.mp4"), "-frames:v", str(nf),
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    last = None; sz = SW * SH * 3
    for _ in range(nf):
        raw = p.stdout.read(sz)
        if len(raw) == sz: last = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
        yield last if last is not None else np.zeros((SH, SW, 3), np.uint8)
    p.stdout.close(); p.wait()


OUT = os.path.join(IDIR, f"{NAME}.mp4")
enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                        "-i", WAV, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k",
                        "-shortest", OUT], stdin=subprocess.PIPE)
qa = {}; gf = 0
spr_cache = {}
for ci, (c, (t, a, b)) in enumerate(zip(clips, L)):
    nf = int(round((L[ci + 1][0] if ci + 1 < len(L) else total) * FPS)) - gf
    frames = decode(c["src"], a, nf)
    z0, z1 = (1.02, 1.13) if ci == len(clips) - 1 else ZP[ci % len(ZP)]
    zone = c.get("zone", "left")
    if zone not in ZONE: zone = "right"
    cen = zone == "bottom"
    evs = [e for e in EV if e["clip"] == c["name"]]
    for e in evs:
        if e.get("underline"): e["text"] = e["text"].upper()          # chu do gach chan: IN HOA TOAN BO
        e["sz"] = fit_size(e["text"], e["style"], zone)
    blk_w = max([F(STY[e["style"]][0], e["sz"]).getlength(e["text"]) for e in evs] + [10])
    zx = ZONE[zone][0] if zone in ("left", "bottom") else int(ZONE[zone][0] - blk_w)
    zy = ZONE[zone][1]
    ys = []; y = zy
    for e in evs: ys.append(y); y += int(LINE_GAP[e["style"]] * e["sz"] / STY[e["style"]][1])
    for lf, frame_in in enumerate(frames):
        tt = gf / FPS; pr = lf / max(1, nf - 1)
        z = z0 + (z1 - z0) * (eio(pr) if z1 < z0 or ci == len(clips) - 1 else eo(pr))
        s = (W / SW) * z; M = np.float32([[s, 0, W * 0.5 - s * SW * 0.5], [0, s, H * 0.31 - s * SH * 0.31]])
        fr = Image.fromarray(cv2.warpAffine(frame_in, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)).convert("RGBA")
        fr = Image.alpha_composite(fr, VIG)
        if ci > 0 and lf < FL_N:              # nhay sang o moi cut (cat nhay) - do manh trong intro json "flash"
            fr = Image.alpha_composite(fr, Image.new("RGBA", (W, H), (255, 250, 245, int(FL_A * (1 - lf / FL_N)))))
        if tt < FADE_IN: fr = Image.alpha_composite(fr, Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - tt / FADE_IN)))))
        if cen: fr = Image.alpha_composite(fr, SCRIM)
        if c.get("bar") and not cen and evs and tt >= evs[0]["T"]:
            hb = int(round((ys[-1] - zy + 70) * eo((tt - evs[0]["T"]) / 0.24)))
            bx = zx - 22
            if hb > 4: ImageDraw.Draw(fr).rounded_rectangle([bx, zy - 2, bx + 8, zy - 2 + hb], radius=3, fill=BRAND_RED)
        for e, ey in zip(evs, ys):
            if tt < e["T"]: continue
            k = (e["text"], e["style"], e["sz"])
            if e["style"] in ("white", "italic", "climax_white"):
                d = e.get("dur", max(0.3, 0.04 * len(e["text"])))
                typew(fr, e["text"], e["style"], zx, ey, (tt - e["T"]) / d, tt - e["T"] - d, center=cen, size=e["sz"])
            elif e["style"] == "climax":
                settle(fr, e["text"], "climax", zx, ey, (tt - e["T"]) / 0.38, center=cen, size=e["sz"])
                if e.get("underline"):
                    full_w = F(STY["climax"][0], e["sz"]).getlength(e["text"])
                    yu = ey + int(e["sz"] * 1.2)
                    if cen:                         # gach chan mo tu giua ra hai ben
                        uw = int(round(full_w / 2 * eo((tt - e["T"] - 0.04) / 0.32)))
                        if uw > 4: ImageDraw.Draw(fr).rounded_rectangle([zx - uw, yu, zx + uw, yu + 7], radius=3, fill=CRIMSON)
                    else:
                        uw = int(round(full_w * eo((tt - e["T"] - 0.04) / 0.32)))
                        if uw > 4: ImageDraw.Draw(fr).rounded_rectangle([zx, yu, zx + uw, yu + 7], radius=3, fill=CRIMSON)
            else:
                if k not in spr_cache: spr_cache[k] = sprite(*k)
                reveal_up(fr, spr_cache[k], zx, ey, (tt - e["T"]) / 0.28, center=cen)
        la = 1.0 if tt < total - 0.3 else max(0, (total - tt) / 0.3)
        if la > 0.02:
            lg = LOGO if la > 0.99 else LOGO.copy()
            if la <= 0.99: lg.putalpha(LOGO.getchannel("A").point(lambda p: int(p * la)))
            fr = Image.alpha_composite(fr, lg)
        rgb = fr.convert("RGB")
        if lf == nf // 2: qa[ci] = rgb.resize((640, 360))
        enc.stdin.write(rgb.tobytes()); gf += 1
enc.stdin.close(); assert enc.wait() == 0
g = Image.new("RGB", (640 * 3, 360 * ((len(qa) + 2) // 3)))
for i, k in enumerate(sorted(qa)): g.paste(qa[k], ((i % 3) * 640, (i // 3) * 360))
g.save(os.path.join(IDIR, f"qa_{NAME}.jpg"), quality=90)
print(f"[DONE] {OUT} ({gf} khung = {gf / FPS:.2f}s)")
