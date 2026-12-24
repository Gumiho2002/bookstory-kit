r"""
13_preview_check.py - ra BAN THU (06 --preview) va lap DANH SACH LOI THEO PHUT, de nguoi chi xem dung cac phut do.

Kiem tra:
  1. Khung hinh quanh MOI diem cat (truoc | sau) -> to tam cut_sheet_XX.jpg (Claude xem bang Read)
     + tu bat: khung den, hinh dung im (freeze) >= 2 s
  2. Diem cat co dung cho khong: do diem doi canh trong ban thu (scdet) so voi bang cat -> lech >= 2 khung = "lech hinh"
  3. Tieng: lech so voi file giong da loc (tuong quan cheo moi ~30 s) -> lech >= 40 ms = "lech tieng"
  4. Am luong tung doan 3 s (chenh > 6 dB so voi trung vi = qua nho/qua to), dinh sat 0 dBFS, LUFS tong
  5. Khoang lang >= 1.2 s
  6. Sai nguoi noi: canh may chinh ma nguoi tren hinh im > 1.5 s lien trong khi nguoi kia noi
     (ngoai J/L-cut va canh nguoi nghe); canh nguoi nghe / canh 2 nguoi ma nguoi tren hinh dang noi ("giong ma")
Luu y: chi la khung hinh lay mau + so do. Loi dien dat, bieu cam, noi dung van can nguoi xem luot.

  python 13_preview_check.py --config <cfg> --preview <_render_tmp\preview\BookStory_TapN_Preview_12-22_540p.mp4>
Ket qua: <preview>\check_<m0>-<m1>\preview_check.txt + cut_sheet_XX.jpg
"""
import os, re, sys, json, wave, glob, argparse, subprocess
import numpy as np
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--preview", required=True)
ap.add_argument("--map", default=None)
A = ap.parse_args()
cfg = json.load(open(A.config, encoding="utf-8"))
TMP = os.path.join(cfg["episode_dir"], "_render_tmp")
FPS, SR = 25, 48000
m = re.search(r"Preview_(\d+)-(\d+)_(\d+)p", os.path.basename(A.preview))
tag = f"{m.group(1)}-{m.group(2)}" if m else "x"
mp = A.map or (os.path.join(os.path.dirname(A.preview), f"preview_map_{tag}_{m.group(3)}p.json") if m else None)
MAP = json.load(open(mp, encoding="utf-8"))
OUT = os.path.join(os.path.dirname(A.preview), f"check_{tag}"); os.makedirs(OUT, exist_ok=True)
T0 = MAP["full_t0"]
segs = MAP["segments"]
fmt = lambda t: f"{int((t + T0) // 60):02d}:{(t + T0) % 60:05.2f}"        # thoi gian tren ban Full
issues = []                                                                  # (preview_t, loai, chi tiet)


def ff(args, **kw):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True, **kw)


pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration,nb_frames",
                                "-of", "json", A.preview], capture_output=True, text=True).stdout)["streams"]
vs = next(s for s in pr if s["codec_type"] == "video"); as_ = next(s for s in pr if s["codec_type"] == "audio")
W, H = int(vs["width"]), int(vs["height"]); vdur, adur = float(vs["duration"]), float(as_["duration"])
exp_dur = sum(s["dur"] for s in segs)
if abs(vdur - exp_dur) > 0.08: issues.append((0, "DO DAI", f"hinh {vdur:.2f}s khac bang cat {exp_dur:.2f}s"))
if abs(vdur - adur) > 0.08: issues.append((0, "DO DAI", f"hinh {vdur:.2f}s vs tieng {adur:.2f}s"))

# ---------- 1. khung quanh diem cat ----------
cuts = [s["preview_s"] for s in segs[1:]]
cam_at = lambda t: next((s["cam"] for s in reversed(segs) if s["preview_s"] <= t + 1e-6), segs[0]["cam"])


def grab(t):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", A.preview, "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    return a.reshape(H, W, 3) if a.size == W * H * 3 else np.zeros((H, W, 3), np.uint8)


