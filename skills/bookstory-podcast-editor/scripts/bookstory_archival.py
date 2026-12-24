# -*- coding: utf-8 -*-
"""
BookStory v3.2 reusable archival puzzle-frame renderer.

Builds 1080p 25fps Rec.709 archival insert clips matching the approved
cream-paper jigsaw aesthetic (zero blurred side ghosting):
- Opaque cream jigsaw background spanning 1920x1080 with subtle bevelled seams
- Enlarged BookStory wordmark (via S.logo_split()[0]) + slogan top-right
- Centered rounded plate frame (dynamic tight frame for single portrait photos)
- Baseline-aligned caption bar: "— TƯ LIỆU | <MÔ TẢ>" at 20px (anchor="ls")
  so Vietnamese diacritics never shift vertical alignment
- Helpers for single photo, diptych, tight portrait slide, multi-slide mp4,
  and video-in-puzzle mp4 (muted, bt709, video_track_timescale=12800).

Important splicing rule (exact-frame cut into Split Screen / next shot):
Pad the clip slightly, set fade_out=0.0, and overlay with integer frame bounds:
    enable='gte(n,F0)*lt(n,F1)'
Never rely on float between(t, a, b) with fade_out at a split-screen boundary.
"""
import math
import os
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from bookstory_series import Series

W, H, FPS = 1920, 1080, 25
BOX_W, BOX_H = 1248, 832
BOX_X = (W - BOX_W) // 2   # 336
BOX_Y = 126
BOX_R = 24

VENC = [
    "-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "20",
    "-maxrate", "12M", "-bufsize", "24M", "-g", "50", "-bf", "2",
    "-profile:v", "high", "-level:v", "4.1",
    "-r", str(FPS), "-video_track_timescale", "12800",
    "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    "-an",
]


def _cubic_bezier(p0, p1, p2, p3, n=18):
    ts = np.linspace(0.0, 1.0, n)
    pts = []
    for t in ts:
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _jigsaw_edge_points(x0, y0, x1, y1, sign=1, tab_size=0.22):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    nx, ny = -uy * sign, ux * sign
    pt = lambda a, b: (x0 + ux * (a * L) + nx * (b * L), y0 + uy * (a * L) + ny * (b * L))
    t = tab_size
    seg1 = _cubic_bezier(pt(0.00, 0.00), pt(0.20, 0.015 * t), pt(0.35, 0.03 * t), pt(0.38, -0.06 * t), 12)
    seg2 = _cubic_bezier(pt(0.38, -0.06 * t), pt(0.41, -0.15 * t), pt(0.33, 0.72 * t), pt(0.50, 0.96 * t), 18)
    seg3 = _cubic_bezier(pt(0.50, 0.96 * t), pt(0.67, 0.72 * t), pt(0.59, -0.15 * t), pt(0.62, -0.06 * t), 18)
    seg4 = _cubic_bezier(pt(0.62, -0.06 * t), pt(0.65, 0.03 * t), pt(0.80, 0.015 * t), pt(1.00, 0.00), 12)
    return seg1[:-1] + seg2[:-1] + seg3[:-1] + seg4


