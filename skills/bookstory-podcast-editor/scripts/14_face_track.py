"""14_face_track.py - vi tri mat tung nguoi theo thoi gian (2 khung/giay) de can khung CHIA DOI va tranh de chu len nguoi.
Dung YuNet (OpenCV FaceDetectorYN, resources/models). Ket qua: _render_tmp/face_track.npz
  guest/host: [t_master, cx, cy, w, h, score, yaw, pitch] (toa do anh 4K goc cua camera; host tu C0002/C0003 theo lag sync_report).
  yaw = (mui - giua 2 mat)/khoang cach 2 mat (am = nhin sang trai anh), pitch = vi tri mui giua mat-mieng (lon = cui).
python 14_face_track.py --config <cfg> --ranges 20-1120 1220-1240 1835-1865
"""
import os, sys, json, argparse, subprocess
import numpy as np, cv2
ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True); ap.add_argument("--ranges", nargs="+", required=True)
ap.add_argument("--fps", type=float, default=2.0)
A = ap.parse_args()
CFG = json.load(open(A.config, encoding="utf-8")); EP = CFG["episode_dir"]; TMP = os.path.join(EP, "_render_tmp")
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(os.path.dirname(HERE), "resources", "models", "face_detection_yunet_2023mar.onnx")
sync = json.load(open(os.path.join(TMP, "sync_report.json"), encoding="utf-8"))["cameras"]
SW, SH = 640, 360
det = cv2.FaceDetectorYN.create(MODEL, "", (SW, SH), 0.6)
def src_dur(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], capture_output=True, text=True).stdout)
def track(cam_file, lag, a, b, W4, H4):
    """khung [a,b] giay master -> giay camera = master - lag"""
    s = max(0.0, a - lag); e = b - lag
    if e <= 0: return []
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{s:.3f}", "-to", f"{e:.3f}", "-i", os.path.join(EP, cam_file),
                          "-vf", f"fps={A.fps},scale={SW}:{SH}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    out = []; i = 0; sz = SW * SH * 3; kx, ky = W4 / SW, H4 / SH
    while True:
        raw = p.stdout.read(sz)
        if len(raw) < sz: break
        im = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
        _, faces = det.detect(im)
        t = s + lag + i / A.fps
        if faces is not None and len(faces):
            f = max(faces, key=lambda r: r[2] * r[3])
            x, y, w, h = f[:4]
            le, re, no, ml, mr = f[4:6], f[6:8], f[8:10], f[10:12], f[12:14]
            ec = (le + re) / 2; mc = (ml + mr) / 2
            yaw = (no[0] - ec[0]) / (np.linalg.norm(re - le) + 1e-6)          # am = quay sang trai anh
            pitch = (no[1] - ec[1]) / (np.linalg.norm(mc - ec) + 1e-6)        # lon = cui xuong
            out.append([t, (x + w / 2) * kx, (y + h / 2) * ky, w * kx, h * ky, f[14], yaw, pitch])
        else:
            out.append([t, np.nan, np.nan, np.nan, np.nan, 0.0, np.nan, np.nan])
        i += 1
    p.wait(); return out
rng = [tuple(map(float, r.split("-"))) for r in A.ranges]
G, Hh = [], []
gcam = CFG["guest"]["camera_file"]
for a, b in rng:
    G += track(gcam, 0.0, a, b, 3840, 2160)
    for cf, info in sync.items():
        lag = info["lag_sec"]; c0, c1 = info["covers_master"]
        aa, bb = max(a, c0), min(b, c1)
        if bb > aa: Hh += track(cf, lag, aa, bb, 3840, 2160)
    print(f"[OK] {a:.0f}-{b:.0f}s", flush=True)
np.savez(os.path.join(TMP, "face_track.npz"), guest=np.array(G, np.float32), host=np.array(Hh, np.float32))
print("[XONG] face_track.npz", len(G), len(Hh))
