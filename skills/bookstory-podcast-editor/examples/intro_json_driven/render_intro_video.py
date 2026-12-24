import os
import subprocess
import json
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter
# --- thuong hieu: lay tu skill (resources/brand_spec.json qua scripts/bookstory_brand.py) - chung cho Claude & Antigravity
import sys as _sys
def _find_skill_dir():
    cands = [
        os.environ.get("BOOKSTORY_SKILL_DIR", ""),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
        os.path.join(os.path.expanduser("~"), ".gemini", "config", "plugins", "bookstory", "skills", "bookstory-podcast-editor"),
        os.path.join(os.path.expanduser("~"), ".gemini", "config", "skills", "bookstory-podcast-editor"),
        os.path.join(os.path.expanduser("~"), ".claude", "skills", "bookstory-podcast-editor"),
        os.path.join(os.path.expanduser("~"), ".agents", "skills", "bookstory-podcast-editor"),
    ]
    for d in cands:
        if d and os.path.exists(os.path.join(d, "scripts", "bookstory_brand.py")):
            return d
    return os.path.join(os.path.expanduser("~"), ".gemini", "config", "skills", "bookstory-podcast-editor")

SKILL_DIR = _find_skill_dir()
_sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
from bookstory_brand import Brand as _Brand
_B = _Brand()

_HERE = os.path.dirname(os.path.abspath(__file__))
_CFG = json.load(open(os.path.join(_HERE, "..", "episode_config.json"), encoding="utf-8"))
EP_DIR = _CFG["episode_dir"]
INTRO_DIR = _HERE
GFX_DIR = os.path.join(EP_DIR, "_render_tmp", "gfx")
EP_NUM = _CFG["episode_number"]
GUEST_LINE = "Khách mời: " + _CFG["guest"]["polite_name"]

FPS = 25
W, H = 1920, 1080
SW, SH = 2112, 1188
CFG = json.load(open(os.path.join(INTRO_DIR, "intro_cuts.json"), encoding="utf-8"))
VIDEO_CUTS = [(c["name"], c["frames"]) for c in CFG["cuts"]]
LOGO_START = sum(n for _, n in VIDEO_CUTS) / FPS      # 19.84
TOTAL_DUR = round(LOGO_START + 3.28, 2)               # 23.12
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))            # 578 frames
CUT_STARTS = []
_acc = 0
for _, _n in VIDEO_CUTS:
    CUT_STARTS.append(_acc / FPS)
    _acc += _n


def F(name, size):
    return ImageFont.truetype(_B.font_path(name), size)


BRAND_RED = _B.color("brand_red")
CRIMSON = _B.color("crimson_text")
WHITE = _B.color("white")
SOFT = _B.color("soft_highlight")


def ease_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ease_in_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 4.0 * x * x * x if x < 0.5 else 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0


def make_text_sprite(text, font_name, size, color):
    font = F(font_name, size)
    pad = 24
    dummy = Image.new("RGBA", (10, 10))
    bb = ImageDraw.Draw(dummy).textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    sw, sh = tw + pad * 2, th + pad * 2
    shd = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shd)
    sd.text((pad - bb[0] + 3, pad - bb[1] + 5), text, font=font, fill=(0, 0, 0, 235))
    sd.text((pad - bb[0], pad - bb[1] + 2), text, font=font, fill=(0, 0, 0, 195))
    shd = shd.filter(ImageFilter.GaussianBlur(8))
    fg = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(fg).text((pad - bb[0], pad - bb[1]), text, font=font, fill=color)
    return Image.alpha_composite(shd, fg), pad, tw, th


def paste_sprite_raw(canvas, sp, px, py, alpha=1.0):
    if alpha <= 0.01:
        return
    if alpha < 0.99:
        sp = sp.copy()
        sp.putalpha(sp.getchannel("A").point(lambda p: int(p * alpha)))
    canvas.alpha_composite(sp, (int(round(px)), int(round(py))))


