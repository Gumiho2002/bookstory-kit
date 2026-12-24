r"""
04b_render_highlights_intro_style.py  (MAC DINH tu Tap 2 - khach hang yeu cau "hieu ung chu nhu Intro")
Cau noi bat kieu INTRO (thay phan dung hinh cua 04; 04 van dung cho --scan-timing)
  - Dong trang / nghieng: go tung ky tu (typewriter) co con tro do + tieng go phim co
  - Dong lon do / trang lon: truot len tu sau vach + tieng click chuot
  - Thanh nhan do doc ben phai khoi chu; mo dan khi ket thuc
Doc highlights.json -> _render_tmp\anim_highlights\hl_XX.mkv (RGBA) + hl_XX_sfx.wav (48k stereo)
06 tu dung hl_XX_sfx.wav thay tieng "pop" cu.

highlights.json: [{"id":"hl_01","start":s,"end":e,"side":"right|left","lines":[[text, style, t_in], ...]}]
  style: white | italic (go chu) · red_big | white_big (truot len + click). t_in tinh tu "start".
  side : cau cua KHACH -> "right" (tuong toi ben phai), cau cua HOST -> "left" (ke sach) - tranh che mat
         (Tap 2: mat Host lech phai khung -> chu ben phai de len mat).
  "end" = tu cuoi + 1.0-1.5 s. Thoi diem lay tu 04 --scan-timing tren tieng DA LOC (moc master).

  python 04b_render_highlights_intro_style.py --config <cfg> --highlights <highlights.json>
"""
import os, json, subprocess, wave, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

_ap = argparse.ArgumentParser(); _ap.add_argument("--config", required=True); _ap.add_argument("--highlights", default=None)
_A = _ap.parse_args()
HERE = os.path.join(json.load(open(_A.config, encoding="utf-8"))["episode_dir"], "_render_tmp")
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bookstory_brand import Brand        # mau / phong chu / vi tri lay tu resources/brand_spec.json (chung voi Antigravity)
_B = Brand()
OUT = os.path.join(HERE, "anim_highlights"); os.makedirs(OUT, exist_ok=True)
FPS, W, H, SR = 25, 1920, 1080, 48000
_HS = _B.spec["highlight"]
TEXT_SFX_GAIN = _HS["text_sfx_gain"]
X_R, X_L, Y0 = _HS["x_right"], _HS["x_left"], _HS["y_top"]   # mep phai (canh phai) / mep trai (canh trai), dinh khoi chu
BAR_RGB = _B.color(_HS["bar_color"])[:3]
STY = _B.highlight_styles()
F = lambda n, s: ImageFont.truetype(_B.font_path(n), s)
eo = lambda x: 1.0 - (1.0 - max(0.0, min(1.0, x))) ** 3

def sprite(text, fn, size, color):
    font = F(fn, size); pad = 24
    bb = ImageDraw.Draw(Image.new("RGBA", (10, 10))).textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    shd = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0)); sd = ImageDraw.Draw(shd)
    sd.text((pad - bb[0] + 3, pad - bb[1] + 5), text, font=font, fill=(0, 0, 0, 235))
    sd.text((pad - bb[0], pad - bb[1] + 2), text, font=font, fill=(0, 0, 0, 195))
    shd = shd.filter(ImageFilter.GaussianBlur(8))
    fg = Image.new("RGBA", shd.size, (0, 0, 0, 0)); ImageDraw.Draw(fg).text((pad - bb[0], pad - bb[1]), text, font=font, fill=color)
    return Image.alpha_composite(shd, fg), pad, tw, th

def with_alpha(im, a):
    if a >= 0.99: return im
    im = im.copy(); im.putalpha(im.getchannel("A").point(lambda p: int(p * a))); return im

