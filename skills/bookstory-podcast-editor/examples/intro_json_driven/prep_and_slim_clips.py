"""Intro (JSON-driven) - per-cut dead-centre crops + intro grade + gentle natural slimming -> c*_slim.mp4
Adapted from the approved Tap 2 script. Cuts and crops come from intro_cuts.json."""
import os
import json
import subprocess
import numpy as np
import cv2
from PIL import Image, ImageDraw

_HERE = os.path.dirname(os.path.abspath(__file__))
_CFG = json.load(open(os.path.join(_HERE, "..", "episode_config.json"), encoding="utf-8"))
EP_DIR = _CFG["episode_dir"]
SRC_MP4 = os.path.join(EP_DIR, _CFG["guest"]["camera_file"])
INTRO_DIR = _HERE
def _find_tool(filename):
    cands = [
        os.environ.get("BOOKSTORY_TOOLS_DIR", ""),
        os.path.join(os.path.dirname(EP_DIR), "BookStory_Assets", "tools"),
        os.path.join(os.path.expanduser("~"), ".bookstory", "tools"),
        os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "scratch", "tools"),
    ]
    for d in cands:
        if d:
            p = os.path.join(d, filename)
            if os.path.exists(p):
                return p
    return os.path.join(os.environ.get("BOOKSTORY_TOOLS_DIR") or os.path.join(os.path.expanduser("~"), ".bookstory", "tools"), filename)

YUNET_PATH = _find_tool("face_detection_yunet_2023mar.onnx")
LBF_PATH = _find_tool("lbfmodel.yaml")
TOOLS_DIR = os.path.dirname(YUNET_PATH)

FPS = 25
SW, SH = 2112, 1188
GW, GH = 528, 297  # 1/4 resolution displacement grid

# Main-episode guest framing (BEFORE reference only)
UNSLIM_CROP_EXPR = _CFG["guest"]["crop_expr"]

CFG = json.load(open(os.path.join(INTRO_DIR, "intro_cuts.json"), encoding="utf-8"))
CUTS = [(c["name"], c["t0"], c["t1"], c["crop"]) for c in CFG["cuts"]]

# Tap 1 main interview grade (female guest preset) - BEFORE reference only
MAIN_GRADE = (
    "curves=m='0/0 0.12/0.048 0.35/0.368 0.65/0.695 0.88/0.920 1/1',"
    "eq=saturation=1.07:contrast=1.00:brightness=0.012:gamma=1.025,"
    "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.015:gm=-0.006:bm=-0.003:rh=0.008:gh=-0.003:bh=0.002"
)

# Tap 1 cinematic intro grade: the healthy rosy female base, with the Tap 2 documentary feel
# (a touch deeper shadows, cool-slate shadows, warm skin highlights). Never pale or blue on skin.
INTRO_GRADE = (
    "curves=m='0/0 0.12/0.040 0.35/0.350 0.65/0.683 0.88/0.915 1/1',"
    "eq=saturation=1.06:contrast=1.05:brightness=0.006:gamma=1.00,"
    "colorbalance=rs=-0.010:gs=0.001:bs=0.014:rm=0.017:gm=-0.005:bm=-0.006:rh=0.012:gh=0.001:bh=-0.006"
)

# Harmonious, ultra-natural slimming strengths (zero distortion!)
FACE_SLIM_STRENGTH = 0.026
CHIN_LIFT_STRENGTH = 0.018
NECK_SLIM_STRENGTH = 0.022
BODY_SLIM_STRENGTH = 0.028
ARM_SLIM_STRENGTH = 0.045


def find_led_x(rgb_frame):
    x_lo, x_hi = 120, int(SW * 0.60)
    top_strip = rgb_frame[0:200, x_lo:x_hi, :].astype(np.float32).mean(axis=(0, 2))
    return x_lo + int(np.argmax(top_strip))


