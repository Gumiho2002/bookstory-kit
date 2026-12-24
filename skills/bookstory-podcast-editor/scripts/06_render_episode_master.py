"""
06_render_episode_master.py
Production BookStory multi-cam NVENC renderer + sample-perfect 48kHz audio assembler:
  - Supports dynamic posture-compensated crops per camera file & timestamp range
    (e.g., Early Host, Late Slouch-Compensated Host, Battery-Swap Part-2 Host, matched Split-Screens)
  - Supports Clean Reaction Bank video swaps (rx_override) with continuous audio underneath
  - Composites voice-locked animated RGBA .mkv highlights + polite .png Lower Thirds + Top-Right Logo
  - Strict bt709 H.264 bitstream VUI flags so Sony HLG metadata never leaks
  - Single-pass Python/NumPy 48kHz audio assembly (Intro + smooth body + subtle highlight SFX
    + ducked/blooming 24s Outro music bed over closing wishes & 3.52s Closing BookStory Logo Card)
  - Automatic ffprobe verification of resolution, fps, bt709 color tags, and video/audio sync.

  (12/2026) zoom dan 5-10 % tren canh dai (shot[5] tu 07, perspective duoi pixel -> khong rung), goc rong WIDE
  (may quay cung luc, edl["wide"]), kiem tra do hoa thuong hieu (brand_manifest) truoc khi render,
  tu dung libx264 khi may khong co NVENC, va BAN THU chat luong thap:

Usage:
  python 06_render_episode_master.py --config episode_config.json --edl edl_clean.json
  python 06_render_episode_master.py --config <cfg> --edl <edl> --preview --from-min 12 --minutes 10 --height 540
        -> _render_tmp/preview/BookStory_TapN_Preview_12-22_540p.mp4 (+ preview_map.json cho 13_preview_check.py)
           phut tinh theo ban Full (da gom Intro); --minutes 0 = ca tap. Ma hoa nhanh, vai phut / 10 phut.
"""
import os, sys, json, time, argparse, subprocess, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bookstory_brand import Brand

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOKSPINE_PNG = os.path.join(SKILL_DIR, "resources", "overlay_split_bookspine.png")
OUTRO_MUSIC_WAV = os.path.join(SKILL_DIR, "resources", "outro_music_bed_24s.wav")

FEMALE_ROSY_GRADE = (
    "curves=m='0/0 0.12/0.048 0.35/0.368 0.65/0.695 0.88/0.920 1/1',"
    "eq=saturation=1.07:contrast=1.00:brightness=0.012:gamma=1.025,"
    "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.015:gm=-0.006:bm=-0.003:rh=0.008:gh=-0.003:bh=0.002"
)
MALE_NATURAL_GRADE = (
    "curves=m='0/0 0.12/0.048 0.36/0.355 0.68/0.70 0.90/0.925 1/1',"
    "eq=saturation=1.05:contrast=1.01:brightness=0.005:gamma=1.01,"
    "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.008:gm=-0.003:bm=-0.002:rh=0.004:bh=0.002"
)

VENC_FLAGS = [
    "-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "20",
    "-maxrate", "12M", "-bufsize", "24M", "-g", "50", "-bf", "2",
    "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
    "-r", "25", "-video_track_timescale", "12800",
    "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    "-an"
]

_NV = None
def _has_nvenc():
    global _NV
    if _NV is None: _NV = _has_nvenc_probe()
    return _NV


def _has_nvenc_probe():
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
        if "h264_nvenc" not in r.stdout: return False
        t = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x144:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                           capture_output=True, text=True)
        return t.returncode == 0
    except Exception:
        return False


def venc_flags(preview=False):
    """NVENC neu co, khong thi libx264. Ban thu: ma hoa nhanh, chat luong vua du de soat."""
    tail = ["-r", "25", "-video_track_timescale", "12800",
            "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-an"]
    if not preview:
        if _has_nvenc(): return VENC_FLAGS
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-g", "50", "-bf", "2",
                "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p"] + tail
    if _has_nvenc():
        return ["-c:v", "h264_nvenc", "-preset", "p1", "-rc:v", "vbr", "-cq", "30", "-g", "50", "-pix_fmt", "yuv420p"] + tail
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-g", "50", "-pix_fmt", "yuv420p"] + tail


def zoom_chain(zm, nf, out_w, out_h, interp="cubic"):
    """Zoom dan muot (duoi pixel, khong rung toi-lui nhu zoompan): scale ve khung ra roi perspective theo tung khung.
    Tuyen tinh z0 -> z1, tam ngang 50 %, doc py (~ mat, 0.30) de dinh dau khong bi cat."""
    z0, z1 = zm["z"]; py = zm.get("py", 0.30)
    z = f"({z0}+({z1 - z0})*in/{max(1, nf - 1)})"
    l = f"(W-W/{z})*0.5"; t = f"(H-H/{z})*{py}"; r = f"({l}+W/{z})"; b = f"({t}+H/{z})"
    return (f"scale={out_w}:{out_h}:flags=lanczos,"
            f"perspective=x0='{l}':y0='{t}':x1='{r}':y1='{t}':x2='{l}':y2='{b}':x3='{r}':y3='{b}'"
            f":interpolation={interp}:sense=source:eval=frame")