def rise(canvas, sp, x_r, y, prog, alpha_mul, left=False):
    if prog <= 0.01: return
    s, pad, tw, th = sp; p = eo(prog); a = min(1.0, prog / 0.28) * alpha_mul
    bx, by = (int(round(x_r - pad)) if left else int(round(x_r - tw - pad))), int(round(y - pad))
    w0, w1 = by + pad - 6, by + s.height - pad + 10
    sy = by + int(round((1 - p) * (th + 14)))
    ct, cb = max(0, w0 - sy), min(s.height, w1 - sy)
    if cb > ct: canvas.alpha_composite(with_alpha(s.crop((0, ct, s.width, cb)), a), (bx, sy + ct))

def typew(canvas, text, fn, size, color, x_r, y, n_chars, cursor_a, alpha_mul, left=False):
    if n_chars <= 0: return
    font = F(fn, size); pad = 20; d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    bf = d0.textbbox((0, 0), text, font=font); sub = text[:n_chars]; bs = d0.textbbox((0, 0), sub, font=font)
    fw, th, swd = bf[2] - bf[0], bf[3] - bf[1], bs[2] - bs[0]
    shd = Image.new("RGBA", (fw + pad * 2 + 18, th + pad * 2 + 8), (0, 0, 0, 0))
    ImageDraw.Draw(shd).text((pad - bf[0] + 3, pad - bf[1] + 5), sub, font=font, fill=(0, 0, 0, 235))
    shd = shd.filter(ImageFilter.GaussianBlur(7))
    fg = Image.new("RGBA", shd.size, (0, 0, 0, 0)); fd = ImageDraw.Draw(fg)
    fd.text((pad - bf[0], pad - bf[1]), sub, font=font, fill=color)
    if cursor_a > 0:
        cx = pad + swd + 5; fd.rectangle([cx, pad + 2, cx + 3, pad + th + 2], fill=(232, 24, 18, int(240 * cursor_a)))
    px = int(round(x_r - pad)) if left else int(round(x_r - fw - pad))
    canvas.alpha_composite(with_alpha(Image.alpha_composite(shd, fg), alpha_mul), (px, int(round(y - pad))))

# ---------- SFX (giong Intro) ----------
rng = np.random.default_rng(321)
def _bp(sig, lo, hi):
    fr = np.fft.rfftfreq(len(sig), 1.0 / SR)
    Hh = (1 / np.sqrt(1 + (lo / (fr + 1e-6)) ** 4)) * (1 / np.sqrt(1 + (fr / hi) ** 4))
    return np.fft.irfft(np.fft.rfft(sig) * Hh, n=len(sig))
def _dn(L, lo, hi, tau):
    t = np.arange(L) / SR; n = _bp(rng.standard_normal(L), lo, hi); n /= np.max(np.abs(n)) + 1e-6; return n * np.exp(-t / tau)
def _ring(L, f, tau): t = np.arange(L) / SR; return np.sin(2 * np.pi * f * t) * np.exp(-t / tau)
def put(buf, sig, t0, pan=0.5):
    i0 = int(round(t0 * SR)); L = min(len(sig), len(buf) - i0)
    if L <= 0: return
    s = sig[:L] * TEXT_SFX_GAIN; buf[i0:i0 + L, 0] += s * (1 - pan) * 2; buf[i0:i0 + L, 1] += s * pan * 2
def key(buf, t, space=False, gain=0.10):
    L = int(0.09 * SR); v = rng.uniform(0.8, 1.15); p = rng.uniform(0.93, 1.07); sig = np.zeros(L)
    sig += _dn(L, 2800 * p, 9000, 0.0022) * 0.85 + _ring(L, 4100 * p, 0.003) * 0.25
    off = int(rng.uniform(0.010, 0.014) * SR)
    sig[off:] += _dn(L - off, 250, 1600, 0.009) * 0.75 + _ring(L - off, (210 if space else 300) * p, 0.012) * 0.55
    sig[off:] += _ring(L - off, 2300 * p, 0.018) * 0.05
    put(buf, sig * gain * v * (1.15 if space else 1.0), t, 0.62)