def build_pure_puzzle_bg(
    S: Series,
    cols: int = 11,
    rows: int = 6,
    logo_h: int = 44,
    slogan_size: int = 18,
    margin_right: int = 48,
    margin_top: int = 34,
    slogan_gap: int = 6,
    slogan: str = "Ai cũng có thể làm tác giả.",
    seed: int = 202612,
) -> Image.Image:
    """Build 1920x1080 opaque cream jigsaw background + top-right BookStory wordmark/slogan."""
    base = S.paper().convert("RGB")
    base_arr = np.array(base, dtype=np.float32)

    SS = 2
    SW, SH = W * SS, H * SS
    cw, ch = SW / cols, SH / rows
    rng = np.random.default_rng(seed)
    h_signs = rng.choice([-1, 1], size=(rows + 1, cols))
    v_signs = rng.choice([-1, 1], size=(rows, cols + 1))

    seam_mask = Image.new("L", (SW, SH), 0)
    draw_seam = ImageDraw.Draw(seam_mask)
    tone_img = Image.new("L", (SW, SH), 128)
    draw_tone = ImageDraw.Draw(tone_img)

    h_edges, v_edges = {}, {}
    for r in range(1, rows):
        for c in range(cols):
            pts = _jigsaw_edge_points(c * cw, r * ch, (c + 1) * cw, r * ch, sign=int(h_signs[r, c]))
            h_edges[(r, c)] = pts
            draw_seam.line(pts, fill=255, width=4, joint="curve")
    for r in range(rows):
        for c in range(1, cols):
            pts = _jigsaw_edge_points(c * cw, r * ch, c * cw, (r + 1) * ch, sign=int(v_signs[r, c]))
            v_edges[(r, c)] = pts
            draw_seam.line(pts, fill=255, width=4, joint="curve")

    for r in range(rows):
        for c in range(cols):
            poly = []
            if r == 0:
                poly.extend([(c * cw, 0), ((c + 1) * cw, 0)])
            else:
                poly.extend(h_edges[(r, c)])
            if c == cols - 1:
                poly.append((SW, (r + 1) * ch))
            else:
                poly.extend(v_edges[(r, c + 1)][1:])
            if r == rows - 1:
                poly.append((c * cw, SH))
            else:
                poly.extend(reversed(h_edges[(r + 1, c)][:-1]))
            if c == 0:
                poly.append((0, r * ch))
            else:
                poly.extend(reversed(v_edges[(r, c)][1:-1]))
            draw_tone.polygon(poly, fill=int(128 + rng.integers(-16, 17)))

    tone_1x = np.array(tone_img.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32)
    delta = (tone_1x - 128.0) * (5.5 / 16.0)
    base_arr[:, :, 0] = np.clip(base_arr[:, :, 0] + delta * 1.00, 0, 255)
    base_arr[:, :, 1] = np.clip(base_arr[:, :, 1] + delta * 0.96, 0, 255)
    base_arr[:, :, 2] = np.clip(base_arr[:, :, 2] + delta * 0.88, 0, 255)

    seam_1x = seam_mask.resize((W, H), Image.Resampling.LANCZOS)
    seam_soft = seam_1x.filter(ImageFilter.GaussianBlur(0.8))
    hi_mask = ImageChops.offset(seam_soft, 2, 2)
    hi_arr = np.array(hi_mask, dtype=np.float32) / 255.0
    hi_arr[:2, :] = 0
    hi_arr[:, :2] = 0
    groove_arr = np.array(seam_1x, dtype=np.float32) / 255.0
    soft_arr = np.array(seam_soft, dtype=np.float32) / 255.0

    hi_col = np.array([255.0, 253.0, 248.0], dtype=np.float32)
    gr_col = np.array([162.0, 146.0, 126.0], dtype=np.float32)
    ao_col = np.array([198.0, 184.0, 165.0], dtype=np.float32)

    a_hi = np.clip(hi_arr * 0.72, 0, 1)[..., None]
    a_ao = np.clip(soft_arr * 0.28, 0, 1)[..., None]
    a_gr = np.clip(groove_arr * 0.62, 0, 1)[..., None]

    out = base_arr * (1.0 - a_hi) + hi_col * a_hi
    out = out * (1.0 - a_ao) + ao_col * a_ao
    out = out * (1.0 - a_gr) + gr_col * a_gr

    bg = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # Always use wordmark-only logo_split()[0] so the baked-in tagline is never duplicated.
    logo_word, _ = S.logo_split()
    lw = int(round(logo_word.width * (logo_h / logo_word.height)))
    logo = logo_word.resize((lw, logo_h), Image.Resampling.LANCZOS)
    sl_font = S.font("sans_regular", slogan_size)
    d_bg = ImageDraw.Draw(bg)
    sb = d_bg.textbbox((0, 0), slogan, font=sl_font)
    sl_w = sb[2] - sb[0]
    lx, ly = W - margin_right - logo.width, margin_top
    bg.alpha_composite(logo, (lx, ly))
    d_bg.text(
        (W - margin_right - sl_w, ly + logo.height + slogan_gap - sb[1]),
        slogan,
        font=sl_font,
        fill=(110, 96, 84, 238),
    )
    return bg


