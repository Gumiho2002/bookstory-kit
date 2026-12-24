"""
04_build_kinetic_highlights.py
Two modes:
  1. --scan-timing : Runs FFmpeg GPU Whisper (max_len=14) on each candidate highlight window
                     in highlights.json so you can lock every line to exact spoken seconds.
  2. (default)     : Renders all voice-locked animated RGBA kinetic highlights (ffv1 bgra .mkv)
                     and patches their exact [start, end] timestamps into edl.json if provided.

highlights.json format:
[
  {
    "id": "hl_01",
    "start": 33.20,
    "end": 36.20,
    "x_left": 1300,
    "scan_window": [30.5, 8.0],
    "lines": [
      ["Ai cũng có thể là", "white", 0.04],
      ["TÁC GIẢ", "red_big", 0.68],
      ["của một cuốn sách", "italic", 1.08]
    ]
  }
]
"""
import os, re, json, argparse, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def _find_tool(filename):
    here = os.path.dirname(os.path.abspath(__file__))
    skill_dir = os.path.dirname(here)
    cands = [
        os.environ.get("BOOKSTORY_TOOLS_DIR", ""),
        os.path.join(skill_dir, "resources", "models"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(skill_dir))), "BookStory_Assets", "tools"),
        os.path.join(os.path.expanduser("~"), ".bookstory", "tools"),
        os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "scratch", "tools"),
    ]
    for d in cands:
        if d:
            p = os.path.join(d, filename)
            if os.path.exists(p):
                return p
    return os.path.join(os.environ.get("BOOKSTORY_TOOLS_DIR") or os.path.join(os.path.expanduser("~"), ".bookstory", "tools"), filename)

WHISPER_MODEL = _find_tool("ggml-large-v3-turbo-q5_0.bin")
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bookstory_brand import Brand
_B = Brand()                      # mau / font chung (resources/brand_spec.json)
W, H, FPS = 1920, 1080, 25
BRAND_RED = _B.color("brand_red")
CRIMSON = _B.color("crimson_text")
WHITE = _B.color("white")
SOFT = _B.color("soft_highlight")

def F(name, size):
    return ImageFont.truetype(_B.font_path(name), size)

def ease_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3

def ease_out_back(x):
    x = max(0.0, min(1.0, x))
    c1 = 1.45; c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)

def make_sprite(text, style):
    fmap = {
        "white":     ("BeVietnamPro-SemiBold.ttf", 40, WHITE),
        "white_big": ("BeVietnamPro-ExtraBold.ttf", 54, WHITE),
        "red_big":   ("BeVietnamPro-Black.ttf", 62, CRIMSON),
        "italic":    ("BeVietnamPro-MediumItalic.ttf", 35, SOFT),
    }
    fn, sz, clr = fmap[style]
    font = F(fn, sz)
    pad = 22
    bb = ImageDraw.Draw(Image.new("RGBA", (10, 10))).textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    sw, sh = tw + pad * 2, th + pad * 2
    shd = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shd)
    sd.text((pad - bb[0] + 3, pad - bb[1] + 5), text, font=font, fill=(0, 0, 0, 235))
    sd.text((pad - bb[0], pad - bb[1] + 2), text, font=font, fill=(0, 0, 0, 180))
    shd = shd.filter(ImageFilter.GaussianBlur(8))
    fg = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(fg).text((pad - bb[0], pad - bb[1]), text, font=font, fill=clr)
    return Image.alpha_composite(shd, fg), pad, tw, th

def paste_sp(canvas, sp, pad, x, y, alpha=1.0, scale=1.0):
    if alpha <= 0.01: return
    im = sp
    if abs(scale - 1.0) > 0.005:
        im = sp.resize((max(2, int(round(sp.width * scale))), max(2, int(round(sp.height * scale)))), Image.Resampling.BICUBIC)
        pad_s = int(round(pad * scale))
    else:
        pad_s = pad
    if alpha < 0.99:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda p: int(p * alpha)))
    canvas.alpha_composite(im, (int(round(x - pad_s)), int(round(y - pad_s))))