def paste_mask_reveal_up(canvas, sprite_info, x, y, prog, anchor="tl"):
    """Clips text to its baseline box and slides smoothly upward from behind the baseline."""
    if prog <= 0.01:
        return
    p = ease_out_cubic(prog)
    sp, pad, tw, th = sprite_info
    alpha = min(1.0, prog / 0.28)
    base_px = int(round(x - sp.width / 2)) if anchor == "center" else int(round(x - pad))
    base_py = int(round(y - sp.height / 2)) if anchor == "center" else int(round(y - pad))

    # Visible window matches final settled box
    win_y0 = base_py + pad - 6
    win_y1 = base_py + sp.height - pad + 10
    win_x0 = base_px
    win_x1 = base_px + sp.width

    shift_y = int(round((1.0 - p) * (th + 14)))
    src_y = base_py + shift_y

    # Crop only the portion of `sp` inside [win_y0, win_y1]
    crop_top = max(0, win_y0 - src_y)
    crop_bot = min(sp.height, win_y1 - src_y)
    if crop_bot <= crop_top:
        return
    cropped = sp.crop((0, crop_top, sp.width, crop_bot))
    paste_sprite_raw(canvas, cropped, base_px, src_y + crop_top, alpha=alpha)


def paste_mask_reveal_right(canvas, sprite_info, x, y, prog, clip_left_x):
    """Slides text horizontally out from behind the vertical crimson accent bar (clipped at clip_left_x)."""
    if prog <= 0.01:
        return
    p = ease_out_cubic(prog)
    sp, pad, tw, th = sprite_info
    alpha = min(1.0, prog / 0.25)
    target_px = int(round(x - pad))
    target_py = int(round(y - pad))
    shift_x = int(round((1.0 - p) * min(tw + 28, 180)))
    cur_px = target_px - shift_x

    crop_left = max(0, int(round(clip_left_x)) - cur_px)
    if crop_left >= sp.width:
        return
    cropped = sp.crop((crop_left, 0, sp.width, sp.height))
    paste_sprite_raw(canvas, cropped, cur_px + crop_left, target_py, alpha=alpha)


def draw_typewriter(canvas, text, font_name, size, color, x, y, prog, t_since_end=0.0, anchor="tl"):
    """Reveals text character-by-character with a sleek 3px crimson vertical cursor."""
    if prog <= 0.0:
        return
    n_chars = max(1, min(len(text), int(round(min(1.0, prog) * len(text)))))
    sub = text[:n_chars]
    font = F(font_name, size)
    pad = 20
    dummy = Image.new("RGBA", (10, 10))
    bb_full = ImageDraw.Draw(dummy).textbbox((0, 0), text, font=font)
    bb_sub = ImageDraw.Draw(dummy).textbbox((0, 0), sub, font=font)
    full_w = bb_full[2] - bb_full[0]
    sub_w = bb_sub[2] - bb_sub[0]
    th = bb_full[3] - bb_full[1]

    # Render sub + shadow on small transparent layer
    sw, sh = full_w + pad * 2 + 18, th + pad * 2 + 8
    shd = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shd)
    sd.text((pad - bb_full[0] + 3, pad - bb_full[1] + 5), sub, font=font, fill=(0, 0, 0, 235))
    shd = shd.filter(ImageFilter.GaussianBlur(7))
    fg = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.text((pad - bb_full[0], pad - bb_full[1]), sub, font=font, fill=color)

    # Thin crimson cursor while typing and briefly (0.35s) after typing finishes
    if prog < 1.0 or t_since_end < 0.35:
        cur_alpha = 240 if prog < 1.0 else int(round(240 * max(0.0, 1.0 - t_since_end / 0.35)))
        cx0 = pad + sub_w + 5
        fd.rectangle([cx0, pad + 2, cx0 + 3, pad + th + 2], fill=(232, 24, 18, cur_alpha))

    layer = Image.alpha_composite(shd, fg)
    if anchor == "center":
        px = int(round(x - full_w / 2 - pad))
        py = int(round(y - th / 2 - pad))
    else:
        px = int(round(x - pad))
        py = int(round(y - pad))
    canvas.alpha_composite(layer, (px, py))