def add_frame_and_caption(
    pure_bg: Image.Image,
    S: Series,
    bx: int,
    by: int,
    bw: int,
    bh: int,
    br: int,
    caption: str = "",
    tag: str = "TƯ LIỆU",
    base_y: int = 82,
    source_credit: str = "",
) -> Image.Image:
    """Return a background with drop shadow, crisp plate border at (bx,by,bw,bh), baseline-aligned caption, and optional crimson italic source credit below."""
    bg = pure_bg.copy()
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(
        [bx - 4, by + 8, bx + bw + 4, by + bh + 14],
        radius=br + 4,
        fill=(33, 27, 23, 84),
    )
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(24)))

    bd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(bd).rounded_rectangle(
        [bx - 5, by - 5, bx + bw + 5, by + bh + 5],
        radius=br + 5,
        fill=(252, 249, 243, 255),
        outline=(198, 184, 164, 255),
        width=2,
    )
    bg = Image.alpha_composite(bg, bd)

    if caption:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        # Same 20px font size + anchor="ls" baseline lock so Vietnamese diacritics never shift alignment.
        f_tag = S.font("sans_bold", 20)
        f_cap = S.font("sans_semibold", 20)
        tw = int(round(d.textlength(tag, font=f_tag)))
        cw = int(round(d.textlength(caption, font=f_cap)))
        hb = d.textbbox((0, 0), "H", font=f_cap, anchor="ls")
        cap_h = abs(hb[1])
        gap, bar_w, sep_w = 14, 24, 2
        total_w = bar_w + gap + tw + gap + sep_w + gap + cw
        x = (W - total_w) // 2
        mid_y = base_y - cap_h // 2
        d.rounded_rectangle([x, mid_y - 2, x + bar_w, mid_y + 2], radius=2, fill=(205, 10, 8, 255))
        x += bar_w + gap
        d.text((x, base_y), tag, font=f_tag, fill=(205, 10, 8, 255), anchor="ls")
        x += tw + gap
        d.rectangle([x, mid_y - 9, x + sep_w, mid_y + 9], fill=(110, 96, 84, 190))
        x += sep_w + gap
        d.text((x, base_y), caption, font=f_cap, fill=(33, 27, 23, 255), anchor="ls")
        bg = Image.alpha_composite(bg, layer)
    if source_credit:
        cl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cl)
        cd.text(
            (W // 2, by + bh + 38),
            source_credit,
            font=S.font("sans_semibold_italic", 24),
            fill=(205, 10, 8, 255),
            anchor="ms",
        )
        bg = Image.alpha_composite(bg, cl)
    return bg


def make_rounded_mask(w: int, h: int, r: int) -> Image.Image:
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=r * 2, fill=255)
    return m.resize((w, h), Image.Resampling.LANCZOS)