tw, th = 320, int(320 * H / W)
PER = 12
for page in range((len(cuts) + PER - 1) // PER):
    sheet = Image.new("RGB", (3 * (2 * tw + 12), 4 * (th + 24)), (20, 20, 24))
    for k, c in enumerate(cuts[page * PER:(page + 1) * PER]):
        a, b = grab(c - 0.12), grab(c + 0.12)
        for fr, side in ((a, "truoc"), (b, "sau")):
            if fr.mean() < 16: issues.append((c, "KHUNG DEN", f"{side} diem cat"))
        x, y = (k % 3) * (2 * tw + 12), (k // 3) * (th + 24)
        sheet.paste(Image.fromarray(a).resize((tw, th)), (x, y + 20)); sheet.paste(Image.fromarray(b).resize((tw, th)), (x + tw, y + 20))
        ImageDraw.Draw(sheet).text((x + 4, y + 4), f"{fmt(c)}  {cam_at(c - 0.1)} -> {cam_at(c + 0.1)}", fill=(255, 220, 90))
    sheet.save(os.path.join(OUT, f"cut_sheet_{page + 1:02d}.jpg"), quality=88)

r = ff(["-i", A.preview, "-vf", "freezedetect=n=0.002:d=2", "-map", "0:v", "-f", "null", "-"])
for st, du in re.findall(r"freeze_start: ([\d.]+).*?freeze_duration: ([\d.]+)", r.stderr, re.S):
    issues.append((float(st), "HINH DUNG", f"{float(du):.1f}s khong chuyen dong"))

# ---------- 2. diem cat dung cho (scdet) ----------
r = ff(["-i", A.preview, "-vf", "scdet=threshold=8,metadata=print:file=-", "-an", "-f", "null", "-"])
det = np.array([float(x) for x in re.findall(r"lavfi\.scd\.time=([\d.]+)", r.stdout + r.stderr)])
for c in cuts:
    if not len(det): break
    d = det[np.argmin(np.abs(det - c))] - c
    if 0.06 <= abs(d) <= 0.5:
        issues.append((c, "LECH HINH", f"diem cat thuc te lech {d * 1000:+.0f} ms ({d * FPS:+.1f} khung) so voi bang cat"))

# ---------- 3-5. tieng ----------
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", A.preview, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
pa = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
smooth = os.path.join(TMP, "full_master_smooth_ai_48k.wav")
if os.path.exists(smooth):
    with wave.open(smooth, "rb") as wm:
        ch = wm.getnchannels()
        def master_at(t, n):
            wm.setpos(max(0, int(t * SR))); a = np.frombuffer(wm.readframes(n), np.int16).astype(np.float32) / 32768.0
            return a.reshape(-1, ch).mean(1)
        acc = 0.0; nxt = 0.0
        for s in segs:
            if s["dur"] >= 4.0 and s["preview_s"] >= nxt:
                tp = s["preview_s"] + 1.0; n = int(2.0 * SR); pad = int(0.25 * SR)
                ref = master_at(s["master_s"] + 1.0 - 0.25, n + 2 * pad); seg = pa[int(tp * SR):int(tp * SR) + n]
                if len(seg) == n and np.std(seg) > 1e-3:
                    cc = np.correlate(ref - ref.mean(), seg - seg.mean(), "valid")
                    lag = (np.argmax(cc) - pad) / SR
                    if abs(lag) >= 0.04: issues.append((tp, "LECH TIENG", f"tieng {'TRE' if lag < 0 else 'SOM'} {abs(lag) * 1000:.0f} ms so voi giong goc (va so voi hinh)"))
                nxt = s["preview_s"] + 30.0
win = int(3 * SR); levels = []
for k in range(0, len(pa) - win, win):
    x = pa[k:k + win]; rms = np.sqrt(np.mean(x ** 2)) + 1e-9
    levels.append((k / SR, 20 * np.log10(rms), np.abs(x).max()))
lv = np.array([l[1] for l in levels]) if levels else np.array([-90.0])
speech = lv[lv > -45]; med = float(np.median(speech)) if len(speech) else -30.0
for t, db, pk in levels:
    if db > -45 and abs(db - med) > 6: issues.append((t, "AM LUONG", f"doan 3 s {db:.1f} dBFS ({db - med:+.1f} dB so voi trung vi)"))
    if pk > 0.989: issues.append((t, "DINH", "sat 0 dBFS (de vo tieng)"))
r = ff(["-i", A.preview, "-vn", "-af", "loudnorm=I=-16:TP=-2:print_format=json", "-f", "null", "-"])
try:
    lj = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1]); lufs = float(lj["input_i"]); ltp = float(lj["input_tp"])
