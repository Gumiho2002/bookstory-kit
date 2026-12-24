r"""
v3_build.py - dung MOT video trong bo "3 video / tap" theo kich ban dung (12/2026).

  python v3_build.py --config <cfg> --plan video_plan_v1.json --stage gfx
  python v3_build.py --config <cfg> --plan video_plan_v1.json --stage edl
  python v3_build.py --config <cfg> --plan video_plan_v1.json --stage render   [--preview --minutes 10 --height 540]
  python v3_build.py --config <cfg> --plan video_plan_v1.json --stage assemble [--preview --minutes 10 --height 540]
  python v3_build.py --config <cfg> --plan video_plan_v1.json --stage all      [--preview --minutes 10]

Trinh tu video:  Intro (cau dat, cat theo nhac) -> Ident 8 s -> Chuong 1 -> [the chuong] -> Chuong 2 -> ... -> Outro
                 (trich doan video sau + nhan "VIDEO TIEP THEO") -> End card ("Video tiep theo ... To be continued...").
Moi chuong = 1 EDL rieng (07 --plan --out) va render rieng bang 06 --body-only (camera theo nguoi noi, J/L-cut,
zoom dan, nguoi nghe that... giu nguyen quy tac cu). Do hoa ve bang bookstory_series.py (brand_spec.json muc "series").
Ban thu (--preview --minutes 10): chi dung du phan dau 10 phut, 540p, de khach duyet truoc khi lam ca video.
"""
import os, sys, json, wave, argparse, subprocess, importlib.util, time
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bookstory_series import Series, write_rgb_mp4, write_rgba_mkv, FPS

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--plan", required=True)
ap.add_argument("--stage", required=True, choices=["gfx", "tighten", "edl", "render", "assemble", "all"])
ap.add_argument("--preview", action="store_true")
ap.add_argument("--minutes", type=float, default=10.0, help="ban thu: so phut dau (0 = ca video)")
ap.add_argument("--height", type=int, default=540, choices=[540, 720])
ap.add_argument("--only", default=None, help="gfx: chi ve muc nay (vd card_2, ident, note_03)")
A = ap.parse_args()

CFG = json.load(open(A.config, encoding="utf-8"))
PLAN = json.load(open(A.plan, encoding="utf-8"))
CFG_EP = json.load(open(A.config, encoding="utf-8"))
EP = CFG["episode_dir"]; TMP = os.path.join(EP, "_render_tmp")
TAG = PLAN["tag"]
GDIR = os.path.join(TMP, "v3", f"gfx_{TAG}"); os.makedirs(GDIR, exist_ok=True)
SR = 48000; SPF = SR // FPS
PY = sys.executable
S = Series()


def movavg(x, w):
    """Trung binh truot nhanh (cumsum) - np.convolve voi cua so lon rat cham tren hang chuc trieu mau."""
    w = max(1, int(w)); c = np.cumsum(np.r_[0.0, np.asarray(x, np.float64)])
    h = w // 2; i0 = np.clip(np.arange(len(x)) - h, 0, len(x)); i1 = np.clip(np.arange(len(x)) - h + w, 0, len(x))
    return ((c[i1] - c[i0]) / np.maximum(1, i1 - i0)).astype(np.float32)


def log(m):
    print(time.strftime("%H:%M:%S ") + m, flush=True)