def click(buf, t, gain=0.16):
    L = int(0.03 * SR)
    one = lambda lv, f: (_dn(L, 1800, 7500, 0.0016) * 0.7 + _ring(L, f, 0.0028) * 0.45) * lv
    put(buf, one(1.0, 3200) * gain, t, 0.62); put(buf, one(0.45, 3600) * gain, t + 0.072, 0.62)

hls = json.load(open(_A.highlights or os.path.join(HERE, "highlights.json"), encoding="utf-8"))
for h in hls:
    dur = round(h["end"] - h["start"], 2); nf = int(round(dur * FPS))
    left = h.get("side", "right") == "left"; XA = X_L if left else X_R
    lines = []
    y = Y0 + 18
    for text, st, t_in in h["lines"]:
        fn, sz, col, kind = STY[st]
        sp = sprite(text, fn, sz, col)
        tdur = min(1.10, max(0.40, 0.045 * len(text))) if kind == "type" else 0.30
        lines.append(dict(text=text, fn=fn, sz=sz, col=col, kind=kind, t_in=t_in, tdur=tdur, sp=sp, y=y))
        y += sp[3] + (20 if kind == "rise" else 16)
    y_end = y
    sfx = np.zeros((int(round(dur * SR)) + SR, 2))
    prev_n = {i: 0 for i in range(len(lines))}
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}",
                            "-pix_fmt", "rgba", "-r", str(FPS), "-i", "-", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "bgra",
                            os.path.join(OUT, f"{h['id']}.mkv")], stdin=subprocess.PIPE)
    for fi in range(nf):
        t = fi / FPS
        ex = 1.0 if t < dur - 0.40 else max(0.0, (dur - t) / 0.40)
        cv = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bh = int(round((y_end - Y0) * eo(t / 0.35)))
        if bh > 2 and ex > 0.02:
            bx0 = X_L - 28 if left else X_R + 18
            ImageDraw.Draw(cv).rectangle([bx0, Y0, bx0 + 5, Y0 + bh], fill=(*BAR_RGB, int(255 * ex)))
        for i, L in enumerate(lines):
            if t < L["t_in"]: continue
            dt = t - L["t_in"]
            if L["kind"] == "type":
                n = max(1, min(len(L["text"]), int(round(min(1.0, dt / L["tdur"]) * len(L["text"])))))
                if n > prev_n[i]:
                    key(sfx, t, space=(L["text"][n - 1] == " ")); prev_n[i] = n
                after = dt - L["tdur"]
                ca = 1.0 if after < 0 else max(0.0, 1.0 - after / 0.35)
                typew(cv, L["text"], L["fn"], L["sz"], L["col"], XA, L["y"], n, ca, ex, left)
            else:
                if prev_n[i] == 0: click(sfx, L["t_in"]); prev_n[i] = 1
                rise(cv, L["sp"], XA, L["y"], dt / L["tdur"], ex, left)
        enc.stdin.write(cv.tobytes())
    enc.stdin.close(); enc.wait()
    sfx = sfx[:int(round(dur * SR))]
    with wave.open(os.path.join(OUT, f"{h['id']}_sfx.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.clip(sfx * 32767, -32768, 32767).astype(np.int16).tobytes())
    print(f"[OK] {h['id']}: {h['start']:.2f}-{h['end']:.2f} ({nf} khung)")

# tam xem truoc: khung cuoi khi chu da hien du cua moi cau
prev = Image.new("RGB", (960 * 3, 540 * ((len(hls) + 2) // 3)), (40, 44, 50))
for i, h in enumerate(hls):
    t = max(0.0, h["end"] - h["start"] - 0.6)
    p = os.path.join(OUT, "_p.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", os.path.join(OUT, f"{h['id']}.mkv"), "-frames:v", "1", p], check=True)
    bg = Image.new("RGBA", (W, H), (70, 74, 80, 255)); bg.alpha_composite(Image.open(p).convert("RGBA"))
    prev.paste(bg.convert("RGB").resize((960, 540)), ((i % 3) * 960, (i // 3) * 540))
prev.save(os.path.join(OUT, "highlights_preview.jpg"), quality=88)
print("[DONE] anim_highlights + highlights_preview.jpg")
