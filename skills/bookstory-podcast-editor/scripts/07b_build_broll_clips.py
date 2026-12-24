r"""
07b_build_broll_clips.py  (moi, tu Tap 2) - chay SAU 07_build_edl.py
  1. Cat cac doan canh 2 nguoi (goc may 3, CHI HINH) theo edl_clean.json["broll"]["clips"] -> rx_bank\brX_NN.mp4
  2. Tam duyet (3 khung/doan)  -> rx_audit\broll_sheet.jpg
     Loai doan co: nguoi KHONG noi lai dang cuoi/ha mieng (trong nhu dang noi), uong nuoc, cam giay, nguoi la lot vao,
     goc may khac han cac doan khac. Ghi ten doan bi loai vao edit_plan.json -> broll.reject roi chay lai 07.
  3. Thu khung chia doi man hinh (+ duong mat 36%) va khung rong -> rx_audit\split_wide_test.jpg

  python 07b_build_broll_clips.py --config <cfg>
"""
import os, json, subprocess, argparse
from PIL import Image, ImageDraw

_ap = argparse.ArgumentParser(); _ap.add_argument("--config", required=True); _A = _ap.parse_args()
cfg = json.load(open(_A.config, encoding="utf-8"))
HERE = os.path.join(cfg["episode_dir"], "_render_tmp")
edl = json.load(open(os.path.join(HERE, "edl_clean.json"), encoding="utf-8"))
EP = cfg["episode_dir"]
FEMALE = ("curves=m='0/0 0.12/0.048 0.35/0.368 0.65/0.695 0.88/0.920 1/1',"
          "eq=saturation=1.07:contrast=1.00:brightness=0.012:gamma=1.025,"
          "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.015:gm=-0.006:bm=-0.003:rh=0.008:gh=-0.003:bh=0.002")
MALE = ("curves=m='0/0 0.12/0.048 0.36/0.355 0.68/0.70 0.90/0.925 1/1',"
        "eq=saturation=1.05:contrast=1.01:brightness=0.005:gamma=1.01,"
        "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.008:gm=-0.003:bm=-0.002:rh=0.004:bh=0.002")
grade = lambda g: FEMALE if g == "female" else MALE if g == "male" else g
G_GRADE, H_GRADE = grade(cfg["guest"]["grade"]), grade(cfg["host"]["grade"])
VENC = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "20", "-maxrate", "12M", "-bufsize", "24M",
        "-g", "50", "-bf", "2", "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p", "-r", "25",
        "-video_track_timescale", "12800",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-an"]
run = lambda c: subprocess.run(c, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
bank = os.path.join(HERE, "rx_bank"); aud = os.path.join(HERE, "rx_audit")
os.makedirs(bank, exist_ok=True); os.makedirs(aud, exist_ok=True)
g_src = os.path.join(EP, cfg["guest"]["camera_file"])

# 1 + 2. B-roll bank
br = edl["broll"]; W, H = 384, 216
sheet = Image.new("RGB", (W * 3, H * len(br["clips"])), (12, 12, 14))
for i, c in enumerate(br["clips"]):
    out = os.path.join(bank, c["file"])
    run(["ffmpeg", "-y", "-ss", f"{c['t']:.2f}", "-t", f"{c.get('dur', br.get('dur', 3.4)) + 0.2:.2f}", "-i", g_src,
         "-vf", f"fps=25,{br['crop']},scale=1920:1080:flags=lanczos,setsar=1,{G_GRADE},format=yuv420p", *VENC, out])
    cd = c.get("dur", br.get("dur", 3.4))
    for j, ts in enumerate([0.1, cd / 2, cd - 0.15]):
        p = os.path.join(aud, "_b.jpg")
        run(["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", out, "-frames:v", "1", "-vf", f"scale={W}:{H}", p])
        im = Image.open(p).convert("RGB"); d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 190, 20], fill=(0, 0, 0)); d.text((5, 4), f"{c['file']} @{c['t']:.0f}s +{ts:.1f}", fill=(255, 230, 80))
        sheet.paste(im, (j * W, i * H))
    print(f"[OK] {c['file']}")
sheet.save(os.path.join(aud, "broll_sheet.jpg"), quality=88)

# 3. split + wide test
sp_t = [s[0] + 1.0 for p in edl["pieces"] for s in p["shots"] if s[2] == "SPLIT"]
wide_t = [s[0] + (s[1] - s[0]) * k for p in edl["pieces"] for s in p["shots"] if s[2] == "GUEST" and not s[4]
          and any(s[0] >= r.get("min_t", 0) for r in cfg["guest"].get("crop_rules", [])) for k in (0.2, 0.5, 0.8)][:3]
rows = []
for t in sp_t:
    hf = next(p["host_file"] for p in edl["pieces"] if p["start"] <= t < p["end"])
    lag = edl["lags"][hf]
    hsc = cfg["host"]["default_split_crop_expr"]
    for r in cfg["host"].get("split_crop_rules", []):
        if r.get("camera_file") == hf and t >= r.get("min_t", 0): hsc = r["crop"]
    fc = (f"[0:v]{cfg['guest']['split_crop_expr']},scale=960:1080:flags=lanczos,setsar=1,{G_GRADE}[l];"
          f"[1:v]{hsc},scale=960:1080:flags=lanczos,setsar=1,{H_GRADE}[r];"
          f"[l][r]hstack=inputs=2,scale=960:540[o]")
    p = os.path.join(aud, f"_s.jpg")
    run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", g_src, "-ss", f"{t - lag:.2f}", "-i", os.path.join(EP, hf),
         "-filter_complex", fc, "-map", "[o]", "-frames:v", "1", p])
    rows.append((f"SPLIT @{t:.0f}s", Image.open(p).convert("RGB")))
for t in wide_t:
    p = os.path.join(aud, f"_w.jpg")
    run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", g_src, "-frames:v", "1",
         "-vf", f"{br['crop']},scale=960:540,setsar=1,{G_GRADE}", p])
    rows.append((f"WIDE @{t:.0f}s", Image.open(p).convert("RGB")))
g = Image.new("RGB", (960 * 2, 540 * ((len(rows) + 1) // 2)), (12, 12, 14))
for i, (lab, im) in enumerate(rows):
    d = ImageDraw.Draw(im)
    for yy, cl in [(0.12, (80, 255, 80)), (0.36, (255, 220, 60))]:
        d.line([(0, int(540 * yy)), (960, int(540 * yy))], fill=cl, width=1)
    d.rectangle([0, 0, 160, 22], fill=(0, 0, 0)); d.text((6, 5), lab, fill=(255, 230, 80))
    g.paste(im, ((i % 2) * 960, (i // 2) * 540))
g.save(os.path.join(aud, "split_wide_test.jpg"), quality=88)
for f in ("_b.jpg", "_s.jpg", "_w.jpg"):
    fp = os.path.join(aud, f)
    if os.path.exists(fp): os.remove(fp)
print("[DONE] rx_bank + rx_audit\\broll_sheet.jpg + split_wide_test.jpg")
