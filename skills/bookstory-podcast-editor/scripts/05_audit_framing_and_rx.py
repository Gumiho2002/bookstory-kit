"""
05_audit_framing_and_rx.py
Mandatory visual QA contact-sheet generator for BookStory:
  --posture   : Samples a camera across its full duration with green head-top (12%),
                yellow eye-line (36%), and blue center-X (50%) guides to detect slouching,
                leaning back, excess headroom, or tripod tilt after battery swaps.
  --reactions : Extracts 5x5 visual audit contact sheets (rx_sheet_1.jpg..N.jpg) for EVERY
                reaction cutaway in edl.json so bad reactions (drinking water, reading notes,
                eyes closed, arms crossed, looking away) can be flagged and swapped cleanly.

Usage:
  python 05_audit_framing_and_rx.py --config episode_config.json --posture --cam C0002.MP4 --crop "crop=2544:1432:808:72"
  python 05_audit_framing_and_rx.py --config episode_config.json --reactions --edl edl.json
"""
import os, json, math, argparse, subprocess
from PIL import Image, ImageDraw

def run_posture_audit(cfg, cam_file, crop_expr, n_samples=16):
    ep_dir = cfg["episode_dir"]
    src = os.path.join(ep_dir, cam_file)
    out_dir = os.path.join(ep_dir, "_render_tmp", "audit")
    os.makedirs(out_dir, exist_ok=True)

    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src
    ], capture_output=True, text=True, check=True)
    dur = float(r.stdout.strip())
    times = [max(5.0, min(dur - 5.0, dur * (i + 0.5) / n_samples)) for i in range(n_samples)]

    W, H = 480, 270
    imgs = []
    for i, ts in enumerate(times):
        p = os.path.join(out_dir, f"_p_{i}.jpg")
        vf = f"{crop_expr},scale={W}:{H}:flags=lanczos" if crop_expr else f"scale={W}:{H}:flags=lanczos"
        subprocess.run([
            "ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", src, "-frames:v", "1", "-vf", vf, "-q:v", "3", p
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        im = Image.open(p).convert("RGB")
        d = ImageDraw.Draw(im)
        d.line([(0, int(H * 0.12)), (W, int(H * 0.12))], fill=(80, 255, 80), width=1)   # Head top
        d.line([(0, int(H * 0.36)), (W, int(H * 0.36))], fill=(255, 220, 60), width=1)  # Eye line
        d.line([(W // 2, 0), (W // 2, H)], fill=(80, 180, 255), width=1)                # Center X
        d.rectangle([0, 0, 150, 24], fill=(0, 0, 0))
        d.text((6, 5), f"{cam_file} {ts/60:.1f}m", fill=(255, 255, 100))
        imgs.append(im)
        os.remove(p)

    cols = 4
    rows = math.ceil(len(imgs) / cols)
    grid = Image.new("RGB", (W * cols, H * rows))
    for i, im in enumerate(imgs):
        grid.paste(im, ((i % cols) * W, (i // cols) * H))
    out = os.path.join(out_dir, f"posture_{os.path.splitext(cam_file)[0]}.jpg")
    grid.save(out, quality=88)
    print(f"[OK] Saved posture timeline sheet -> {out}")

def run_reaction_audit(cfg, edl_path):
    ep_dir = cfg["episode_dir"]
    out_dir = os.path.join(ep_dir, "_render_tmp", "rx_audit")
    os.makedirs(out_dir, exist_ok=True)
    with open(edl_path, "r", encoding="utf-8") as f:
        edl = json.load(f)

    rx_list = edl.get("reactions", [])
    print(f"Extracting midpoint thumbnails for {len(rx_list)} reaction cutaways...")
    W, H = 384, 216
    thumbs = []
    for r in rx_list:
        rid = r["rx_id"]
        cam = r["cam"]
        mid_t = 0.5 * (r["t_start"] + r["t_end"])
        if cam == "GUEST":
            src = os.path.join(ep_dir, cfg["guest"]["camera_file"])
            ss = mid_t
            crop = cfg["guest"]["crop_expr"]
        else:
            hf = r["host_file"]
            src = os.path.join(ep_dir, hf)
            lag = edl["lags"][hf]
            ss = max(0.0, mid_t - lag)
            crop = cfg["host"]["default_crop_expr"]

        p = os.path.join(out_dir, f"_rx_{rid:03d}.jpg")
        subprocess.run([
            "ffmpeg", "-y", "-ss", f"{ss:.2f}", "-i", src, "-frames:v", "1",
            "-vf", f"{crop},scale={W}:{H}:flags=lanczos", "-q:v", "3", p
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        im = Image.open(p).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 150, 24], fill=(0, 0, 0))
        tag = "H" if cam == "HOST" else "G"
        mm, sec = int(mid_t // 60), int(mid_t % 60)
        d.text((6, 5), f"#{rid:03d} {tag} {mm:02d}:{sec:02d}", fill=(255, 225, 80) if cam == "HOST" else (120, 235, 255))
        thumbs.append(im)
        os.remove(p)

    per_sheet = 25
    n_sheets = math.ceil(len(thumbs) / per_sheet)
    for si in range(n_sheets):
        chunk = thumbs[si * per_sheet:(si + 1) * per_sheet]
        sheet = Image.new("RGB", (W * 5, H * 5), (15, 15, 18))
        for idx, im in enumerate(chunk):
            sheet.paste(im, ((idx % 5) * W, (idx // 5) * H))
        out = os.path.join(out_dir, f"rx_sheet_{si+1}.jpg")
        sheet.save(out, quality=88)
        print(f"  [OK] {out}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--posture", action="store_true")
    ap.add_argument("--cam", default=None)
    ap.add_argument("--crop", default=None)
    ap.add_argument("--reactions", action="store_true")
    ap.add_argument("--edl", default=None)
    args = ap.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    if args.posture:
        assert args.cam, "--cam is required with --posture"
        run_posture_audit(cfg, args.cam, args.crop)
    if args.reactions:
        assert args.edl, "--edl is required with --reactions"
        run_reaction_audit(cfg, args.edl)

if __name__ == "__main__":
    main()