# ---------------- audio helpers ----------------
def read_audio(path, ss=0.0, dur=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{ss:.3f}"] + (["-t", f"{dur:.3f}"] if dur else []) + \
          ["-i", path, "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


def write_wav(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.clip(x * 32767, -32768, 32767).astype(np.int16).tobytes())


def fade(x, fi, fo):
    x = x.copy(); n = len(x)
    a, b = int(fi * SR), int(fo * SR)
    if a: x[:a] *= np.linspace(0, 1, min(a, n))[:, None] ** 2
    if b: x[-b:] *= np.linspace(1, 0, min(b, n))[:, None] ** 2
    return x


def db(g):
    return 10 ** (g / 20)


def music(name):
    rel = PLAN["music"][name]
    cands = [
        os.path.expandvars(PLAN.get("music_dir", "")),
        os.environ.get("BOOKSTORY_MUSIC_DIR", ""),
        os.path.join(os.path.dirname(EP), "BookStory_Assets", "music", "File bản quyền nhạc"),
        os.path.join(os.path.expanduser("~"), ".bookstory", "music", "File bản quyền nhạc"),
    ]
    for d in cands:
        if d:
            p = os.path.join(d, rel)
            if os.path.exists(p):
                return p
    return os.path.join(os.path.expandvars(PLAN.get("music_dir", "")) or os.environ.get("BOOKSTORY_MUSIC_DIR", ""), rel)


def paper_swish(dur=0.45, gain=-28, seed=3):
    rng = np.random.default_rng(seed); n = int(dur * SR); t = np.arange(n) / SR
    x = rng.normal(0, 1, n).astype(np.float32)
    X = np.fft.rfft(x); f = np.fft.rfftfreq(n, 1 / SR)
    X *= np.exp(-((np.log(f + 1) - np.log(2600)) ** 2) / 0.9)
    x = np.fft.irfft(X, n).astype(np.float32)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.5
    x = x * env; x /= np.abs(x).max() + 1e-9
    return np.stack([x, np.roll(x, 40)], 1) * db(gain)


def pad_to(x, n):
    if len(x) >= n: return x[:n]
    return np.concatenate([x, np.zeros((n - len(x), 2), np.float32)])


# ---------------- plan helpers ----------------
def parts():
    return PLAN["parts"]


# ================= 12/2026: vi tri mat (14_face_track.py) -> khung chia doi can giua + chu khong de len nguoi =================
_FT = None
def face_track():
    global _FT
    if _FT is None:
        f = os.path.join(TMP, "face_track.npz")
        _FT = dict(np.load(f)) if os.path.exists(f) else {}
    return _FT


def crop_xywh(expr):
    w, h, x, y = [float(v) for v in expr.split("=")[1].split(":")]
    return w, h, x, y


def faces_in(who, a, b):
    """[(cx, cy, w)] trong [a, b] giay master (toa do anh 4K)."""
    ft = face_track().get("guest" if who == "GUEST" else "host")
    if ft is None or not len(ft): return np.zeros((0, 3))
    m = (ft[:, 0] >= a - 0.25) & (ft[:, 0] <= b + 0.25) & ~np.isnan(ft[:, 1])
    return ft[m][:, 1:4]


SPLIT_FACE = 0.24     # be rong mat = 24 % be ngang moi nua man hinh (hai nguoi bang nhau, du cho nghieng nguoi)


def split_crop_for(who, a, b, fallback):
    """Khung 960x1080 cho 1 nguoi trong canh chia doi: mat O GIUA ngang, mat ~38 % chieu cao; noi rong neu nguoi nghieng nhieu."""
    f = faces_in(who, a, b)
    if len(f) == 0: return fallback
    cx, cy, fw = float(np.median(f[:, 0])), float(np.median(f[:, 1])), float(np.median(f[:, 2]))
    Wc = fw / SPLIT_FACE
    Wc = max(Wc, float(np.ptp(f[:, 0])) + fw * 2.6)          # ca doan nghieng nguoi van nam trong khung
    Wc = min(Wc, 2200.0); Hc = Wc * 1080 / 960
    if Hc > 2160: Hc = 2160.0; Wc = Hc * 960 / 1080
    x0 = min(max(cx - Wc / 2, 0), 3840 - Wc); y0 = min(max(cy - 0.38 * Hc, 0), 2160 - Hc)
    ev = lambda v: int(round(v / 2) * 2)
    return f"crop={ev(Wc)}:{ev(Hc)}:{ev(x0)}:{ev(y0)}"


def annotate_split_crops(e):
    n = 0
    for pc in e["pieces"]:
        for sh in pc["shots"]:
            if sh[2] != "SPLIT": continue
            gc = split_crop_for("GUEST", sh[0], sh[1], CFG_EP["guest"]["split_crop_expr"])
            hc = split_crop_for("HOST", sh[0], sh[1], CFG_EP["host"]["default_split_crop_expr"])
            while len(sh) < 5: sh.append(None)
            opt = sh[5] if len(sh) > 5 and sh[5] else {}
            opt.update({"gcrop": gc, "hcrop": hc})
            if len(sh) > 5: sh[5] = opt
            else: sh.append(opt)
            n += 1
    return n


def annotate_host_crops(e):
    """Can giua khuon mat anh Binh (Host) cho tung shot don HOST theo face_track.npz (khong de lech phai/trai)."""
    rules = CFG_EP["host"].get("crop_rules", [])
    fallback = CFG_EP["host"]["default_crop_expr"]
    n = 0
    for pc in e["pieces"]:
        hf = pc.get("host_file", "")
        expr = fallback
        for r in rules:
            if r.get("camera_file", hf) == hf and pc["start"] >= r.get("min_t", 0.0):
                expr = r["crop"]
        cw, ch, _, dy = crop_xywh(expr)
        lo_x = 1040 if "C0004" in hf else (960 if "C0005" in hf else 0)
        hi_x = int(3840 - cw)
        for sh in pc["shots"]:
            if sh[2] != "HOST": continue
            f = faces_in("HOST", sh[0], sh[1])
            if len(f) == 0: continue
            cx = float(np.median(f[:, 0]))
            x0 = int(round((cx - cw / 2) / 2) * 2)
            x0 = max(lo_x, min(hi_x, x0))
            while len(sh) < 5: sh.append(None)
            opt = dict(sh[5]) if (len(sh) > 5 and sh[5]) else {}
            opt["hcrop"] = f"crop={int(cw)}:{int(ch)}:{x0}:{int(dy)}"
            if len(sh) > 5: sh[5] = opt
            else: sh.append(opt)
            n += 1
    return n


def note_room(p, n, side):
    """Be rong toi da cua the chu de KHONG che nguoi: tu mep man hinh den canh nguoi (toc/vai) - 40 px."""
    who = n.get("who", "GUEST"); a, b = n["t"] - 0.3, n["t"] + n.get("dur", 5.0)
    f = faces_in(who, a, b)
    if len(f) == 0: return None
    crop = CFG_EP["guest"]["crop_expr"] if who == "GUEST" else CFG_EP["host"]["default_crop_expr"]
    cw, ch, cx0, cy0 = crop_xywh(crop); k = 1920 / cw
    left = (float(np.min(f[:, 0] - f[:, 2] * 0.95)) - cx0) * k           # toc / vai rong hon mat
    right = (float(np.max(f[:, 0] + f[:, 2] * 0.95)) - cx0) * k
    room = (1920 - 64 - right - 40) if side == "right" else (left - 40 - 64)
    return int(max(340, min(720, room)))          # 17/12: the chu to hon (khach Tap 2) -> cho rong toi 720


def clean_ends(segs, max_ext=1.2, max_back=1.0):
    """Cat SACH: dau/cuoi doan khong roi giua mot tu - neu dang co nguoi noi o diem cat thi keo cuoi doan den cho ngat
    gan nhat (+0.12 s hoi tho) / lui dau doan ve dau cum noi. Khong tim thay cho ngat trong gioi han -> giu nguyen (bao log)."""
    f = os.path.join(TMP, "talk_map.npz")
    if not os.path.exists(f): return segs
    tm = np.load(f); act = (tm["host"] > 0.5) | (tm["guest"] > 0.5)
    on = lambda t: 0 <= int(round(t * FPS)) < len(act) and bool(act[int(round(t * FPS))])
    busy = lambda t0, t1: any(on(x) for x in np.arange(t0, t1 + 1e-6, 0.04))
    out = []
    for a, b in segs:
        if busy(b - 0.12, b + 0.04):
            t = b
            while t < b + max_ext and busy(t, t + 0.2): t += 0.04
            if t < b + max_ext: b = round(round((t + 0.12) * FPS) / FPS, 2)
        if busy(a - 0.04, a + 0.12):
            t = a
            while t > a - max_back and busy(t - 0.2, t): t -= 0.04
            if t > a - max_back: a = round(round((t - 0.08) * FPS) / FPS, 2)
        out.append([a, b])
    return out


def part_overlays(p):
    """Overlay (giay master) cua chuong: thanh chu de (theo tung doan), the ghi chu, chu duoi ten."""
    ovs = []
    segs = p["segments"]
    lt_end = max([x[2] for x in p.get("lower_thirds", [])] + [0])
    if p.get("topic_bar", True):
        fn = os.path.join(GDIR, f"topic_{p['no']}.png")
        # thanh chuong hien suot chuong, TRU luc chu duoi ten dang hien (cung goc duoi trai) va vai giay dau
        holes = [(a - 0.4, b + 0.6) for _, a, b in p.get("lower_thirds", [])]
        holes.append((segs[0][0] - 1, segs[0][0] + p.get("topic_delay", 2.0)))
        ivs = []
        for a, b in segs:
            cur = [(a, b)]
            for ha, hb in holes:
                nxt = []
                for x, y in cur:
                    if hb <= x or ha >= y: nxt.append((x, y)); continue
                    if ha > x: nxt.append((x, ha))
                    if hb < y: nxt.append((hb, y))
                cur = nxt
            ivs += [(x, y, x > a + 0.01 or a == segs[0][0], y < b - 0.01 or b == segs[-1][1]) for x, y in cur if y - x > 1.5]
        for x, y, fi, fo in ivs:
            ovs.append({"file": fn, "s": round(x, 2), "e": round(y, 2), "type": "png", "fade": False, "fade_in": fi, "fade_out": fo})
    for i, n in enumerate(p.get("notes", [])):
        fn = os.path.join(GDIR, f"note_{p['no']}_{i + 1:02d}.mkv")
        ovs.append({"file": fn, "s": n["t"], "e": round(n["t"] + n.get("dur", 5.0), 2), "type": "mkv"})
    return ovs


def lt_files(p):
    out = []
    for who, a, b in p.get("lower_thirds", []):
        out.append([os.path.join(GDIR, f"lt_{who}.mkv"), a, b])
    return out


# ================= GFX =================
def stage_gfx():
    G = PLAN["graphics"]; only = A.only
    if only is None:                       # do hoa thuong hieu (logo goc, manifest) cung spec -> 06 khong dung vi lech spec
        from bookstory_brand import Brand
        Brand().build_all(CFG, os.path.join(TMP, "gfx"), agent=os.environ.get("BOOKSTORY_AGENT", "claude"))
    def want(k): return only is None or only == k
    # logo goc
    if want("logo"):
        S.logo_bug(os.path.join(GDIR, "logo_bug.png"))
    # chu duoi ten (do dai = dai nhat trong plan)
    for who in ("host", "guest"):
        if not want(f"lt_{who}"): continue
        durs = [b - a for p in parts() for w, a, b in p.get("lower_thirds", []) if w == who]
        if durs:
            write_rgba_mkv(S.lower_third_frames(G[who]["name"], G[who]["roles"], max(durs)), os.path.join(GDIR, f"lt_{who}.mkv"))
            write_wav(os.path.join(GDIR, f"lt_{who}_sfx.wav"), S.take_sfx(max(durs)))
            log(f"lt_{who}.mkv")
    for p in parts():
        if p.get("topic_bar", True) and want(f"topic_{p['no']}"):
            S.topic_bar(p["no"], p["title"], p.get("bar_sub"), os.path.join(GDIR, f"topic_{p['no']}.png"))
        if p.get("card") and want(f"card_{p['no']}"):
            out = os.path.join(GDIR, f"card_{p['no']}.mp4")
            dur = p.get("card_dur", S.S["chapter_card"]["dur"])
            write_rgb_mp4(S.chapter_card_frames(p["no"], p["title"], p["card_sub"], G["card_footer"], len(parts()), dur), out)
            # am thanh: lat trang + doan nhac chuyen
            st = PLAN["stings"]["card"]
            mus = read_audio(music(st["music"]), st["ss"], dur)
            mus = fade(mus, st.get("fi", 0.25), st.get("fo", 1.4)) * db(st.get("gain", -4))
            a = pad_to(mus, int(dur * SR)); sw = paper_swish(0.5, -24); a[:len(sw)] += sw
            a += S.take_sfx(dur)[:len(a)]
            write_wav(out.replace(".mp4", ".wav"), a)
            log(f"card_{p['no']}")
        for i, n in enumerate(p.get("notes", [])):
            k = f"note_{p['no']}_{i + 1:02d}"
            if not want(k): continue
            side = n.get("side") or ("right" if n.get("who", "GUEST") == "GUEST" else "left")
            out = os.path.join(GDIR, k + ".mkv")
            mw = n.get("max_w") or note_room(p, n, side)
            write_rgba_mkv(S.note_frames(n.get("kind", "fact"), n["lines"], n.get("dur", 5.0), side, n.get("author"), n.get("y"), mw), out)
            if mw: log(f"  {k}: cho trong ben canh nguoi = {mw}px")
            write_wav(out.replace(".mkv", "_sfx.wav"), S.take_sfx(n.get("dur", 5.0)))
            log(k)
    if want("ident"):
        ph = Image.open(os.path.join(TMP, PLAN["ident"]["photo"])) if PLAN["ident"].get("photo") else None
        dur = S.S["ident"]["dur"]
        out = os.path.join(GDIR, "ident.mp4")
        write_rgb_mp4(S.ident_frames(G["guest"]["ident_name"], G["guest"]["ident_roles"], PLAN["ident"]["label"], PLAN["title"], ph,
                                     dur, tuple(PLAN["ident"].get("focus", [0.5, 0.33])), G["guest"].get("ident_prefix")), out)
        st = PLAN["stings"]["ident"]
        sfx_id = S.take_sfx(dur)
        a = pad_to(fade(read_audio(music(st["music"]), st.get("ss", 0.0)), 0.0, 0.6) * db(st.get("gain", -2)), int(dur * SR))
        a += sfx_id[:len(a)]
        if st.get("bed"):                       # nhac nen nhe noi duoi tieng logo (logo tat dan sau ~5 s -> khong de khoang lang)
            bd = st["bed"]; t_at = bd.get("at", 4.0)
            bed = fade(read_audio(music(bd["music"]), bd.get("ss", 0.0), dur - t_at), 0.8, 0.7) * db(bd.get("gain", -10))
            i0 = int(t_at * SR); a[i0:i0 + len(bed)] += bed[:len(a) - i0]
        write_wav(out.replace(".mp4", ".wav"), a)
        log("ident")
    if want("end") and PLAN.get("end_card"):
        E = PLAN["end_card"]; dur = E.get("dur", S.S["next_card"]["dur"])
        out = os.path.join(GDIR, "end.mp4")
        ep_rel = E.get("photo") or PLAN.get("ident", {}).get("photo")
        eph = Image.open(os.path.join(TMP, ep_rel)) if ep_rel else None
        efoc = tuple(E.get("focus") or PLAN.get("ident", {}).get("focus", [0.5, 0.33]))
        write_rgb_mp4(S.next_card_frames(E["label"], E["title"], E.get("cont", "To be continued..."), dur, photo=eph, photo_focus=efoc), out)
        write_wav(out.replace(".mp4", ".wav"), S.take_sfx(dur))
        log("end")
    if want("next_label") and PLAN.get("outro"):
        O = PLAN["outro"]; d = sum(b - a for a, b in O["segments"])
        write_rgba_mkv(S.next_label_frames(O["label"], O["title"], d), os.path.join(GDIR, "next_label.mkv"))
        log("next_label")


# ================= EDL =================
def part_plan(p, outro=False):
    segs0 = p["segments"]
    segs = segs0 if outro else tightened_segments(p)
    cuts = [[round(b, 2), round(c, 2)] for (_, b), (c, _) in zip(segs, segs[1:])]
    base = json.load(open(os.path.join(os.path.dirname(HERE), "examples", "edit_plan_template.json"), encoding="utf-8"))
    pl = {k: v for k, v in base.items() if not k.startswith("_")}
    pl.update({"body_start": segs[0][0], "body_end": segs[-1][1], "cuts": cuts + p.get("cuts", []),
               "force_cam": p.get("force_cam", []) +
                            [[n["t"] - 0.3, round(n["t"] + n.get("dur", 5.0), 2), n.get("who", "GUEST")] for n in p.get("notes", [])] +
                            [],      # 12/2026: chen nguoi nghe do calm_camera() lam sau 07 (it chuyen canh hon)
               "splits": p.get("splits", []),
               "guest_no_rx": p.get("guest_no_rx", []), "host_no_rx": p.get("host_no_rx", []),
               "lower_thirds": lt_files(p), "highlights": None, "broll": {}, "shake": PLAN.get("shake"),
               "intro_dur": 0.0, "outro_card_dur": 0.0, "seed": 7 + p["no"],
               "extra_overlays": part_overlays(p) if not outro else
               [{"file": os.path.join(GDIR, "next_label.mkv"), "s": segs[0][0], "e": segs[0][0] + sum(b - a for a, b in segs), "type": "mkv"}]})
    pl["host_only_until"] = p.get("host_only_until", None if p["no"] == 1 else segs[0][0])
    pl["rx"] = {"len": [2.0, 2.4], "reject_ids": p.get("rx_reject", [])}
    if p.get("cut_rules"): pl["cut_rules"].update(p["cut_rules"])
    return pl


# ================= TIGHTEN (cat gon: khoang lang dai + tieng e/a keo dai) =================
def stage_tighten():
    """Tim trong tung chuong: (1) khoang lang >= pause_min s -> giu lai 2 x keep s (hoi tho tu nhien);
    (2) tieng 'e... a... o...' keo dai (am thanh dung yen, it thay doi pho) >= filler_min s -> giu dau/cuoi keep_f s.
    Ket qua: _render_tmp/tighten_<tag>.json + tighten_<tag>_report.txt (khach nghe lai cac moc nay)."""
    TG = PLAN.get("tighten", {})
    pause_min, keep = TG.get("pause_min", 0.45), TG.get("keep", 0.10)
    filler_min, keep_f = TG.get("filler_min", 0.60), TG.get("keep_filler", 0.08)
    sm = os.path.join(TMP, "full_master_smooth_ai_48k.wav")
    tm = np.load(os.path.join(TMP, "talk_map.npz")); THm, TGm = tm["host"], tm["guest"]
    out, rep_ = {}, []
    sr = 16000; hop = 160
    for p in parts():
        a0, b0 = p["segments"][0][0], p["segments"][-1][1]
        x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a0:.3f}", "-t", f"{b0 - a0:.3f}", "-i", sm, "-ac", "1",
                                          "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout, np.float32)
        n = len(x) // hop
        e = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-7)
        e = np.convolve(e, np.ones(3) / 3, "same")
        floor = np.percentile(e, 10); thr = floor + TG.get("thr_db", 9.0)
        voiced = e > thr
        win = 512; nf2 = (len(x) - win) // hop
        idx = np.arange(nf2)[:, None] * hop + np.arange(win)[None, :]
        X = np.log1p(np.abs(np.fft.rfft(x[idx] * np.hanning(win), axis=1)))[:, 4:160]
        flux = np.r_[0, np.sqrt((np.diff(X, axis=0) ** 2).mean(1))]
        flux = np.convolve(flux, np.ones(7) / 7, "same")
        fl_thr = np.percentile(flux[voiced[:nf2]], TG.get("filler_pct", 8))
        rem = []
        def runs(mask):
            r = []; k = 0
            while k < len(mask):
                if mask[k]:
                    j = k
                    while j < len(mask) and mask[j]: j += 1
                    r.append((k, j)); k = j
                else: k += 1
            return r
        segs = p["segments"]
        def inside(t0, t1):
            return any(a + 0.3 <= t0 and t1 <= b - 0.3 for a, b in segs)
        for k, j in runs(~voiced):
            d = (j - k) * hop / sr
            if d >= pause_min:
                t0 = a0 + k * hop / sr + keep; t1 = a0 + j * hop / sr - keep
                rem.append((t0, t1, "lang"))
        fm = voiced[:nf2] & (flux < fl_thr)
        for k, j in runs(fm):
            d = (j - k) * hop / sr
            if d >= filler_min:
                t0 = a0 + k * hop / sr + keep_f; t1 = a0 + j * hop / sr - keep_f
                f0, f1 = int(t0 * FPS), int(t1 * FPS)
                if (THm[f0:f1] & TGm[f0:f1]).mean() < 0.2:          # khong cat cho ca hai cung noi
                    rem.append((t0, t1, "e a"))
        snap = lambda t, up: (np.ceil if up else np.floor)(t * FPS - 1e-6) / FPS
        clean = []
        for t0, t1, why in sorted(rem):
            t0, t1 = round(float(snap(t0, True)), 2), round(float(snap(t1, False)), 2)
            if t1 - t0 >= 0.2 and inside(t0, t1):
                if clean and t0 <= clean[-1][1] + 0.08: clean[-1][1] = max(clean[-1][1], t1); continue
                clean.append([t0, t1, why])
        out[str(p["no"])] = clean
        tot = sum(b - a for a, b, _ in clean)
        rep_.append(f"Chuong {p['no']}: bo {len(clean)} cho, tong {tot:.1f}s "
                    f"(lang {sum(b - a for a, b, w in clean if w == 'lang'):.1f}s, e/a {sum(b - a for a, b, w in clean if w != 'lang'):.1f}s)")
        rep_ += [f"   {int(a // 60):02d}:{a % 60:05.2f} -{b - a:4.1f}s {w}" for a, b, w in clean if w != "lang"]
    json.dump(out, open(os.path.join(TMP, f"tighten_{TAG}.json"), "w"), indent=1)
    open(os.path.join(TMP, f"tighten_{TAG}_report.txt"), "w", encoding="utf-8").write("\n".join(rep_) + "\n")
    log("\n".join(r for r in rep_ if not r.startswith("   ")))


