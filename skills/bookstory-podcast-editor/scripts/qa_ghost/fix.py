"""
qa_ghost/fix.py - Buoc 2 & 4 kiem tra "giong ma": so tung canh ngan voi may goc, va sua bang HINH DONG BO.

  --plan  : moi canh ngan (<= 5s) cua Khach/Host duoc so voi may goc O DUNG GIAY DO (so chuyen dong),
            do crop + kiem tra mau (grade trong config) + do troi hinh/tieng tren canh chinh.
            Ket qua: ghost_plan.json, ghost_plan.txt, plan_sheet_XX.jpg (anh TRUOC/SAU)
  --apply : thay cac canh da duoc voice.py danh dau, chi render lai dung cac GOP chua canh do
            (cat ban Full bang segment muxer -> frame-exact), giu nguyen 100% am thanh.
            Ket qua: <ten ban Full>_fixed.mp4 (ban Full goc giu nguyen)
Chay:  python fix.py --config "<cfg>" --plan      ->  python voice.py --config "<cfg>"  ->  python fix.py --config "<cfg>" --apply
"""
import os, sys, json, subprocess, time, shutil
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

ARGS, C = common.load([(("--plan",), {"action": "store_true"}), (("--apply",), {"action": "store_true"})])
EP_DIR = C["ep"]
FULL = C["full"]
OUT_MP4 = os.path.splitext(FULL)[0] + "_fixed.mp4"
CAM_G = C["cam_g"]
WORK = C["work"]
EP_NUM = C["n"]