except Exception:
    lufs = ltp = float("nan")
r = ff(["-i", A.preview, "-vn", "-af", "silencedetect=noise=-45dB:d=1.2", "-f", "null", "-"])
for st, du in re.findall(r"silence_start: ([\d.]+)[\s\S]*?silence_duration: ([\d.]+)", r.stderr):
    issues.append((float(st), "KHOANG LANG", f"{float(du):.1f}s"))

# ---------- 6. sai nguoi noi / giong ma ----------
tmp_tm = os.path.join(TMP, "talk_map.npz")
if os.path.exists(tmp_tm):
    tm = np.load(tmp_tm); TH, TG = tm["host"].astype(bool), tm["guest"].astype(bool)
    edl = json.load(open(MAP["edl"], encoding="utf-8")) if os.path.exists(MAP.get("edl", "")) else None
    rx_master = {(r["t_start"]) for r in (edl or {}).get("reactions", [])}
    for s in segs:
        a = int(round(s["master_s"] * FPS)); b = a + int(round(s["dur"] * FPS))
        if s["cam"] not in ("HOST", "GUEST") or b > len(TH): continue
        me, other = (TH, TG) if s["cam"] == "HOST" else (TG, TH)
        is_rx = any(abs(s["master_s"] - x) < 0.05 for x in rx_master)
        if is_rx:
            if me[a:b].mean() > 0.10: issues.append((s["preview_s"], "GIONG MA", f"canh nguoi nghe {s['cam']} nhung nguoi do dang noi"))
            continue
        bad = (~me[a:b]) & other[a:b]; run = best = 0
        for x in bad:
            run = run + 1 if x else 0; best = max(best, run)
        if best > 1.5 * FPS:
            issues.append((s["preview_s"], "SAI NGUOI NOI", f"hien {s['cam']} nhung nguoi kia noi {best / FPS:.1f}s lien"))

# ---------- bao cao ----------
issues.sort()
by_min = {}
for t, k, d in issues:
    by_min.setdefault(int((t + T0) // 60), []).append(f"   {fmt(t)}  [{k}] {d}")
lines = [f"BAN THU: {os.path.basename(A.preview)}  ({fmt(0)} -> {fmt(vdur)} tren ban Full, {W}x{H})",
         f"Diem cat: {len(cuts)} | to tam: {len(glob.glob(os.path.join(OUT, 'cut_sheet_*.jpg')))} (cut_sheet_XX.jpg)",
         f"Am luong ban thu: {lufs:.1f} LUFS (ban cuoi dich -16) | dinh {ltp:.1f} dBTP | trung vi doan noi {med:.1f} dBFS",
         f"Loi tu dong: {len(issues)}", "",
         "CAC PHUT CAN XEM: " + (", ".join(f"{k:02d}'" for k in sorted(by_min)) or "khong co - van nen xem luot 1 lan"), ""]
for k in sorted(by_min):
    lines.append(f"Phut {k:02d}:"); lines += by_min[k]
lines += ["", "Luu y: kiem tra bang khung hinh lay mau + so do. Loi dien dat, bieu cam, noi dung can nguoi xem luot."]
open(os.path.join(OUT, "preview_check.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines)); print(f"[DONE] {OUT}")