def detect_face_landmarks(bgr_full, detector, facemark, prev_pts):
    small = cv2.resize(bgr_full, (SW // 2, SH // 2), interpolation=cv2.INTER_AREA)
    _, faces = detector.detect(small)
    if faces is None or len(faces) == 0:
        return prev_pts

    best = None
    best_area = 0.0
    for f in faces:
        fx, fy, fw, fh = f[0] * 2.0, f[1] * 2.0, f[2] * 2.0, f[3] * 2.0
        cx, cy = fx + fw * 0.5, fy + fh * 0.5
        if 0.25 * SW <= cx <= 0.75 * SW and 0.05 * SH <= cy <= 0.60 * SH:
            if fw * fh > best_area:
                best_area = fw * fh
                best = np.array([[int(round(fx)), int(round(fy)), int(round(fw)), int(round(fh))]], dtype=np.int32)
    if best is None:
        return prev_pts

    ok, landmarks = facemark.fit(bgr_full, best)
    if not ok or len(landmarks) == 0:
        return prev_pts
    pts = np.asarray(landmarks[0], dtype=np.float32).reshape(-1, 2)
    if len(pts) != 68:
        return prev_pts
    return pts


def detect_foreground_arm_profile(rgb_grid, cx_body_g, cy_chin_g, fw_g, fh_g, prev_arm):
    x_min = max(0, int(round(cx_body_g + 0.72 * fw_g)))
    x_max = min(GW - 25, int(round(cx_body_g + 3.10 * fw_g)))
    y_min = max(0, int(round(cy_chin_g + 0.10 * fh_g)))
    y_max = GH - 2
    if x_max <= x_min + 12 or y_max <= y_min + 20:
        return prev_arm

    roi = rgb_grid[y_min:y_max, x_min:x_max]
    ycrcb = cv2.cvtColor(roi, cv2.COLOR_RGB2YCrCb)
    Y, Cr, Cb = ycrcb[:, :, 0], ycrcb[:, :, 1], ycrcb[:, :, 2]
    mask = ((Y > 70) & (Cr >= 133) & (Cr <= 176) & (Cb >= 77) & (Cb <= 127)).astype(np.uint8) * 255

    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k_open)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k_close)

    n_lbl, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n_lbl <= 1:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    best_idx = 1 + int(np.argmax(areas))
    if areas[best_idx - 1] < 240:
        return None

    blob = (labels == best_idx)
    ys, _ = np.where(blob)
    yb0, yb1 = int(ys.min()), int(ys.max())
    y_forearm_start = yb0 + int(0.22 * (yb1 - yb0))
    if yb1 - y_forearm_start < 8:
        return None

    row_cx = np.full(GH, np.nan, dtype=np.float32)
    row_hw = np.full(GH, np.nan, dtype=np.float32)
    for ry in range(y_forearm_start, yb1 + 1):
        cols = np.where(blob[ry])[0]
        if len(cols) >= 4:
            gy_abs = y_min + ry
            row_cx[gy_abs] = x_min + 0.5 * (float(cols.min()) + float(cols.max()))
            row_hw[gy_abs] = max(4.0, 0.5 * float(cols.max() - cols.min()))

    valid = ~np.isnan(row_cx)
    if np.sum(valid) < 6:
        return None
    idx_valid = np.where(valid)[0]
    row_cx[idx_valid[0]:idx_valid[-1] + 1] = np.interp(
        np.arange(idx_valid[0], idx_valid[-1] + 1), idx_valid, row_cx[idx_valid]
    )
    row_hw[idx_valid[0]:idx_valid[-1] + 1] = np.interp(
        np.arange(idx_valid[0], idx_valid[-1] + 1), idx_valid, row_hw[idx_valid]
    )

    k = np.ones(7, dtype=np.float32) / 7.0
    s0, s1 = int(idx_valid[0]), int(idx_valid[-1]) + 1
    row_cx[s0:s1] = np.convolve(np.pad(row_cx[s0:s1], (3, 3), mode="edge"), k, mode="valid")
    row_hw[s0:s1] = np.convolve(np.pad(row_hw[s0:s1], (3, 3), mode="edge"), k, mode="valid")

    if prev_arm is not None:
        _, _, prev_cx, prev_hw = prev_arm
        both = valid & (~np.isnan(prev_cx))
        row_cx[both] = 0.25 * row_cx[both] + 0.75 * prev_cx[both]
        row_hw[both] = 0.25 * row_hw[both] + 0.75 * prev_hw[both]

    return (s0, s1 - 1, row_cx, row_hw)