FPS = 25
W, H = 1920, 1080
INTRO_END_F = int(round(C["intro_dur"] * FPS))
OUTRO_TAIL_F = 40 * FPS
MAX_RUN_F = 125            # runs up to 5.0 s are checked
MIN_RUN_F = 8
GRADE = {1: C["grade_g"], 2: C["grade_h"]}
VENC = [*(["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"] if os.environ.get("BOOKSTORY_NO_NVENC") else ["-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "19"]),
        "-maxrate", "12M", "-bufsize", "24M", "-g", "50", "-bf", "2",
        "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
        "-r", "25", "-video_track_timescale", "12800",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-an"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def hms(f):
    t = f / FPS
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def pjson(path, args):
    return json.loads(subprocess.run(["ffprobe", "-v", "error"] + args + ["-of", "json", path],
                                     capture_output=True, text=True, check=True).stdout)


def read_frames(cmd, w, h, ch=3):
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (w * h * ch)
    shape = (n, h, w, ch) if ch > 1 else (n, h, w)
    return np.frombuffer(raw[: n * w * h * ch], np.uint8).reshape(shape)


# ------------------------------------------------------------------ load audit
REP = json.load(open(os.path.join(WORK, "ghost_report.json"), encoding="utf-8"))
TR = np.load(os.path.join(WORK, "ghost_tracks.npz"))
CLS = TR["cls"]
OFF = TR["off"]
N_FRAMES = len(CLS)
RUNS = REP["runs"]


HOSTS = []      # [(path, offset_to_guest_time, duration)] in camera order
for c in REP["cam_sync"]:
    o = float(np.median([p["src_t"] - p["cam_t"] for p in c["points"]]))
    HOSTS.append((os.path.join(EP_DIR, c["file"]), o, c["duration"]))
VW, VH = 3840, 2160
try:
    s0 = pjson(CAM_G, ["-select_streams", "v:0", "-show_entries", "stream=width,height"])["streams"][0]
    VW, VH = s0["width"], s0["height"]
except Exception:
    pass


LAG_MODEL = {}
try:
    LAG_MODEL = json.load(open(os.path.join(WORK, "ghost_plan.json"), encoding="utf-8")).get("lag_model", {})
except Exception:
    pass


def lag_frames(person, f):
    """Picture drift of the Full vs camera (frames), linear in time, fitted on main shots."""
    a, b = LAG_MODEL.get("G" if person == 1 else "H", [0.0, 0.0])
    return a + b * f / FPS


def cam_for(person, src_t):
    """-> (file, cam_time, cam_key) for the person's camera at guest-camera time src_t."""
    if person == 1:
        return CAM_G, src_t, "G"
    for k, (path, o, dur) in enumerate(HOSTS):
        ct = src_t - o
        if ct < dur - 0.6 or k == len(HOSTS) - 1:
            return path, ct, f"H{k + 1}"


def grab_cam(cam, t, n, vf, w, h, fmt="rgb24"):
    ch = 3 if fmt == "rgb24" else 1
    return read_frames(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", cam, "-frames:v", str(n),
                        "-vf", f"fps={FPS},{vf}", "-f", "rawvideo", "-pix_fmt", fmt, "-"], w, h, ch)


def grab_full(f0, n, w, h, fmt="rgb24"):
    ch = 3 if fmt == "rgb24" else 1
    return read_frames(["ffmpeg", "-v", "error", "-ss", f"{f0 / FPS:.3f}", "-i", FULL, "-frames:v", str(n),
                        "-vf", f"scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", fmt, "-"], w, h, ch)


# ------------------------------------------------------------------ calibration (crop + colour) per reference shot
CAL_CACHE = {}


def find_crop(full_g, cam_g):
    """full_g: 960x540 gray of Full; cam_g: VWxVH gray. Returns (x, y, cw) in camera pixels, score."""
    k8 = VW / 480.0
    src8 = cv2.resize(cam_g, (480, int(round(VH / k8))), interpolation=cv2.INTER_AREA)
    best = (-1, 0, 0, 0)
    for cw in range(int(VW * 0.46), int(VW * 0.80), 16):
        tw, th = int(round(cw / k8)), int(round(cw * 9 / 16 / k8))
        if tw >= src8.shape[1] or th >= src8.shape[0]:
            continue
        tmpl = cv2.resize(full_g, (tw, th), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(src8, tmpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, ml = cv2.minMaxLoc(res)
        if mv > best[0]:
            best = (mv, cw, ml[0] * k8, ml[1] * k8)
    # refine at 1/4 scale
    k4 = VW / 960.0
    src4 = cv2.resize(cam_g, (960, int(round(VH / k4))), interpolation=cv2.INTER_AREA)
    sc, cw0, x0, y0 = best
    for cw in range(cw0 - 24, cw0 + 25, 4):
        tw, th = int(round(cw / k4)), int(round(cw * 9 / 16 / k4))
        xa, ya = max(0, int(x0 / k4) - 10), max(0, int(y0 / k4) - 10)
        xb, yb = min(src4.shape[1], xa + tw + 20), min(src4.shape[0], ya + th + 20)
        if xb - xa <= tw or yb - ya <= th:
            continue
        tmpl = cv2.resize(full_g, (tw, th), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(src4[ya:yb, xa:xb], tmpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, ml = cv2.minMaxLoc(res)
        if mv > best[0]:
            best = (mv, cw, (xa + ml[0]) * k4, (ya + ml[1]) * k4)
    sc, cw, x, y = best
    cw = int(round(cw / 2)) * 2
    chh = int(round(cw * 9 / 16 / 2)) * 2
    x = int(np.clip(round(x / 2) * 2, 0, VW - cw))
    y = int(np.clip(round(y / 2) * 2, 0, VH - chh))
    return (x, y, cw, chh), float(sc)


def calibrate(person, near_f):
    """Nearest long single-person shot of the same person (assumed in sync): measure crop, check colour + timing."""
    body = [r for r in RUNS if r[2] == person and r[1] - r[0] >= 100 and r[0] > INTRO_END_F
            and r[1] < N_FRAMES - OUTRO_TAIL_F]
    body.sort(key=lambda r: abs((r[0] + r[1]) / 2 - near_f))
    for r in body[:4]:
        key = (person, r[0])
        if key in CAL_CACHE:
            return CAL_CACHE[key]
        fm = (r[0] + r[1]) // 2
        if not np.isfinite(OFF[fm]):
            continue
        src_t = fm / FPS + float(OFF[fm])
        cam, ct, ck = cam_for(person, src_t)
        full_rgb = grab_full(fm, 1, 960, 540)[0]
        cam_rgb = grab_cam(cam, ct, 1, f"scale={VW}:{VH},{GRADE[person]},format=rgb24", VW, VH)
        if len(cam_rgb) == 0:
            continue
        crop, sc = find_crop(cv2.cvtColor(full_rgb, cv2.COLOR_RGB2GRAY), cv2.cvtColor(cam_rgb[0], cv2.COLOR_RGB2GRAY))
        if sc < 0.6:
            continue
        cal = {"crop": crop, "score": round(sc, 3), "ref_f": r[0], "cam": ck, "person": person}
        src_c = grab_cam(cam, ct, 1, cam_vf(cal, 960, 540), 960, 540)[0]
        mask = np.ones((540, 960), bool)
        mask[:80, 660:] = False
        cal["mae"] = round(float(np.abs(src_c.astype(np.float32) - full_rgb.astype(np.float32))[mask].mean()), 2)
        # timing check on the reference shot itself (must be lag 0 if the audio map is exact)
        s0 = max(r[0], fm - 50)
        chk = sync_check(s0, min(r[1], s0 + 100), person, cal)
        cal["ref_lag"] = None if chk is None else chk["lag"]
        cal["ref_peak"] = None if chk is None else chk["peak"]
        CAL_CACHE[key] = cal
        return cal
    return None


def cam_vf(cal, w, h):
    x, y, cw, chh = cal["crop"]
    return f"crop={cw}:{chh}:{x}:{y},scale={w}:{h}:flags=lanczos,setsar=1,{GRADE[cal['person']]},format=rgb24"


# ------------------------------------------------------------------ sync check
def motion(a):
    """Temporal difference images (static background cancels out), z-normalised per frame."""
    a = a.astype(np.float32)
    a = np.stack([cv2.GaussianBlur(f, (3, 3), 0) for f in a])
    d = (a[1:] - a[:-1]).reshape(len(a) - 1, -1)
    d -= d.mean(1, keepdims=True)
    return d / (d.std(1, keepdims=True) + 1e-3), d.std(1)


def sync_check(s, e, person, cal):
    offs = OFF[s:e]
    if e - s < 6 or not np.isfinite(offs).all():
        return None
    src_t = np.arange(s, e) / FPS + offs
    t_lo = float(src_t.min()) - 1.2
    n_src = int(round((src_t.max() - src_t.min() + 2.4) * FPS)) + 2
    cam, ct0, _ = cam_for(person, t_lo)
    if ct0 < 0:
        return None
    x, y, cw, chh = cal["crop"]
    cam_th = grab_cam(cam, ct0, n_src, f"crop={cw}:{chh}:{x}:{y},scale=128:72:flags=area", 128, 72, "gray")
    full_th = grab_full(s, e - s, 128, 72, "gray")
    if len(cam_th) < 10 or len(full_th) < e - s:
        return None
    A, act_a = motion(full_th)
    B, _ = motion(cam_th)
    base = np.round((src_t[:-1] - t_lo) * FPS + lag_frames(person, s)).astype(int)
    use = act_a > np.percentile(act_a, 25)          # frames that actually move
    curve = []
    for L in range(-25, 26):
        ii = base + L
        ok = (ii >= 0) & (ii < len(B)) & use
        if ok.sum() < 0.4 * len(ii):
            curve.append(-1.0)
            continue
        curve.append(float((A[ok] * B[ii[ok]]).mean(1).mean()))
    curve = np.array(curve)
    k = int(np.argmax(curve))
    lag = k - 25
    peak = float(curve[k])
    valid = curve[curve > -1]
    second = float(np.sort(valid)[-4]) if len(valid) > 4 else 0.0   # best value away from the peak neighbourhood
    at0 = float(curve[25])
    sync = abs(lag) <= 1 and peak >= 0.35 and peak - second >= 0.10
    return {"sync": bool(sync), "lag": lag, "peak": round(peak, 3), "at0": round(at0, 3), "second": round(second, 3),
            "motion": round(float(act_a.mean()), 2), "splice": bool(np.ptp(offs) > 0.06)}


# ------------------------------------------------------------------ logo bug (DUNG file cua 03 / bookstory_brand - khong ve lai)
def logo_bug():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from bookstory_brand import Brand
    B = Brand()
    p = os.path.join(C["ep"], "_render_tmp", "gfx", B.spec["logo_topright"]["file"])
    if not os.path.exists(p):                      # chua co gfx cua tap -> tao bang module chung (giong 03 tung pixel)
        p = os.path.join(WORK, f"logo_topright_tap{EP_NUM}.png")
        B.build_logo_topright(EP_NUM, p)
    return np.array(Image.open(p).convert("RGBA"))


def composite_bug(frames, bug):
    a = bug[:, :, 3:4].astype(np.float32) / 255
    ys, xs = np.where(bug[:, :, 3] > 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    aa = a[y0:y1, x0:x1]
    cc = bug[y0:y1, x0:x1, :3].astype(np.float32)
    out = frames.copy()
    reg = out[:, y0:y1, x0:x1].astype(np.float32)
    out[:, y0:y1, x0:x1] = np.clip(reg * (1 - aa) + cc * aa, 0, 255).astype(np.uint8)
    return out


def replacement_pieces(s, e):
    """Split s..e-1 into pieces of constant source offset -> [(i0, i1, src_t_at_i0)] (local indices)."""
    offs = OFF[s:e]
    out, i = [], 0
    while i < e - s:
        j = i
        while j + 1 < e - s and abs(offs[j + 1] - offs[i]) < 0.02:
            j += 1
        out.append((i, j + 1, (s + i) / FPS + float(offs[i])))
        i = j + 1
    return out


def stream_replacement(s, e, person, cal, bug):
    """Yield frames s..e-1 rebuilt from the synchronous camera (1920x1080 rgb24, logo bug composited)."""
    fb = W * H * 3
    last = None
    for i0, i1, src_t in replacement_pieces(s, e):
        cam, ct, _ = cam_for(person, src_t + lag_frames(person, s) / FPS)
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, ct):.3f}", "-i", cam,
                              "-frames:v", str(i1 - i0), "-vf", f"fps={FPS},{cam_vf(cal, W, H)}",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        for _ in range(i1 - i0):
            raw = p.stdout.read(fb)
            if len(raw) == fb:
                last = composite_bug(np.frombuffer(raw, np.uint8).reshape(1, H, W, 3), bug)[0]
            if last is None:
                raise RuntimeError("khong doc duoc hinh goc")
            yield last
        p.stdout.close()
        p.wait()


def render_replacement(s, e, person, cal, bug):
    return np.stack(list(stream_replacement(s, e, person, cal, bug)))


# ------------------------------------------------------------------ PLAN
def plan():
    os.chdir(WORK)
    t0 = time.time()
    cands = [r for r in RUNS if r[2] in (1, 2) and MIN_RUN_F <= r[1] - r[0] <= MAX_RUN_F
             and r[0] > INTRO_END_F + 2 and r[1] < N_FRAMES - OUTRO_TAIL_F]
    log(f"Kiem tra {len(cands)} canh ngan (Khach/Host <= 5s) ...")
    items = []
    for k, (s, e, c) in enumerate(cands):
        cal = calibrate(c, (s + e) // 2)
        if cal is None:
            items.append({"f0": s, "f1": e, "person": c, "status": "khong_do_duoc_crop"})
            continue
        sc = sync_check(s, e, c, cal)
        if sc is None:
            status = "khong_map_duoc"
        elif sc["sync"]:
            status = "dong_bo"
        elif sc["splice"]:
            status = "lech_co_diem_cat"
        else:
            status = "THAY"
        items.append({"f0": s, "f1": e, "t": f"{hms(s)}-{hms(e)}", "person": c, "status": status,
                      "check": sc, "cal": cal})
        if (k + 1) % 20 == 0:
            log(f"   {k + 1}/{len(cands)} ...")
    # picture drift vs camera, fitted on the main shots (Tap 1: 0 -> 4 frames over 65 min)
    lag_model = {}
    for grp, keys in (("G", ("G",)), ("H", tuple(f"H{k + 1}" for k in range(len(HOSTS))))):
        L = [c for c in CAL_CACHE.values() if c["cam"] in keys and c.get("ref_lag") is not None and (c.get("ref_peak") or 0) >= 0.85]
        if len(L) >= 3:
            t = np.array([c["ref_f"] / FPS for c in L])
            l = np.array([c["ref_lag"] for c in L], float)
            lag_model[grp] = np.linalg.lstsq(np.stack([np.ones_like(t), t], 1), l, rcond=None)[0].tolist()
    LAG_MODEL.update(lag_model)
    for it in items:                       # re-judge sync with the drift taken into account
        chk = it.get("check")
        if chk and it["status"] in ("THAY", "lech_co_diem_cat"):
            e = lag_frames(it["person"], it["f0"])
            if abs(chk["lag"] - e) <= 1.2 and chk["peak"] >= 0.35 and chk["peak"] - chk["second"] >= 0.08:
                it["status"] = "dong_bo"
    json.dump({"items": items, "lag_model": lag_model, "cal": {f"{k[0]}_{k[1]}": v for k, v in CAL_CACHE.items()}},
              open(os.path.join(WORK, "ghost_plan.json"), "w", encoding="utf-8"), indent=1)

    rep = [i for i in items if i["status"] == "THAY"]
    man = [i for i in items if i["status"] in ("lech_co_diem_cat", "khong_map_duoc", "khong_do_duoc_crop")]
    with open(os.path.join(WORK, "ghost_plan.txt"), "w", encoding="utf-8") as f:
        lags = [c["ref_lag"] for c in CAL_CACHE.values() if c.get("ref_lag") is not None]
        f.write(f"Kiem tra moc thoi gian tren canh chinh: lag = {sorted(lags)}\n")
        f.write(f"Sai so mau (MAE 0-255) tung lan do: {sorted(c['mae'] for c in CAL_CACHE.values())}\n")
        f.write(f"THAY bang hinh dong bo: {len(rep)} canh | dong bo san: {sum(i['status'] == 'dong_bo' for i in items)} | can xem tay: {len(man)}\n\n")
        for i in items:
            chk = i.get("check") or {}
            f.write(f"{i['status']:18s} {hms(i['f0'])}-{hms(i['f1'])} {'Khach' if i['person'] == 1 else 'Host '} "
                    f"lag={chk.get('lag')} peak={chk.get('peak')} at0={chk.get('at0')} 2nd={chk.get('second')} motion={chk.get('motion')}\n")

    # preview: Full frame | replacement frame, 6 rows per sheet
    bug = logo_bug()
    rows = []
    for i in rep + man[:12]:
        m = (i["f0"] + i["f1"]) // 2
        a = grab_full(m, 1, 640, 360)
        try:
            b = render_replacement(m, m + 1, i["person"], i["cal"], bug) if i.get("cal") and np.isfinite(OFF[m]) else None
        except Exception:
            b = None
        row = Image.new("RGB", (1280, 380), (16, 16, 20))
        if len(a):
            row.paste(Image.fromarray(a[0]), (0, 20))
        if b is not None and len(b):
            row.paste(Image.fromarray(b[0]).resize((640, 360), Image.Resampling.LANCZOS), (640, 20))
        d = ImageDraw.Draw(row)
        chk = i.get("check") or {}
        d.text((6, 3), f"{i['status']}  {hms(i['f0'])}-{hms(i['f1'])}  TRUOC (ban Full)", fill=(255, 220, 90))
        d.text((646, 3), f"SAU (hinh dong bo)  peak={chk.get('peak')} lag={chk.get('lag')} mae={i.get('cal', {}).get('mae')}", fill=(120, 255, 140))
        rows.append(row)
    for sh in range(0, len(rows), 6):
        grp = rows[sh:sh + 6]
        img = Image.new("RGB", (1280, 380 * len(grp)))
        for r, row in enumerate(grp):
            img.paste(row, (0, 380 * r))
        img.save(os.path.join(WORK, f"plan_sheet_{sh // 6 + 1:02d}.jpg"), quality=86)
    log(f"[XONG --plan] THAY {len(rep)} canh, xem tay {len(man)} -> ghost_plan.txt, plan_sheet_*.jpg "
        f"({(time.time() - t0) / 60:.1f} phut)")


# ------------------------------------------------------------------ APPLY
def apply():
    os.chdir(WORK)
    t0 = time.time()
    P = json.load(open(os.path.join(WORK, "ghost_plan.json"), encoding="utf-8"))
    for k, v in P["cal"].items():
        p, f = k.split("_")
        CAL_CACHE[(int(p), int(f))] = v
    if not any("decision" in i for i in P["items"]):
        sys.exit("[DUNG] Chua co quyet dinh tung canh - chay 'python ghost_voice.py' truoc.")
    reps = []
    for i in P["items"]:
        d = i.get("decision", "THAY_X" if i["status"] == "THAY" else "GIU")
        if d == "THAY_X":
            reps.append(i)
        elif d == "THAY_Y":
            j = dict(i)
            j["person"] = 3 - i["person"]
            j["cal"] = calibrate(j["person"], (i["f0"] + i["f1"]) // 2)
            reps.append(j)
    extra = os.path.join(WORK, "ghost_plan_extra.json")          # optional manual additions / removals
    if os.path.exists(extra):
        ex = json.load(open(extra, encoding="utf-8"))
        drop = set(map(tuple, ex.get("skip", [])))
        reps = [i for i in reps if (i["f0"], i["f1"]) not in drop] + ex.get("add", [])
    if not reps:
        sys.exit("Khong co canh nao can thay.")
    log(f"Thay {len(reps)} canh ...")

    log("Doc vi tri keyframe cua ban Full ...")
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags",
                        "-of", "csv=p=0", FULL], capture_output=True, text=True, check=True).stdout
    keys = sorted({int(round(float(l.split(",")[0]) * FPS)) for l in r.splitlines() if l and "K" in l.split(",")[1]})
    keys = np.array(keys + [N_FRAMES])

    regions = []
    for i in sorted(reps, key=lambda x: x["f0"]):
        a = int(keys[keys <= i["f0"]].max())
        b = int(keys[keys >= i["f1"]].min())
        if regions and a <= regions[-1][1]:
            regions[-1][1] = max(regions[-1][1], b)
            regions[-1][2].append(i)
        else:
            regions.append([a, b, [i]])
    cuts = sorted({x for a, b, _ in regions for x in (a, b) if 0 < x < N_FRAMES})
    log(f"   {len(regions)} vung can render lai (theo GOP), cat ban Full tai {len(cuts)} diem")

    seg_dir = os.path.join(WORK, "segs")
    shutil.rmtree(seg_dir, ignore_errors=True)
    os.makedirs(seg_dir)
    subprocess.run(["ffmpeg", "-v", "error", "-i", FULL, "-map", "0:v:0", "-c", "copy", "-f", "segment",
                    "-segment_frames", ",".join(map(str, cuts)), "-reset_timestamps", "1",
                    os.path.join(seg_dir, "seg_%04d.mp4")], check=True)
    bounds = [0] + cuts + [N_FRAMES]
    segs = sorted(os.listdir(seg_dir))
    assert len(segs) == len(bounds) - 1, f"so doan {len(segs)} != {len(bounds) - 1}"

    bug = logo_bug()
    starts = {a: (b, items) for a, b, items in regions}
    for si, name in enumerate(segs):
        a, b = bounds[si], bounds[si + 1]
        if a not in starts:
            continue
        _, items = starts[a]
        path = os.path.join(seg_dir, name)
        patched = os.path.join(seg_dir, "p_" + name)
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               stdout=subprocess.PIPE)
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]
                               + VENC + [patched], stdin=subprocess.PIPE)
        fb = W * H * 3
        by_start = {it["f0"]: it for it in items}
        gen, gen_end = None, -1
        for f in range(a, b):
            raw = dec.stdout.read(fb)
            assert len(raw) == fb, f"{name}: thieu khung tai {f}"
            if f in by_start:
                it = by_start[f]
                gen, gen_end = stream_replacement(it["f0"], it["f1"], it["person"], it["cal"], bug), it["f1"]
            if gen is not None and f < gen_end:
                enc.stdin.write(next(gen).tobytes())
            else:
                gen = None
                enc.stdin.write(raw)
        assert len(dec.stdout.read(fb)) == 0, f"{name}: thua khung"
        dec.wait()
        enc.stdin.close()
        assert enc.wait() == 0, f"NVENC loi o {name}"
        os.replace(patched, path)
        log(f"   render lai {hms(a)}-{hms(b)} ({len(items)} canh)")

    lst = os.path.join(WORK, "concat_v2.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for name in segs:
            f.write(f"file '{os.path.join(seg_dir, name)}'\n")
    vid = os.path.join(WORK, "video_v2.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", vid, "-i", FULL, "-map", "0:v:0", "-map", "1:a:0",
                    "-c", "copy", "-movflags", "+faststart", OUT_MP4], check=True)

    nf = int(pjson(OUT_MP4, ["-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets"])["streams"][0]["nb_read_packets"])
    j = pjson(OUT_MP4, ["-show_entries", "stream=codec_type,duration"])
    dv = float(next(s["duration"] for s in j["streams"] if s["codec_type"] == "video"))
    da = float(next(s["duration"] for s in j["streams"] if s["codec_type"] == "audio"))
    log(f"   kiem tra: {nf} khung (goc {N_FRAMES}), video {dv:.2f}s / audio {da:.2f}s")
    assert nf == N_FRAMES and abs(dv - da) <= 0.08, "Sai so khung hoac lech tieng!"
    os.remove(vid)
    shutil.rmtree(seg_dir, ignore_errors=True)
    log(f"[XONG --apply] {OUT_MP4} ({(time.time() - t0) / 60:.1f} phut)")


if __name__ == "__main__":
    if ARGS.apply:
        apply()
    else:
        plan()