def tightened_segments(p):
    tf = os.path.join(TMP, f"tighten_{TAG}.json")
    if not os.path.exists(tf) or not PLAN.get("tighten", {}).get("on", True):
        return p["segments"]
    rem = json.load(open(tf)).get(str(p["no"]), [])
    # khong cat gon trong luc dang hien chu duoi ten / the ghi chu (giu chuyen dong cua do hoa tron ven)
    prot = [(a - 0.2, b + 0.2) for _, a, b in p.get("lower_thirds", [])] + \
           [(n["t"] - 0.3, n["t"] + n.get("dur", 5.0) + 0.2) for n in p.get("notes", [])] + \
           [(x[0] - 0.2, x[1] + 0.2) for x in p.get("force_cam", []) + p.get("splits", [])] + \
           [tuple(x) for x in p.get("keep_pauses", [])]     # khach chon giu khoang nghi (khong cat -> khong can canh che)
    rem = [r for r in rem if not any(r[0] < y and x < r[1] for x, y in prot)]
    # khong de doan con lai giua 2 cho cat qua ngan (< min_piece s) -> tranh hinh nhay lien tuc
    mp = PLAN.get("tighten", {}).get("min_piece", 2.5); keep_ = []
    for r in rem:
        if keep_ and r[0] - keep_[-1][1] < mp: continue
        keep_.append(r)
    rem = keep_
    out = []
    for a, b in p["segments"]:
        cur = a
        for r0, r1, _ in rem:
            if a < r0 and r1 < b:
                if r0 - cur >= 0.12: out.append([round(cur, 2), round(r0, 2)])
                cur = r1
        if b - cur >= 0.12: out.append([round(cur, 2), round(b, 2)])
    return out