def trim_pieces(pieces, intro_dur, t0, t1):
    """Cat EDL theo cua so [t0, t1] tinh tren ban Full (giay, da gom Intro). Tra ve pieces moi + map thoi gian."""
    out, seg_map, t = [], [], intro_dur
    for pc in pieces:
        shots = []
        for sh in pc["shots"]:
            d = round(sh[1] - sh[0], 2)
            a_o, b_o = t, t + d
            if b_o > t0 and a_o < t1:
                ca, cb = max(a_o, t0), min(b_o, t1)
                na, nb = round(sh[0] + (ca - a_o), 2), round(sh[0] + (cb - a_o), 2)
                ns = [na, nb] + list(sh[2:5])
                if len(sh) > 5 and sh[5]:
                    if "z" in sh[5]:
                        z0, z1 = sh[5]["z"]; fz = lambda x: round(z0 + (z1 - z0) * (x - sh[0]) / max(1e-6, d), 4)
                        ns.append(dict(sh[5], z=[fz(na), fz(nb)]))
                    else:
                        ns.append(dict(sh[5]))
                if nb - na >= 0.04: shots.append(ns)
            t = b_o
        if shots:
            out.append(dict(pc, start=shots[0][0], end=shots[-1][1], shots=shots))
    acc = 0.0
    for pc in out:
        for sh in pc["shots"]:
            seg_map.append({"preview_s": round(acc, 2), "dur": round(sh[1] - sh[0], 2), "master_s": sh[0], "cam": sh[2]})
            acc += sh[1] - sh[0]
    return out, seg_map


def resolve_grade(gender_or_custom):
    if gender_or_custom == "female": return FEMALE_ROSY_GRADE
    if gender_or_custom == "male": return MALE_NATURAL_GRADE
    return gender_or_custom

def pick_crop_for_shot(crop_rules, cam_file, t_sec, fallback_crop):
    """Selects posture-compensated crop matching (cam_file, t_sec) from config rules."""
    chosen = fallback_crop
    for rule in crop_rules:
        if rule.get("camera_file", cam_file) == cam_file and t_sec >= rule.get("min_t", 0.0):
            chosen = rule["crop"]
    return chosen

def build_batches(pieces):
    batches = []
    cur_shots, cur_ovs, cur_hfile, cur_out_t = [], [], None, 0.0

    def flush():
        nonlocal cur_shots, cur_ovs, cur_hfile, cur_out_t
        if cur_shots:
            batches.append({"host_file": cur_hfile, "shots": cur_shots, "overlays": cur_ovs, "out_dur": round(cur_out_t, 2)})
        cur_shots, cur_ovs, cur_hfile, cur_out_t = [], [], None, 0.0

    for pc in pieces:
        hf = pc["host_file"]
        pc_ovs = pc.get("overlays", [])
        for sh in pc["shots"]:
            sh_s, sh_e, cam = sh[0], sh[1], sh[2]
            is_rx = sh[3] if len(sh) > 3 else False
            rx_ov = sh[4] if len(sh) > 4 else None
            zm = sh[5] if len(sh) > 5 else None
            sh_dur = round(sh_e - sh_s, 2)
            if cur_shots:
                src_span = sh_e - cur_shots[0][0]
                gap_prev = sh_s - cur_shots[-1][1]
                ov_cross = any(ov["s"] < sh_s < ov["e"] for ov in pc_ovs)
                if hf != cur_hfile or gap_prev > 25.0 or ((len(cur_shots) >= 14 or src_span >= 160.0) and not ov_cross):
                    flush()
            if cur_hfile is None:
                cur_hfile = hf
            for ov in pc_ovs:
                os_c, oe_c = max(sh_s, ov["s"]), min(sh_e, ov["e"])
                if oe_c > os_c + 0.01:
                    rel_s = round(cur_out_t + (os_c - sh_s), 2)
                    rel_e = round(cur_out_t + (oe_c - sh_s), 2)
                    ov_fn = ov["file"]
                    ov_type = ov.get("type", "mkv" if ov_fn.endswith(".mkv") else "png")
                    merged = False
                    ends = oe_c >= ov["e"] - 0.01
                    for ex in cur_ovs:
                        if ex[0] == ov_fn and abs(ex[2] - rel_s) < 0.06:
                            ex[2] = rel_e; ex[5] = ends; merged = True; break
                    if not merged:
                        # [file, rel_s, rel_e, type, da chay bao lau (giay, khi overlay bat dau o batch truoc), ket thuc o batch nay, fade]
                        cur_ovs.append([ov_fn, rel_s, rel_e, ov_type, round(os_c - ov["s"], 2), ends, ov.get("fade", True),
                                        ov.get("fade_in", True), ov.get("fade_out", True)])
            cur_shots.append((sh_s, sh_e, cam, is_rx, rx_ov, zm))
            cur_out_t = round(cur_out_t + sh_dur, 2)
    flush()
    return batches

