# -*- coding: utf-8 -*-
"""
BookStory v3.6 reusable YouTube Thumbnail generator (Option 3 Long Video + Layout A Trailer).

Design DNA:
- Output: 1280x720 PNG (2x supersampled from 2560x1440 for razor-sharp Vietnamese typography)
- Long Video (Phần 1/2/3 — --mode closeup|fullbody|both, Option 3 "Ký Ức / Kể Chuyện Tư Liệu"):
  * Warm dark editorial canvas (#181412) + full natural photo (NO harsh cutout!)
  * closeup (DEFAULT): crops excess top sky & press watermark, centers subject cleanly in right
    64% zone, smooth left-edge blur (radius=18) + S-curve alpha feather into #181412.
  * fullbody (only if explicitly requested): optional bright-text corner watermark inpaint, keeps
    full seated body/hands, seamlessly extends left bokeh to the exact same 64% width with LIGHT
    optical lens blur (sigma=14/12, 110px crossfade, edge radius=8 — never heavy fog!).
  * Left typography stack: white+red BookStory wordmark (S.logo_split()[0]), white ExtraBold
    line 1, white Black line 2 inside #CD0A08 rounded box, warm cream (#F4E8D1) Black line 3,
    1–2 line italic sub-hook, crimson dash + footer, optional tilted Polaroid (+6.5 deg).
- New-Guest Trailer (ONLY once per new guest — --mode trailer, approved Layout A "GridRow"):
  * Warm cream paper canvas (#F3ECDF) matching Ident/Trailer, double parchment border + red ticks.
  * 2-column magazine grid: left stack (BookStory wordmark + red TRAILER pill, kicker, bold ink
    + giant #CD0A08 headline, dark hook pill, 3 equal straight horizontal bordered clue cards
    supporting image or video frame at `ss` sec) with STRICT >=80px gap before right portrait border.
  * Right clean untouched vertical mystery silhouette portrait frame (warm charcoal/sepia blur,
    radial vignette, bold cream `?`, red `BẬT MÍ TRONG TRAILER` pill, white matte border + red accent).
- Clear bottom-right corner for YouTube's duration pill (`16:32` / `0:25`).
- Auto-generates QA sheet showing full 1280x720 + 320x180 phone preview w/ duration badge.

Usage:
  python scripts/build_thumbnail.py --config examples/v3/thumbnail_template.json --mode closeup
  python scripts/build_thumbnail.py --config examples/v3/thumbnail_trailer_template.json --mode trailer
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.environ.get("BOOKSTORY_SKILL_DIR", os.path.dirname(HERE))
os.environ["BOOKSTORY_SKILL_DIR"] = SKILL_DIR
os.environ.setdefault("BOOKSTORY_FONTS", os.path.join(SKILL_DIR, "resources", "fonts"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from bookstory_series import Series  # noqa: E402

W, H = 2560, 1440
OUT_W, OUT_H = 1280, 720

BG_HEX = (24, 20, 18, 255)
BRAND_RED = (205, 10, 8, 255)
CRIMSON = (232, 24, 18, 255)
WHITE = (250, 250, 252, 255)
CREAM_SOFT = (244, 232, 209, 255)
TRAILER_INK = (25, 22, 20, 255)
TRAILER_MUTED = (110, 96, 84, 255)
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")
FONTS_DIR = os.path.join(SKILL_DIR, "resources", "fonts")


def _gf(S: Series, role: str, size: int):
    extra = {
        "sans_black": "BeVietnamPro-Black.ttf",
        "sans_extrabold": "BeVietnamPro-ExtraBold.ttf",
    }
    if role in extra:
        return ImageFont.truetype(os.path.join(FONTS_DIR, extra[role]), size)
    return S.font(role, size)


def _make_logo_white(S: Series, target_h: int) -> Image.Image:
    """Recolor black 'Book' pixels to crisp white while preserving vibrant red 'Story'."""
    lw_img, _ = S.logo_split()
    arr = np.array(lw_img.convert("RGBA"), dtype=np.float32)
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    is_red = (r - g > 45.0) & (r - b > 45.0)
    is_dark = (~is_red) & (a > 10.0) & (r < 120.0) & (g < 120.0) & (b < 120.0)
    arr[is_dark, 0] = 250.0
    arr[is_dark, 1] = 250.0
    arr[is_dark, 2] = 252.0
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    nw = int(round(im.width * (target_h / im.height)))
    return im.resize((nw, target_h), Image.Resampling.LANCZOS)


def _fit_cover(im: Image.Image, tw: int, th: int, fx: float = 0.5, fy: float = 0.5, zoom: float = 1.0) -> Image.Image:
    iw, ih = im.size
    sc = max(tw / iw, th / ih) * zoom
    nw, nh = tw / sc, th / sc
    x0 = max(0.0, min(iw - nw, iw * fx - nw * 0.5))
    y0 = max(0.0, min(ih - nh, ih * fy - nh * 0.5))
    return im.crop((x0, y0, x0 + nw, y0 + nh)).resize((tw, th), Image.Resampling.LANCZOS)


def _text_shadow(base: Image.Image, xy, text: str, font, fill, shadow_fill=(0, 0, 0, 175), offset=(0, 8), blur=14):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((xy[0] + offset[0], xy[1] + offset[1]), text, font=font, fill=shadow_fill)
    out = Image.alpha_composite(base, layer.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(out).text(xy, text, font=font, fill=fill)
    return out


def _inpaint_watermark(rgb: np.ndarray, box_frac, luma_thresh: int = 105) -> np.ndarray:
    """Cleanly inpaint bright text watermark inside fractional box [x0, y0, x1, y1]."""
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    x0 = max(0, int(round(box_frac[0] * w)))
    y0 = max(0, int(round(box_frac[1] * h)))
    x1 = min(w, int(round(box_frac[2] * w)))
    y1 = min(h, int(round(box_frac[3] * h)))
    if x1 <= x0 or y1 <= y0:
        return rgb
    roi = bgr[y0:y1, x0:x1]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    mask = (gray > luma_thresh).astype(np.uint8) * 255
    mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    cleaned = cv2.inpaint(roi, mask, 6, cv2.INPAINT_TELEA)
    out = bgr.copy()
    out[y0:y1, x0:x1] = cleaned
    return cv2.cvtColor(out, cv2.COLOR_BGR2RGB)


def _apply_left_blur_feather(bg: Image.Image, p_sharp: Image.Image, blur_radius: float, blur_end: float, fade_span: float, gw: int):
    p_blur = p_sharp.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    xs = np.linspace(0.0, 1.0, gw, dtype=np.float32)
    blur_w = np.clip((blur_end - xs) / 0.16, 0.0, 1.0)
    blur_w = blur_w * blur_w * (3.0 - 2.0 * blur_w)
    s_arr = np.array(p_sharp, dtype=np.float32)
    b_arr = np.array(p_blur, dtype=np.float32)
    blended = s_arr * (1.0 - blur_w[None, :, None]) + b_arr * blur_w[None, :, None]

    mask_x = np.clip((xs - 0.02) / fade_span, 0.0, 1.0)
    mask_x = mask_x * mask_x * (3.0 - 2.0 * mask_x)
    blended[:, :, 3] = mask_x[None, :] * 255.0
    bg.alpha_composite(Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), "RGBA"), (W - gw, 0))
    return bg


def _overlay_branding_and_polaroid(bg: Image.Image, S: Series, cfg: dict) -> Image.Image:
    # Subtle bottom-right warm dark wash for YouTube duration badge legibility
    yy, xx = np.meshgrid(np.linspace(0, 1, H, dtype=np.float32), np.linspace(0, 1, W, dtype=np.float32), indexing="ij")
    wash = np.zeros((H, W, 4), dtype=np.uint8)
    wash[:, :, 0], wash[:, :, 1], wash[:, :, 2] = 20, 16, 14
    a_w = np.clip((yy - 0.72) / 0.28, 0, 1) * np.clip((xx - 0.30) / 0.70, 0, 1) * 0.56
    wash[:, :, 3] = (a_w * 255).astype(np.uint8)
    bg = Image.alpha_composite(bg, Image.fromarray(wash, "RGBA"))

    # Optional tilted Polaroid archival card
    pol_cfg = cfg.get("polaroid")
    if pol_cfg and pol_cfg.get("src") and os.path.exists(pol_cfg["src"]):
        va = ImageOps.exif_transpose(Image.open(pol_cfg["src"])).convert("RGB")
        pol_w, pol_h = int(pol_cfg.get("w", 540)), int(pol_cfg.get("h", 368))
        fx, fy = pol_cfg.get("focus", [0.5, 0.38])
        va_crop = ImageEnhance.Contrast(_fit_cover(va, pol_w - 36, pol_h - 68, fx=fx, fy=fy, zoom=1.04)).enhance(1.06)
        pol = Image.new("RGBA", (pol_w, pol_h), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pol)
        pd.rounded_rectangle([0, 0, pol_w - 1, pol_h - 1], radius=8, fill=(247, 241, 229, 255), outline=(196, 184, 166, 255), width=2)
        pol.paste(va_crop, (18, 18))
        cap_txt = pol_cfg.get("caption", "")
        if cap_txt:
            pd.text((pol_w // 2, pol_h - 26), cap_txt, font=S.font("sans_semibold_italic", 23), fill=(72, 60, 50, 255), anchor="mm")
        pol_rot = pol.rotate(float(pol_cfg.get("angle_deg", 6.5)), resample=Image.Resampling.BICUBIC, expand=True)
        pol_x, pol_y = int(pol_cfg.get("x", 740)), int(pol_cfg.get("y", 845))
        pol_sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        pol_sh.paste(Image.new("RGBA", pol_rot.size, (0, 0, 0, 185)), (pol_x + 12, pol_y + 18), pol_rot.split()[3])
        bg = Image.alpha_composite(bg, pol_sh.filter(ImageFilter.GaussianBlur(26)))
        bg.alpha_composite(pol_rot, (pol_x, pol_y))

    # Left typography stack
    logo = _make_logo_white(S, 94)
    bg.alpha_composite(logo, (112, 102))

    tx = cfg.get("text", {})
    l1 = tx.get("line1", "")
    l2_box = tx.get("line2_red_box", "")
    l3 = tx.get("line3", "")
    subs = tx.get("subtitle_lines", [])
    footer = tx.get("footer", "")

    if l1:
        bg = _text_shadow(bg, (108, 286), l1, _gf(S, "sans_extrabold", 104), WHITE, blur=14, offset=(0, 6))

    d = ImageDraw.Draw(bg)
    if l2_box:
        f_box = _gf(S, "sans_black", 122)
        bw = int(round(d.textlength(l2_box, font=f_box)))
        bx0, by0 = 104, 434
        bx1, by1 = bx0 + bw + 66, by0 + 170
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=16, fill=BRAND_RED)
        d.text((bx0 + 33, (by0 + by1) // 2 + 2), l2_box, font=f_box, fill=WHITE, anchor="lm")

    if l3:
        bg = _text_shadow(bg, (108, 646), l3, _gf(S, "sans_black", 112), CREAM_SOFT, blur=14, offset=(0, 6))

    d = ImageDraw.Draw(bg)
    f_sub = S.font("sans_semibold_italic", 46)
    for i, sl in enumerate(subs[:2]):
        d.text((112, 824 + i * 60), sl, font=f_sub, fill=(216, 206, 192, 255))

    if footer:
        d.rectangle([112, 1214, 174, 1222], fill=CRIMSON)
        d.text((196, 1218), footer, font=_gf(S, "sans_bold", 34), fill=WHITE, anchor="lm")

    return bg


def render_closeup(S: Series, cfg: dict) -> Image.Image:
    raw_im = ImageOps.exif_transpose(Image.open(cfg["portrait"]["src"])).convert("RGB")
    iw, ih = raw_im.size
    cu = cfg.get("closeup", {})
    x0, y0, x1, y1 = cu.get("crop_box", [0.0, 0.11, 0.88, 0.90])
    crop_im = raw_im.crop((int(iw * x0), int(ih * y0), int(iw * x1), int(ih * y1)))
    crop_im = ImageEnhance.Contrast(crop_im).enhance(1.06)
    crop_im = ImageEnhance.Color(crop_im).enhance(1.04)
    crop_im = ImageEnhance.Sharpness(crop_im).enhance(1.06)

    gw = int(W * float(cu.get("right_zone_frac", 0.64)))
    fx, fy = cu.get("focus", [0.45, 0.39])
    zoom = float(cu.get("zoom", 1.02))
    p_sharp = _fit_cover(crop_im, gw, H, fx=fx, fy=fy, zoom=zoom).convert("RGBA")

    bg = Image.new("RGBA", (W, H), BG_HEX)
    bg = _apply_left_blur_feather(bg, p_sharp, blur_radius=18, blur_end=0.26, fade_span=0.34, gw=gw)
    bg = _overlay_branding_and_polaroid(bg, S, cfg)
    return bg.convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)


def render_fullbody(S: Series, cfg: dict) -> Image.Image:
    raw_im = ImageOps.exif_transpose(Image.open(cfg["portrait"]["src"])).convert("RGB")
    fb = cfg.get("fullbody", {})
    wm_box = fb.get("watermark_inpaint_box")
    if wm_box:
        raw_im = Image.fromarray(_inpaint_watermark(np.array(raw_im), wm_box, int(fb.get("watermark_luma", 105))), "RGB")

    iw, ih = raw_im.size
    x0, y0, x1, y1 = fb.get("crop_box", [0.0, 0.09, 1.0, 1.0])
    crop_im = raw_im.crop((int(iw * x0), int(ih * y0), int(iw * x1), int(ih * y1)))
    crop_im = ImageEnhance.Contrast(crop_im).enhance(1.06)
    crop_im = ImageEnhance.Color(crop_im).enhance(1.04)
    crop_im = ImageEnhance.Sharpness(crop_im).enhance(1.06)

    target_w = int(round(crop_im.width * (H / crop_im.height)))
    p_real = crop_im.resize((target_w, H), Image.Resampling.LANCZOS).convert("RGB")

    gw = int(W * float(fb.get("right_zone_frac", 0.64)))
    if target_w < gw:
        ext_w = gw - target_w
        real_arr = np.array(p_real, dtype=np.float32)
        ov = 110
        strip = real_arr[:, :38, :]
        row_prof = np.median(strip, axis=1)
        ext_base = np.repeat(row_prof[:, None, :], ext_w + ov, axis=1)

        ext_src = real_arr[:, :min(170, target_w), :][:, ::-1, :]
        ext_tex = cv2.resize(ext_src, (ext_w + ov, H), interpolation=cv2.INTER_CUBIC)
        # Light optical lens bokeh blur matching close-up (never heavy fog!)
        ext_tex = cv2.GaussianBlur(ext_tex, (0, 0), sigmaX=14.0, sigmaY=12.0)
        ext_base_soft = cv2.GaussianBlur(ext_base, (0, 0), sigmaX=16.0, sigmaY=14.0)

        yy_rel = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
        tex_w = np.clip((0.68 - yy_rel) / 0.22, 0.0, 1.0) * 0.85
        ext_arr = ext_base_soft * (1.0 - tex_w) + ext_tex * tex_w

        full_arr = np.empty((H, gw, 3), dtype=np.float32)
        full_arr[:, :ext_w, :] = ext_arr[:, :ext_w, :]
        full_arr[:, ext_w:, :] = real_arr
        t_ov = np.linspace(0.0, 1.0, ov, dtype=np.float32)
        t_ov = t_ov * t_ov * (3.0 - 2.0 * t_ov)
        full_arr[:, ext_w:ext_w + ov, :] = (
            ext_arr[:, ext_w:ext_w + ov, :] * (1.0 - t_ov[None, :, None])
            + real_arr[:, :ov, :] * t_ov[None, :, None]
        )
        p_sharp = Image.fromarray(np.clip(full_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    else:
        p_sharp = _fit_cover(p_real, gw, H, fx=0.5, fy=0.45, zoom=1.0).convert("RGBA")

    bg = Image.new("RGBA", (W, H), BG_HEX)
    bg = _apply_left_blur_feather(bg, p_sharp, blur_radius=8, blur_end=0.24, fade_span=0.34, gw=gw)
    bg = _overlay_branding_and_polaroid(bg, S, cfg)
    return bg.convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)


def _load_clue_image(clue_cfg: dict) -> Image.Image:
    """Load still image (EXIF-normalized) or extract a video frame at `ss` seconds."""
    src = clue_cfg["src"]
    if src.lower().endswith(VIDEO_EXTS):
        ss = float(clue_cfg.get("ss", 0.0))
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open clue video: {src}")
        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            target_f = max(0, int(round(ss * fps)))
            if total > 0:
                target_f = min(total - 1, target_f)
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_f)
            ok, bgr = cap.read()
            if not ok or bgr is None:
                cap.set(cv2.CAP_PROP_POS_MSEC, ss * 1000.0)
                ok, bgr = cap.read()
            if not ok or bgr is None:
                raise RuntimeError(f"Cannot read frame at ss={ss}s from: {src}")
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            return Image.fromarray(rgb, "RGB")
        finally:
            cap.release()
    return ImageOps.exif_transpose(Image.open(src)).convert("RGB")


def _make_cream_base(S: Series, right_band_x: float = 0.60) -> Image.Image:
    bg = S.paper().convert("RGB").resize((W, H), Image.Resampling.LANCZOS).convert("RGBA")
    d = ImageDraw.Draw(bg)
    if right_band_x < 1.0:
        d.rectangle([int(W * right_band_x), 0, W, H], fill=(224, 212, 192, 128))
    m1, m2 = 46, 58
    d.rectangle([m1, m1, W - m1, H - m1], outline=(192, 178, 158, 220), width=3)
    d.rectangle([m2, m2, W - m2, H - m2], outline=(210, 198, 178, 165), width=2)
    tk = 44
    for (cx, cy, sx, sy) in ((m1, m1, 1, 1), (W - m1, m1, -1, 1), (m1, H - m1, 1, -1), (W - m1, H - m1, -1, -1)):
        d.line([(cx, cy), (cx + sx * tk, cy)], fill=BRAND_RED, width=6)
        d.line([(cx, cy), (cx, cy + sy * tk)], fill=BRAND_RED, width=6)
    return bg


def _make_mystery_portrait(portrait_cfg: dict, pw: int, ph: int) -> Image.Image:
    im = ImageOps.exif_transpose(Image.open(portrait_cfg["src"])).convert("RGB")
    iw, ih = im.size
    x0, y0, x1, y1 = portrait_cfg.get("crop_box", [0.0, 0.11, 0.90, 0.89])
    crop = im.crop((int(iw * x0), int(ih * y0), int(iw * x1), int(ih * y1)))
    fx, fy = portrait_cfg.get("focus", [0.47, 0.38])
    zoom = float(portrait_cfg.get("zoom", 1.03))
    base = _fit_cover(crop, pw, ph, fx=fx, fy=fy, zoom=zoom)
    soft = base.filter(ImageFilter.GaussianBlur(radius=9))
    gray = ImageOps.grayscale(soft).convert("RGB")
    mix = Image.blend(soft, gray, 0.72)
    arr = np.array(mix, dtype=np.float32)
    arr[:, :, 0] = np.clip(arr[:, :, 0] * 0.44 + 16.0, 0, 255)
    arr[:, :, 1] = np.clip(arr[:, :, 1] * 0.38 + 13.0, 0, 255)
    arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.35 + 12.0, 0, 255)
    yy, xx = np.meshgrid(np.linspace(-1, 1, ph, dtype=np.float32), np.linspace(-1, 1, pw, dtype=np.float32), indexing="ij")
    dist = np.sqrt((xx * 1.05) ** 2 + ((yy + 0.08) * 0.95) ** 2)
    vig = np.clip(1.0 - np.clip((dist - 0.38) / 0.85, 0.0, 1.0) * 0.62, 0.38, 1.0)
    arr *= vig[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _paste_mystery_frame(bg: Image.Image, S: Series, portrait_cfg: dict, px: int, py: int, pw: int, ph: int, q_size: int = 430, tag_size: int = 25) -> Image.Image:
    myst = _make_mystery_portrait(portrait_cfg, pw, ph)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([px - 18, py + 18, px + pw + 24, py + ph + 34], fill=(32, 24, 18, 108))
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(32)))

    d = ImageDraw.Draw(bg)
    d.rectangle([px - 22, py - 22, px + pw + 22, py + ph + 22], fill=(254, 251, 246, 255), outline=(198, 184, 164, 255), width=3)
    bg.paste(myst, (px, py))
    d = ImageDraw.Draw(bg)
    d.rectangle([px - 22, py - 22, px + min(260, pw // 3), py - 8], fill=BRAND_RED)
    d.rectangle([px + 20, py + 20, px + pw - 20, py + ph - 20], outline=(243, 236, 223, 55), width=2)

    q_cx, q_cy = px + pw // 2, py + ph // 2 - 12
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    r_g = int(min(pw, ph) * 0.25)
    ImageDraw.Draw(glow).ellipse([q_cx - r_g, q_cy - r_g, q_cx + r_g, q_cy + r_g], fill=(16, 12, 10, 120))
    bg = Image.alpha_composite(bg, glow.filter(ImageFilter.GaussianBlur(42)))

    f_q = _gf(S, "sans_black", q_size)
    ql = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(ql).text((q_cx, q_cy + 12), "?", font=f_q, fill=(0, 0, 0, 185), anchor="mm")
    bg = Image.alpha_composite(bg, ql.filter(ImageFilter.GaussianBlur(20)))
    ImageDraw.Draw(bg).text((q_cx, q_cy), "?", font=f_q, fill=(248, 242, 230, 245), anchor="mm")

    ptag = portrait_cfg.get("tag", "BẬT MÍ TRONG TRAILER")
    if ptag:
        f_ptag = _gf(S, "sans_bold", tag_size)
        d = ImageDraw.Draw(bg)
        ptw = int(round(d.textlength(ptag, font=f_ptag)))
        bh = int(tag_size * 1.85)
        ty = py + int(ph * 0.055)
        d.rounded_rectangle([q_cx - ptw // 2 - 22, ty, q_cx + ptw // 2 + 22, ty + bh], radius=bh // 2, fill=(205, 10, 8, 228))
        d.text((q_cx, ty + bh // 2), ptag, font=f_ptag, fill=WHITE, anchor="mm")
    return bg


def _paste_logo_and_trailer_badge(bg: Image.Image, S: Series, x: int, y: int, lh: int = 92, badge_txt: str = "TRAILER"):
    lw_img, _ = S.logo_split()
    logo = lw_img.resize((int(round(lw_img.width * (lh / lw_img.height))), lh), Image.Resampling.LANCZOS)
    bg.alpha_composite(logo, (x, y))
    if badge_txt:
        d = ImageDraw.Draw(bg)
        f_tr = _gf(S, "sans_black", 34)
        tr_w = int(round(d.textlength(badge_txt, font=f_tr)))
        tx0 = x + logo.width + 32
        ty0 = y + (lh - 54) // 2
        d.rounded_rectangle([tx0, ty0, tx0 + tr_w + 44, ty0 + 54], radius=10, fill=BRAND_RED)
        d.text((tx0 + 22, ty0 + 27), badge_txt, font=f_tr, fill=WHITE, anchor="lm")


def _make_clue_card(S: Series, clue_cfg: dict, cw: int, ch: int, default_num: str, cap_size: int = 22) -> Image.Image:
    im = _load_clue_image(clue_cfg)
    fx, fy = clue_cfg.get("focus", [0.50, 0.45])
    zoom = float(clue_cfg.get("zoom", 1.04))
    num = str(clue_cfg.get("num", default_num))
    caption = clue_cfg.get("caption", "")

    pad = 12
    cap_h = 46 if caption else 12
    img_w = cw - pad * 2
    img_h = ch - pad - cap_h
    crop = ImageEnhance.Contrast(_fit_cover(im, img_w, img_h, fx=fx, fy=fy, zoom=zoom)).enhance(1.07)

    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=12, fill=(254, 251, 246, 255), outline=(198, 184, 164, 255), width=2)
    card.paste(crop, (pad, pad))

    f_n = _gf(S, "sans_black", 24 if cw < 500 else 28)
    nw = int(round(d.textlength(num, font=f_n))) + 24
    nh = 34 if cw < 500 else 40
    d.rounded_rectangle([pad + 10, pad + 10, pad + 10 + nw, pad + 10 + nh], radius=8, fill=BRAND_RED)
    d.text((pad + 10 + nw // 2, pad + 10 + nh // 2), num, font=f_n, fill=WHITE, anchor="mm")

    if caption:
        f_c = _gf(S, "sans_bold", cap_size)
        d.text((cw // 2, ch - cap_h // 2 - 2), caption, font=f_c, fill=TRAILER_INK, anchor="mm")
    return card


def _paste_with_shadow(bg: Image.Image, item: Image.Image, x: int, y: int, blur: int = 20, off=(6, 12), alpha: int = 105) -> Image.Image:
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", item.size, (26, 20, 16, alpha)), (x + off[0], y + off[1]), item.split()[3])
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(blur)))
    bg.alpha_composite(item, (x, y))
    return bg


def render_trailer(S: Series, cfg: dict) -> Image.Image:
    """Layout A (approved 22/12/2026) — 2-column magazine grid for new-guest Trailer only.

    3 equal straight horizontal clue cards sit cleanly below the left headline with a strict
    >=80px clearance from the guest's mystery portrait outer border (never touch portrait).
    """
    clues = cfg.get("clues", [])
    if len(clues) != 3:
        raise ValueError(f"Layout A trailer thumbnail requires exactly 3 clues, got {len(clues)}")

    px, py, pw, ph = 1600, 155, 790, 1100
    frame_left_x = px - 22  # 1578 (includes white matte border)

    tx = cfg.get("text", {})
    bg = _make_cream_base(S, right_band_x=0.60)
    bg = _paste_mystery_frame(bg, S, cfg["portrait"], px=px, py=py, pw=pw, ph=ph, q_size=430, tag_size=25)
    _paste_logo_and_trailer_badge(bg, S, 138, 128, lh=92, badge_txt=tx.get("badge", "TRAILER"))

    d = ImageDraw.Draw(bg)
    kicker = tx.get("kicker", "KHÁCH MỜI SỐ NÀY")
    d.text((142, 294), kicker, font=_gf(S, "sans_bold", 34), fill=TRAILER_MUTED)
    d.rectangle([142, 352, 256, 360], fill=BRAND_RED)

    line1 = tx.get("line1", "TÁC GIẢ SỐ NÀY")
    f_l1 = _gf(S, "sans_black", 122)
    while d.textlength(line1, font=f_l1) > 1320 and f_l1.size > 72:
        f_l1 = _gf(S, "sans_black", f_l1.size - 4)
    d.text((134, 404), line1, font=f_l1, fill=TRAILER_INK)

    line2 = tx.get("line2_red", "LÀ AI?")
    f_l2 = _gf(S, "sans_black", 198)
    while d.textlength(line2, font=f_l2) > 1320 and f_l2.size > 110:
        f_l2 = _gf(S, "sans_black", f_l2.size - 6)
    d.text((132, 540), line2, font=f_l2, fill=BRAND_RED)

    hook_txt = tx.get("hook_pill", "")
    if hook_txt:
        f_hk = _gf(S, "sans_bold", 40)
        while d.textlength(hook_txt, font=f_hk) > 1260 and f_hk.size > 26:
            f_hk = _gf(S, "sans_bold", f_hk.size - 2)
        htw = int(round(d.textlength(hook_txt, font=f_hk)))
        d.rounded_rectangle([140, 796, 140 + htw + 60, 876], radius=12, fill=TRAILER_INK)
        d.text((170, 836), hook_txt, font=f_hk, fill=WHITE, anchor="lm")

    clues_label = tx.get("clues_label", "3 GỢI Ý TRONG TRAILER")
    f_cl = _gf(S, "sans_bold", 26)
    d.text((142, 926), clues_label, font=f_cl, fill=TRAILER_MUTED)
    lbl_end = min(1400, 142 + int(round(d.textlength(clues_label, font=f_cl))) + 24)
    d.line([(lbl_end, 941), (1462, 941)], fill=(198, 184, 164, 210), width=3)

    x0, y_row = 140, 978
    cw, ch, gap = 420, 296, 31
    row_right = x0 + 3 * cw + 2 * gap  # 1462 -> 116px clear of frame_left_x=1578
    assert row_right <= frame_left_x - 80, f"Layout A clue row too close to portrait border! row_right={row_right}, frame_left={frame_left_x}"

    for i, clue in enumerate(clues):
        card = _make_clue_card(S, clue, cw, ch, f"0{i + 1}", cap_size=22)
        bg = _paste_with_shadow(bg, card, x0 + i * (cw + gap), y_row, blur=20, off=(6, 12), alpha=105)

    return bg.convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)


def save_qa_sheet(S: Series, rendered: list, qa_path: str, dur_label: str):
    n = len(rendered)
    qa_w = 1340 if n == 1 else 2640
    qa_h = 1020 if n == 1 else 1060
    qa = Image.new("RGB", (qa_w, qa_h), (22, 22, 26))
    qd = ImageDraw.Draw(qa)

    for i, (label, im) in enumerate(rendered):
        x0 = (30 if n == 1 else 40 + i * 1320)
        y_img = 52 if n == 1 else 72
        qd.text((x0, 16 if n == 1 else 22), label, font=S.font("sans_bold", 22 if n == 1 else 28), fill=(240, 212, 168))
        qa.paste(im, (x0, y_img))
        mini = im.resize((320, 180), Image.Resampling.LANCZOS)
        my = y_img + 752
        qa.paste(mini, (x0, my))
        qd.rounded_rectangle([x0 + 320 - 58, my + 180 - 26, x0 + 320 - 6, my + 180 - 6], radius=4, fill=(0, 0, 0))
        qd.text((x0 + 320 - 32, my + 180 - 16), dur_label, font=S.font("sans_bold", 13), fill=(255, 255, 255), anchor="mm")
        qd.text((x0 + 340, my + 82), "Cỡ điện thoại 320×180", font=S.font("sans_semibold", 20), fill=(200, 200, 210))

    os.makedirs(os.path.dirname(os.path.abspath(qa_path)), exist_ok=True)
    qa.save(qa_path, "PNG", optimize=True)
    print(f"[OK] QA sheet: {qa_path}")


def main():
    ap = argparse.ArgumentParser(description="Build BookStory YouTube Thumbnail (Option 3 closeup / fullbody / both, or Layout A trailer).")
    ap.add_argument("--config", required=True, help="Path to thumbnail JSON config")
    ap.add_argument("--mode", choices=["closeup", "fullbody", "both", "trailer"], default="both", help="Template/framing variant to render")
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding="utf-8"))
    S = Series()
    rendered = []

    if args.mode in ("closeup", "both"):
        im_c = render_closeup(S, cfg)
        out_c = cfg["out_closeup"]
        os.makedirs(os.path.dirname(os.path.abspath(out_c)), exist_ok=True)
        im_c.save(out_c, "PNG", optimize=True)
        print(f"[OK] Closeup: {out_c} ({im_c.size})")
        rendered.append(("CLOSE-UP  ·  " + os.path.basename(out_c), im_c))

    if args.mode in ("fullbody", "both"):
        im_f = render_fullbody(S, cfg)
        out_f = cfg["out_fullbody"]
        os.makedirs(os.path.dirname(os.path.abspath(out_f)), exist_ok=True)
        im_f.save(out_f, "PNG", optimize=True)
        print(f"[OK] Full-Body: {out_f} ({im_f.size})")
        rendered.append(("FULL-BODY  ·  " + os.path.basename(out_f), im_f))

    if args.mode == "trailer":
        im_t = render_trailer(S, cfg)
        out_t = cfg["out_trailer"]
        os.makedirs(os.path.dirname(os.path.abspath(out_t)), exist_ok=True)
        im_t.save(out_t, "PNG", optimize=True)
        print(f"[OK] Trailer (Layout A): {out_t} ({im_t.size})")
        rendered.append(("TRAILER (LAYOUT A)  ·  " + os.path.basename(out_t), im_t))

    qa_path = cfg.get("qa_sheet")
    if qa_path and rendered:
        default_dur = "0:25" if args.mode == "trailer" else "16:32"
        save_qa_sheet(S, rendered, qa_path, cfg.get("duration_label", default_dur))


if __name__ == "__main__":
    main()