def scan_timing(cfg, hl_defs):
    tmp = os.path.join(cfg["episode_dir"], "_render_tmp")
    wav = os.path.join(tmp, "full_master_smooth_ai_48k.wav")
    out_dir = os.path.join(tmp, "hl_timing")
    os.makedirs(out_dir, exist_ok=True)
    m_esc = WHISPER_MODEL.replace("\\", "/").replace(":", "\\:")
    for item in hl_defs:
        hid = item["id"]
        s, d = item.get("scan_window", [max(0.0, item["start"] - 3.0), (item["end"] - item["start"]) + 8.0])
        jpath = os.path.join(out_dir, f"{hid}.jsonl")
        j_esc = jpath.replace("\\", "/").replace(":", "\\:")
        af = f"whisper=model='{m_esc}':language=vi:use_gpu=true:destination='{j_esc}':format=json:max_len=14"
        subprocess.run([
            "ffmpeg", "-y", "-ss", f"{s:.3f}", "-t", f"{d:.3f}", "-i", wav,
            "-af", af, "-f", "null", "-"
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"=== {hid} (base={s:.2f}s) ===")
        with open(jpath, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip(): continue
                try:
                    obj = json.loads(line)
                except Exception:   # Tap 2: dau " trong text lam hong JSON
                    m = re.match(r'\{"start":(\d+),"end":(\d+),"text":"(.*)","language".*', line.strip())
                    if not m: continue
                    obj = {"start": int(m[1]), "end": int(m[2]), "text": m[3]}
                if re.search(r"subscribe|Ghiền Mì Gõ|đăng ký kênh", obj["text"], re.I):
                    print("  [!] Whisper nghe nham thanh cau 'subscribe' -> doan nay khong khoa duoc thoi diem, quet lai cua so hep hon hoac bo cau")
                    continue
                print(f"  [{s + obj['start']/1000.0:7.2f} - {s + obj['end']/1000.0:7.2f}] {obj['text'].strip()}")

def render_highlights(cfg, hl_defs, edl_path=None):
    anim_dir = os.path.join(cfg["episode_dir"], "_render_tmp", "anim_highlights")
    os.makedirs(anim_dir, exist_ok=True)
    timing_map = {}

    for item in hl_defs:
        hid = item["id"]
        s_t, e_t = float(item["start"]), float(item["end"])
        dur = round(e_t - s_t, 2)
        x_left = int(item.get("x_left", 1290))
        lines = item["lines"]
        timing_map[f"{hid}.mkv"] = (s_t, e_t)

        out_mkv = os.path.join(anim_dir, f"{hid}.mkv")
        n_f = int(round(dur * FPS))
        sprites = [make_sprite(txt, st) for txt, st, _ in lines]
        gaps = [14 if "big" in st else 10 for _, st, _ in lines]
        tot_h = 22 + sum(th + g for (_, _, _, th), g in zip(sprites, gaps))
        y0 = 445 - tot_h // 2

        enc = subprocess.Popen([
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgba", "-r", str(FPS), "-i", "-",
            "-c:v", "ffv1", "-level", "3", "-pix_fmt", "bgra", out_mkv
        ], stdin=subprocess.PIPE)

        for fi in range(n_f):
            t = fi / FPS
            exit_a = 1.0 if t < dur - 0.36 else max(0.0, (dur - t) / 0.36)
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            bw = int(round(62 * ease_out_cubic(t / 0.28)))
            if bw > 2 and exit_a > 0.02:
                ImageDraw.Draw(canvas).rounded_rectangle([x_left, y0, x_left + bw, y0 + 5], radius=2,
                                                         fill=(*BRAND_RED[:3], int(round(255 * exit_a))))
            cy = y0 + 22
            for (sp, pad, tw, th), (_, st, t_in), g in zip(sprites, lines, gaps):
                if t >= t_in:
                    dt = t - t_in
                    tx = min(x_left, 1865 - tw)
                    if "red" in st or "big" in st:
                        sc = 0.80 + 0.20 * ease_out_back(dt / 0.24)
                        a = min(1.0, dt / 0.14) * exit_a
                        paste_sp(canvas, sp, pad, tx, cy, alpha=a, scale=sc)
                    else:
                        dx = int(round(44 * (1.0 - ease_out_cubic(dt / 0.28))))
                        a = min(1.0, dt / 0.18) * exit_a
                        paste_sp(canvas, sp, pad, tx + dx, cy, alpha=a, scale=1.0)
                cy += th + g
            enc.stdin.write(canvas.tobytes())
        enc.stdin.close()
        enc.wait()
        print(f"  [OK] {hid}.mkv ({s_t:.2f}..{e_t:.2f}, dur={dur:.2f}s, {n_f}f)")

    if edl_path and os.path.exists(edl_path):
        with open(edl_path, "r", encoding="utf-8") as f:
            edl = json.load(f)
        cnt = 0
        for pc in edl["pieces"]:
            for ov in pc.get("overlays", []):
                if ov.get("file") in timing_map:
                    ov["s"], ov["e"] = timing_map[ov["file"]]
                    cnt += 1
        with open(edl_path, "w", encoding="utf-8") as f:
            json.dump(edl, f, ensure_ascii=False, indent=2)
        print(f"[OK] Synced {cnt} highlight timings into {edl_path}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--highlights", required=True, help="Path to highlights.json")
    ap.add_argument("--scan-timing", action="store_true")
    ap.add_argument("--patch-edl", default=None)
    args = ap.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    with open(args.highlights, "r", encoding="utf-8") as f:
        hl_defs = json.load(f)

    if args.scan_timing:
        scan_timing(cfg, hl_defs)
    else:
        render_highlights(cfg, hl_defs, edl_path=args.patch_edl)

if __name__ == "__main__":
    main()