def make_editorial_hl_sfx(sr=48000):
    dur = 0.42
    n = int(dur * sr)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    rng = np.random.default_rng(77)
    air = np.convolve(rng.normal(0.0, 1.0, n).astype(np.float32), np.ones(18, dtype=np.float32) / 18.0, mode="same")
    env_air = np.exp(-((t - 0.11) / 0.065) ** 2) * 0.22
    env_chime = np.where(t >= 0.06, np.exp(-(t - 0.06) * 9.5) * (1.0 - np.exp(-(t - 0.06) * 160.0)), 0.0)
    chime = (0.65 * np.sin(2 * np.pi * 587.33 * t) + 0.35 * np.sin(2 * np.pi * 880.0 * t)) * env_chime * 0.18
    mono = (air * env_air + chime) * 0.45
    return np.stack([mono * 0.96, np.roll(mono, 18) * 0.96], axis=1).astype(np.float32)

def render_preview_av(args, cfg, edl, pieces, vparts, tmp, anim_hl_dir, m0, m1, t_all):
    """Ban thu: noi cac chunk + tieng (giong da loc + SFX cau noi bat, khong nhac outro) -> preview/*.mp4"""
    SR = 48000; SPF = SR // 25
    prev_dir = os.path.join(tmp, "preview")
    vlist = os.path.join(prev_dir, f"vconcat_{m0}-{m1}.txt")
    with open(vlist, "w", encoding="utf-8") as f:
        for vp in vparts: f.write(f"file '{vp}'\n")
    pv = os.path.join(prev_dir, f"_v_{m0}-{m1}.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", vlist, "-c", "copy", pv], check=True)
    smooth_wav = os.path.join(tmp, "full_master_smooth_ai_48k.wav")
    blocks = []
    with wave.open(smooth_wav, "rb") as wm:
        ch = wm.getnchannels()
        for pc in pieces:
            for sh in pc["shots"]:
                n = int(round((sh[1] - sh[0]) * 25)) * SPF
                wm.setpos(int(round(sh[0] * 25)) * SPF)
                seg = np.frombuffer(wm.readframes(n), dtype=np.int16).astype(np.float32).reshape(-1, ch) / 32768.0
                if ch == 1: seg = np.repeat(seg, 2, axis=1)
                if len(seg) < n: seg = np.concatenate([seg, np.zeros((n - len(seg), 2), np.float32)])
                blocks.append(seg)
    aud = np.concatenate(blocks) if blocks else np.zeros((SPF, 2), np.float32)
    # SFX cau noi bat trong cua so
    acc = 0
    for pc in pieces:
        for sh in pc["shots"]:
            for ov in pc.get("overlays", []):
                if ov["file"].endswith(".mkv") and sh[0] <= ov["s"] < sh[1]:
                    wp = (ov["file"] if os.path.isabs(ov["file"]) else os.path.join(anim_hl_dir, ov["file"])).replace(".mkv", "_sfx.wav")
                    if os.path.exists(wp):
                        with wave.open(wp, "rb") as wsx:
                            sx = np.frombuffer(wsx.readframes(wsx.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float32) / 32768.0
                        st = acc + int(round((ov["s"] - sh[0]) * SR)); en = min(len(aud), st + len(sx))
                        if en > st: aud[st:en] += sx[:en - st]
            acc += int(round((sh[1] - sh[0]) * 25)) * SPF
    pw = os.path.join(prev_dir, f"_a_{m0}-{m1}.wav")
    with wave.open(pw, "wb") as wo:
        wo.setnchannels(2); wo.setsampwidth(2); wo.setframerate(SR)
        wo.writeframes(np.clip(aud * 32767, -32768, 32767).astype(np.int16).tobytes())
    out = os.path.join(prev_dir, (f"{args.tag}_{args.height}p.mp4" if args.tag else f"BookStory_Tap{cfg['episode_number']}_Preview_{m0}-{m1}_{args.height}p.mp4"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", pv, "-i", pw, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out], check=True)
    os.remove(pv); os.remove(pw)
    print(f"\n[DONE] Ban thu: {out}  ({(time.time() - t_all) / 60:.1f} phut)")
    print(f"  Tiep: python 13_preview_check.py --config <cfg> --preview \"{out}\"")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--edl", required=True)
    ap.add_argument("--preview", action="store_true", help="ban thu chat luong thap, ma hoa nhanh")
    ap.add_argument("--from-min", type=float, default=0.0)
    ap.add_argument("--minutes", type=float, default=10.0, help="0 = ca tap")
    ap.add_argument("--height", type=int, default=540, choices=[540, 720])
    ap.add_argument("--skip-brand-check", action="store_true")
    ap.add_argument("--tag", default=None, help="(3 video) ten phan, vd v1_p2 -> chunk/ket qua rieng")
    ap.add_argument("--body-only", action="store_true",
                    help="(3 video) chi render than (khong Intro, khong the dong, khong nhac Outro) -> _render_tmp/v3/<tag>.mp4")
    args = ap.parse_args()

    t_all = time.time()
    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    with open(args.edl, "r", encoding="utf-8") as f:
        edl = json.load(f)

    ep_dir = cfg["episode_dir"]
    ep_num = cfg["episode_number"]
    tmp = os.path.join(ep_dir, "_render_tmp")
    chunks_dir = os.path.join(tmp, "vchunks_final" if not args.tag else f"vchunks_{args.tag}")
    B = Brand()
    if not args.skip_brand_check:
        B.check_gfx(cfg, os.path.join(tmp, "gfx"))          # logo / Lower Third phai do 03 tao tu brand_spec hien tai
    LT_FI, LT_FO = B.spec["lower_third"]["fade_in"], B.spec["lower_third"]["fade_out"]
    VENC = venc_flags(args.preview)
    OUT_W, OUT_H = (1920, 1080)
    ZINT = "cubic"
    if args.preview:
        OUT_W, OUT_H = (960, 540) if args.height == 540 else (1280, 720)
        ZINT = "linear"
    rx_bank_dir = os.path.join(tmp, "rx_bank")
    gfx_dir = os.path.join(tmp, "gfx")
    anim_hl_dir = os.path.join(tmp, "anim_highlights")
    os.makedirs(chunks_dir, exist_ok=True)

    logo_png = edl.get("logo_png") or os.path.join(gfx_dir, "logo_topright.png")
    title_card_png = os.path.join(gfx_dir, "bookstory_title_card.png")
    smooth_wav = os.path.join(tmp, "full_master_smooth_ai_48k.wav")
    intro_mp4 = None if args.body_only else cfg.get("intro_mp4")
    intro_wav = cfg.get("intro_wav")
    guest_mp4 = os.path.join(ep_dir, cfg["guest"]["camera_file"])

    host_grade = resolve_grade(cfg["host"].get("grade", "male"))
    guest_grade = resolve_grade(cfg["guest"].get("grade", "female"))
    host_crop_rules = cfg["host"].get("crop_rules", [])
    guest_crop_rules = cfg["guest"].get("crop_rules", [])
    host_split_rules = cfg["host"].get("split_crop_rules", [])
    guest_split_crop = cfg["guest"]["split_crop_expr"]

    outro_card_dur = float(edl.get("outro_card_dur", 3.52))
    pieces = edl["pieces"]
    wide = edl.get("wide") or None
    if args.preview:
        intro_d = float(edl.get("intro_dur") or 0.0)
        total_full = intro_d + sum(sh[1] - sh[0] for pc in pieces for sh in pc["shots"])
        t0 = max(intro_d, args.from_min * 60.0)
        t1 = total_full if args.minutes <= 0 else min(total_full, t0 + args.minutes * 60.0)
        pieces, seg_map = trim_pieces(pieces, intro_d, t0, t1)
        m0, m1 = int(t0 // 60), int(round(t1 / 60))
        prev_dir = os.path.join(tmp, "preview"); os.makedirs(prev_dir, exist_ok=True)
        chunks_dir = os.path.join(tmp, f"vchunks_preview_{args.height}_{m0}-{m1}" + (f"_{args.tag}" if args.tag else ""))
        os.makedirs(chunks_dir, exist_ok=True)
        json.dump({"full_t0": t0, "full_t1": t1, "intro_dur": intro_d, "height": args.height, "segments": seg_map,
                   "edl": os.path.abspath(args.edl)},
                  open(os.path.join(prev_dir, f"preview_map_{m0}-{m1}_{args.height}p.json"), "w", encoding="utf-8"), indent=1)
        print(f"=== BAN THU {m0}'-{m1}' ({args.height}p, ma hoa nhanh) ===")
    batches = build_batches(pieces)
    print(f"=== RENDERING BOOKSTORY TẬP {ep_num} ({len(batches)} video batches) ===")

    vparts = []
    # 1. Normalized Intro
    if intro_mp4 and os.path.exists(intro_mp4) and not args.preview:
        p_intro = os.path.join(chunks_dir, "ch_000_intro.mp4")
        if not os.path.exists(p_intro):
            subprocess.run(["ffmpeg", "-y", "-i", intro_mp4, "-vf", "setsar=1,format=yuv420p", *VENC, p_intro],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        vparts.append(p_intro)

    # 2. Render all episode batches
    for bi, b in enumerate(batches):
        bid = f"ch_{bi+1:03d}_{os.path.splitext(b['host_file'])[0]}"
        out_path = os.path.join(chunks_dir, f"{bid}.mp4")
        if os.path.exists(out_path) and os.path.getsize(out_path) > 50_000:
            print(f"  [SKIP] {bid}")
            vparts.append(out_path)
            continue

        shots, ovs, hf, out_dur = b["shots"], b["overlays"], b["host_file"], b["out_dur"]
        native = [(a, b_t) for a, b_t, _, _, ov, _ in shots if ov is None]
        win_s = min(a for a, _ in native) if native else 0.0
        win_e = max(b_t for _, b_t in native) if native else 0.0
        win_dur = round(win_e - win_s, 2)
        lag = edl["lags"][hf]
        h_mp4 = os.path.join(ep_dir, hf)

        uses_g = any(c in ("GUEST", "SPLIT") and ov is None for _, _, c, _, ov, _ in shots)
        uses_h = any(c in ("HOST", "SPLIT") and ov is None for _, _, c, _, ov, _ in shots)
        uses_sp = any(c == "SPLIT" and ov is None for _, _, c, _, ov, _ in shots)
        uses_w = bool(wide) and any(c == "WIDE" and ov is None for _, _, c, _, ov, _ in shots)

        cmd = ["ffmpeg", "-y"]
        ci = 0
        idx_g = idx_h = idx_logo = idx_spine = idx_w = None
        if uses_g:
            cmd += ["-ss", f"{win_s:.4f}", "-t", f"{win_dur + 0.5:.3f}", "-i", guest_mp4]; idx_g = ci; ci += 1
        if uses_h:
            if win_s - lag >= 0:
                cmd += ["-ss", f"{win_s - lag:.4f}", "-t", f"{win_dur + 0.5:.3f}", "-i", h_mp4]
            else:   # 17/12: cua so bat dau truoc khi may Host bat -> day hinh Host lui dung cho (khong kep ve 0 = lech hinh)
                cmd += ["-itsoffset", f"{lag - win_s:.4f}", "-t", f"{win_dur + 0.5:.3f}", "-i", h_mp4]
            idx_h = ci; ci += 1
        if uses_w:
            cmd += ["-ss", f"{max(0.0, win_s - wide['lag']):.4f}", "-t", f"{win_dur + 0.5:.3f}", "-i", os.path.join(ep_dir, wide["file"])]
            idx_w = ci; ci += 1
        rx_map = {}
        for k, (_, _, _, _, rx_ov, _) in enumerate(shots):
            if rx_ov is not None:
                cmd += ["-i", os.path.join(rx_bank_dir, rx_ov)]; rx_map[k] = ci; ci += 1
        cmd += ["-loop", "1", "-r", "25", "-t", f"{out_dur:.2f}", "-i", logo_png]; idx_logo = ci; ci += 1
        if uses_sp:
            cmd += ["-loop", "1", "-r", "25", "-t", f"{out_dur:.2f}", "-i", BOOKSPINE_PNG]; idx_spine = ci; ci += 1

        ov_entries = []; ov_skip = {}; ov_nofade = {}; ov_fade_io = {}
        for ov_fn, rs, re, ov_type, ov_sk, ov_end, ov_fd, ov_fi, ov_fo in ovs:
            if re - rs < 0.35 and ov_type != "png": continue
            if re - rs < 0.08: continue
            k_ = len(ov_entries); ov_skip[k_] = ov_sk; ov_nofade[k_] = not ov_fd
            ov_fade_io[k_] = (ov_sk < 0.01 and ov_fi, ov_end and ov_fo)
            ov_path = ov_fn if os.path.isabs(ov_fn) else os.path.join(anim_hl_dir if ov_type == "mkv" else gfx_dir, ov_fn)
            if ov_type == "mkv":
                cmd += ["-i", ov_path]
            else:
                cmd += ["-loop", "1", "-r", "25", "-t", f"{re - rs:.2f}", "-i", ov_path]
            ov_entries.append((ci, rs, re, ov_type)); ci += 1

        fc = []
        n_g = sum(1 for _, _, c, _, ov, _ in shots if c in ("GUEST", "SPLIT") and ov is None)
        n_h = sum(1 for _, _, c, _, ov, _ in shots if c in ("HOST", "SPLIT") and ov is None)
        n_sp = sum(1 for _, _, c, _, ov, _ in shots if c == "SPLIT" and ov is None)
        n_w = sum(1 for _, _, c, _, ov, _ in shots if c == "WIDE" and ov is None) if uses_w else 0
        if uses_g: fc.append(f"[{idx_g}:v]fps=25" + (f",split={n_g}" + "".join(f"[gin{i}]" for i in range(n_g)) if n_g > 1 else "[gin0]"))
        if uses_h: fc.append(f"[{idx_h}:v]fps=25" + (f",split={n_h}" + "".join(f"[hin{i}]" for i in range(n_h)) if n_h > 1 else "[hin0]"))
        if uses_sp: fc.append(f"[{idx_spine}:v]format=rgba" + (f",split={n_sp}" + "".join(f"[spn{i}]" for i in range(n_sp)) if n_sp > 1 else "[spn0]"))
        if uses_w: fc.append(f"[{idx_w}:v]fps=25" + (f",split={n_w}" + "".join(f"[win{i}]" for i in range(n_w)) if n_w > 1 else "[win0]"))

        gi = hi = spi = wi = 0
        slbls = []
        HALF = f"{OUT_W // 2}:{OUT_H}"
        for k, (a, b_t, cam, _, rx_ov, zm) in enumerate(shots):
            lbl = f"[s{k}]"; slbls.append(lbl)
            sd = round(b_t - a, 2)
            if rx_ov is not None:
                fc.append(f"[{rx_map[k]}:v]fps=25,trim=start=0:end={sd:.2f},setpts=PTS-STARTPTS,scale={OUT_W}:{OUT_H},setsar=1{lbl}")
                continue
            rs, re = round(a - win_s, 2), round(b_t - win_s, 2)
            mid_t = 0.5 * (a + b_t)
            nf = int(round(sd * 25))
            fit = zoom_chain(zm, nf, OUT_W, OUT_H, ZINT) if (zm and "z" in zm) else f"scale={OUT_W}:{OUT_H}:flags=lanczos"
            if cam == "GUEST":
                gc = pick_crop_for_shot(guest_crop_rules, cfg["guest"]["camera_file"], mid_t, cfg["guest"]["crop_expr"])
                fc.append(f"[gin{gi}]trim=start={rs:.2f}:end={re:.2f},setpts=PTS-STARTPTS,{gc},{fit},setsar=1,{guest_grade}{lbl}")
                gi += 1
            elif cam == "HOST":
                hc = pick_crop_for_shot(host_crop_rules, hf, mid_t, cfg["host"]["default_crop_expr"])
                if zm and zm.get("hcrop"): hc = zm["hcrop"]
                fc.append(f"[hin{hi}]trim=start={rs:.2f}:end={re:.2f},setpts=PTS-STARTPTS,{hc},{fit},setsar=1,{host_grade}{lbl}")
                hi += 1
            elif cam == "WIDE":
                fc.append(f"[win{wi}]trim=start={rs:.2f}:end={re:.2f},setpts=PTS-STARTPTS,{wide['crop']},scale={OUT_W}:{OUT_H}:flags=lanczos,"
                          f"setsar=1,{resolve_grade(wide.get('grade', 'male'))}{lbl}")
                wi += 1
            elif cam == "SPLIT":
                shc = pick_crop_for_shot(host_split_rules, hf, mid_t, cfg["host"]["default_split_crop_expr"])
                gsc = guest_split_crop
                if zm and zm.get("gcrop"): gsc = zm["gcrop"]          # 12/2026: khung chia doi can giua theo mat (v3_build)
                if zm and zm.get("hcrop"): shc = zm["hcrop"]
                fc.append(
                    f"[gin{gi}]trim=start={rs:.2f}:end={re:.2f},setpts=PTS-STARTPTS,{gsc},scale={HALF}:flags=lanczos,setsar=1,{guest_grade}[sl{k}];"
                    f"[hin{hi}]trim=start={rs:.2f}:end={re:.2f},setpts=PTS-STARTPTS,{shc},scale={HALF}:flags=lanczos,setsar=1,{host_grade}[sr{k}];"
                    f"[sl{k}][sr{k}]hstack=inputs=2,setsar=1[sc{k}];"
                    f"[spn{spi}]trim=start=0:end={sd:.2f},setpts=PTS-STARTPTS,scale={OUT_W}:{OUT_H}[spb{k}];"
                    f"[sc{k}][spb{k}]overlay=0:0:shortest=1,setsar=1{lbl}"
                )
                gi += 1; hi += 1; spi += 1

        # Tap 2: ep dung so khung cua batch (truoc day moi batch hay hut 1 khung -> hinh troi dan so voi tieng)
        exp_frames = sum(int(round((b2 - a2) * 25)) for a2, b2, _, _, _, _ in shots)
        if len(slbls) > 1:
            fc.append(f"{''.join(slbls)}concat=n={len(slbls)}:v=1:a=0,fps=25,setsar=1[vcat]")
        else:
            fc.append(f"{slbls[0]}fps=25,setsar=1[vcat]")
        fc.append(f"[vcat]tpad=stop_mode=clone:stop=6,trim=end_frame={exp_frames},setpts=PTS-STARTPTS[vbase]")
        cur_v = "[vbase]"

        for oi, (inp_i, rs, re, ov_type) in enumerate(ov_entries):
            od = round(re - rs, 2)
            if ov_type == "mkv":
                fc.append(f"[{inp_i}:v]format=rgba,trim=start={ov_skip.get(oi, 0.0):.2f},scale={OUT_W}:{OUT_H},setpts=PTS-STARTPTS+{rs:.2f}/TB[ov{oi}]")
            elif ov_nofade.get(oi):     # (3 video) thanh chuong hien suot: chi mo o dau that / tat o cuoi that, khong nhay o ranh gioi batch
                f_in, f_out = ov_fade_io[oi]; ff = ""
                if f_in: ff += f",fade=t=in:st=0:d={min(0.4, od * 0.3):.2f}:alpha=1"
                if f_out: ff += f",fade=t=out:st={od - min(0.4, od * 0.3):.2f}:d={min(0.4, od * 0.3):.2f}:alpha=1"
                fc.append(f"[{inp_i}:v]format=rgba,scale={OUT_W}:{OUT_H}{ff},setpts=PTS+{rs:.2f}/TB[ov{oi}]")
            else:
                fi_o, fo_o = min(LT_FI, od * 0.25), min(LT_FO, od * 0.25)
                fc.append(f"[{inp_i}:v]format=rgba,scale={OUT_W}:{OUT_H},fade=t=in:st=0:d={fi_o:.2f}:alpha=1,fade=t=out:st={od-fo_o:.2f}:d={fo_o:.2f}:alpha=1,setpts=PTS+{rs:.2f}/TB[ov{oi}]")
            nv = f"[vov{oi}]"
            fc.append(f"{cur_v}[ov{oi}]overlay=0:0:enable='between(t,{rs:.2f},{re:.2f})':eof_action=pass{nv}")
            cur_v = nv

        fc.append(f"[{idx_logo}:v]format=rgba,scale={OUT_W}:{OUT_H}[lg]")
        fc.append(f"{cur_v}[lg]overlay=0:0:shortest=1[vlg]")
        post = []
        _fd = os.environ.get("BOOKSTORY_PART_FADE", "in,out")   # 17/12 (Tap 2): 2 chuong lien nhau khong co the -> khong toi den
        if bi == 0 and "in" in _fd: post.append("fade=t=in:st=0:d=0.35")
        if bi == len(batches) - 1 and "out" in _fd: post.append(f"fade=t=out:st={out_dur - 0.65:.2f}:d=0.65")
        post.append("format=yuv420p")
        fc.append(f"[vlg]{','.join(post)}[vout]")

        cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", *VENC, out_path]
        t0 = time.time()
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Batch {bid} failed:\n{res.stderr[-1500:]}")
        dt = time.time() - t0
        print(f"  [OK] {bid}: {out_dur:6.2f}s in {dt:5.1f}s ({out_dur/dt:.2f}x RT)")
        vparts.append(out_path)

    if args.preview:
        render_preview_av(args, cfg, edl, pieces, vparts, tmp, anim_hl_dir, m0, m1, t_all)
        return

    # 3. Closing BookStory Card (3.52s)  -- (3 video) --body-only: khong co the dong, khong nhac Outro
    if args.body_only: outro_card_dur = 0.0
    p_ocard = os.path.join(chunks_dir, f"ch_{len(batches)+1:03d}_outrocard.mp4")
    if not args.body_only: subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-r", "25", "-t", f"{outro_card_dur:.2f}", "-i", title_card_png,
        "-vf", f"setsar=1,fade=t=in:st=0:d=0.50,fade=t=out:st={outro_card_dur-0.65:.2f}:d=0.65,format=yuv420p",
        *VENC, p_ocard
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not args.body_only: vparts.append(p_ocard)

    # 4. Lossless video concat
    vlist = os.path.join(tmp, "vconcat_final.txt" if not args.tag else f"vconcat_{args.tag}.txt")
    with open(vlist, "w", encoding="utf-8") as f:
        for vp in vparts:
            f.write(f"file '{vp}'\n")
    full_v = os.path.join(tmp, "full_video_only.mp4" if not args.tag else f"_v_{args.tag}.mp4")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vlist, "-c", "copy", full_v],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 5. Single-pass sample-perfect 48kHz audio assembly
    SR = 48000; SPF = SR // 25
    stitched_wav = os.path.join(tmp, "full_stitched_48k.wav" if not args.tag else f"_a_{args.tag}.wav")
    need_intro = int(round(edl.get("intro_dur", 0.0) * 25)) * SPF
    intro_raw = np.zeros((need_intro, 2), dtype=np.float32)
    if need_intro > 0 and intro_wav and os.path.exists(intro_wav):
        with wave.open(intro_wav, "rb") as wi:
            arr = np.frombuffer(wi.readframes(wi.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float32) / 32768.0
        n_cp = min(need_intro, len(arr))
        intro_raw[:n_cp] = arr[:n_cp]

    with wave.open(OUTRO_MUSIC_WAV, "rb") as wmus:
        outro_mus = np.frombuffer(wmus.readframes(wmus.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float32) / 32768.0

    ep_frames = 0; hl_events = []
    for pc in pieces:
        pc_frames = sum(int(round((sh[1] - sh[0]) * 25)) for sh in pc["shots"])
        pc_start_samp = need_intro + ep_frames * SPF
        for ov in pc.get("overlays", []):
            if ov.get("type") == "mkv" or ov["file"].endswith(".mkv"):
                rel_samp = int(round((ov["s"] - pc["start"]) * SR))
                if rel_samp >= 0: hl_events.append((pc_start_samp + rel_samp, ov["file"]))
        ep_frames += pc_frames

    outro_frames = int(round(outro_card_dur * 25))
    total_samps = need_intro + ep_frames * SPF + outro_frames * SPF
    mus_len = len(outro_mus)
    mus_end_samp = total_samps - int(0.12 * SR)
    mus_start_samp = mus_end_samp - mus_len
    card_start_samp = need_intro + ep_frames * SPF

    mus_env = np.full(mus_len, 0.30, dtype=np.float32)
    fi_n = int(2.8 * SR)
    mus_env[:fi_n] = 0.30 * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fi_n, dtype=np.float32)))
    b_s = max(fi_n, (card_start_samp - int(0.8 * SR)) - mus_start_samp)
    b_e = min(mus_len, (card_start_samp + int(0.5 * SR)) - mus_start_samp)
    if b_e > b_s:
        mus_env[b_s:b_e] = 0.30 + 0.56 * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, b_e - b_s, dtype=np.float32)))
    if b_e < mus_len: mus_env[b_e:] = 0.86
    tail_n = int(0.40 * SR)
    mus_env[-tail_n:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, tail_n, dtype=np.float32)))
    outro_mus_shaped = outro_mus * mus_env[:, None] * (0.0 if args.body_only else 1.0)

    # Tap 2: cau noi bat kieu Intro -> moi cau co SFX rieng (hl_XX_sfx.wav: go phim + click); khong co thi dung SFX cu
    hl_sfx_map = {}
    for _, fnm in hl_events:
        wp = (fnm if os.path.isabs(fnm) else os.path.join(anim_hl_dir, fnm)).replace(".mkv", "_sfx.wav")
        if os.path.exists(wp):
            with wave.open(wp, "rb") as wsx:
                hl_sfx_map[fnm] = np.frombuffer(wsx.readframes(wsx.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float32) / 32768.0
        else:
            hl_sfx_map[fnm] = np.zeros((1, 2), np.float32) if os.path.isabs(fnm) else make_editorial_hl_sfx(SR)
    with wave.open(smooth_wav, "rb") as wm, wave.open(stitched_wav, "wb") as wo:
        wo.setnchannels(2); wo.setsampwidth(2); wo.setframerate(SR)
        def write_block(buf, g_s):
            g_e = g_s + len(buf)
            for hs, fnm in hl_events:
                hl_sfx = hl_sfx_map[fnm]; hl_len = len(hl_sfx)
                ov_s, ov_e = max(g_s, hs), min(g_e, hs + hl_len)
                if ov_e > ov_s: buf[ov_s - g_s:ov_e - g_s] += hl_sfx[ov_s - hs:ov_e - hs]
            ov_s, ov_e = max(g_s, mus_start_samp), min(g_e, mus_end_samp)
            if ov_e > ov_s: buf[ov_s - g_s:ov_e - g_s] += outro_mus_shaped[ov_s - mus_start_samp:ov_e - mus_start_samp]
            mag = np.abs(buf); over = mag > 0.90
            if np.any(over): buf = np.where(over, np.sign(buf) * (0.90 + 0.08 * np.tanh((mag - 0.90) / 0.08)), buf)
            wo.writeframes(np.clip(buf * 32767.0, -32768, 32767).astype(np.int16).tobytes())

        if need_intro > 0: write_block(intro_raw, 0)
        cursor = need_intro; fade_n = int(0.018 * SR)
        for pi, pc in enumerate(pieces):
            f_start = int(round(pc["start"] * 25))
            pc_frames = sum(int(round((sh[1] - sh[0]) * 25)) for sh in pc["shots"])
            n_samp = pc_frames * SPF
            wm.setpos(f_start * SPF)
            seg = np.frombuffer(wm.readframes(n_samp), dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0
            if len(seg) < n_samp: seg = np.concatenate([seg, np.zeros((n_samp - len(seg), 2), dtype=np.float32)], axis=0)
            fi = int(0.06 * SR) if pi == 0 else fade_n
            fo = int(0.45 * SR) if pi == len(pieces) - 1 else fade_n
            ri = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, min(fi, len(seg)//4), dtype=np.float32)))[:, None]
            ro = (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, min(fo, len(seg)//4), dtype=np.float32)))[:, None]
            seg[:len(ri)] *= ri; seg[-len(ro):] *= ro
            write_block(seg, cursor); cursor += n_samp
        write_block(np.zeros((outro_frames * SPF, 2), dtype=np.float32), cursor)

    full_a = os.path.join(tmp, "full_audio_final.m4a" if not args.tag else f"_a_{args.tag}.m4a")
    subprocess.run(["ffmpeg", "-y", "-i", stitched_wav, "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2", full_a],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.remove(stitched_wav)

    final_mp4 = os.path.join(ep_dir, f"BookStory_Tap{ep_num}_Full.mp4")
    if args.body_only:
        os.makedirs(os.path.join(tmp, "v3"), exist_ok=True)
        final_mp4 = os.path.join(tmp, "v3", f"{args.tag or 'body'}.mp4")
    subprocess.run(["ffmpeg", "-y", "-i", full_v, "-i", full_a, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", final_mp4],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    pr = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,duration,color_primaries,color_transfer,color_space",
        "-of", "json", final_mp4
    ], capture_output=True, text=True, check=True)
    st = json.loads(pr.stdout)["streams"]
    vd = float([s["duration"] for s in st if s["codec_type"] == "video"][0])
    ad = float([s["duration"] for s in st if s["codec_type"] == "audio"][0])
    print(f"\n[DONE] {final_mp4} ({os.path.getsize(final_mp4)/1024/1024/1024:.2f} GB) in {(time.time()-t_all)/60:.1f} min")
    print(f"  Verified streams: v={vd:.2f}s, a={ad:.2f}s (diff={abs(vd-ad):.3f}s), color={st[0].get('color_space')}/{st[0].get('color_transfer')}")

if __name__ == "__main__":
    main()
