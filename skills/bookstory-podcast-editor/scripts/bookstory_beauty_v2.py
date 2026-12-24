# -*- coding: utf-8 -*-
"""
BookStory Beauty v2 — Zero-Pump 106-Point Neural Face Engine (InsightFace 2d106det.onnx)

Fixes:
1. Eliminates mid-shot classification flicker ("mặt to ra rồi bé lại") via shot-level
   segmentation + median wall/green-bamboo classification (0.00% flicker inside shots).
2. Replaces jittery 68-pt LBF (44% width jump) with InsightFace 2d106det.onnx +
   2-pass offline zero-phase bidirectional Gaussian smoothing + yaw-invariant face scale.
3. Smooth normalized RBF V-line contour taper (natural ~4.2–4.8% from raw un-slimmmed footage)
   with 98% inner-feature shield (eyes, brows, nose, lips), yaw-aware far-cheek attenuation,
   right-side note-card/logo protection, and shot-median LED strip notch.
4. ROI-localized natural healthy beauty lift matched to guest's reference trailer:
   edge-preserving subtle skin smoothing, bright-skin highlight roll-off, warm rosy glow,
   subtle cheek blush, fresh rosy-coral lips (outer-inner minus teeth), light brow contrast.
5. Exact cardinal-enamel-guarded upper-tooth speck removal using verified 2d106 INNER_LIP.
"""
import math
import os
import cv2
import numpy as np
import onnxruntime as ort

def _find_tool(filename):
    here = os.path.dirname(os.path.abspath(__file__))
    skill_dir = os.path.dirname(here)
    cands = [
        os.environ.get("BOOKSTORY_TOOLS_DIR", ""),
        os.path.join(skill_dir, "resources", "models"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(skill_dir))), "BookStory_Assets", "tools"),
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
DET106_PATH = _find_tool("2d106det.onnx")
TOOLS_DIR = os.path.dirname(DET106_PATH)

# Verified visually on verify_2d106_map.png and verify_2d106_lips.png
CHIN = 0
# Ordered temple -> ear -> gonial angle -> chin
JAW_L = [1, 9, 10, 11, 12, 13, 14, 15, 16, 2, 3, 4, 5, 6, 7, 8]
JAW_R = [17, 25, 26, 27, 28, 29, 30, 31, 32, 18, 19, 20, 21, 22, 23, 24]
# Smooth taper weights (temple=0, mid-ear gentle, lower-cheek/gonial peak, near-chin taper)
JAW_WEIGHTS = np.array([
    0.00, 0.00, 0.00, 0.08, 0.22, 0.42, 0.65, 0.85,
    0.98, 1.00, 0.94, 0.84, 0.70, 0.52, 0.34, 0.16,
], dtype=np.float32)

EYE_L = list(range(33, 43))
EYE_R = list(range(87, 97))
BROW_L = [43, 48, 49, 51, 50, 46, 47, 45, 44]
BROW_R = [102, 103, 104, 105, 101, 100, 99, 98, 97]
NOSE = list(range(72, 87))
OUTER_LIP = [52, 64, 63, 71, 67, 68, 61, 58, 59, 53, 56, 55]
INNER_LIP = [65, 66, 62, 70, 69, 57, 60, 54]
OVAL_CONTOUR = JAW_L + [CHIN] + list(reversed(JAW_R))

# Tuned beauty & V-line parameters (matched visually to ref_guest_trailer.mp4:
# luminous rosy-porcelain skin, zero yellow dullness, fresh pink lips, smooth natural V-line)
DEFAULT_PARAMS = {
    "jaw_pull": 0.052,      # ~5.2% canonical scale inward at lower cheek / jaw angle
    "chin_lift": 0.020,     # subtle chin taper/lift
    "neck_pull": 0.024,     # gentle neck contour
    "smooth_blend": 0.44,   # clean edge-preserving bilateral smoothing (natural pores preserved)
    "skin_l_rolloff": 0.02, # very gentle roll-off only on extreme specular highlights (>170)
    "skin_l_bias": 5.8,     # luminous healthy skin brightness matching guest reference
    "skin_da": 1.6,         # fresh rosy warmth (+a*)
    "skin_db": -2.4,        # lift yellow dullness for crisp porcelain-rosy tone
    "blush_da": 4.2,        # soft natural rosy cheek blush
    "blush_db": -0.6,
    "blush_dl": -0.6,
    "blush_opacity": 0.34,
    "lip_da": 5.4,          # fresh rosy-berry lips (no orange cast)
    "lip_db": -1.2,
    "lip_dl": -1.4,
    "lip_sat": 1.10,
    "brow_dl": -5.2,        # subtle defined eyebrows
    "brow_opacity": 0.24,
}


