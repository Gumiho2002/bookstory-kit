r"""
10_scan_camera_shake.py  (moi, tu Tap 2: chan may Khach khong vung -> "rung ban bat")
Do rung may suot buoi quay
Giai ma 10 khung/giay o do phan giai thap, do do dich chuyen toan khung giua 2 khung lien tiep
(phase correlation), ghi ra _render_tmp\shake_<may>.json. Chay song song 4 luong (~15-30 phut cho file 4K 60 phut).
07_build_edl.py doc file nay (edit_plan.json -> "shake") va thay cac doan rung.
Tap 2: 5 cu va manh ~2 s (dich 100-190 px o 4K) o 11:59, 12:54, 22:48, 41:53, 46:07.

  python 10_scan_camera_shake.py --config <cfg> [--cam C0002.MP4] [--from 15 --to 3420]
"""
import os, json, subprocess, threading, time, argparse
import numpy as np

_ap = argparse.ArgumentParser(); _ap.add_argument("--config", required=True); _ap.add_argument("--cam", default=None)
_ap.add_argument("--from", dest="t0", type=float, default=0.0); _ap.add_argument("--to", dest="t1", type=float, default=None)
_A = _ap.parse_args()
cfg = json.load(open(_A.config, encoding="utf-8"))
HERE = os.path.join(cfg["episode_dir"], "_render_tmp")
CAM = _A.cam or cfg["guest"]["camera_file"]
SRC = os.path.join(cfg["episode_dir"], CAM)
_dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", SRC],
                            capture_output=True, text=True).stdout)
T0, T1, NW = _A.t0, (_A.t1 or _dur), 4
W, H, FPS = 384, 216, 10
win = np.outer(np.hanning(H), np.hanning(W)).astype(np.float32)
results = {}

def shift(a, b):
    A = np.fft.rfft2(a * win); B = np.fft.rfft2(b * win)
    R = A * np.conj(B); R /= np.abs(R) + 1e-6
    r = np.fft.irfft2(R, s=a.shape)
    i = np.unravel_index(np.argmax(r), r.shape)
    dy = i[0] if i[0] < H // 2 else i[0] - H
    dx = i[1] if i[1] < W // 2 else i[1] - W
    # sub-pixel parabolic
    def sub(m, p, n):
        d = (m - 2 * p + n); return 0.0 if abs(d) < 1e-9 else 0.5 * (m - n) / d
    y0, x0 = i
    sy = sub(r[(y0 - 1) % H, x0], r[y0, x0], r[(y0 + 1) % H, x0]); sx = sub(r[y0, (x0 - 1) % W], r[y0, x0], r[y0, (x0 + 1) % W])
    return dx + sx, dy + sy, float(r[i])

def work(k, a, b):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", SRC,
           "-vf", f"fps={FPS},scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    out = []; prev = None; n = 0
    while True:
        buf = p.stdout.read(W * H)
        if len(buf) < W * H: break
        f = np.frombuffer(buf, np.uint8).astype(np.float32)
        f = f.reshape(H, W); f = f - f.mean()
        if prev is not None:
            dx, dy, pk = shift(f, prev)
            out.append((round(a + n / FPS, 2), round(dx, 3), round(dy, 3), round(pk, 4)))
        prev = f; n += 1
    p.wait(); results[k] = out
    print(f"  [luong {k}] xong {a/60:.1f}-{b/60:.1f} phut ({len(out)} cap khung)")

t = time.time()
edges = np.linspace(T0, T1, NW + 1)
ths = [threading.Thread(target=work, args=(k, edges[k], edges[k + 1])) for k in range(NW)]
[x.start() for x in ths]; [x.join() for x in ths]
allr = [r for k in range(NW) for r in results.get(k, [])]
OUTF = f"shake_{os.path.splitext(CAM)[0]}.json"
json.dump(allr, open(os.path.join(HERE, OUTF), "w"))
print(f"[DONE] {OUTF} ({len(allr)} diem) trong {(time.time() - t) / 60:.1f} phut")