def punch_alternate(edl_path):
    """Cho cat gon (cung mot nguoi noi o hai ben diem noi) -> doi co khung 1.00 <-> 1.10 de khong 'nhay hinh'."""
    e = json.load(open(edl_path, encoding="utf-8"))
    PZ = PLAN.get("tighten", {}).get("punch", 1.10)
    state = {"HOST": 1.0, "GUEST": 1.0}; prev = None; n = 0
    for pc in e["pieces"]:
        first = pc["shots"][0] if pc["shots"] else None
        if prev and first and prev[2] == first[2] and first[2] in state and not first[3] and not prev[3]:
            state[first[2]] = PZ if state[first[2]] == 1.0 else 1.0; n += 1
        for sh in pc["shots"]:
            c = sh[2]
            if c not in state or sh[3] or (len(sh) > 4 and sh[4]): continue
            sc = state[c]
            if sc == 1.0: continue
            if len(sh) > 5 and sh[5]:
                sh[5]["z"] = [round(sh[5]["z"][0] * sc, 3), round(sh[5]["z"][1] * sc, 3)]
            else:
                while len(sh) < 5: sh.append(None)
                sh[5:] = [{"z": [sc, sc], "py": 0.30}]
        if pc["shots"]: prev = pc["shots"][-1]
    json.dump(e, open(edl_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


MIN_SHOT = 1.6      # canh ngan hon muc nay nhin nhu cat loi (khach phan nan 9:41 ban thu 3)
SHORT_FIX = 2.0     # khi muon thoi gian tu canh chia doi ben canh, keo canh ngan len bang nay


def fix_short_shots(e, min_d=MIN_SHOT, target=SHORT_FIX):
    """Khong de canh nao < min_d giay trong cung mot doan (hinh dong bo that, nen hien ai cung khong sai giong).
    1) Lay them thoi gian tu canh ben canh (uu tien SPLIT, roi canh dai hon) de canh ngan dai = target,
       mien canh ben canh con >= 2.5 s va khong dung vao cua so the chu (note) - o do camera da duoc chot.
    2) Khong lay duoc thi gop canh ngan vao canh ben canh."""
    log = []
    for pc in e["pieces"]:
        sh = pc["shots"]
        notes = [(o["s"], o["e"]) for o in pc.get("overlays", []) if "note_" in os.path.basename(str(o.get("file", "")))]
        in_note = lambda a, b: any(x < b and a < y for x, y in notes)
        changed = True
        while changed:
            changed = False
            for i, s in enumerate(sh):
                d = s[1] - s[0]
                if d >= min_d - 1e-6 or len(sh) == 1:
                    continue
                prv = sh[i - 1] if i > 0 else None
                nxt = sh[i + 1] if i + 1 < len(sh) else None
                need = target - d
                opts = []
                if prv and (prv[1] - prv[0]) - need >= 2.5:
                    cut = round(round((s[0] - need) * 25) / 25, 2)
                    if not in_note(cut, s[0]): opts.append((prv[2] != "SPLIT", -(prv[1] - prv[0]), "prv", cut))
                if nxt and (nxt[1] - nxt[0]) - need >= 2.5:
                    cut = round(round((s[1] + need) * 25) / 25, 2)
                    if not in_note(s[1], cut): opts.append((nxt[2] != "SPLIT", -(nxt[1] - nxt[0]), "nxt", cut))
                if opts:
                    _, _, side, cut = sorted(opts)[0]
                    if side == "prv": log.append(f"{s[0]:.2f} {s[2]} {d:.2f}s -> lay {need:.2f}s tu {prv[2]} truoc"); prv[1] = cut; s[0] = cut
                    else: log.append(f"{s[0]:.2f} {s[2]} {d:.2f}s -> lay {need:.2f}s tu {nxt[2]} sau"); nxt[0] = cut; s[1] = cut
                else:
                    cands = [x for x in (prv, nxt) if x]
                    tgt = sorted(cands, key=lambda x: (x[2] != "SPLIT", -(x[1] - x[0])))[0]
                    log.append(f"{s[0]:.2f} {s[2]} {d:.2f}s -> gop vao {tgt[2]}")
                    if tgt is prv: prv[1] = s[1]
                    else: nxt[0] = s[0]
                    sh.pop(i)
                changed = True
                break
    return log


CALM = {"min_turn": 2.5,      # nguoi kia chen < 2.5 s ("u", "vang", hoi ngan) -> camera VAN o nguoi dang ke
        "max_hold": 20.0,      # mot nguoi noi lien > 20 s -> chen nguoi nghe 2-3 s
        "rx_len": 2.6, "rx_gap": 15.0,   # canh nguoi nghe dai 2.6 s, cach lan doi canh truoc >= 15 s
        "lead": 0.12}          # cat sang nguoi moi som 0.12 s truoc khi ho mo loi


def calm_camera(e, p):
    """Viet lai camera cua moi doan theo nguyen tac: AI NOI THI GIU NGUOI DO (ngap ngung cung giu),
    chi doi khi nguoi kia noi that (>= min_turn s); noi lien qua max_hold s -> chen nguoi nghe rx_len s (im lang that,
    uu tien dat ngay cho noi 2 doan de che vet cat); cho noi con lai trong 1 luot noi -> doi co khung 1.0 <-> 1.08 (khong giat).
    Giu: chia doi thu cong (p.splits), camera chot luc hien the chu (notes), khong hien nguoi chua noi lan nao trong phan."""
    C = CALM
    tm = np.load(os.path.join(TMP, "talk_map.npz")); TH, TG = tm["host"].astype(float), tm["guest"].astype(float)
    sm = lambda a: movavg(a, int(0.4 * FPS))
    SH, SG = sm(TH), sm(TG)
    def lab(t):
        f = int(t * FPS); h, g = SH[f], SG[f]
        return None if max(h, g) < 0.3 else ("HOST" if h >= g else "GUEST")
    silent = lambda who, a, b: (TH if who == "HOST" else TG)[int(a * FPS):int(b * FPS)].mean() < 0.2
    other = lambda c: "GUEST" if c == "HOST" else "HOST"
    # canh nguoi nghe "dep" (nhin + lang nghe khach, cuoi) da loc tu anh camera: PLAN["rx_pool"][who] = [[a, b], ...]
    POOL = PLAN.get("rx_pool", {})
    def good(who, a, b):
        if not silent(who, a, b): return False
        if who in POOL: return any(x <= a and b <= y for x, y in POOL[who])
        return True
    notes = [(n["t"] - 0.3, n["t"] + n.get("dur", 5.0), n.get("who", "GUEST")) for n in p.get("notes", [])] + \
            [tuple(x) for x in p.get("force_cam", [])]          # camera chot tay trong plan: [a, b, "GUEST"|"HOST"]
    splits = [tuple(x) for x in p.get("splits", [])]
    snap = lambda t: round(round(t * FPS) / FPS, 2)
    # 1) nhan nguoi noi theo khung hinh tren tung doan (dinh: im lang = giu nguoi truoc)
    seq = []                     # [(piece_idx, t0, t1, cam)]
    prev = None
    for k, pc in enumerate(e["pieces"]):
        a, b = pc["start"], pc["end"]; ts = np.arange(a, b, 1 / FPS)
        # dau doan moi (sau vet cat): ai mo loi trong 1 s dau thi camera vao nguoi do ngay (khong giu nguoi cu)
        for t_ in ts[:FPS]:
            if lab(t_): prev = lab(t_); break
        labs = []
        for t in ts:
            l_ = lab(t) or prev or "HOST"; labs.append(l_); prev = l_
        runs = []; s0 = 0
        for i in range(1, len(labs) + 1):
            if i == len(labs) or labs[i] != labs[s0]:
                runs.append([ts[s0], ts[i - 1] + 1 / FPS, labs[s0]]); s0 = i
        seq.append((k, runs))
    # 2) hut luot ngan (< min_turn) vao nguoi dang noi - tinh lien tuc qua cac doan
    flat = [[k, r[0], r[1], r[2]] for k, runs in seq for r in runs]
    changed = True
    while changed:
        changed = False
        for i, r in enumerate(flat):
            if r[2] - r[1] < C["min_turn"] and len(flat) > 1:
                j = i - 1 if i > 0 else i + 1
                if i > 0 and flat[i - 1][0] != r[0] and i + 1 < len(flat) and flat[i + 1][0] == r[0]:
                    j = i + 1                        # dau doan moi: theo nguoi noi TIEP trong doan, khong theo doan truoc
                if flat[j][3] != r[3]:
                    r[3] = flat[j][3]; changed = True
        # gop lien ke cung cam trong cung doan
        out = []
        for r in flat:
            if out and out[-1][0] == r[0] and out[-1][3] == r[3] and abs(out[-1][2] - r[1]) < 1e-6:
                out[-1][2] = r[2]
            else:
                out.append(list(r))
        if len(out) != len(flat): changed = True
        flat = out
        # luot ngan van con sau khi gop (vd. ca hai ben deu ngan) -> dung lai, toi da
        if not changed: break
    # cat som 'lead' s truoc luot moi (trong cung doan)
    for x, y in zip(flat, flat[1:]):
        if x[0] == y[0] and x[3] != y[3] and x[2] - x[1] > 1.5:
            t = snap(y[1] - C["lead"]); x[2] = t; y[1] = t
    # 3) chot camera: the chu + chia doi thu cong
    def force(t0, t1):
        for a, b in splits:
            if a < t1 and t0 < b: return "SPLIT"
        for a, b, w in notes:
            if a < t1 and t0 < b: return w
        return None
    shots = []                   # [k, a, b, cam, kind]
    for k, a, b, cam in flat:
        cuts = sorted({a, b} | {x for s_ in splits for x in s_ if a < x < b} | {x for n in notes for x in n[:2] if a < x < b})
        for x, y in zip(cuts, cuts[1:]):
            shots.append([k, snap(x), snap(y), force(x, y) or cam, "f" if force(x, y) else "n"])
    # gop lien ke cung cam (cung doan)
    m = []
    for s_ in shots:
        if m and m[-1][0] == s_[0] and m[-1][3] == s_[3] and abs(m[-1][2] - s_[1]) < 1e-6:
            m[-1][2] = s_[2]; m[-1][4] = "f" if "f" in (m[-1][4], s_[4]) else "n"
        else: m.append(s_)
    shots = m
    first_seen = {}
    for s_ in shots:
        if s_[3] in ("HOST", "GUEST") and s_[3] not in first_seen: first_seen[s_[3]] = s_[1]
    # 4) chen nguoi nghe: duyet theo thoi gian XUAT (cong don qua cac doan)
    rx_n = 0; since = 0.0; last_cam = None; res = []
    for i, s_ in enumerate(shots):
        k, a, b, cam, kind = s_
        splice = i > 0 and shots[i - 1][0] != k
        if cam != last_cam: since = 0.0
        L = other(cam) if cam in ("HOST", "GUEST") else None
        # chi Phan 1 moi cam hien nguoi chua noi lan nao (khach chua duoc gioi thieu); phan sau ai cung da quen mat
        ok_who = L and (p.get("no", 1) != 1 or (L in first_seen and first_seen[L] <= a))
        t = a; cur_a = a
        # (a) KHONG JUMP CUT: cho noi 2 doan ma hai ben cung mot camera -> che bang nguoi nghe (tot) hoac chia doi
        if splice and res and res[-1][3] == cam and cam in ("HOST", "GUEST"):
            d_ = min(C["rx_len"], b - a)
            pa = res[-1]
            if ok_who and good(L, a, a + d_) and not force(a, a + d_):
                res.append([k, a, snap(a + d_), L, "rx"]); cur_a = snap(a + d_)
            elif ok_who and pa[2] - pa[1] >= C["rx_len"] + 3.5 and good(L, pa[2] - C["rx_len"], pa[2]) and not force(pa[2] - C["rx_len"], pa[2]):
                c_ = snap(pa[2] - C["rx_len"]); res.append([pa[0], c_, pa[2], L, "rx"]); pa[2] = c_
                res[-1], res[-2] = res[-1], res[-2]
                res[-2:] = sorted(res[-2:], key=lambda x: x[1])
            elif not force(a, a + d_) and (p.get("no", 1) != 1 or "GUEST" in first_seen and first_seen["GUEST"] <= a):
                res.append([k, a, snap(a + d_), "SPLIT", "rx"]); cur_a = snap(a + d_)
            elif pa[2] - pa[1] >= C["rx_len"] + 2.5 and not force(pa[2] - C["rx_len"], pa[2]) and p.get("no", 1) != 1:
                c_ = snap(pa[2] - C["rx_len"]); res.append([pa[0], c_, pa[2], "SPLIT", "rx"]); pa[2] = c_   # che o cuoi doan truoc
            rx_n += 1; since = 0.0
        # (b) giu qua lau -> chen giua luot noi
        while ok_who and since + (b - cur_a) > C["max_hold"]:
            want = cur_a + max(0.0, C["max_hold"] - since - 4.0)
            best = None
            for tt in list(np.arange(want, b - C["rx_len"] - 3.5, 0.2)) + list(np.arange(want - 0.2, cur_a + 2.5, -0.2)):
                if tt - cur_a >= 2.5 and good(L, tt, tt + C["rx_len"]) and not force(tt, tt + C["rx_len"]):
                    best = snap(tt); break
            rcam = L
            if best is None and not CALM.get("split_fallback", False):
                break                              # 14/12: khong co canh nguoi nghe dep -> GIU nguoi dang noi (khach khong muon chia doi o day)
            if best is None:                      # (tuy chon) chia doi thay vi giu
                cand = [snap(x) for x in np.arange(cur_a + max(2.5, C["max_hold"] - since - 2.0), b - C["rx_len"] - 3.5, 0.2)
                        if not force(x, x + C["rx_len"])]
                if not cand: break
                best, rcam = cand[0], "SPLIT"
            res.append([k, cur_a, best, cam, "n"]); res.append([k, best, snap(best + C["rx_len"]), rcam, "rx"]); rx_n += 1
            cur_a = snap(best + C["rx_len"]); since = 0.0
        res.append([k, cur_a, b, cam, kind]); since += b - cur_a; last_cam = cam
    # 4b) luot ngan (< 3.2 s, khong phai canh nguoi nghe) kep giua hai canh cung mot nguoi -> gop (khong lat qua lat lai)
    changed = True
    while changed:
        changed = False
        for i in range(1, len(res) - 1):
            x, y, z = res[i - 1], res[i], res[i + 1]
            if y[4] != "rx" and x[0] == y[0] == z[0] and x[3] == z[3] and y[3] != x[3] and y[2] - y[1] < 3.2 and x[3] in ("HOST", "GUEST") and not force(y[1], y[2]):
                x[2] = z[2]; del res[i:i + 2]; changed = True; break
    # 5) ghi lai: zoom dan 1.0 -> 1.06 tren canh >= 10 s
    pieces = e["pieces"]
    for pc in pieces: pc["shots"] = []
    prev = None
    for s_ in res:                                     # khong doi co khung o cho noi nua (giat) - chi zoom dan canh dai
        k, a, b, cam, kind = s_
        if b - a < 0.04: continue
        shot = [a, b, cam, False, None]
        if cam in ("HOST", "GUEST") and b - a >= 10.0: shot.append({"z": [1.0, 1.06], "py": 0.3})
        pieces[k]["shots"].append(shot); prev = s_
    return [f"chen nguoi nghe: {rx_n}"]


def splice_cutaways(segs, no_rx, dur=2.0):
    """Moi cho rut (noi 2 doan) ma CUNG mot nguoi noi o hai ben -> chen 2.2 s hinh THAT cua nguoi nghe ngay sau
    diem noi (tranh nhay hinh cung nguoi). Nguoi nghe phai im trong 2.2 s do (talk map)."""
    tm = np.load(os.path.join(TMP, "talk_map.npz")); TH, TG = tm["host"], tm["guest"]
    who = lambda a, b: ('HOST' if TH[int(a * FPS):int(b * FPS)].mean() > TG[int(a * FPS):int(b * FPS)].mean() else 'GUEST')
    out = []
    for (_, b1), (a2, _) in zip(segs, segs[1:]):
        w1, w2 = who(b1 - 2.5, b1), who(a2, a2 + 2.5)
        if w1 != w2: continue
        L = 'GUEST' if w1 == 'HOST' else 'HOST'
        arr = TG if L == 'GUEST' else TH
        t = a2
        nxt_end = min([b for a, b in segs if a >= a2 - 0.01] + [a2 + dur])
        d_ = min(dur, nxt_end - t - 0.3)
        if d_ < 1.2: continue      # fix_short_shots keo len >= 2 s sau
        if arr[int(t * FPS):int((t + d_) * FPS)].mean() < 0.1 and not any(x - 1 < t + d_ and t < y + 1 for x, y in no_rx.get(L, [])):
            out.append([round(t, 2), round(t + d_, 2), L])
    return out


def stage_edl():
    items = [(f"{TAG}_p{p['no']}", p, False) for p in parts()]
    if PLAN.get("outro"):
        items.append((f"{TAG}_outro", {"no": 9, "segments": PLAN["outro"]["segments"],
                                       "force_cam": [[a, b, "GUEST"] for a, b in PLAN["outro"]["segments"]], "topic_bar": False}, True))
    for name, p, is_out in items:
        pp = os.path.join(TMP, f"plan_{name}.json")
        json.dump(part_plan(p, is_out), open(pp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        r = subprocess.run([PY, os.path.join(HERE, "07_build_edl.py"), "--config", A.config, "--plan", pp, "--out", f"edl_{name}.json"])
        if r.returncode: sys.exit(f"[DUNG] 07 loi o {name}")
        e = json.load(open(os.path.join(TMP, f"edl_{name}.json"), encoding="utf-8"))
        e["logo_png"] = os.path.join(GDIR, "logo_bug.png")
        fx = ([] if is_out else calm_camera(e, p)) + fix_short_shots(e)
        fx.append(f"chia doi can giua theo mat: {annotate_split_crops(e)} canh")
        fx.append(f"can giua Host theo mat: {annotate_host_crops(e)} canh")
        for a_, b_, z_ in (p.get("punch", []) if not is_out else []):      # canh dat tay: khung chat hon (doi co, che vet noi)
            for pc in e["pieces"]:
                for sh in pc["shots"]:
                    if sh[0] >= a_ - 0.05 and sh[1] <= b_ + 0.05 and sh[2] in ("HOST", "GUEST"):
                        while len(sh) < 5: sh.append(None)
                        if len(sh) > 5: sh[5] = {"z": [z_, z_], "py": 0.3}
                        else: sh.append({"z": [z_, z_], "py": 0.3})
        with open(os.path.join(TMP, f"edl_{name}_report.txt"), "a", encoding="utf-8") as f:
            f.write("\nCanh ngan da sua (" + str(len(fx)) + "):\n" + "\n".join(fx) + "\n")
        print(f"  {name}: sua {len(fx)} canh ngan < {MIN_SHOT}s")
        json.dump(e, open(os.path.join(TMP, f"edl_{name}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

        json.dump(e, open(os.path.join(TMP, f"edl_{name}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def edl_dur(name):
    e = json.load(open(os.path.join(TMP, f"edl_{name}.json"), encoding="utf-8"))
    return sum(int(round((sh[1] - sh[0]) * FPS)) for pc in e["pieces"] for sh in pc["shots"]) / FPS


# ================= timeline =================
def timeline():
    """[(kind, name, dur)] theo thu tu phat."""
    T = []
    I = PLAN.get("intro") or {}
    if I.get("mp4") and os.path.exists(os.path.join(TMP, I["mp4"])):
        T.append(("file", "intro", float(I["dur"])))
    T.append(("gfx", "ident", S.S["ident"]["dur"]))
    for p in parts():
        if p.get("card"):
            T.append(("gfx", f"card_{p['no']}", p.get("card_dur", S.S["chapter_card"]["dur"])))
        T.append(("part", f"{TAG}_p{p['no']}", edl_dur(f"{TAG}_p{p['no']}")))
    O = PLAN.get("outro_file") or {}
    if O.get("mp4") and os.path.exists(os.path.join(TMP, O["mp4"])):     # 12/2026: outro kieu intro (cat theo nhac)
        T.append(("file", "outro", float(O["dur"])))
    elif PLAN.get("outro"):
        T.append(("part", f"{TAG}_outro", edl_dur(f"{TAG}_outro")))
    if PLAN.get("end_card"):
        T.append(("gfx", "end", PLAN["end_card"].get("dur", S.S["next_card"]["dur"])))
    return T


def window(T):
    """Ban thu: cat timeline o A.minutes phut. Tra ve [(kind, name, dur, dung_bao_nhieu_giay)]."""
    lim = A.minutes * 60 if (A.preview and A.minutes > 0) else 1e9
    out, t = [], 0.0
    for k, n, d in T:
        if t >= lim: break
        use = min(d, lim - t) if k == "part" else d
        out.append((k, n, d, use)); t += use
    return out


# ================= RENDER =================
def stage_render():
    W_ = window(timeline())
    for k, n, d, use in W_:
        if k != "part": continue
        cmd = [PY, os.path.join(HERE, "06_render_episode_master.py"), "--config", A.config, "--edl",
               os.path.join(TMP, f"edl_{n}.json"), "--tag", n, "--body-only"]
        if A.preview:
            cmd += ["--preview", "--from-min", "0", "--minutes", f"{use / 60 + 0.02:.3f}" if use < d - 0.5 else "0",
                    "--height", str(A.height)]
        # EDL doi -> xoa chunk cu cua phan nay (06 bo qua chunk da co -> se dung nham hinh cu)
        import hashlib, glob, shutil
        raw = open(os.path.join(TMP, f"edl_{n}.json"), "rb").read()
        # do hoa doi ma EDL khong doi (vd. doi mau Lower Third) -> van phai render lai: dua kich thuoc + gio sua
        # cua moi file do hoa trong EDL vao khoa
        import re as _re
        gsig = []
        for f in sorted(set(_re.findall(r'"([^"]+\.(?:png|mkv|mov))"', raw.decode("utf-8")))):
            f = f.replace("\\\\", "\\")
            if os.path.exists(f):
                st_ = os.stat(f); gsig.append((f, st_.st_size, int(st_.st_mtime)))
        h = hashlib.sha1(raw + repr((A.preview, A.height, use, gsig, "fade17")).encode()).hexdigest()
        for cd in glob.glob(os.path.join(TMP, f"vchunks_*{n}")):
            hf = os.path.join(cd, "_edl_sha.txt")
            if not os.path.exists(hf) or open(hf).read() != h:
                shutil.rmtree(cd, ignore_errors=True)
        log(f"=== render {n} ({use / 60:.1f}/{d / 60:.1f} phut) ===")
        # 17/12: chuong khong co the chuyen phan -> noi thang voi chuong truoc (khong mo den/sang o cho noi)
        _ps = parts(); _no = int(n.rsplit("_p", 1)[1]) if "_p" in n and n.rsplit("_p", 1)[1].isdigit() else None
        _env = dict(os.environ)
        if _no is not None:
            _i = [p_["no"] for p_ in _ps].index(_no)
            _fin = _i == 0 or bool(_ps[_i].get("card"))
            _fout = _i == len(_ps) - 1 or bool(_ps[_i + 1].get("card"))
            _env["BOOKSTORY_PART_FADE"] = ",".join(x for x, ok in (("in", _fin), ("out", _fout)) if ok) or "none"
        r = subprocess.run(cmd, env=_env)
        if r.returncode: sys.exit(f"[DUNG] 06 loi o {n}")
        for cd in glob.glob(os.path.join(TMP, f"vchunks_*{n}")):
            open(os.path.join(cd, "_edl_sha.txt"), "w").write(h)


def part_file(n, d, use):
    if A.preview:
        m1 = int(round(use / 60)) if use < d - 0.5 else int(round(d / 60))
        p = os.path.join(TMP, "preview", f"{n}_{A.height}p.mp4")
        return p
    return os.path.join(TMP, "v3", f"{n}.mp4")


# ================= ASSEMBLE =================
def load_06():
    spec = importlib.util.spec_from_file_location("r06", os.path.join(HERE, "06_render_episode_master.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def stage_assemble():
    r06 = load_06()
    VENC = r06.venc_flags(A.preview)
    OW, OH = (1920, 1080) if not A.preview else ((960, 540) if A.height == 540 else (1280, 720))
    W_ = window(timeline())
    adir = os.path.join(TMP, "v3", f"asm_{TAG}" + ("_prev" if A.preview else "")); os.makedirs(adir, exist_ok=True)
    vlist, auds = [], []
    total_f = 0
    for k, n, d, use in W_:
        nf = int(round(use * FPS))
        if k == "part":
            src = part_file(n, d, use)
            if not os.path.exists(src): sys.exit(f"[DUNG] chua co {src} -> chay --stage render")
            v = os.path.join(adir, f"{n}.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-map", "0:v:0", "-c", "copy", "-frames:v", str(nf), v], check=True)
            a = read_audio(src)
        else:
            src = os.path.join(TMP, PLAN["intro"]["mp4"]) if n == "intro" else \
                os.path.join(TMP, PLAN["outro_file"]["mp4"]) if n == "outro" else os.path.join(GDIR, f"{n}.mp4")
            v = os.path.join(adir, f"{n}.mp4")
            if not os.path.exists(v) or os.path.getmtime(v) < os.path.getmtime(src):
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-vf",
                                f"scale={OW}:{OH}:flags=lanczos,setsar=1,fps={FPS},tpad=stop_mode=clone:stop=10,trim=end_frame={nf},format=yuv420p",
                                *VENC, v], check=True)
            wav = os.path.join(TMP, PLAN["intro"]["wav"]) if n == "intro" else \
                os.path.join(TMP, PLAN["outro_file"]["wav"]) if n == "outro" else os.path.join(GDIR, f"{n}.wav")
            a = read_audio(wav) if os.path.exists(wav) else np.zeros((0, 2), np.float32)
        a = pad_to(a, nf * SPF)
        vlist.append(v); auds.append((n, a)); total_f += nf
        log(f"{n:14s} {nf / FPS:7.2f}s")
    # nhac outro: nen duoi trich doan video sau + end card
    full = np.concatenate([a for _, a in auds])
    if PLAN.get("outro") and PLAN["stings"].get("outro_bed"):
        ob = PLAN["stings"]["outro_bed"]; t0 = 0
        for n, a in auds:
            if n == f"{TAG}_outro": break
            t0 += len(a)
        L = len(full) - t0
        if L > SR:
            src_len = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                            music(ob["music"])], capture_output=True, text=True).stdout)
            ss = max(0.0, src_len - ob.get("tail_pad", 1.0) - L / SR)
            bed = pad_to(read_audio(music(ob["music"]), ss, L / SR + 0.2), L)
            env = np.full(L, db(ob.get("under", -26)), np.float32)
            outro_len = sum(len(a) for n, a in auds if n == f"{TAG}_outro")
            rise = int(1.2 * SR); e0 = outro_len - rise // 2
            if 0 < e0 < L:
                env[e0:e0 + rise] = np.linspace(db(ob.get("under", -26)), db(ob.get("up", -10)), min(rise, L - e0))
                env[e0 + rise:] = db(ob.get("up", -10))
            env[:int(1.5 * SR)] *= np.linspace(0, 1, int(1.5 * SR))
            full[t0:] += bed * env[:, None]
    # duoi nhac outro (kieu intro) keo sang the cuoi, tat dan tu nhien
    OT = (PLAN.get("outro_file") or {}).get("tail")
    if OT and any(n == "outro" for n, _ in auds):
        t0 = 0
        for n, a in auds:
            t0 += len(a)
            if n == "outro": break
        L = len(full) - t0
        if L > 0:
            tl = pad_to(read_audio(music(OT["music"]), OT["ss"], L / SR), L) * db(OT.get("gain", -14))
            fo = min(L, int(OT.get("fo", 1.5) * SR)); tl[-fo:] *= np.linspace(1, 0, fo)[:, None]
            full[t0:] += tl
    # nhac ket tap (closing_bed) cho phan cuoi khong co outro: em duoi loi chao cuoi -> tang len khi vao end card
    CB = PLAN["stings"].get("closing_bed")
    if CB and not PLAN.get("outro") and not PLAN.get("outro_file") and any(n == "end" for n, _ in auds):
        end_len = sum(len(a) for n, a in auds if n == "end")
        tail_under = int(CB.get("tail_under", 16.0) * SR)
        L = min(len(full), tail_under + end_len)
        t0 = len(full) - L
        src_len = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                        music(CB["music"])], capture_output=True, text=True).stdout)
        ss = max(0.0, src_len - CB.get("tail_pad", 1.0) - L / SR)
        bed = pad_to(read_audio(music(CB["music"]), ss, L / SR + 0.2), L)
        u_db = db(CB.get("under", -26)); up_db = db(CB.get("up", -11))
        env = np.full(L, u_db, np.float32)
        rise = int(1.2 * SR); e0 = max(0, L - end_len - rise // 2)
        if 0 < e0 < L:
            rlen = min(rise, L - e0)
            env[e0:e0 + rlen] = np.linspace(u_db, up_db, rlen)
            env[e0 + rlen:] = up_db
        fi = min(L, int(CB.get("fi", 2.0) * SR))
        if fi > 0: env[:fi] *= np.linspace(0, 1, fi)
        fo = min(L, int(CB.get("fo", 1.6) * SR))
        if fo > 0: env[-fo:] *= np.linspace(1, 0, fo)
        full[t0:] += bed * env[:, None]
    # nhac nen em, rat nho xuyen suot cac chuong (to hon chut o cho ngat nghi), che tieng on nen con sot
    BD = PLAN["stings"].get("bed")
    if BD:
        src = read_audio(music(BD["music"]), BD.get("ss", 0.0))
        src = src / (np.sqrt((src ** 2).mean()) + 1e-9)                    # chuan hoa RMS = 1
        xf = int(3.0 * SR)
        last_p = max((n for n, _ in auds if n.startswith(f"{TAG}_p")), default=None)
        cb_tail = int(CB.get("tail_under", 16.0) * SR) if (CB and not PLAN.get("outro") and not PLAN.get("outro_file")) else 0
        t0 = 0
        for n, a in auds:
            L = len(a)
            if n.startswith(f"{TAG}_p"):
                bed = np.zeros((L, 2), np.float32); pos = 0; k = 0
                while pos < L:                                              # lap vong, noi cheo 3 s
                    seg = src.copy()
                    if k: seg[:xf] *= np.linspace(0, 1, xf)[:, None]
                    seg[-xf:] *= np.linspace(1, 0, xf)[:, None]
                    m = min(len(seg), L - pos); bed[pos:pos + m] += seg[:m]; pos += len(seg) - xf; k += 1
                v = np.sqrt((a ** 2).mean(1)); w_ = int(0.4 * SR)
                v = movavg(v, w_)
                g = np.where(v > 0.02, db(BD.get("under", -42)), db(BD.get("gap", -35))).astype(np.float32)
                g = movavg(g, 0.5 * SR)
                fi = min(L, int(2.0 * SR)); g[:fi] *= np.linspace(0, 1, fi); g[-fi:] *= np.linspace(1, 0, fi)
                if cb_tail > 0 and n == last_p and L > cb_tail + SR:
                    f0 = max(0, L - cb_tail - int(1.5 * SR))
                    g[f0:L - cb_tail] *= np.linspace(1, 0, (L - cb_tail) - f0)
                    g[L - cb_tail:] = 0.0
                full[t0:t0 + L] += bed * g[:, None]
            t0 += L
    mix = os.path.join(adir, "mix.wav"); write_wav(mix, full)
    # do lon -16 LUFS (2 luot, tuyen tinh)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", mix, "-af", "loudnorm=I=-16:TP=-2:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    js = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    mixn = os.path.join(adir, "mix_norm.m4a")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", mix, "-af",
                    f"loudnorm=I=-16:TP=-2:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:measured_LRA={js['input_lra']}"
                    f":measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true,aresample={SR}",
                    "-c:a", "aac", "-b:a", "256k", "-ar", str(SR), mixn], check=True)
    lst = os.path.join(adir, "list.txt")
    open(lst, "w", encoding="utf-8").write("".join(f"file '{v}'\n" for v in vlist))
    vcat = os.path.join(adir, "_v.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vcat], check=True)
    if A.preview:
        out = os.path.join(EP, "Ban thu", f"{PLAN['out_name'].replace('.mp4', '')}_THU_{int(round(total_f / FPS / 60))}phut_{A.height}p.mp4")
    else:
        out = os.path.join(EP, PLAN["out_name"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", vcat, "-i", mixn, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
                    "-shortest", "-movflags", "+faststart", out], check=True)
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration,width,height", "-of", "json", out],
                                   capture_output=True, text=True).stdout)["streams"]
    vd = float([s_["duration"] for s_ in pr if s_["codec_type"] == "video"][0]); ad = float([s_["duration"] for s_ in pr if s_["codec_type"] == "audio"][0])
    # moc thoi gian de khach soat
    t = 0.0; marks = []
    for k, n, d, use in W_:
        marks.append(f"{int(t // 60):02d}:{t % 60:05.2f}  {n}"); t += round(use * FPS) / FPS
    open(out.replace(".mp4", "_moc.txt"), "w", encoding="utf-8").write("\n".join(marks) + "\n")
    log(f"[XONG] {out}  ({vd / 60:.2f} phut, v-a {abs(vd - ad):.3f}s)")


if __name__ == "__main__":
    for p_ in PLAN["parts"]:                            # cat sach dau/cuoi moi doan (khong roi giua tu)
        ex = p_.get("exact", [])                         # moc da do tay theo tung chu -> giu nguyen
        cl = clean_ends(p_["segments"])
        p_["segments"] = [[a0 if any(abs(a0 - x) < 0.01 for x in ex) else a1, b0 if any(abs(b0 - x) < 0.01 for x in ex) else b1]
                          for (a0, b0), (a1, b1) in zip(p_["segments"], cl)]
    st = A.stage
    if st in ("gfx", "all"): stage_gfx()
    if st in ("tighten", "all") or (st == "edl" and not os.path.exists(os.path.join(TMP, f"tighten_{TAG}.json"))): stage_tighten()
    if st in ("edl", "all"): stage_edl()
    if st in ("render", "all"): stage_render()
    if st in ("assemble", "all"): stage_assemble()