def draw_tracking_settle(canvas, text, font_name, size, color, x, y, prog, extra_px=14.0, anchor="tl"):
    """Cinematic film-title reveal: letter-spacing contracts smoothly to 0 as opacity fades in."""
    if prog <= 0.01:
        return
    p = ease_out_cubic(prog)
    alpha = min(1.0, prog / 0.45)
    sp_extra = (1.0 - p) * extra_px
    font = F(font_name, size)
    dummy = Image.new("RGBA", (10, 10))
    dd = ImageDraw.Draw(dummy)

    chars = list(text)
    advances = [dd.textlength(ch, font=font) for ch in chars]
    total_w = sum(advances) + sp_extra * max(0, len(chars) - 1)
    bb = dd.textbbox((0, 0), text, font=font)
    th = bb[3] - bb[1]
    pad = 24
    sw, sh = int(round(total_w)) + pad * 2 + 20, th + pad * 2 + 12

    shd = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shd)
    fg = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)

    cx = float(pad)
    ty = pad - bb[1]
    for ch, adv in zip(chars, advances):
        sd.text((cx + 3, ty + 5), ch, font=font, fill=(0, 0, 0, 235))
        fd.text((cx, ty), ch, font=font, fill=color)
        cx += adv + sp_extra

    shd = shd.filter(ImageFilter.GaussianBlur(7))
    layer = Image.alpha_composite(shd, fg)
    if anchor == "center":
        px = int(round(x - total_w / 2 - pad))
        py = int(round(y - th / 2 - pad))
    else:
        px = int(round(x - pad))
        py = int(round(y - pad))
    paste_sprite_raw(canvas, layer, px, py, alpha=alpha)


def load_white_red_logo():
    return _B.logo_white_red()


def decode_slim_frames(name, n_f):
    path = os.path.join(INTRO_DIR, f"{name}_slim.mp4")
    p = subprocess.Popen([
        "ffmpeg", "-v", "error", "-i", path,
        "-frames:v", str(n_f), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    ], stdout=subprocess.PIPE)
    raw = p.stdout.read(n_f * SW * SH * 3)
    p.wait()
    arr = np.frombuffer(raw, dtype=np.uint8)
    actual = len(arr) // (SW * SH * 3)
    frames = arr[:actual * SW * SH * 3].reshape(actual, SH, SW, 3)
    while len(frames) < n_f:
        frames = np.concatenate([frames, frames[-1:]], axis=0)
    return frames[:n_f]


