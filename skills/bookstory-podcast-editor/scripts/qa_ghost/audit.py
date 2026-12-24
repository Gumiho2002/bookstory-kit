"""
qa_ghost/audit.py - Buoc 1/3 kiem tra "giong ma" tren ban Full da render (khong sua gi).

Do tren TOAN BO ban Full:
  1. Ai DANG HIEN HINH tung khung (Khach / Host / khac) - anh mau tu dong lay tu may goc + crop/grade trong config
  2. Moc thoi gian GOC trong may Khach cua tung doan (doi chieu am thanh, thu ca tieng may Khach lan may Host)
  3. Do lech may Host so voi may Khach
Ket qua (_render_tmp\\ghostfix): ghost_report.json, ghost_tracks.npz  -> dung cho fix.py / voice.py
Chay:  python audit.py --config "<episode_dir>\\_render_tmp\\episode_config.json" [--full <master.mp4>]
"""
import os, sys, json, subprocess, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

ARGS, C = common.load()
FULL = C["full"]
CAM_G = C["cam_g"]
CAM_H = C["cam_h"]
OUT = C["work"]
FPS = 25
INTRO_END = C["intro_dur"]   # Full starts with the intro
OUTRO_TAIL = 40.0        # ignore the last 40 s (split-screen goodbye + logo card)
ASR = 4000               # analysis sample rate for mapping
HOP = 0.04               # speaker analysis hop (1 video frame)
TW, TH = 48, 27


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ffprobe_json(path, args):
    r = subprocess.run(["ffprobe", "-v", "error"] + args + ["-of", "json", path], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def read_pcm(path, sr, ch_args, ss=None, dur=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", f"{max(0.0, ss):.3f}", "-t", f"{dur:.3f}"]
    cmd += ["-i", path, "-vn"] + ch_args + ["-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).copy()


def bandpass(x, sr, lo, hi):
    out = np.empty_like(x)
    n = 1 << 22
    step = n - 8192
    for i in range(0, len(x), step):  # overlap-free chunked FFT mask (chunks large enough that edges don't matter)
        seg = x[i:i + n]
        X = np.fft.rfft(seg)
        f = np.fft.rfftfreq(len(seg), 1.0 / sr)
        X[(f < lo) | (f > hi)] = 0
        out[i:i + len(seg)] = np.fft.irfft(X, n=len(seg))
    return out


def ncc_search(src, tpl):
    n, m = len(src), len(tpl)
    if n <= m or m == 0:
        return 0, 0.0
    nfft = 1 << int(np.ceil(np.log2(n + m)))
    c = np.fft.irfft(np.fft.rfft(src, nfft) * np.conj(np.fft.rfft(tpl, nfft)), nfft)[: n - m + 1]
    cs = np.concatenate([[0.0], np.cumsum(src.astype(np.float64) ** 2)])
    e = np.sqrt(np.maximum(cs[m:] - cs[:-m], 1e-12))
    ncc = c / (e * (np.linalg.norm(tpl) + 1e-9))
    i = int(np.argmax(ncc))
    return i, float(ncc[i])


def frame_rms_db(x, sr, hop):
    h = int(round(hop * sr))
    n = len(x) // h
    r = np.sqrt(np.mean(x[: n * h].reshape(n, h) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(r)


# ---------------------------------------------------------------- 1. on-screen class per frame
def auto_refs():
    """48x27 reference thumbnails of each camera, built from the camera files with the episode crop + grade."""
    def one(cam, crop, grd, times):
        acc = []
        for t in times:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", cam, "-frames:v", "1", "-vf",
                                  f"{crop},scale=1920:1080:flags=lanczos,setsar=1,{grd},scale={TW}:{TH}:flags=area",
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
            if len(raw) == TW * TH * 3:
                acc.append(np.frombuffer(raw, np.uint8).reshape(TH, TW, 3).astype(np.float32))
        return np.mean(acc, axis=0)
    dur = lambda p: float(ffprobe_json(p, ["-show_entries", "format=duration"])["format"]["duration"])
    dg, dh = dur(CAM_G), dur(CAM_H[0])
    g = one(CAM_G, C["crop_g"], C["grade_g"], [dg * q for q in (0.2, 0.4, 0.6, 0.8)])
    h = one(CAM_H[0], C["crop_h"], C["grade_h"], [dh * q for q in (0.2, 0.4, 0.6, 0.8)])
    return g, h


def onscreen_classes():
    log("1/5 Doc hinh ban Full (thumbnail 48x27, 25 fps)...")
    raw = b""
    for hw in (["-hwaccel", "cuda"], []):          # GPU decode if available, else CPU
        p = subprocess.Popen(["ffmpeg", "-v", "error"] + hw + ["-i", FULL, "-an", "-vf", f"scale={TW}:{TH}:flags=area",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        raw = p.stdout.read()
        if p.wait() == 0 and len(raw) > 0:
            break
        log("   (giai ma GPU khong duoc, chuyen sang CPU)")
    th = np.frombuffer(raw, np.uint8).reshape(-1, TH, TW, 3)
    n = len(th)
    g, h = auto_refs()
    dg = np.empty(n, np.float32)
    dh = np.empty(n, np.float32)
    diff = np.zeros(n, np.float32)
    for i in range(0, n, 5000):
        b = th[i:i + 5000].astype(np.float32)
        dg[i:i + len(b)] = np.sqrt(((b - g) ** 2).mean(axis=(1, 2, 3)))
        dh[i:i + len(b)] = np.sqrt(((b - h) ** 2).mean(axis=(1, 2, 3)))
    d = np.abs(th[1:].astype(np.int16) - th[:-1].astype(np.int16)).mean(axis=(1, 2, 3))
    diff[1:] = d
    # 1 guest, 2 host, 0 other (split-screen, cards): clearly closer to one camera than the other
    cls = np.where(dg < 0.75 * dh, 1, np.where(dh < 0.75 * dg, 2, 0)).astype(np.int8)
    log(f"   {n} khung ({n / FPS / 60:.1f} phut)")
    return th, cls, diff, dg, dh


def shot_runs(cls, diff):
    """Shots = cuts (big frame diff) or class change."""
    n = len(cls)
    cut = np.zeros(n, bool)
    cut[0] = True
    thr = max(12.0, float(np.percentile(diff, 99.0)))
    cut[1:] = (diff[1:] > thr) | (cls[1:] != cls[:-1])
    starts = np.flatnonzero(cut)
    ends = np.append(starts[1:], n)
    runs = []
    for s, e in zip(starts, ends):
        c = np.bincount(cls[s:e] + 0, minlength=3).argmax()
        runs.append([int(s), int(e), int(c)])
    # merge consecutive runs of the same class that are separated only by a tiny flicker
    merged = []
    for r in runs:
        if merged and merged[-1][2] == r[2] and (r[1] - r[0] <= 2 or merged[-1][1] - merged[-1][0] <= 2):
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return merged


# ---------------------------------------------------------------- 2. audio mapping Full -> C0001
def per_frame_offset(win_off, n_frames):
    """Offset (src - full) for each Full frame; pieces are constant, change points at window boundaries."""
    t_win = np.arange(len(win_off)) * 0.4 + 0.8   # window centre
    valid = np.isfinite(win_off)
    tv, ov = t_win[valid], win_off[valid]
    # robust: median-filter offsets of 3 neighbours to drop single outliers
    if len(ov) >= 3:
        ov_f = ov.copy()
        for i in range(1, len(ov) - 1):
            ov_f[i] = np.median(ov[i - 1:i + 2])
        ov = ov_f
    tf = np.arange(n_frames) / FPS
    idx = np.clip(np.searchsorted(tv, tf), 1, len(tv) - 1)
    left_closer = (tf - tv[idx - 1]) <= (tv[idx] - tf)
    off = np.where(left_closer, ov[idx - 1], ov[idx])
    gap = np.minimum(np.abs(tf - tv[idx - 1]), np.abs(tv[idx] - tf))
    off[tf < INTRO_END] = np.nan
    return off, gap


# ---------------------------------------------------------------- 3. speaker activity
CAM_SYNC = []


def host_in_guest_time(n):
    """Host-camera audio placed on the guest-camera timeline (uses CAM_SYNC offsets)."""
    h = np.zeros(n, np.float32)
    for c in CAM_SYNC:
        o = float(np.median([p["src_t"] - p["cam_t"] for p in c["points"]]))
        a = bandpass(read_pcm(c["path"], ASR, ["-ac", "1"]), ASR, 300, 1800)
        i0 = int(round(o * ASR))
        s0, s1 = max(0, i0), min(n, i0 + len(a))
        if s1 > s0:
            h[s0:s1] = np.where(h[s0:s1] == 0, a[s0 - i0:s1 - i0], h[s0:s1])
    return h


def map_two(full_a, srcs, thr=0.45):
    """Full -> guest-camera time. Each 1.6 s window is tried against every source (guest mic, host mic)."""
    log("3/5 Doi chieu am thanh Full -> may goc ...")
    Wn = int(1.6 * ASR)
    hopw = int(0.4 * ASR)
    n_win = (len(full_a) - Wn) // hopw
    full_db = frame_rms_db(full_a, ASR, 0.4)
    floor = min(np.percentile(full_db, 5) + 4, np.median(full_db) - 12)   # only true silence is skipped
    off, cool = None, 0
    res = np.full(n_win, np.nan)
    q = np.zeros(n_win)
    for k in range(n_win):
        if k * 0.4 < INTRO_END - 0.2 or full_db[min(k, len(full_db) - 1)] < floor + 6:
            continue
        a0 = k * hopw
        tpl = full_a[a0:a0 + Wn]
        best = None
        if off is not None:
            s0 = a0 + int(round(off * ASR)) - int(0.12 * ASR)
            for src in srcs:
                if s0 >= 0 and s0 + Wn + int(0.24 * ASR) <= len(src):
                    i, v = ncc_search(src[s0:s0 + Wn + int(0.24 * ASR)], tpl)
                    if v > thr + 0.1 and (best is None or v > best[1]):
                        best = ((s0 + i - a0) / ASR, v)
        if best is None and cool > 0:
            cool -= 1
            continue
        if best is None:
            for src in srcs:
                lo = 0 if off is None else max(0, a0 + int(round((off - 60) * ASR)))
                hi = len(src) if off is None else min(len(src), a0 + int(round((off + 900) * ASR)) + Wn)
                i, v = ncc_search(src[lo:hi], tpl)
                if v > thr and (best is None or v > best[1]):
                    best = ((lo + i - a0) / ASR, v)
        if best is not None:
            off = best[0]
            res[k], q[k] = best
        elif off is not None:
            cool = 4
    v = np.isfinite(res)
    log(f"   khop {v.sum()}/{n_win} cua so (do khop trung vi {np.median(q[v]) if v.any() else 0:.2f})")
    if v.sum() < 0.5 * n_win:
        log("   [CANH BAO] khop duoi 50% - kiem tra lai nguon am thanh truoc khi sua!")
    return res, q


def main():
    t_start = time.time()
    full_dur = float(ffprobe_json(FULL, ["-show_entries", "format=duration"])["format"]["duration"])
    log(f"Full: {FULL} ({full_dur / 60:.1f} phut)")

    th, cls, diff, dg, dh = onscreen_classes()
    n_frames = len(cls)
    runs = shot_runs(cls, diff)
    share = np.bincount(cls, minlength=3) / n_frames
    log(f"   khung: Khach {share[1]*100:.0f}% | Host {share[2]*100:.0f}% | khac {share[0]*100:.0f}%")

    log("2/5 Doc am thanh ban Full va may Khach (doc ca file may goc - lau nhat)...")
    full_a = read_pcm(FULL, ASR, ["-ac", "1"])
    src_mix = bandpass(read_pcm(CAM_G, ASR, ["-ac", "1"]), ASR, 300, 1800)
    full_bp = bandpass(full_a, ASR, 300, 1800)

    log("3/5 Do lech may Host so voi may Khach ...")
    for cam in CAM_H:
        if not os.path.exists(cam):
            continue
        dur = float(ffprobe_json(cam, ["-show_entries", "format=duration"])["format"]["duration"])
        pts = [dur * 0.2, dur * 0.5, dur * 0.85] if dur > 300 else [dur * 0.5]
        offs = []
        for tc in pts:
            seg = bandpass(read_pcm(cam, ASR, ["-ac", "1"], ss=tc - 10, dur=20), ASR, 300, 1800)
            i, v = ncc_search(src_mix, seg)
            offs.append({"cam_t": round(tc - 10, 3), "src_t": round(i / ASR, 4), "ncc": round(v, 3)})
        good = [p for p in offs if p["ncc"] > 0.3] or offs
        CAM_SYNC.append({"file": os.path.basename(cam), "path": cam, "duration": dur, "points": good})
        log(f"   {os.path.basename(cam)}: " + ", ".join(f"cam {p['cam_t']:.0f}s = Khach {p['src_t']:.2f}s (ncc {p['ncc']})" for p in offs))

    log("4/5 Doi chieu tung doan ...")
    host_virtual = host_in_guest_time(len(src_mix))
    win_off, win_q = map_two(full_bp, [src_mix, host_virtual])
    off, gap = per_frame_offset(win_off, n_frames)

    np.savez_compressed(os.path.join(OUT, "ghost_tracks.npz"), cls=cls, diff=diff, off=off, gap=gap,
                        win_off=win_off, win_q=win_q)
    json.dump({"full": FULL, "n_frames": n_frames, "intro_dur": INTRO_END,
               "cam_sync": [{k: v for k, v in c.items() if k != "path"} for c in CAM_SYNC], "runs": runs},
              open(os.path.join(OUT, "ghost_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"[XONG] {len(runs)} canh -> {OUT}  ({(time.time() - t_start) / 60:.1f} phut). Tiep theo: python fix.py --config ... --plan")


if __name__ == "__main__":
    main()
