"""
intro_find_cuts.py - tao intro_cuts.json cho bo script Intro JSON (examples/intro_json_driven/).

Hai che do:
  A) Tu cau trich da chon trong transcript (tap moi):
     python intro_find_cuts.py --config <cfg> --quotes quotes.json
       quotes.json = [{"name": "c1_xxx", "t0": 1234.10, "t1": 1238.30}, ...]  (giay tren may Khach, uoc luong)
     -> moi cau duoc noi duoi toi khoang lang gan nhat (giu 0.15-0.25s hoi tho, KHONG cat mat chu cuoi),
        lam tron theo khung 0.04s, crop "khach o giua" (mat o vach 50%, mat o 34% chieu cao) bang YuNet.
  B) Lam lai Intro cu theo phong cach moi (giu nguyen cau da duyet - nhu Tap 1):
     python intro_find_cuts.py --config <cfg> --old-intro <Intro_cu.mp4> --search search.json
       search.json = {"<ten canh>": [t_from, t_to], ...} vung tim tren may Khach (lay tu SRT)
     -> tach canh Intro cu (scene detect), doi chieu am thanh de tim moc goc chinh xac (ncc ~0.9).
Ket qua: <episode_dir>\\_render_tmp\\intro\\intro_cuts.json + framing_check.jpg (xem truoc khi render).
"""
import os, sys, json, shutil, subprocess, argparse
import numpy as np
import cv2
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--quotes")
ap.add_argument("--old-intro")
ap.add_argument("--search")
ARGS = ap.parse_args()
CFG = json.load(open(ARGS.config, encoding="utf-8"))
EP_DIR = CFG["episode_dir"]
SRC_MP4 = os.path.join(EP_DIR, CFG["guest"]["camera_file"])
INTRO_DIR = os.path.join(EP_DIR, "_render_tmp", "intro")
os.makedirs(INTRO_DIR, exist_ok=True)
SRT = os.path.join(EP_DIR, f"BookStory_Tap{CFG['episode_number']}_Subtitles.srt")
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

YUNET = _find_tool("face_detection_yunet_2023mar.onnx")
OUT_JSON = os.path.join(INTRO_DIR, "intro_cuts.json")
CHECK_GRADE = {"female": "curves=m='0/0 0.12/0.048 0.35/0.368 0.65/0.695 0.88/0.920 1/1',eq=saturation=1.07:contrast=1.00:brightness=0.012:gamma=1.025",
               "male": "curves=m='0/0 0.12/0.048 0.36/0.355 0.68/0.70 0.90/0.925 1/1',eq=saturation=1.05:contrast=1.01:brightness=0.005:gamma=1.01"}[CFG["guest"].get("grade", "female")]

FPS = 25
SR = 8000
SPF = SR // FPS  # 320 samples / frame

# Crop size at 3840x2160 (same scale as the approved Tap 2 intro)
CW_4K, CH_4K = 2454, 1340
EYE_Y_TARGET = 0.34   # eye line at 34% of crop height


def probe(path, entries, stream=None):
    cmd = ["ffprobe", "-v", "error"]
    if stream:
        cmd += ["-select_streams", stream]
    cmd += ["-show_entries", entries, "-of", "json", path]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)