def load_clean(path: str, inset=(0.0, 0.0, 0.0, 0.0), rotate_ccw: int = 0) -> Image.Image:
    """Load image with EXIF transpose, optional CCW rotation (e.g. 90), and fractional border crop (l,t,r,b)."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if rotate_ccw:
        im = im.rotate(rotate_ccw, expand=True)
    iw, ih = im.size
    l, t, r, b = inset
    if any(inset):
        im = im.crop((int(iw * l), int(ih * t), int(iw * (1.0 - r)), int(ih * (1.0 - b))))
    return im


def fit_cover_zoom(img: Image.Image, tw: int, th: int, zoom: float = 1.0, focus_y: float = 0.45) -> Image.Image:
    iw, ih = img.size
    scale = max(tw / iw, th / ih) * zoom
    nw, nh = tw / scale, th / scale
    cx, cy = iw * 0.5, ih * focus_y
    x0 = max(0.0, min(iw - nw, cx - nw * 0.5))
    y0 = max(0.0, min(ih - nh, cy - nh * 0.5))
    return img.crop((x0, y0, x0 + nw, y0 + nh)).resize((tw, th), Image.Resampling.LANCZOS)


def make_diptych(
    im1: Image.Image,
    im2: Image.Image,
    tw: int = BOX_W,
    th: int = BOX_H,
    zoom: float = 1.0,
    fy1: float = 0.40,
    fy2: float = 0.40,
) -> Image.Image:
    panel = Image.new("RGB", (tw, th), (247, 242, 232))
    pad, gap = 22, 18
    slot_w = (tw - pad * 2 - gap) // 2
    slot_h = th - pad * 2
    for idx, (im, fy) in enumerate(((im1, fy1), (im2, fy2))):
        crop = fit_cover_zoom(im, slot_w, slot_h, zoom=zoom, focus_y=fy)
        sx = pad + idx * (slot_w + gap)
        ImageDraw.Draw(panel).rectangle(
            [sx - 1, pad - 1, sx + slot_w, pad + slot_h],
            outline=(206, 194, 176),
            width=2,
        )
        panel.paste(crop, (sx, pad))
    return panel


def make_wide_slide(pure_bg: Image.Image, S: Series, mask_wide: Image.Image, im_fn, caption: str):
    """Create a slide renderer callback for the standard wide rounded plate (BOX_W x BOX_H)."""
    bg = add_frame_and_caption(pure_bg, S, BOX_X, BOX_Y, BOX_W, BOX_H, BOX_R, caption)

    def render(p: float) -> Image.Image:
        f = bg.copy()
        f.paste(im_fn(p), (BOX_X, BOX_Y), mask_wide)
        return f.convert("RGB")

    return render


def make_tight_portrait_slide(
    pure_bg: Image.Image,
    S: Series,
    im: Image.Image,
    caption: str,
    focus_y: float = 0.50,
    zoom_delta: float = 0.05,
    min_w: int = 480,
):
    """Tightly fit the rounded frame to a single portrait photo (zero double background)."""
    iw, ih = im.size
    ph = BOX_H
    pw = int(round(ph * (iw / ih)))
    pw = min(BOX_W, max(min_w, pw - (pw % 2)))
    px = (W - pw) // 2
    py = BOX_Y
    bg = add_frame_and_caption(pure_bg, S, px, py, pw, ph, BOX_R, caption)
    pmask = make_rounded_mask(pw, ph, BOX_R)

    def render(p: float) -> Image.Image:
        f = bg.copy()
        crop = fit_cover_zoom(im, pw, ph, zoom=1.00 + zoom_delta * p, focus_y=focus_y)
        f.paste(crop, (px, py), pmask)
        return f.convert("RGB")

    return render


def render_full_slides_mp4(slides, out_mp4: str, xfade_frames: int = 12):
    """
    Render a list of (dur_sec, render_full_rgb_fn(progress_0_1) -> RGB Image(1920, 1080))
    to a muted 1080p 25fps bt709 MP4 with smooth crossfade between slides.
    """
    total_f = sum(int(round(d * FPS)) for d, _ in slides)
    xf = xfade_frames
    bounds = []
    cur = 0
    for d, fn in slides:
        nf = int(round(d * FPS))
        bounds.append((cur, cur + nf, fn))
        cur += nf

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        *VENC, out_mp4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for fi in range(total_f):
            s_idx = 0
            for idx, (a, b, _) in enumerate(bounds):
                if a <= fi < b:
                    s_idx = idx
                    break
            a, b, fn = bounds[s_idx]
            p = (fi - a) / max(1, (b - a - 1))
            rgb = fn(p)
            if s_idx + 1 < len(bounds) and fi >= b - xf:
                t = (fi - (b - xf)) / float(xf)
                alpha = t * t * (3.0 - 2.0 * t)
                rgb_next = bounds[s_idx + 1][2](0.0)
                rgb = Image.blend(rgb, rgb_next, alpha)
            proc.stdin.write(rgb.tobytes())
    finally:
        if proc.stdin:
            proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on {out_mp4}")
    print(f"[OK] {os.path.basename(out_mp4)} ({total_f / FPS:.2f}s, {total_f}f)", flush=True)


def render_video_in_puzzle(
    bg_img: Image.Image,
    mask_png: str,
    src_mp4: str,
    ss: float,
    dur: float,
    out_mp4: str,
    bx: int = BOX_X,
    by: int = BOX_Y,
    bw: int = BOX_W,
    bh: int = BOX_H,
):
    """Composite a muted video excerpt inside the rounded plate of an archival puzzle background."""
    nf = int(round(dur * FPS))
    bg_png = out_mp4.replace(".mp4", "_bg.png")
    bg_img.convert("RGB").save(bg_png)
    fc = (
        f"[1:v]fps={FPS},scale={bw}:{bh}:force_original_aspect_ratio=increase,"
        f"crop={bw}:{bh},setsar=1,format=rgba[vid];"
        f"[2:v]format=gray[m];"
        f"[vid][m]alphamerge[masked];"
        f"[0:v][masked]overlay={bx}:{by}:shortest=0,trim=end_frame={nf},setpts=PTS-STARTPTS,"
        f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[out]"
    )
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-t", f"{dur + 0.5:.2f}", "-i", bg_png,
        "-ss", f"{ss:.2f}", "-t", f"{dur + 0.5:.2f}", "-i", src_mp4,
        "-loop", "1", "-t", f"{dur + 0.5:.2f}", "-i", mask_png,
        "-filter_complex", fc, "-map", "[out]",
        *VENC, out_mp4,
    ]
    try:
        subprocess.run(cmd, check=True)
    finally:
        if os.path.exists(bg_png):
            os.remove(bg_png)
    print(f"[OK] {os.path.basename(out_mp4)} ({dur:.2f}s, {nf}f)", flush=True)