def zoom_frame_subpixel(frame_1188, zoom):
    """Silky-smooth subpixel affine zoom anchored on dead-center face/body (50% X, 31% Y)."""
    s = (W / SW) * zoom
    tx = W * 0.50 - s * (SW * 0.50)
    ty = H * 0.31 - s * (SH * 0.31)
    M = np.array([[s, 0.0, tx], [0.0, s, ty]], dtype=np.float32)
    warped = cv2.warpAffine(frame_1188, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(warped, "RGB")


def get_cut_zoom(c_idx, lf, n_f):
    """Alternating gentle push-in / breathing pull-out; the last cut is the intimate climax push-in."""
    prog = lf / max(1, n_f - 1)
    if c_idx == len(VIDEO_CUTS) - 1:
        return 1.02 + 0.11 * ease_in_out_cubic(prog)
    pattern = [
        (1.00, 1.07, ease_out_cubic),
        (1.09, 1.01, ease_in_out_cubic),
        (1.00, 1.05, ease_in_out_cubic),
        (1.08, 1.01, ease_in_out_cubic),
        (1.01, 1.07, ease_out_cubic),
        (1.10, 1.01, ease_in_out_cubic),
    ]
    z0, z1, fn = pattern[c_idx % len(pattern)]
    return z0 + (z1 - z0) * fn(prog)


def build_logo_topright(logo_wr, ep_num, out_path):
    """Logo goc phai: CHI tao bang module chung (giong 03 tung pixel)."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    _B.build_logo_topright(ep_num, out_path)


def main():
    logo_raw = load_white_red_logo()
    logo_card_full = logo_raw.resize((int(round(logo_raw.width * 195 / logo_raw.height)), 195), Image.Resampling.LANCZOS)
    bug_path = os.path.join(GFX_DIR, "logo_topright.png")
    if not os.path.exists(bug_path):
        build_logo_topright(logo_raw, EP_NUM, bug_path)
    logo_bug = Image.open(bug_path).convert("RGBA")

    y_g, x_g = np.mgrid[0:H, 0:W]
    dist = np.sqrt(((x_g - 960.0) / 960.0) ** 2 + ((y_g - 520.0) / 540.0) ** 2)
    glow = np.clip(1.0 - dist * 0.85, 0.0, 1.0) ** 1.6
    card_bg_arr = np.zeros((H, W, 3), dtype=np.uint8)
    card_bg_arr[:, :, 0] = np.clip(10 + glow * 24, 0, 255).astype(np.uint8)
    card_bg_arr[:, :, 1] = np.clip(11 + glow * 20, 0, 255).astype(np.uint8)
    card_bg_arr[:, :, 2] = np.clip(15 + glow * 22, 0, 255).astype(np.uint8)
    for lx in range(120, W, 120):
        card_bg_arr[:, lx] = np.clip(card_bg_arr[:, lx].astype(int) + 5, 0, 255).astype(np.uint8)
    card_bg_img = Image.fromarray(card_bg_arr, "RGB")

    # Cinema Spotlight Vignette (keeps center speaker luminous; darkens outer surroundings up to 145/255)
    v_dist = np.sqrt(((x_g - W * 0.50) / (W * 0.44)) ** 2 + ((y_g - H * 0.38) / (H * 0.56)) ** 2)
    v_norm = np.clip((v_dist - 0.50) / 0.86, 0.0, 1.0)
    v_alpha = (145.0 * (v_norm ** 1.6)).astype(np.uint8)
    vig_arr = np.zeros((H, W, 4), dtype=np.uint8)
    vig_arr[:, :, 0] = 5
    vig_arr[:, :, 1] = 7
    vig_arr[:, :, 2] = 11
    vig_arr[:, :, 3] = v_alpha
    vignette_img = Image.fromarray(vig_arr, "RGBA")

    scrim_arr = np.zeros((H, W, 4), dtype=np.uint8)
    for py in range(620, H):
        frac = (py - 620) / (H - 620.0)
        scrim_arr[py, :, 3] = int(round(182 * (frac ** 1.5)))
    scrim_img = Image.fromarray(scrim_arr, "RGBA")

    SP = {
        "b1_l2": make_text_sprite("DOANH NHÂN", "BeVietnamPro-Black.ttf", 64, CRIMSON),
        "b2_l1": make_text_sprite("Và một cuộc đời nữa", "BeVietnamPro-SemiBold.ttf", 38, WHITE),
        "b3_l2": make_text_sprite("KINH DOANH", "BeVietnamPro-ExtraBold.ttf", 60, WHITE),
        "b3_r2": make_text_sprite("QUYẾT LIỆT", "BeVietnamPro-ExtraBold.ttf", 60, WHITE),
        "b3_r4": make_text_sprite("LÃNG MẠN", "BeVietnamPro-Black.ttf", 64, CRIMSON),
        "b4_l1": make_text_sprite("Khi lãng mạn,", "BeVietnamPro-SemiBold.ttf", 36, WHITE),
        "b4_l2": make_text_sprite("BỚT SỢ HÃI", "BeVietnamPro-ExtraBold.ttf", 56, WHITE),
        "b4_l5": make_text_sprite("KHÔNG TƯỞNG", "BeVietnamPro-Black.ttf", 56, CRIMSON),
        "tc_ep": make_text_sprite(f"TẬP {EP_NUM}", "BeVietnamPro-Bold.ttf", 28, (220, 24, 20, 255)),
        "tc_gs": make_text_sprite(GUEST_LINE, "BeVietnamPro-MediumItalic.ttf", 30, (232, 235, 240, 245)),
    }


    audio_master = os.path.join(INTRO_DIR, f"intro_tap{EP_NUM}_master.wav")
    out_mp4 = os.path.join(EP_DIR, f"BookStory_Tap{EP_NUM}_Intro_Demo.mp4")

    enc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-i", audio_master,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "18",
        "-maxrate", "14M", "-bufsize", "28M", "-g", "50", "-bf", "2",
        "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
        "-r", "25", "-video_track_timescale", "12800",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-movflags", "+faststart", out_mp4
    ], stdin=subprocess.PIPE)

    qa_target_times = [1.20, 5.96, 9.40, 11.40, 17.20, 19.60, LOGO_START + 1.40]
    qa_target_frames = {int(round(t * FPS)): t for t in qa_target_times}
    qa_captures = {}

    print("Rendering smooth zoom + diverse voice-locked intro frames...", flush=True)
    global_f = 0
    for c_idx, (nm, n_f) in enumerate(VIDEO_CUTS):
        frames_1188 = decode_slim_frames(nm, n_f)
        for lf in range(n_f):
            t = global_f / FPS
            z = get_cut_zoom(c_idx, lf, n_f)
            frame = zoom_frame_subpixel(frames_1188[lf], z).convert("RGBA")
            frame = Image.alpha_composite(frame, vignette_img)

            if c_idx > 0 and lf < 2:
                flash_a = 38 if lf == 0 else 15
                frame = Image.alpha_composite(frame, Image.new("RGBA", (W, H), (255, 250, 245, flash_a)))

            if t < 0.24:
                fa = int(round(255 * (1.0 - t / 0.24)))
                frame = Image.alpha_composite(frame, Image.new("RGBA", (W, H), (0, 0, 0, fa)))

            # BEAT 1 (0.00 - 4.24s) left zone: Typewriter + Baseline Mask Slide-Up + Tracking Settle
            if 0.0 <= t < 4.24:
                if t >= 0.06:
                    draw_typewriter(frame, "Một cuộc đời", "BeVietnamPro-SemiBold.ttf", 40, WHITE,
                                    58, 315, (t - 0.06) / 0.50, t_since_end=max(0.0, t - 0.56))
                if t >= 0.64:
                    paste_mask_reveal_up(frame, SP["b1_l2"], 58, 374, (t - 0.64) / 0.30)
                if t >= 1.86:
                    draw_tracking_settle(frame, "đầy vất vả & thách thức", "BeVietnamPro-MediumItalic.ttf", 36, SOFT,
                                         60, 456, (t - 1.86) / 0.40, extra_px=12.0)

            # BEAT 2 (4.24 - 6.44s) right zone: Crimson Bar Curtain Unmask + Film-Title Tracking Settle
            elif 4.24 <= t < 6.44:
                if t >= 4.40:
                    pb = ease_out_cubic((t - 4.40) / 0.24)
                    bar_h = int(round(132 * pb))
                    if bar_h > 4:
                        ImageDraw.Draw(frame).rounded_rectangle([1330, 336, 1338, 336 + bar_h], radius=3, fill=BRAND_RED)
                    paste_mask_reveal_right(frame, SP["b2_l1"], 1355, 335, (t - 4.40) / 0.32, clip_left_x=1338)
                if t >= 5.66:
                    draw_tracking_settle(frame, "NGHỆ THUẬT", "BeVietnamPro-Black.ttf", 62, CRIMSON,
                                         1355, 398, (t - 5.66) / 0.36, extra_px=14.0)

            # BEAT 3 (6.44 - 11.80s) dual zone: Typewriter + Masked Baseline Reveals (no underline)
            elif 6.44 <= t < 11.80:
                if t >= 6.62:
                    draw_typewriter(frame, "Kể cả trong", "BeVietnamPro-SemiBold.ttf", 36, WHITE,
                                    56, 240, (t - 6.62) / 0.46, t_since_end=max(0.0, t - 7.08))
                if t >= 7.20:
                    paste_mask_reveal_up(frame, SP["b3_l2"], 56, 292, (t - 7.20) / 0.28)
                if t >= 8.18:
                    draw_typewriter(frame, "không chỉ cần", "BeVietnamPro-MediumItalic.ttf", 34, SOFT,
                                    1440, 215, (t - 8.18) / 0.48, t_since_end=max(0.0, t - 8.66))
                if t >= 8.92:
                    paste_mask_reveal_up(frame, SP["b3_r2"], 1440, 262, (t - 8.92) / 0.28)
                if t >= 10.60:
                    draw_typewriter(frame, "mà rất cần", "BeVietnamPro-MediumItalic.ttf", 34, SOFT,
                                    1440, 352, (t - 10.60) / 0.36, t_since_end=max(0.0, t - 10.96))
                if t >= 11.04:
                    paste_mask_reveal_up(frame, SP["b3_r4"], 1440, 398, (t - 11.04) / 0.28)

            # BEAT 4 (11.80 - 17.48s) right zone: Crimson Bar Curtain + Mask Slide-Up + Typewriter
            elif 11.80 <= t < 17.48:
                if t >= 12.30:
                    pb = ease_out_cubic((t - 12.30) / 0.24)
                    bar_h = int(round(296 * pb))
                    if bar_h > 4:
                        ImageDraw.Draw(frame).rounded_rectangle([1372, 292, 1380, 292 + bar_h], radius=3, fill=BRAND_RED)
                    paste_mask_reveal_right(frame, SP["b4_l1"], 1397, 290, (t - 12.30) / 0.30, clip_left_x=1380)
                if t >= 13.12:
                    paste_mask_reveal_up(frame, SP["b4_l2"], 1397, 340, (t - 13.12) / 0.28)
                if t >= 14.82:
                    draw_typewriter(frame, "để làm những thứ", "BeVietnamPro-MediumItalic.ttf", 32, SOFT,
                                    1397, 422, (t - 14.82) / 0.60, t_since_end=max(0.0, t - 15.42))
                if t >= 15.70:
                    draw_typewriter(frame, "có thể nói là...", "BeVietnamPro-MediumItalic.ttf", 32, SOFT,
                                    1397, 464, (t - 15.70) / 0.60, t_since_end=max(0.0, t - 16.30))
                if t >= 16.78:
                    paste_mask_reveal_up(frame, SP["b4_l5"], 1397, 516, (t - 16.78) / 0.28)

            # BEAT 5 (17.48 - 19.84s): Scrim + Typewriter + Cinematic Tracking Settle Climax (only underline)
            elif 17.48 <= t < LOGO_START:
                frame = Image.alpha_composite(frame, scrim_img)
                if t >= 17.66:
                    draw_typewriter(frame, "Nếu các bạn mong muốn...", "BeVietnamPro-SemiBold.ttf", 44, WHITE,
                                    960, 812, (t - 17.66) / 0.80, t_since_end=max(0.0, t - 18.46), anchor="center")
                if t >= 19.04:
                    draw_tracking_settle(frame, "PHẢI BẮT ĐẦU!", "BeVietnamPro-Black.ttf", 82, CRIMSON,
                                         960, 905, (t - 19.04) / 0.38, extra_px=14.0, anchor="center")
                if t >= 19.08:
                    uw = int(round(300 * ease_out_cubic((t - 19.08) / 0.32)))
                    if uw > 4:
                        ImageDraw.Draw(frame).rounded_rectangle([960 - uw, 976, 960 + uw, 983], radius=3, fill=CRIMSON)

            # Top-Right BookStory | TẬP 2 Bug
            bug_a = 1.0 if t < (LOGO_START - 0.25) else max(0.0, (LOGO_START - t) / 0.25)
            if bug_a > 0.02:
                if bug_a < 0.99:
                    lb = logo_bug.copy()
                    lb.putalpha(lb.getchannel("A").point(lambda p: int(p * bug_a)))
                    frame = Image.alpha_composite(frame, lb)
                else:
                    frame = Image.alpha_composite(frame, logo_bug)

            rgb = frame.convert("RGB")
            if global_f in qa_target_frames:
                qa_captures[global_f] = rgb.copy()
            enc.stdin.write(rgb.tobytes())
            global_f += 1

    # BEAT 6 (19.84 - 23.12s): Animated Title Card
    n_logo_frames = TOTAL_FRAMES - global_f
    for lf in range(n_logo_frames):
        lt = lf / FPS
        dur_l = n_logo_frames / FPS
        frame = card_bg_img.copy().convert("RGBA")

        if lt < 0.28:
            fl = int(round(45 * ((1.0 - lt / 0.28) ** 2)))
            frame = Image.alpha_composite(frame, Image.new("RGBA", (W, H), (200, 20, 16, fl)))

        if lt < 0.45:
            sc = 0.86 + 0.14 * ease_out_cubic(lt / 0.45)
            la = min(1.0, lt / 0.18)
        else:
            sc = 1.00 + 0.02 * ((lt - 0.45) / max(0.1, dur_l - 0.45))
            la = 1.0

        lw = int(round(logo_card_full.width * sc))
        lh = int(round(logo_card_full.height * sc))
        lg = logo_card_full.resize((lw, lh), Image.Resampling.BICUBIC)
        if la < 0.99:
            lg.putalpha(lg.getchannel("A").point(lambda p: int(p * la)))
        frame.alpha_composite(lg, ((W - lw) // 2, 462 - lh // 2))

        if lt >= 0.18:
            bw = int(round(56 * ease_out_cubic((lt - 0.18) / 0.42)))
            if bw > 2:
                ImageDraw.Draw(frame).rounded_rectangle([960 - bw, 605, 960 + bw, 610], radius=2, fill=BRAND_RED)

        if lt >= 0.30:
            paste_mask_reveal_up(frame, SP["tc_ep"], 960, 650, (lt - 0.30) / 0.36, anchor="center")
        if lt >= 0.42:
            paste_mask_reveal_up(frame, SP["tc_gs"], 960, 696, (lt - 0.42) / 0.38, anchor="center")

        if lt > dur_l - 0.50:
            fo = int(round(255 * ((lt - (dur_l - 0.50)) / 0.50)))
            frame = Image.alpha_composite(frame, Image.new("RGBA", (W, H), (0, 0, 0, min(255, fo))))

        rgb = frame.convert("RGB")
        if global_f in qa_target_frames:
            qa_captures[global_f] = rgb.copy()
        enc.stdin.write(rgb.tobytes())
        global_f += 1

    enc.stdin.close()
    rc = enc.wait()
    assert rc == 0, f"Encoder failed rc={rc}"
    print(f"[DONE] Rendered {global_f} frames ({global_f/FPS:.2f}s) -> {out_mp4} ({os.path.getsize(out_mp4)/1024/1024:.1f} MB)")

    keys = sorted(qa_captures.keys())[:6]
    grid = Image.new("RGB", (1920, 720))
    for i, k in enumerate(keys):
        r, c = divmod(i, 3)
        grid.paste(qa_captures[k].resize((640, 360), Image.Resampling.LANCZOS), (c * 640, r * 360))
    grid.save(os.path.join(INTRO_DIR, f"qa_intro_tap{EP_NUM}_grid.jpg"), quality=92)
    if len(qa_captures) >= 7:
        qa_captures[sorted(qa_captures.keys())[6]].resize((960, 540), Image.Resampling.LANCZOS).save(
            os.path.join(INTRO_DIR, f"qa_intro_tap{EP_NUM}_card.jpg"), quality=92
        )
    print("[DONE] Saved visual QA grids!")


if __name__ == "__main__":
    main()