def build_warp_grid(pts, cx_body, cy_chin, fw, fh, x_led, arm_prof, gx, gy):
    sx = GW / SW
    sy = GH / SH
    p = pts.copy()
    p[:, 0] *= sx
    p[:, 1] *= sy
    cx_b = cx_body * sx
    cy_c = cy_chin * sy
    fw_g = fw * sx
    fh_g = fh * sy
    led_g = x_led * sx

    dx = np.zeros((GH, GW), dtype=np.float32)
    dy = np.zeros((GH, GW), dtype=np.float32)

    # 1) Gentle Natural Face & Jawline Contour (wide organic Gaussian)
    r_jaw = max(10.0, 0.62 * fw_g)
    r2_jaw = r_jaw * r_jaw
    amp_jaw = FACE_SLIM_STRENGTH * fw_g
    for idx in [3, 4, 5, 6]:
        lx, ly = float(p[idx, 0]), float(p[idx, 1])
        w = np.exp(-((gx - lx) ** 2 + (gy - ly) ** 2) / (2.0 * r2_jaw))
        dx -= w * amp_jaw * 0.45
    for idx in [10, 11, 12, 13]:
        rx, ry = float(p[idx, 0]), float(p[idx, 1])
        w = np.exp(-((gx - rx) ** 2 + (gy - ry) ** 2) / (2.0 * r2_jaw))
        dx += w * amp_jaw * 0.45

    # 2) Subtle Chin Lift (pts[7, 8, 9] only, wide radius — zero pointy chin!)
    r_chin = max(8.0, 0.46 * fw_g)
    r2_chin = r_chin * r_chin
    amp_chin = CHIN_LIFT_STRENGTH * fh_g
    for idx in [7, 8, 9]:
        kx, ky = float(p[idx, 0]), float(p[idx, 1])
        w = np.exp(-((gx - kx) ** 2 + (gy - ky) ** 2) / (2.0 * r2_chin))
        dy += w * amp_chin * 0.45

    # Wide protection zone over eyes, nose, and mouth
    eye_nose_mouth = np.vstack([p[27:36], p[36:48], p[48:68]])
    feat_cx = float(np.mean(eye_nose_mouth[:, 0]))
    feat_cy = float(np.mean(eye_nose_mouth[:, 1]))
    rx_prot = max(8.0, 0.36 * fw_g)
    ry_prot = max(8.0, 0.34 * fh_g)
    protect = np.exp(-(((gx - feat_cx) / rx_prot) ** 2 + ((gy - feat_cy) / ry_prot) ** 2) * 1.15)
    face_mask = 1.0 - np.clip(protect * 0.96, 0.0, 0.96)
    dx *= face_mask
    dy *= face_mask

    # 3) Subtle Seamless Neck Contour
    cx_neck = 0.5 * (float(p[8, 0]) + float(p[30, 0]))
    neck_yc = cy_c + 0.35 * fh_g
    neck_hy = max(6.0, 0.34 * fh_g)
    wy_neck = np.exp(-0.5 * ((gy - neck_yc) / neck_hy) ** 2)
    nx_norm = (gx - cx_neck) / max(8.0, 0.50 * fw_g)
    dx += nx_norm * np.exp(-0.60 * (nx_norm ** 2)) * (NECK_SLIM_STRENGTH * fw_g * 1.8) * wy_neck

    # 4) Harmonious Body / Shoulders / Torso Slimming
    y_start = cy_c + 0.38 * fh_g
    y_ramp = np.clip((gy - y_start) / max(8.0, 0.58 * fh_g), 0.0, 1.0)
    y_ramp = 0.5 - 0.5 * np.cos(np.pi * y_ramp)
    norm_x = (gx - cx_b) / max(15.0, 1.90 * fw_g)
    dx += norm_x * np.exp(-0.55 * (norm_x ** 2)) * (BODY_SLIM_STRENGTH * fw_g * 2.0) * y_ramp

    # 5) Subtle Foreground Forearm Polish
    if arm_prof is not None:
        s0, s1, row_cx, row_hw = arm_prof
        arm_dx = np.zeros((GH, GW), dtype=np.float32)
        for ry in range(s0, s1 + 1):
            acx = row_cx[ry]
            ahw = row_hw[ry]
            if np.isnan(acx) or np.isnan(ahw):
                continue
            anorm = (gx[ry] - acx) / max(5.0, 1.20 * ahw)
            arm_dx[ry] = anorm * np.exp(-0.65 * (anorm ** 2)) * (ARM_SLIM_STRENGTH * ahw * 1.9)
        if s1 - s0 > 6:
            feather = np.ones(s1 - s0 + 1, dtype=np.float32)
            fl = min(8, (s1 - s0) // 3)
            feather[:fl] = np.linspace(0.0, 1.0, fl)
            arm_dx[s0:s1 + 1] *= feather[:, None]
        dx += arm_dx

    # 6) Narrow LED Notch Protection (only in upper 72% where LED strip is visible)
    led_y_mask = np.clip((0.72 * GH - gy) / 18.0, 0.0, 1.0)
    led_notch = 1.0 - led_y_mask * np.exp(-0.5 * ((gx - led_g) / 7.5) ** 2)
    dx *= led_notch
    dy *= led_notch

    dx_full = cv2.resize(dx * (SW / GW), (SW, SH), interpolation=cv2.INTER_CUBIC)
    dy_full = cv2.resize(dy * (SH / GH), (SW, SH), interpolation=cv2.INTER_CUBIC)
    return dx_full, dy_full


def main():
    detector = cv2.FaceDetectorYN.create(YUNET_PATH, "", (SW // 2, SH // 2), 0.65, 0.3, 5000)
    facemark = cv2.face.createFacemarkLBF()
    facemark.loadModel(LBF_PATH)

    gx, gy = np.meshgrid(np.arange(GW, dtype=np.float32), np.arange(GH, dtype=np.float32))
    base_x, base_y = np.meshgrid(np.arange(SW, dtype=np.float32), np.arange(SH, dtype=np.float32))

    comparison_rows = []

    for cut_idx, (name, t0, t1, cut_crop_expr) in enumerate(CUTS):
        n_frames = int(round((t1 - t0) * FPS))
        out_mp4 = os.path.join(INTRO_DIR, f"{name}_slim.mp4")

        vf_in = f"{cut_crop_expr},{INTRO_GRADE},scale={SW}:{SH}:flags=lanczos,setsar=1"
        dec = subprocess.Popen([
            "ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", SRC_MP4,
            "-frames:v", str(n_frames), "-vf", vf_in,
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
        ], stdout=subprocess.PIPE)

        enc = subprocess.Popen([
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{SW}x{SH}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
            "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "14", "-b:v", "0", "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-an", out_mp4
        ], stdin=subprocess.PIPE)

        frame_bytes = SW * SH * 3
        ema_pts = None
        ema_cx_body = None
        ema_cy_chin = None
        ema_fw = None
        ema_fh = None
        ema_arm = None
        x_led = 830
        mid_f = n_frames // 2
        saved_after = None

        for fi in range(n_frames):
            raw = dec.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                break
            rgb = np.frombuffer(raw, dtype=np.uint8).reshape(SH, SW, 3)
            if fi == 0:
                x_led = find_led_x(rgb)
                print(f"  {name}: detected LED x={x_led}px, processing {n_frames} frames...", flush=True)

            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            pts = detect_face_landmarks(bgr, detector, facemark, ema_pts)

            if pts is not None:
                ema_pts = pts.copy() if ema_pts is None else (0.25 * pts + 0.75 * ema_pts)

                fw = float(np.linalg.norm(ema_pts[16] - ema_pts[0]))
                mid_brow = 0.5 * (ema_pts[21] + ema_pts[22])
                fh = float(np.linalg.norm(ema_pts[8] - mid_brow))
                cx_b = float(ema_pts[30, 0])
                cy_c = float(ema_pts[8, 1])

                ema_fw = fw if ema_fw is None else (0.15 * fw + 0.85 * ema_fw)
                ema_fh = fh if ema_fh is None else (0.15 * fh + 0.85 * ema_fh)
                ema_cx_body = cx_b if ema_cx_body is None else (0.08 * cx_b + 0.92 * ema_cx_body)
                ema_cy_chin = cy_c if ema_cy_chin is None else (0.12 * cy_c + 0.88 * ema_cy_chin)

                rgb_grid = cv2.resize(rgb, (GW, GH), interpolation=cv2.INTER_AREA)
                ema_arm = detect_foreground_arm_profile(
                    rgb_grid, ema_cx_body * (GW / SW), ema_cy_chin * (GH / SH),
                    ema_fw * (GW / SW), ema_fh * (GH / SH), ema_arm
                )

                dx_full, dy_full = build_warp_grid(
                    ema_pts, ema_cx_body, ema_cy_chin, ema_fw, ema_fh, x_led, ema_arm, gx, gy
                )
                slim_rgb = cv2.remap(rgb, base_x + dx_full, base_y + dy_full, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            else:
                slim_rgb = rgb

            if cut_idx < 4 and fi == mid_f:
                saved_after = slim_rgb.copy()

            enc.stdin.write(slim_rgb.tobytes())

        dec.stdout.close()
        dec.wait()
        enc.stdin.close()
        rc = enc.wait()
        assert rc == 0, f"NVENC failed for {name}"
        print(f"  [OK] {out_mp4}", flush=True)

        if cut_idx < 4 and saved_after is not None:
            mid_t = t0 + mid_f / FPS
            vf_unslim = f"{UNSLIM_CROP_EXPR},{MAIN_GRADE},scale=960:540:flags=lanczos,setsar=1"
            raw_before = subprocess.check_output([
                "ffmpeg", "-v", "error", "-ss", f"{mid_t:.3f}", "-i", SRC_MP4,
                "-frames:v", "1", "-vf", vf_unslim, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
            ])
            before_im = Image.fromarray(np.frombuffer(raw_before, dtype=np.uint8).reshape(540, 960, 3), "RGB")
            after_im = Image.fromarray(saved_after, "RGB").resize((960, 540), Image.Resampling.LANCZOS)
            row = Image.new("RGB", (1920, 540))
            row.paste(before_im, (0, 0))
            row.paste(after_im, (960, 0))
            d = ImageDraw.Draw(row)
            d.rectangle([0, 0, 340, 34], fill=(0, 0, 0))
            d.text((10, 8), f"{name} MAIN GRADE (Unslimmed)", fill=(255, 220, 100))
            d.rectangle([960, 0, 1390, 34], fill=(0, 0, 0))
            d.text((970, 8), f"{name} INTRO GRADE (Gentle Natural Slim)", fill=(120, 255, 140))
            comparison_rows.append(row)

    if comparison_rows:
        sheet = Image.new("RGB", (1920, 540 * len(comparison_rows)))
        for idx, r in enumerate(comparison_rows):
            sheet.paste(r, (0, idx * 540))
        cmp_path = os.path.join(INTRO_DIR, "slimming_before_after.jpg")
        sheet.save(cmp_path, quality=92)
        print(f"[DONE] Saved Before/After slimming check -> {cmp_path}")


if __name__ == "__main__":
    main()