def read_audio(path, ss=None, dur=None, ch=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", f"{ss:.3f}", "-t", f"{dur:.3f}"]
    cmd += ["-i", path, "-vn"]
    cmd += ["-af", f"pan=mono|c0=c{ch}"] if ch is not None else ["-ac", "1"]
    cmd += ["-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def bandpass(x, lo=250.0, hi=3400.0):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, n=len(x)).astype(np.float32)


def ncc_search(src, tpl):
    """Normalised cross-correlation of tpl over src. Returns (best_index, best_ncc)."""
    n, m = len(src), len(tpl)
    if n <= m:
        return 0, 0.0
    nfft = 1 << int(np.ceil(np.log2(n + m)))
    c = np.fft.irfft(np.fft.rfft(src, nfft) * np.conj(np.fft.rfft(tpl, nfft)), nfft)[: n - m + 1]
    cs = np.concatenate([[0.0], np.cumsum(src.astype(np.float64) ** 2)])
    e = np.sqrt(np.maximum(cs[m:] - cs[:-m], 1e-12))
    ncc = c / (e * (np.linalg.norm(tpl) + 1e-9))
    i = int(np.argmax(ncc))
    return i, float(ncc[i])


def srt_text_at(t0, t1):
    if not os.path.exists(SRT):
        return ""
    import re
    blocks = open(SRT, encoding="utf-8-sig").read().strip().split("\n\n")
    out = []
    for b in blocks:
        lines = b.strip().splitlines()
        if len(lines) < 3:
            continue
        m = re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)", lines[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        z = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        if z > t0 - 0.5 and a < t1 + 0.5:
            out.append(" ".join(lines[2:]))
    return " | ".join(out)


def scene_bounds(mp4):
    """Shot boundaries (frames) of an existing intro: big frame changes, ignoring the title card at the end."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp4, "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, 36, 64).astype(np.float32)
    d = np.abs(f[1:] - f[:-1]).mean(axis=(1, 2))
    thr = max(10.0, float(np.percentile(d, 97)))
    cuts = [0] + [i + 1 for i in range(len(d)) if d[i] > thr and (i + 1) > 3]
    out = [cuts[0]]
    for c in cuts[1:]:
        if c - out[-1] >= 10:            # flash frames -> one cut
            out.append(c)
    return out + [len(f)]


def tail_extend(t1, ch, max_ext=0.30):
    """Move a quote end to the nearest pause (keeps the last syllable + a 0.15-0.25 s breath)."""
    a = read_audio(SRC_MP4, t1 - 0.2, 0.2 + max_ext + 0.1, ch)
    hop = SR // 50
    e = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2)) for i in range(0, len(a) - hop, hop)])
    if len(e) < 5:
        return t1
    db = 20 * np.log10(e + 1e-7)
    quiet = db < np.median(db) - 12
    for k in range(10, len(db)):
        if quiet[k:k + 3].all():
            return t1 - 0.2 + k * 0.02 + 0.18
    return t1 + max_ext


def main():
    info = probe(SRC_MP4, "stream=channels,width,height")
    a_ch = next((s.get("channels") for s in info["streams"] if "channels" in s), 1) or 1
    vw = next(s["width"] for s in info["streams"] if "width" in s)
    vh = next(s["height"] for s in info["streams"] if "height" in s)
    segs = []
    if ARGS.quotes:
        for q in json.load(open(ARGS.quotes, encoding="utf-8")):
            t0 = round(q["t0"] * FPS) / FPS
            t1 = round(tail_extend(q["t1"], 0) * FPS) / FPS
            segs.append({"name": q["name"], "frames": int(round((t1 - t0) * FPS)), "t0": round(t0, 2), "ch": 0,
                         "ncc": 1.0, "half_ok": True})
    else:
        old_backup = os.path.join(INTRO_DIR, os.path.splitext(os.path.basename(ARGS.old_intro))[0] + "_OLD.mp4")
        if not os.path.exists(old_backup):
            shutil.copy2(ARGS.old_intro, old_backup)
        search = json.load(open(ARGS.search, encoding="utf-8"))
        names = list(search.keys())
        bounds = scene_bounds(old_backup)[:len(names) + 1]
        print(f"Intro cu: {len(bounds) - 1} canh tai khung {bounds}")
        old = bandpass(read_audio(old_backup))
        for k, name in enumerate(names):
            f0, f1 = bounds[k], bounds[k + 1]
            tpl = old[f0 * SPF: f1 * SPF]
            w0, w1 = search[name]
            best = None
            for ch in range(min(a_ch, 2)):
                src = bandpass(read_audio(SRC_MP4, w0, w1 - w0, ch))
                i, v = ncc_search(src, tpl)
                if best is None or v > best[2]:
                    best = (ch, i, v)
            ch, i, v = best
            t0 = round((w0 + i / SR) * FPS) / FPS
            segs.append({"name": name, "frames": f1 - f0, "t0": round(t0, 2), "ch": ch, "ncc": round(v, 3), "half_ok": True})
            print(f"  {name:14s} {f1 - f0:3d}f  src {t0:8.2f}s  ncc={v:.2f}{'' if v >= 0.45 else '  <-- KIEM TRA'}")

    # Merge shots that are continuous in the source (e.g. a zoom punch, not a real cut)
    cuts = []
    for s in segs:
        if cuts and s["ch"] == cuts[-1]["ch"] and abs(s["t0"] - (cuts[-1]["t0"] + cuts[-1]["frames"] / FPS)) <= 0.05:
            cuts[-1]["frames"] += s["frames"]
            cuts[-1]["merged"] = cuts[-1].get("merged", [cuts[-1]["name"]]) + [s["name"]]
        else:
            cuts.append(dict(s))
    for c in cuts:
        c["t1"] = round(c["t0"] + c["frames"] / FPS, 2)
        c["srt"] = srt_text_at(c["t0"], c["t1"])

    # Face-centred crop per cut (YuNet on 1920-wide frames)
    sc = vw / 1920.0
    det = cv2.FaceDetectorYN.create(YUNET, "", (1920, int(round(vh / sc))), 0.6, 0.3, 5000)
    cw = int(round(CW_4K * vw / 3840)) // 2 * 2
    ch_ = int(round(CH_4K * vw / 3840)) // 2 * 2
    sheet_tiles = []
    for c in cuts:
        cxs, eys = [], []
        for q in (0.15, 0.35, 0.5, 0.65, 0.85):
            t = c["t0"] + q * c["frames"] / FPS
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", SRC_MP4, "-frames:v", "1",
                                  "-vf", "scale=1920:-2", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                                 capture_output=True, check=True).stdout
            hh = len(raw) // (1920 * 3)
            img = np.frombuffer(raw, np.uint8).reshape(hh, 1920, 3)
            det.setInputSize((1920, hh))
            _, faces = det.detect(img)
            if faces is None or len(faces) == 0:
                continue
            f = max(faces, key=lambda r: r[2] * r[3])
            eye_x = 0.5 * (f[4] + f[6]); eye_y = 0.5 * (f[5] + f[7]); nose_x = f[8]
            cxs.append((0.5 * eye_x + 0.5 * nose_x) * sc)
            eys.append(eye_y * sc)
        if not cxs:
            raise SystemExit(f"Khong tim thay mat khach moi trong {c['name']}")
        cx, ey = float(np.median(cxs)), float(np.median(eys))
        x0 = int(np.clip(round(cx - cw / 2), 0, vw - cw)) // 2 * 2
        y0 = int(np.clip(round(ey - EYE_Y_TARGET * ch_), 0, vh - ch_)) // 2 * 2
        c["crop"] = f"crop={cw}:{ch_}:{x0}:{y0}"
        c["face_cx"] = round(cx, 1)
        c["eye_y"] = round(ey, 1)
        print(f"  crop {c['name']:14s} {c['crop']}   (mat x={cx:.0f}, mat y={ey:.0f})")

        mid = c["t0"] + 0.5 * c["frames"] / FPS
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{mid:.3f}", "-i", SRC_MP4, "-frames:v", "1",
                              "-vf", f"{c['crop']},{CHECK_GRADE},scale=640:360,setsar=1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        tile = Image.fromarray(np.frombuffer(raw, np.uint8).reshape(360, 640, 3), "RGB")
        d = ImageDraw.Draw(tile)
        d.line([(320, 0), (320, 360)], fill=(60, 140, 255), width=1)
        d.line([(0, int(360 * 0.12)), (640, int(360 * 0.12))], fill=(60, 220, 90), width=1)
        d.line([(0, int(360 * EYE_Y_TARGET)), (640, int(360 * EYE_Y_TARGET))], fill=(255, 220, 40), width=1)
        d.rectangle([0, 0, 640, 22], fill=(0, 0, 0))
        d.text((6, 5), f"{c['name']}  {c['t0']:.2f}s  ncc={c['ncc']}", fill=(255, 255, 255))
        sheet_tiles.append(tile)

    cols = 3
    rows = (len(sheet_tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (640 * cols, 360 * rows))
    for i, t in enumerate(sheet_tiles):
        sheet.paste(t, ((i % cols) * 640, (i // cols) * 360))
    sheet.save(os.path.join(INTRO_DIR, "framing_check_tap1.jpg"), quality=90)

    json.dump({"src": SRC_MP4, "episode": CFG["episode_number"], "fps": FPS, "cuts": cuts, "segments": segs},
              open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[DONE] {len(cuts)} cut -> {OUT_JSON}")
    for c in cuts:
        print(f"   {c['name']:14s} {c['t0']:8.2f}-{c['t1']:8.2f}  {c['srt'][:90]}")
    bad = [s["name"] for s in segs if s["ncc"] < 0.45 or not s["half_ok"]]
    if bad:
        print(f"[CANH BAO] Can kiem tra: {bad}")


if __name__ == "__main__":
    main()