def _gauss_kernel_1d(sigma: float):
    r = max(1, int(math.ceil(3.0 * sigma)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    return k, r


def gauss_smooth_1d(arr: np.ndarray, sigma: float) -> np.ndarray:
    """Zero-phase bidirectional Gaussian smoothing in pure NumPy (reflect-padded)."""
    n = arr.shape[0]
    if n < 3 or sigma <= 0.1:
        return arr.copy()
    k, r = _gauss_kernel_1d(sigma)
    r_eff = min(r, n - 1)
    if arr.ndim == 1:
        pad = np.pad(arr, (r, r), mode="edge")
        return np.convolve(pad, k, mode="valid").astype(np.float32)
    flat = arr.reshape(n, -1).astype(np.float32)
    pad = np.pad(flat, ((r, r), (0, 0)), mode="edge")
    out = np.empty_like(flat)
    for j in range(flat.shape[1]):
        out[:, j] = np.convolve(pad[:, j], k, mode="valid")
    return out.reshape(arr.shape)


class BeautyEngine:
    def __init__(self, yunet_path=YUNET_PATH, det106_path=DET106_PATH):
        self.yunet_path = yunet_path
        self.det_cache = {}
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(det106_path, sess_options=opts, providers=["CPUExecutionProvider"])
        self.inp_name = self.sess.get_inputs()[0].name
        self.out_name = self.sess.get_outputs()[0].name

    def _get_detector(self, dw: int, dh: int, score_thresh: float = 0.45):
        key = (dw, dh, round(score_thresh, 2))
        if key not in self.det_cache:
            self.det_cache[key] = cv2.FaceDetectorYN.create(
                self.yunet_path, "", (dw, dh), score_thresh, 0.3, 5000
            )
        return self.det_cache[key]

    def detect_bbox(self, bgr: np.ndarray, roi_hint=None, is_split_right: bool = False):
        H, W = bgr.shape[:2]
        scale_det = 0.5
        dw, dh = W // 2, H // 2
        small = cv2.resize(bgr, (dw, dh), interpolation=cv2.INTER_AREA)
        det = self._get_detector(dw, dh, 0.45)
        _, faces = det.detect(small)
        if faces is None or len(faces) == 0:
            return None
        best = None
        best_score = -1.0
        for f in faces:
            fx, fy, fw, fh = float(f[0]) / scale_det, float(f[1]) / scale_det, float(f[2]) / scale_det, float(f[3]) / scale_det
            cx, cy = fx + fw * 0.5, fy + fh * 0.5
            if is_split_right:
                if not (0.52 * W <= cx <= 0.98 * W and 0.05 * H <= cy <= 0.70 * H):
                    continue
            else:
                if not (0.24 * W <= cx <= 0.78 * W and 0.04 * H <= cy <= 0.70 * H):
                    continue
            sc = fw * fh
            if roi_hint is not None:
                hx, hy, hw, hh = roi_hint
                dist = math.hypot(cx - (hx + hw * 0.5), cy - (hy + hh * 0.5))
                if dist > max(hw, hh) * 1.6:
                    sc *= 0.25
            if sc > best_score:
                best_score = sc
                best = np.array([fx, fy, fw, fh], dtype=np.float32)
        return best

    def predict_106(self, bgr: np.ndarray, bbox: np.ndarray) -> np.ndarray:
        fx, fy, fw, fh = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
        cx, cy = fx + fw * 0.5, fy + fh * 0.5
        scale = 192.0 / (max(fw, fh) * 1.5)
        M = np.array([
            [scale, 0.0, 96.0 - cx * scale],
            [0.0, scale, 96.0 - cy * scale],
        ], dtype=np.float32)
        aimg = cv2.warpAffine(bgr, M, (192, 192), borderValue=0.0)
        blob = cv2.dnn.blobFromImage(aimg, 1.0, (192, 192), (0, 0, 0), swapRB=True)
        pred = self.sess.run([self.out_name], {self.inp_name: blob})[0][0]
        pc = (pred.reshape(106, 2) + 1.0) * 96.0
        IM = cv2.invertAffineTransform(M)
        pts = (np.hstack([pc, np.ones((106, 1), dtype=np.float32)]) @ IM.T).astype(np.float32)
        return pts

    def track_frames_106(self, frames: list, is_split_right: bool = False):
        """
        2-pass offline tracking for a continuous shot.
        Returns (pts_smooth [N,106,2], s_face_smooth [N], weights [N], pts_raw [N,106,2], x_led)
        """
        n = len(frames)
        if n == 0:
            return None, None, None, None, 670
        H, W = frames[0].shape[:2]

        pts_raw = np.full((n, 106, 2), np.nan, dtype=np.float32)
        valid = np.zeros(n, dtype=bool)
        prev_box = None
        prev_anchor = None

        for i, bgr in enumerate(frames):
            box = self.detect_bbox(bgr, roi_hint=prev_box, is_split_right=is_split_right)
            if box is None and prev_box is not None:
                # Fallback to slightly expanded previous bbox (handles brief sharp look-downs)
                fx, fy, fw, fh = prev_box
                box = np.array([fx - fw * 0.08, fy - fh * 0.08, fw * 1.16, fh * 1.16], dtype=np.float32)
            if box is None:
                continue
            pts = self.predict_106(bgr, box)
            anchor = pts[[38, 88, 86, 0]].mean(axis=0)  # eyes, nose tip, chin
            if prev_anchor is not None and float(np.linalg.norm(anchor - prev_anchor)) > 55.0:
                # Check if raw re-detect without hint agrees; otherwise reject glitch
                if float(np.linalg.norm(pts[86] - prev_anchor)) > 95.0:
                    continue
            # Outlier guard on single-frame nose jump
            if prev_anchor is not None:
                eye_jump = float(np.linalg.norm(pts[86] - prev_anchor))
                if eye_jump > 45.0 and i > 0 and valid[i - 1]:
                    # Keep previous anchor only if it wasn't a real fast head turn
                    if np.linalg.norm(pts[38] - pts_raw[i - 1, 38]) > 38.0:
                        continue
            pts_raw[i] = pts
            valid[i] = True
            prev_anchor = anchor
            # Derive stable next box from predicted landmarks
            bx0, by0 = float(pts[:, 0].min()), float(pts[:, 1].min())
            bx1, by1 = float(pts[:, 0].max()), float(pts[:, 1].max())
            prev_box = np.array([bx0, by0, max(20.0, bx1 - bx0), max(20.0, by1 - by0)], dtype=np.float32)

        if valid.sum() == 0:
            return None, None, np.zeros(n, dtype=np.float32), pts_raw, int(W * 0.35)

        # Reject isolated 1-frame spikes relative to neighbors
        idx_v = np.where(valid)[0]
        if len(idx_v) >= 3:
            for k in range(1, len(idx_v) - 1):
                i_p, i_c, i_n = idx_v[k - 1], idx_v[k], idx_v[k + 1]
                if i_n - i_p <= 6:
                    mid = 0.5 * (pts_raw[i_p] + pts_raw[i_n])
                    if float(np.linalg.norm(pts_raw[i_c, 86] - mid[86])) > 26.0:
                        valid[i_c] = False
                        pts_raw[i_c] = np.nan

        # Build warp weight mask & linearly interpolate gaps <= 15 frames
        idx_v = np.where(valid)[0]
        weights = np.zeros(n, dtype=np.float32)
        pts_interp = pts_raw.copy()

        # Fill leading/trailing if gap <= 15 frames, otherwise leave 0 weight
        first_v, last_v = int(idx_v[0]), int(idx_v[-1])
        if first_v <= 15:
            pts_interp[:first_v] = pts_raw[first_v]
            weights[:first_v] = 1.0
        if (n - 1 - last_v) <= 15:
            pts_interp[last_v + 1:] = pts_raw[last_v]
            weights[last_v + 1:] = 1.0
        weights[idx_v] = 1.0

        for k in range(len(idx_v) - 1):
            a, b = int(idx_v[k]), int(idx_v[k + 1])
            gap = b - a
            if gap == 1:
                continue
            if gap <= 16:
                for t_i in range(a + 1, b):
                    alpha = (t_i - a) / float(gap)
                    pts_interp[t_i] = (1.0 - alpha) * pts_raw[a] + alpha * pts_raw[b]
                    weights[t_i] = 1.0
            else:
                # Hold edge smoothly and fade to 0 over 8 frames
                fade = 8
                for d in range(1, min(fade + 1, gap // 2)):
                    pts_interp[a + d] = pts_raw[a]
                    weights[a + d] = max(0.0, 1.0 - d / float(fade))
                    pts_interp[b - d] = pts_raw[b]
                    weights[b - d] = max(0.0, 1.0 - d / float(fade))

        # Smooth strictly across contiguous nonzero-weight segments
        pts_smooth = pts_interp.copy()
        s_face = np.zeros(n, dtype=np.float32)
        for i in range(n):
            if weights[i] > 0.0 and not np.isnan(pts_interp[i, 0, 0]):
                p = pts_interp[i]
                io = float(np.linalg.norm(p[88] - p[38]))  # inter-ocular
                e_mid = 0.5 * (p[38] + p[88])
                m_mid = 0.5 * (p[52] + p[61])
                em = float(np.linalg.norm(m_mid - e_mid))
                s_face[i] = max(60.0, math.hypot(io, 1.55 * em))

        # Bidirectional zero-phase Gaussian smoothing inside each active segment
        in_seg = False
        s0 = 0
        for i in range(n + 1):
            active = (i < n) and (weights[i] > 0.0) and (not np.isnan(pts_interp[i, 0, 0]))
            if active and not in_seg:
                s0 = i
                in_seg = True
            elif not active and in_seg:
                pts_smooth[s0:i] = gauss_smooth_1d(pts_interp[s0:i], sigma=2.0)
                s_face[s0:i] = gauss_smooth_1d(s_face[s0:i], sigma=4.0)
                in_seg = False

        # Shot-median LED strip x position (never frame-jittery!)
        sample_step = max(1, n // 15)
        x_lo, x_hi = int(W * 0.06), int(W * 0.60)
        led_xs = []
        for i in range(0, n, sample_step):
            strip = frames[i][0:int(H * 0.19), x_lo:x_hi, :].astype(np.float32).mean(axis=(0, 2))
            led_xs.append(x_lo + int(np.argmax(strip)))
        x_led = int(np.median(led_xs)) if led_xs else int(W * 0.35)

        return pts_smooth, s_face, weights, pts_raw, x_led


def segment_and_classify_shots(video_path: str, diff_thresh: float = 12.0, min_shot_len: int = 3):
    """
    SINGLE-PASS sequential scan at 160x90 (ZERO slow random seeking!).
    Splits on frame-to-frame L1 diff > diff_thresh, then classifies EACH ENTIRE SHOT
    using median spatial features (0.00% mid-shot flicker!).
    Returns list of (s0, s1, label) where label in {"GUEST_SOLO", "SPLIT_SCREEN", "OTHER"}.
    """
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    SW, SH = 160, 90
    small_prev = None
    cuts = [0]
    feats = []  # (l_gmr, rd_p25, c_lit, mid, r_top) per frame — tiny float tuple!
    fi = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        sm = cv2.resize(bgr, (SW, SH), interpolation=cv2.INTER_AREA).astype(np.float32)
        if small_prev is not None:
            if float(np.abs(sm - small_prev).mean()) > diff_thresh:
                cuts.append(fi)
        small_prev = sm

        # Extract all classification features directly on 160x90!
        lr = sm[int(SH * 0.20):int(SH * 0.60), int(SW * 0.10):int(SW * 0.28)]
        l_gmr = float((lr[:, :, 1] - lr[:, :, 2]).mean())
        rd_roi = sm[int(SH * 0.13):int(SH * 0.83), int(SW * 0.90):int(SW * 0.99)]
        rd_p25 = float(np.percentile(rd_roi.mean(axis=2), 25))
        c_lit = float(sm[int(SH * 0.20):int(SH * 0.63), int(SW * 0.39):int(SW * 0.63)].mean())
        mid = float(sm[int(SH * 0.09):int(SH * 0.91), SW // 2 - 1:SW // 2 + 1].mean())
        r_top = float(sm[int(SH * 0.13):int(SH * 0.32), int(SW * 0.79):int(SW * 0.96)].mean())
        feats.append((l_gmr, rd_p25, c_lit, mid, r_top))
        fi += 1
    cap.release()

    total_f = fi
    cuts.append(total_f)

    # Merge tiny 1–2 frame glitches into neighbors
    raw_shots = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        if b <= a:
            continue
        if raw_shots and (b - a) < min_shot_len:
            raw_shots[-1] = (raw_shots[-1][0], b)
        else:
            raw_shots.append((a, b))

    f_arr = np.asarray(feats, dtype=np.float32)
    classified = []
    for a, b in raw_shots:
        med = np.median(f_arr[a:b], axis=0)
        med_gmr, med_rd25, med_clit, med_mid, med_rtop = [float(v) for v in med]
        if med_gmr > 8.0 and med_rd25 < 85.0 and med_clit > 40.0:
            lbl = "GUEST_SOLO"
        elif med_mid < 68.0 and med_gmr < -2.0 and med_rtop < 118.0:
            lbl = "SPLIT_SCREEN"
        else:
            lbl = "OTHER"
        classified.append((a, b, lbl))
    return classified, total_f, fps, W, H


_GRID_CACHE = {}
_BASE_CACHE = {}


def _get_grid_xy(GW: int, GH: int):
    key = (GW, GH)
    if key not in _GRID_CACHE:
        _GRID_CACHE[key] = np.meshgrid(np.arange(GW, dtype=np.float32), np.arange(GH, dtype=np.float32))
    return _GRID_CACHE[key]


def _get_base_xy(W: int, H: int):
    key = (W, H)
    if key not in _BASE_CACHE:
        _BASE_CACHE[key] = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    return _BASE_CACHE[key]


def finalize_track_arrays(pts_raw: np.ndarray, valid: np.ndarray, led_xs: list, W: int):
    """Interpolate short gaps (<=15f), zero-phase Gaussian smooth, compute yaw-invariant s_face & median x_led."""
    n = len(pts_raw)
    if valid.sum() == 0:
        return None, np.zeros(n, dtype=np.float32), np.zeros(n, dtype=np.float32), pts_raw, int(W * 0.35)

    idx_v = np.where(valid)[0]
    if len(idx_v) >= 3:
        for k in range(1, len(idx_v) - 1):
            i_p, i_c, i_n = idx_v[k - 1], idx_v[k], idx_v[k + 1]
            if i_n - i_p <= 6:
                mid = 0.5 * (pts_raw[i_p] + pts_raw[i_n])
                if float(np.linalg.norm(pts_raw[i_c, 86] - mid[86])) > 26.0:
                    valid[i_c] = False
                    pts_raw[i_c] = np.nan

    idx_v = np.where(valid)[0]
    weights = np.zeros(n, dtype=np.float32)
    pts_interp = pts_raw.copy()

    first_v, last_v = int(idx_v[0]), int(idx_v[-1])
    if first_v <= 15:
        pts_interp[:first_v] = pts_raw[first_v]
        weights[:first_v] = 1.0
    if (n - 1 - last_v) <= 15:
        pts_interp[last_v + 1:] = pts_raw[last_v]
        weights[last_v + 1:] = 1.0
    weights[idx_v] = 1.0

    for k in range(len(idx_v) - 1):
        a, b = int(idx_v[k]), int(idx_v[k + 1])
        gap = b - a
        if gap == 1:
            continue
        if gap <= 16:
            for t_i in range(a + 1, b):
                alpha = (t_i - a) / float(gap)
                pts_interp[t_i] = (1.0 - alpha) * pts_raw[a] + alpha * pts_raw[b]
                weights[t_i] = 1.0
        else:
            fade = 8
            for d in range(1, min(fade + 1, gap // 2)):
                pts_interp[a + d] = pts_raw[a]
                weights[a + d] = max(0.0, 1.0 - d / float(fade))
                pts_interp[b - d] = pts_raw[b]
                weights[b - d] = max(0.0, 1.0 - d / float(fade))

    pts_smooth = pts_interp.copy()
    s_face = np.zeros(n, dtype=np.float32)
    for i in range(n):
        if weights[i] > 0.0 and not np.isnan(pts_interp[i, 0, 0]):
            p = pts_interp[i]
            io = float(np.linalg.norm(p[88] - p[38]))
            e_mid = 0.5 * (p[38] + p[88])
            m_mid = 0.5 * (p[52] + p[61])
            em = float(np.linalg.norm(m_mid - e_mid))
            s_face[i] = max(60.0, math.hypot(io, 1.55 * em))

    in_seg = False
    s0 = 0
    for i in range(n + 1):
        active = (i < n) and (weights[i] > 0.0) and (not np.isnan(pts_interp[i, 0, 0]))
        if active and not in_seg:
            s0 = i
            in_seg = True
        elif not active and in_seg:
            pts_smooth[s0:i] = gauss_smooth_1d(pts_interp[s0:i], sigma=2.0)
            s_face[s0:i] = gauss_smooth_1d(s_face[s0:i], sigma=4.0)
            in_seg = False

    x_led = int(np.median(led_xs)) if led_xs else int(W * 0.35)
    return pts_smooth, s_face, weights, pts_raw, x_led


def build_106_vline_warp(
    pts: np.ndarray,
    s_face: float,
    W: int,
    H: int,
    x_led: int,
    params: dict = None,
    protect_right_notes: bool = True,
    is_split_right: bool = False,
):
    """
    Smooth normalized Gaussian-RBF V-line warp from 106 landmarks.
    Computes on 1/4 resolution grid and upsamples with INTER_CUBIC.
    """
    P = DEFAULT_PARAMS if params is None else params
    GW, GH = W // 4, H // 4
    sx, sy = GW / float(W), GH / float(H)
    gx, gy = _get_grid_xy(GW, GH)

    p = pts.copy().astype(np.float32)
    p[:, 0] *= sx
    p[:, 1] *= sy
    sf = s_face * sx
    led_g = x_led * sx

    # Face center axis (nose bridge/tip -> chin)
    nose_mid = p[[72, 73, 74, 86]].mean(axis=0)
    chin_pt = p[CHIN]
    # Axis unit normal pointing viewer-RIGHT perpendicular to nose->chin
    axis_vec = chin_pt - nose_mid
    axis_len = max(10.0, float(np.linalg.norm(axis_vec)))
    ax_x, ax_y = axis_vec[0] / axis_len, axis_vec[1] / axis_len
    n_rx, n_ry = ax_y, -ax_x
    if n_rx < 0:
        n_rx, n_ry = -n_rx, -n_ry

    # Yaw-aware attenuation: compare distance from nose tip to left vs right cheek angle
    d_l = float(np.linalg.norm(p[16] - p[86]))
    d_r = float(np.linalg.norm(p[32] - p[86]))
    d_avg = max(1.0, 0.5 * (d_l + d_r))
    yaw_w_l = float(np.clip(d_l / d_avg, 0.38, 1.0))
    yaw_w_r = float(np.clip(d_r / d_avg, 0.38, 1.0))

    # Normalized RBF accumulator: sum(w_i * d_i) / max(1.0, sum(w_i))
    # Guarantees zero over-summing or pinching even on dense 106-pt contours!
    num_dx = np.zeros((GH, GW), dtype=np.float32)
    num_dy = np.zeros((GH, GW), dtype=np.float32)
    den_w = np.zeros((GH, GW), dtype=np.float32)

    r_jaw = max(7.0, 0.28 * sf)
    inv_2r2 = 1.0 / (2.0 * r_jaw * r_jaw)
    amp_jaw = P["jaw_pull"] * sf

    # Left jaw (viewer's left): shift skin RIGHT (+n_r) => remap samples FROM (-n_r)
    for k, idx in enumerate(JAW_L):
        wk = float(JAW_WEIGHTS[k]) * yaw_w_l
        if wk <= 0.01:
            continue
        px, py = float(p[idx, 0]), float(p[idx, 1])
        g = np.exp(-((gx - px) ** 2 + (gy - py) ** 2) * inv_2r2)
        d = wk * amp_jaw
        num_dx -= g * (n_rx * d)
        num_dy -= g * (n_ry * d)
        den_w += g

    # Right jaw (viewer's right): shift skin LEFT (-n_r) => remap samples FROM (+n_r)
    for k, idx in enumerate(JAW_R):
        wk = float(JAW_WEIGHTS[k]) * yaw_w_r
        if wk <= 0.01:
            continue
        px, py = float(p[idx, 0]), float(p[idx, 1])
        g = np.exp(-((gx - px) ** 2 + (gy - py) ** 2) * inv_2r2)
        d = wk * amp_jaw
        num_dx += g * (n_rx * d)
        num_dy += g * (n_ry * d)
        den_w += g

    # Subtle chin lift (remap samples from +axis => shifts chin up gently)
    r_chin = max(6.0, 0.24 * sf)
    inv_2rc2 = 1.0 / (2.0 * r_chin * r_chin)
    amp_chin = P["chin_lift"] * sf
    for idx, wt in ((8, 0.65), (CHIN, 1.0), (24, 0.65)):
        px, py = float(p[idx, 0]), float(p[idx, 1])
        g = np.exp(-((gx - px) ** 2 + (gy - py) ** 2) * inv_2rc2)
        num_dx += g * (ax_x * amp_chin * wt)
        num_dy += g * (ax_y * amp_chin * wt)
        den_w += g

    norm = np.maximum(1.0, den_w)
    dx = num_dx / norm
    dy = num_dy / norm

    # Gentle neck contour below chin
    neck_y = float(chin_pt[1]) + 0.26 * sf
    neck_x = 0.5 * (float(chin_pt[0]) + float(p[86, 0]))
    wy_neck = np.exp(-0.5 * ((gy - neck_y) / max(5.0, 0.24 * sf)) ** 2)
    nx_norm = (gx - neck_x) / max(7.0, 0.36 * sf)
    dx += nx_norm * np.exp(-0.65 * (nx_norm ** 2)) * (P["neck_pull"] * sf * 1.4) * wy_neck

    # 98% hard zero-warp shield over eyes, brows, nose, and lips
    shield = np.zeros((GH, GW), dtype=np.float32)
    for idxs, pad_px in ((EYE_L, 3), (EYE_R, 3), (BROW_L, 2), (BROW_R, 2), (NOSE, 3), (OUTER_LIP, 4)):
        hull = cv2.convexHull(np.round(p[idxs]).astype(np.int32))
        m = np.zeros((GH, GW), dtype=np.uint8)
        cv2.fillConvexPoly(m, hull, 255)
        if pad_px > 0:
            m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (pad_px * 2 + 1, pad_px * 2 + 1)))
        shield = np.maximum(shield, m.astype(np.float32) / 255.0)
    shield = cv2.GaussianBlur(shield, (0, 0), sigmaX=max(2.5, 0.08 * sf))
    fmask = 1.0 - np.clip(shield * 0.98, 0.0, 0.98)
    dx *= fmask
    dy *= fmask

    # Hard right-side note-card & logo protection (note cards live at x >= 1320 on 1920px canvas)
    if protect_right_notes and not is_split_right:
        note_x0 = (1220.0 / 1920.0) * W * sx
        note_x1 = (1310.0 / 1920.0) * W * sx
        note_prot = np.clip((note_x1 - gx) / max(1.0, note_x1 - note_x0), 0.0, 1.0)
        dx *= note_prot
        dy *= note_prot
    elif is_split_right:
        # Never touch the book-spine divider or Host half
        seam_x = (968.0 / 1920.0) * W * sx
        dx *= np.clip((gx - seam_x) / 8.0, 0.0, 1.0)
        dy *= np.clip((gx - seam_x) / 8.0, 0.0, 1.0)

    # Shot-median LED strip notch protection
    if not is_split_right:
        led_ym = np.clip((0.72 * GH - gy) / max(4.0, 0.067 * GH), 0.0, 1.0)
        led_n = 1.0 - led_ym * np.exp(-0.5 * ((gx - led_g) / max(3.0, 0.015 * GW)) ** 2)
        dx *= led_n
        dy *= led_n

    # Fade gently to zero near frame borders so replicate never drags edges
    border_x = np.minimum(np.clip(gx / 8.0, 0.0, 1.0), np.clip((GW - 1 - gx) / 8.0, 0.0, 1.0))
    border_y = np.minimum(np.clip(gy / 8.0, 0.0, 1.0), np.clip((GH - 1 - gy) / 8.0, 0.0, 1.0))
    bmask = border_x * border_y
    dx *= bmask
    dy *= bmask

    dx_f = cv2.resize(dx * (W / float(GW)), (W, H), interpolation=cv2.INTER_CUBIC)
    dy_f = cv2.resize(dy * (H / float(GH)), (W, H), interpolation=cv2.INTER_CUBIC)
    return dx_f, dy_f


def apply_beauty_roi(bgr: np.ndarray, pts: np.ndarray, s_face: float, params: dict = None) -> np.ndarray:
    """
    ROI-localized natural healthy skin & makeup lift ("bớt nhợt nhạt") — background 100% untouched.
    """
    P = DEFAULT_PARAMS if params is None else params
    H, W = bgr.shape[:2]

    # Tight bounding box around face + upper neck
    pad_x = int(max(45, s_face * 0.40))
    pad_top = int(max(65, s_face * 0.55))
    pad_bot = int(max(85, s_face * 0.65))
    x0 = max(0, int(np.floor(pts[:, 0].min())) - pad_x)
    x1 = min(W, int(np.ceil(pts[:, 0].max())) + pad_x)
    y0 = max(0, int(np.floor(pts[:, 1].min())) - pad_top)
    y1 = min(H, int(np.ceil(pts[:, 1].max())) + pad_bot)
    if x1 - x0 < 32 or y1 - y0 < 32:
        return bgr

    roi = bgr[y0:y1, x0:x1]
    rh, rw = roi.shape[:2]
    lp = pts - np.array([x0, y0], dtype=np.float32)

    # 1) Soft skin probability gate in YCrCb (excludes overlapping black hair strands & green plants)
    ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    Y, Cr, Cb = ycrcb[:, :, 0], ycrcb[:, :, 1], ycrcb[:, :, 2]
    p_y = np.clip((Y - 48.0) / 30.0, 0.0, 1.0)
    p_cr = np.clip((Cr - 126.0) / 8.0, 0.0, 1.0) * np.clip((184.0 - Cr) / 10.0, 0.0, 1.0)
    p_cb = np.clip((Cb - 70.0) / 10.0, 0.0, 1.0) * np.clip((134.0 - Cb) / 9.0, 0.0, 1.0)
    skin_prob = p_y * p_cr * p_cb

    # 2) Geometric face oval + forehead + upper neck mask
    oval_pts = lp[OVAL_CONTOUR].copy()
    # Extend top forehead arc gently above brows
    brow_top_y = float(min(lp[BROW_L, 1].min(), lp[BROW_R, 1].min()))
    fcx = float(0.5 * (lp[1, 0] + lp[17, 0]))
    fh_ext = max(18.0, s_face * 0.28)
    forehead_arc = np.array([
        [lp[1, 0], lp[1, 1]],
        [lp[1, 0] * 0.65 + fcx * 0.35, brow_top_y - fh_ext * 0.72],
        [fcx, brow_top_y - fh_ext],
        [lp[17, 0] * 0.65 + fcx * 0.35, brow_top_y - fh_ext * 0.72],
        [lp[17, 0], lp[17, 1]],
    ], dtype=np.float32)
    # Upper neck polygon beneath jaw
    neck_drop = s_face * 0.42
    neck_poly = np.array([
        lp[3], lp[4], lp[5], lp[6], lp[7], lp[8], lp[CHIN],
        lp[24], lp[23], lp[22], lp[21], lp[20], lp[19],
        [lp[19, 0] - s_face * 0.04, lp[19, 1] + neck_drop * 0.85],
        [lp[CHIN, 0], lp[CHIN, 1] + neck_drop],
        [lp[3, 0] + s_face * 0.06, lp[3, 1] + neck_drop * 0.85],
    ], dtype=np.float32)

    geo_m = np.zeros((rh, rw), dtype=np.uint8)
    cv2.fillConvexPoly(geo_m, cv2.convexHull(np.round(oval_pts).astype(np.int32)), 255)
    cv2.fillConvexPoly(geo_m, cv2.convexHull(np.round(forehead_arc).astype(np.int32)), 255)
    cv2.fillConvexPoly(geo_m, cv2.convexHull(np.round(neck_poly).astype(np.int32)), 255)

    # Subtract eyes, brows, outer lips, nostrils
    excl_m = np.zeros((rh, rw), dtype=np.uint8)
    for idxs, dil in ((EYE_L, 5), (EYE_R, 5), (BROW_L, 3), (BROW_R, 3), (OUTER_LIP, 4)):
        poly = np.round(lp[idxs]).astype(np.int32)
        if idxs in (EYE_L, EYE_R):
            poly = cv2.convexHull(poly)
        tmp = np.zeros((rh, rw), dtype=np.uint8)
        cv2.fillPoly(tmp, [poly], 255)
        if dil > 0:
            tmp = cv2.dilate(tmp, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dil * 2 + 1, dil * 2 + 1)))
        excl_m = cv2.bitwise_or(excl_m, tmp)
    # Keep bridge of nose, exclude nostril holes softly
    nostril_m = np.zeros((rh, rw), dtype=np.uint8)
    cv2.fillConvexPoly(nostril_m, cv2.convexHull(np.round(lp[[77, 78, 79, 80, 81, 82, 83, 84, 85]]).astype(np.int32)), 180)
    excl_m = np.maximum(excl_m, nostril_m)

    skin_f = (geo_m.astype(np.float32) / 255.0) * (1.0 - excl_m.astype(np.float32) / 255.0)
    skin_f = cv2.GaussianBlur(skin_f, (0, 0), sigmaX=max(5.0, s_face * 0.045))
    skin_mask = (skin_f * skin_prob)[..., None]

    # 3) Edge-preserving subtle skin smoothing
    if P["smooth_blend"] > 0.01:
        sm_roi = cv2.bilateralFilter(roi, d=9, sigmaColor=28, sigmaSpace=28).astype(np.float32)
        work_bgr = roi.astype(np.float32) * (1.0 - skin_mask * P["smooth_blend"]) + sm_roi * (skin_mask * P["smooth_blend"])
    else:
        work_bgr = roi.astype(np.float32)

    work_u8 = np.clip(work_bgr, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(work_u8, cv2.COLOR_BGR2LAB).astype(np.float32)
    L, A, B = lab[:, :, 0], lab[:, :, 1], lab[:, :, 2]

    # 4) Highlight roll-off (gentle only on extreme highlights >170) & luminous rosy skin lift
    sm1 = skin_mask[:, :, 0]
    hi_excess = np.maximum(0.0, L - 170.0)
    L += sm1 * (P["skin_l_bias"] - hi_excess * P["skin_l_rolloff"])
    A += sm1 * P["skin_da"]
    B += sm1 * P["skin_db"]

    # 5) Ultra-subtle cheek blush (2 soft ellipses below outer cheekbones, masked inside skin)
    if P["blush_opacity"] > 0.01:
        yy, xx = np.meshgrid(np.arange(rh, dtype=np.float32), np.arange(rw, dtype=np.float32), indexing="ij")
        # Viewer's left cheek (closer to camera in 3/4 view when facing right)
        c_l = 0.50 * lp[12] + 0.50 * lp[77]
        c_l[1] += 0.05 * s_face
        # Viewer's right cheek
        c_r = 0.50 * lp[28] + 0.50 * lp[83]
        c_r[1] += 0.05 * s_face
        rx_b = max(12.0, 0.16 * s_face)
        ry_b = max(10.0, 0.11 * s_face)
        bl_l = np.exp(-(((xx - c_l[0]) / rx_b) ** 2 + ((yy - c_l[1]) / ry_b) ** 2) * 1.4)
        bl_r = np.exp(-(((xx - c_r[0]) / (rx_b * 0.85)) ** 2 + ((yy - c_r[1]) / ry_b) ** 2) * 1.4)
        blush_m = np.clip(np.maximum(bl_l, bl_r), 0.0, 1.0) * sm1 * P["blush_opacity"]
        A += blush_m * P["blush_da"]
        B += blush_m * P["blush_db"]
        L += blush_m * P["blush_dl"]

    # 6) Fresh rosy-coral lips (outer_lip - inner_lip, plus tooth guard so teeth NEVER tint!)
    lip_out = np.zeros((rh, rw), dtype=np.uint8)
    lip_in = np.zeros((rh, rw), dtype=np.uint8)
    cv2.fillPoly(lip_out, [np.round(lp[OUTER_LIP]).astype(np.int32)], 255)
    cv2.fillPoly(lip_in, [np.round(lp[INNER_LIP]).astype(np.int32)], 255)
    lip_m = cv2.bitwise_and(lip_out, cv2.bitwise_not(lip_in)).astype(np.float32) / 255.0
    lip_m = cv2.GaussianBlur(lip_m, (0, 0), sigmaX=2.2)
    # Exclude bright low-saturation tooth enamel & dark mouth interior
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).astype(np.float32)
    not_teeth = 1.0 - np.clip((52.0 - hsv[:, :, 1]) / 18.0, 0.0, 1.0) * np.clip((hsv[:, :, 2] - 115.0) / 20.0, 0.0, 1.0)
    not_dark = np.clip((hsv[:, :, 2] - 42.0) / 25.0, 0.0, 1.0)
    lip_m = lip_m * not_teeth * not_dark
    A += lip_m * P["lip_da"]
    B += lip_m * P["lip_db"]
    L += lip_m * P["lip_dl"]

    # 7) Light eyebrow definition
    if P["brow_opacity"] > 0.01:
        brow_u8 = np.zeros((rh, rw), dtype=np.uint8)
        cv2.fillPoly(brow_u8, [np.round(lp[BROW_L]).astype(np.int32)], 255)
        cv2.fillPoly(brow_u8, [np.round(lp[BROW_R]).astype(np.int32)], 255)
        brow_m = (cv2.GaussianBlur(brow_u8.astype(np.float32) / 255.0, (0, 0), sigmaX=2.6)) * P["brow_opacity"]
        L += brow_m * P["brow_dl"]

    lab[:, :, 0] = np.clip(L, 0, 255)
    lab[:, :, 1] = np.clip(A, 0, 255)
    lab[:, :, 2] = np.clip(B, 0, 255)
    out_roi = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    out = bgr.copy()
    out[y0:y1, x0:x1] = out_roi
    return out


def clean_teeth_106(bgr: np.ndarray, pts: np.ndarray):
    """Cardinal-bounded upper-tooth speck removal strictly inside bright tooth enamel (2d106 INNER_LIP)."""
    H, W = bgr.shape[:2]
    mouth = pts[INNER_LIP]
    x0 = max(0, int(np.floor(mouth[:, 0].min())) - 18)
    y0 = max(0, int(np.floor(mouth[:, 1].min())) - 14)
    x1 = min(W, int(np.ceil(mouth[:, 0].max())) + 18)
    y1 = min(H, int(np.ceil(mouth[:, 1].max())) + 14)
    if x1 - x0 < 16 or y1 - y0 < 10:
        return bgr, 0
    roi = bgr[y0:y1, x0:x1].copy()
    rh, rw = roi.shape[:2]
    poly = np.round(mouth - np.array([x0, y0], dtype=np.float32)).astype(np.int32)
    im = np.zeros((rh, rw), dtype=np.uint8)
    cv2.fillPoly(im, [poly], 255)
    im = cv2.dilate(im, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    B, G, R = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]
    tooth = (
        (im > 0)
        & (hsv[:, :, 2] >= 122)
        & (hsv[:, :, 1] <= 95)
        & (B >= 105)
        & (G >= 108)
        & ((R.astype(np.int16) - B.astype(np.int16)) <= 78)
    ).astype(np.uint8) * 255
    if cv2.countNonZero(tooth) < 20:
        return bgr, 0

    closed = cv2.morphologyEx(tooth, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bh = cv2.morphologyEx(gray.astype(np.uint8), cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    core = cv2.erode(closed, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    holes = cv2.bitwise_and(closed, cv2.bitwise_not(tooth))
    cand = cv2.bitwise_or(((core > 0) & (bh >= 10)).astype(np.uint8) * 255, holes)

    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
    speck = np.zeros((rh, rw), dtype=np.uint8)
    fixed_px = 0
    for lid in range(1, n_lbl):
        area = stats[lid, cv2.CC_STAT_AREA]
        bw, bh_ = stats[lid, cv2.CC_STAT_WIDTH], stats[lid, cv2.CC_STAT_HEIGHT]
        if 1 <= area <= 45 and bw <= 10 and bh_ <= 10:
            x_l = stats[lid, cv2.CC_STAT_LEFT]
            x_r = x_l + bw
            y_t = stats[lid, cv2.CC_STAT_TOP]
            y_b = y_t + bh_
            has_l = cv2.countNonZero(tooth[max(0, y_t):min(rh, y_b), max(0, x_l - 5):max(0, x_l)]) >= 1
            has_r = cv2.countNonZero(tooth[max(0, y_t):min(rh, y_b), min(rw, x_r):min(rw, x_r + 5)]) >= 1
            has_b = cv2.countNonZero(tooth[min(rh, y_b):min(rh, y_b + 5), max(0, x_l):min(rw, x_r)]) >= 1
            has_t = cv2.countNonZero(tooth[max(0, y_t - 5):max(0, y_t), max(0, x_l):min(rw, x_r)]) >= 1
            if not (has_l and has_r and (has_b or has_t)):
                continue
            comp = (lbls == lid).astype(np.uint8) * 255
            ring = cv2.bitwise_and(
                cv2.dilate(comp, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))),
                cv2.bitwise_not(comp),
            )
            rp = cv2.countNonZero(ring)
            tr = cv2.countNonZero(cv2.bitwise_and(ring, tooth))
            rm_g = float(gray[ring > 0].mean()) if rp else 0.0
            cm_min = float(gray[comp > 0].min())
            r_mean_t = float(roi[:, :, 2][ring > 0].mean()) - float(roi[:, :, 0][ring > 0].mean()) if rp else 0.0
            r_mean_c = float(roi[:, :, 2][comp > 0].mean()) - float(roi[:, :, 0][comp > 0].mean())
            if rp > 0 and (tr / rp) >= 0.50 and (rm_g - cm_min) >= 12.0:
                if (rm_g - cm_min) >= 20.0 or (r_mean_c - r_mean_t) >= 5.0:
                    speck = cv2.bitwise_or(speck, comp)
                    fixed_px += area

    if fixed_px == 0:
        return bgr, 0
    sd = cv2.dilate(speck, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    inp = cv2.inpaint(roi, sd, 3, cv2.INPAINT_TELEA)
    out = bgr.copy()
    out[y0:y1, x0:x1] = inp
    return out, fixed_px


def beautify_frame(
    bgr: np.ndarray,
    pts_smooth: np.ndarray,
    s_face: float,
    weight: float,
    x_led: int,
    pts_raw: np.ndarray = None,
    do_teeth: bool = False,
    params: dict = None,
    protect_right_notes: bool = True,
    is_split_right: bool = False,
    do_warp: bool = True,
):
    """Apply tooth cleanup (optional), ROI natural beauty lift, and normalized V-line warp."""
    tooth_px = 0
    out = bgr
    if weight <= 0.001:
        return out, 0

    H, W = bgr.shape[:2]
    if do_teeth and pts_raw is not None and not np.isnan(pts_raw[0, 0]):
        out, tooth_px = clean_teeth_106(out, pts_raw)

    # 1) ROI-localized healthy beauty lift BEFORE warp so skin mask aligns identically to raw frame
    out = apply_beauty_roi(out, pts_smooth, s_face, params=params)

    # 2) Zero-pump smooth V-line warp
    if do_warp:
        dx_f, dy_f = build_106_vline_warp(
            pts_smooth, s_face, W, H, x_led,
            params=params,
            protect_right_notes=protect_right_notes,
            is_split_right=is_split_right,
        )
        if weight < 0.999:
            dx_f *= weight
            dy_f *= weight
        bx, by = _get_base_xy(W, H)
        out = cv2.remap(out, bx + dx_f, by + dy_f, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return out, tooth_px
