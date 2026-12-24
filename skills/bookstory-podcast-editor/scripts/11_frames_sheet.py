r"""
11_frames_sheet.py  (moi, tu Tap 2) - trich khung hinh theo moc MASTER cho bat ky may nao, ghep 1 tam
Dung de: tim doan canh 2 nguoi sau buoi quay (broll.windows), tim luc may on dinh sau khi chinh goc (tang qua),
         kiem tra nguoi la lot vao khung.
  python 11_frames_sheet.py --config <cfg> --cam C0002.MP4 --from 3320 --to 3672 --step 8 --name broll_C0002
  python 11_frames_sheet.py --config <cfg> --cam C0002.MP4 --from 3338 --to 3372 --step 1 --name gift_1s --cols 6
Ket qua: _render_tmp\frames\<name>.jpg
"""
import os, json, math, argparse, subprocess
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--cam", required=True)
ap.add_argument("--from", dest="t0", type=float, required=True)
ap.add_argument("--to", dest="t1", type=float, required=True)
ap.add_argument("--step", type=float, default=10.0)
ap.add_argument("--crop", default=None)
ap.add_argument("--name", required=True)
ap.add_argument("--cols", type=int, default=5)
a = ap.parse_args()
cfg = json.load(open(a.config, encoding="utf-8"))
HERE = os.path.join(cfg["episode_dir"], "_render_tmp")
sync = json.load(open(os.path.join(HERE, "sync_report.json"), encoding="utf-8"))

src = os.path.join(cfg["episode_dir"], a.cam)
lag = 0.0 if a.cam == cfg["master_audio_camera"] else sync["cameras"][a.cam]["lag_sec"]
out_dir = os.path.join(HERE, "frames"); os.makedirs(out_dir, exist_ok=True)
W, H = 384, 216
ims = []
t = a.t0
while t <= a.t1 + 1e-6:
    ss = t - lag
    p = os.path.join(out_dir, "_f.jpg")
    vf = (a.crop + "," if a.crop else "") + f"scale={W}:{H}:flags=lanczos"
    r = subprocess.run(["ffmpeg", "-y", "-ss", f"{max(0, ss):.2f}", "-i", src, "-frames:v", "1", "-vf", vf, "-q:v", "3", p],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    im = Image.open(p).convert("RGB") if r.returncode == 0 and os.path.exists(p) else Image.new("RGB", (W, H), (40, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 120, 20], fill=(0, 0, 0))
    d.text((5, 4), f"{int(t // 60):02d}:{t % 60:05.2f}", fill=(255, 230, 80))
    ims.append(im)
    if os.path.exists(p): os.remove(p)
    t += a.step
cols = a.cols
rows = math.ceil(len(ims) / cols)
g = Image.new("RGB", (W * cols, H * rows), (12, 12, 14))
for i, im in enumerate(ims):
    g.paste(im, ((i % cols) * W, (i // cols) * H))
out = os.path.join(out_dir, f"{a.name}.jpg")
g.save(out, quality=88)
print(f"[OK] {len(ims)} khung -> {out}")
