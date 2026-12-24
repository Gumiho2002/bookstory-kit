# -*- coding: utf-8 -*-
"""
build_guest_trailer.py — Reusable BookStory Guest Reveal Trailer Generator (v1.0)
Works for ANY future BookStory guest via a single JSON config (see examples/v3/trailer_template.json).

Structure (~25s, 1920x1080, 25fps, bt709, -16 LUFS):
  Act 1 (3.0s): Dark Editorial Mystery Hook ("Tác giả tiếp theo là ai?")
  Act 2 (3x3.5s = 10.5s): 3 Visual Archival Clues (alternating left/right dark dossier cards, muted clips/photos)
  Act 3 (quote dur): Best Standalone Quote on camera (bottom-center ALL CAPS crimson climax + animated red underline + swoosh SFX)
  Act 4 (7.0s): Distinct Prestige Dark-Editorial Reveal Ident (static portrait, Lora Bold name, roles, BookStory white/red logo, CTA)

Usage:
  python build_guest_trailer.py --trailer <trailer_config.json>
"""
import os, sys, json, math, shutil, argparse, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
os.environ.setdefault("BOOKSTORY_SKILL_DIR", SKILL_DIR)
os.environ.setdefault("BOOKSTORY_FONTS", os.path.join(SKILL_DIR, "resources", "fonts"))

from bookstory_series import Series, eo, eio, clamp  # noqa: E402

W, H, FPS = 1920, 1080, 25
SR = 48000

VENC = [
    "-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "20",
    "-maxrate", "12M", "-bufsize", "24M", "-g", "50", "-bf", "2",
    "-profile:v", "high", "-level:v", "4.1",
    "-r", str(FPS), "-video_track_timescale", "12800",
    "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    "-an",
]

# BookStory Warm Cream-Paper Palette (100% synced with Ident / brand_spec.json)
C_INK = (33, 27, 23)             # BookStory ink (#211B17)
C_INK_SOFT = (110, 96, 84)       # BookStory ink_soft (#6E6054)
C_SHADE = (196, 182, 160)        # Warm parchment hairline
C_CREAM = (250, 245, 235)        # Warm cream white (for climax quote on footage)
C_PLATE = (252, 249, 243)        # Gallery card frame (#FCF9F3)
C_RED = (205, 10, 8)             # BookStory brand_red (#CD0A08)
C_CRIMSON = (232, 24, 18)        # BookStory crimson_text (#E81812)


def db(x):
    return 10.0 ** (x / 20.0)


def read_audio_stereo(path, ss=0.0, dur=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss > 0:
        cmd += ["-ss", f"{ss:.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def write_wav_stereo(path, arr):
    arr = np.clip(arr, -0.98, 0.98)
    i16 = (arr * 32767.0).astype(np.int16)
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(i16.tobytes())


def synth_swoosh(dur=0.42, gain_db=-10.0):
    n = int(SR * dur)
    rng = np.random.default_rng(77)
    noise = rng.normal(0, 1, n).astype(np.float32)
    # Soft bandpass-like sweep via moving-average difference
    t = np.linspace(0, 1, n, dtype=np.float32)
    env = np.maximum(0.0, np.sin(np.pi * t)) ** 1.6
    k = np.hanning(35).astype(np.float32); k /= k.sum()
    smooth = np.convolve(noise, k, mode="same")
    sig = (noise - smooth * 0.7) * env * db(gain_db) * 0.45
    return np.stack([sig, sig], axis=1)


def synth_click(gain_db=-8.0):
    n = int(SR * 0.035)
    t = np.arange(n, dtype=np.float32) / SR
    sig = (np.sin(2 * np.pi * 1950 * t) * 0.6 + np.sin(2 * np.pi * 3400 * t) * 0.4) * np.exp(-t * 140.0)
    sig *= db(gain_db) * 0.55
    return np.stack([sig, sig], axis=1)


def synth_keystroke(seed, gain_db=-14.0):
    rng = np.random.default_rng(seed)
    n = int(SR * 0.028)
    t = np.arange(n, dtype=np.float32) / SR
    f = 2400.0 + rng.uniform(-350, 350)
    sig = (np.sin(2 * np.pi * f * t) + 0.45 * rng.normal(0, 1, n)) * np.exp(-t * 190.0)
    sig = sig.astype(np.float32) * db(gain_db) * 0.35
    return np.stack([sig, sig], axis=1)


def build_cream_editorial_bg(S: Series, accent_right_strip=False):
    """BookStory warm cream paper (exact Ident palette) + double parchment border + red corner ticks."""
    im = S.paper().copy().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rectangle([42, 42, W - 43, H - 43], outline=C_SHADE + (155,), width=1)
    d.rectangle([52, 52, W - 53, H - 53], outline=(210, 198, 178, 110), width=1)
    cr = C_RED + (195,)
    d.line([(42, 42), (82, 42)], fill=cr, width=2)
    d.line([(42, 42), (42, 82)], fill=cr, width=2)
    d.line([(W - 82, H - 43), (W - 43, H - 43)], fill=cr, width=2)
    d.line([(W - 43, H - 82), (W - 43, H - 43)], fill=cr, width=2)
    if accent_right_strip:
        # Distinct editorial magazine accent band on the right behind the portrait (different from Episode Ident!)
        d.rectangle([1440, 53, W - 53, H - 53], fill=(228, 217, 199, 130))
        d.line([(1440, 53), (1440, H - 53)], fill=(196, 182, 160, 140), width=1)
    return Image.alpha_composite(im, ov)


def fit_cover_zoom(img, tw, th, zoom=1.0, focus_y=0.45):
    iw, ih = img.size
    scale = max(tw / iw, th / ih) * zoom
    nw, nh = tw / scale, th / scale
    cx, cy = iw * 0.5, ih * focus_y
    x0 = max(0.0, min(iw - nw, cx - nw * 0.5))
    y0 = max(0.0, min(ih - nh, cy - nh * 0.5))
    return img.crop((x0, y0, x0 + nw, y0 + nh)).resize((tw, th), Image.Resampling.LANCZOS)


def make_rounded_mask(w, h, r):
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=r * 2, fill=255)
    return m.resize((w, h), Image.Resampling.LANCZOS)


def draw_rich_wrapped_text(img, S, text, x, y, max_w, font_key="sans_semibold", size=40, line_h=56, alpha=1.0):
    """Draw wrapped text with *red* keyword highlights on dark background."""
    font = S.font(font_key, size)
    # Tokenize keeping *...* spans
    tokens = []
    in_red = False
    for part in text.split("*"):
        for w in part.split():
            tokens.append((w, in_red))
        in_red = not in_red

    # Wrap tokens into lines
    lines = []
    cur, cur_w = [], 0.0
    d = ImageDraw.Draw(img)
    sp_w = d.textlength(" ", font=font)
    for w, is_r in tokens:
        ww = d.textlength(w, font=font)
        if cur and cur_w + sp_w + ww > max_w:
            lines.append(cur)
            cur, cur_w = [(w, is_r)], ww
        else:
            if cur:
                cur_w += sp_w
            cur.append((w, is_r))
            cur_w += ww
    if cur:
        lines.append(cur)

    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    cy = y
    for line in lines:
        cx = float(x)
        for idx, (w, is_r) in enumerate(line):
            col = (C_RED if is_r else C_INK) + (int(255 * alpha),)
            dl.text((cx, cy), w, font=font, fill=col, anchor="ls")
            cx += dl.textlength(w, font=font) + sp_w
        cy += line_h
    img.alpha_composite(lay)
    return cy


def extract_video_frames(path, ss, n_frames, tw, th):
    """Read n_frames RGB frames at 25fps from a video clip, cover-cropped to (tw, th)."""
    cmd = [
        "ffmpeg", "-v", "error", "-ss", f"{ss:.2f}", "-i", path,
        "-vf", f"fps={FPS},scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},setsar=1",
        "-frames:v", str(n_frames), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    ]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.uint8)
    got = len(arr) // (tw * th * 3)
    arr = arr[:got * tw * th * 3].reshape(got, th, tw, 3)
    frames = [Image.fromarray(arr[i], "RGB") for i in range(got)]
    while len(frames) < n_frames:
        frames.append(frames[-1])
    return frames


def build_trailer(cfg_path):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    S = Series()

    # Ink + Red BookStory logo for cream paper, and White + Red for footage shot
    logo_col = S.logo_color()
    logo_wr = S.logo_white_red()

    def scaled_col_logo(h_px):
        w_px = int(round(logo_col.width * (h_px / logo_col.height)))
        return logo_col.resize((w_px, h_px), Image.Resampling.LANCZOS)

    def scaled_wr_logo(h_px):
        w_px = int(round(logo_wr.width * (h_px / logo_wr.height)))
        return logo_wr.resize((w_px, h_px), Image.Resampling.LANCZOS)

    lg_top = scaled_col_logo(48)
    lg_ident = scaled_col_logo(60)
    lg_clue = scaled_col_logo(38)
    lg_vid = scaled_wr_logo(42)

    # Timeline durations
    dur_hook = float(cfg.get("hook", {}).get("dur", 3.0))
    clues = cfg["clues"]
    dur_clues = sum(float(c.get("dur", 3.5)) for c in clues)
    q = cfg["climax_quote"]
    dur_quote = float(q["out"]) - float(q["in"])
    dur_ident = float(cfg.get("reveal_ident", {}).get("dur", 7.0))

    total_dur = dur_hook + dur_clues + dur_quote + dur_ident
    total_f = int(round(total_dur * FPS))
    print(f"Trailer timeline: hook={dur_hook:.2f}s + clues={dur_clues:.2f}s + quote={dur_quote:.2f}s + ident={dur_ident:.2f}s = {total_dur:.2f}s ({total_f}f)", flush=True)

    # Preload warm BookStory cream-paper backgrounds (100% synced with Ident!)
    bg_hook = build_cream_editorial_bg(S, accent_right_strip=False)
    bg_clue_r = bg_hook
    bg_clue_l = bg_hook
    bg_ident = build_cream_editorial_bg(S, accent_right_strip=True)

    # Preload clue media
    CARD_W, CARD_H, CARD_R = 880, 620, 18
    card_mask = make_rounded_mask(CARD_W, CARD_H, CARD_R)
    clue_assets = []
    for c in clues:
        nf_c = int(round(float(c.get("dur", 3.5)) * FPS))
        if c["type"] == "video":
            frs = extract_video_frames(c["src"], float(c.get("ss", 0.0)), nf_c, CARD_W, CARD_H)
            clue_assets.append(("video", frs))
        else:
            im = ImageOps.exif_transpose(Image.open(c["src"])).convert("RGB")
            clue_assets.append(("image", im))

    # Preload climax quote video frames (1920x1080)
    nf_q = int(round(dur_quote * FPS))
    quote_frames = extract_video_frames(q["video"], float(q["in"]), nf_q, W, H)

    # Preload dark scrim for climax quote
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sc_arr = np.zeros((H, W, 4), dtype=np.uint8)
    for yy in range(int(H * 0.56), H):
        frac = max(0.0, (yy - H * 0.56) / (H * 0.44))
        sc_arr[yy, :, 3] = int(round(205 * (frac ** 1.35)))
    scrim = Image.fromarray(sc_arr, "RGBA")

    # Preload static portrait plate for Reveal Ident (NO zoom!)
    ri = cfg["reveal_ident"]
    pw_, phh = 520, 660
    im_port = ImageOps.exif_transpose(Image.open(ri["photo"])).convert("RGB")
    r_sc = max(pw_ / im_port.width, phh / im_port.height)
    bb = im_port.resize((int(round(im_port.width * r_sc)), int(round(im_port.height * r_sc))), Image.Resampling.LANCZOS)
    fx, fy = ri.get("focus", [0.5, 0.30])
    cx0 = int(clamp(fx * bb.width - pw_ / 2, 0, bb.width - pw_))
    cy0 = int(clamp(fy * bb.height - phh * 0.36, 0, bb.height - phh))
    port_crop = bb.crop((cx0, cy0, cx0 + pw_, cy0 + phh)).convert("RGBA")
    bd = 10
    port_plate = Image.new("RGBA", (pw_ + bd * 2, phh + bd * 2), C_PLATE + (255,))
    port_plate.alpha_composite(port_crop, (bd, bd))
    # Distinct BookStory crimson ribbon accent bar on top-left of portrait plate
    pd_ = ImageDraw.Draw(port_plate)
    pd_.rectangle([0, 0, port_plate.width - 1, port_plate.height - 1], outline=C_SHADE + (210,), width=1)
    pd_.rectangle([0, 0, 110, 5], fill=C_RED + (255,))
    port_sh = S.shadow_of(port_plate, blur=24, op=0.38, off=(0, 12))

    # SFX event timeline
    sfx_events = []  # (time_sec, type)
    sfx_events.append((0.35, "click"))

    out_mp4 = cfg["out_mp4"]
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    tmp_vid = out_mp4.replace(".mp4", "_vid_tmp.mp4")
    tmp_wav = out_mp4.replace(".mp4", "_aud_tmp.wav")

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        *VENC, tmp_vid,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    # Record QA frame numbers
    qa_frames = {}

    # ---------- ACT 1: MYSTERY HOOK ----------
    nf_hook = int(round(dur_hook * FPS))
    hook_tag = cfg.get("hook", {}).get("tag", "KHÁCH MỜI TIẾP THEO")
    hook_title = cfg.get("hook", {}).get("title", "Tác giả tiếp theo là ai?")
    for i in range(nf_hook):
        t = i / FPS
        fr = bg_hook.copy()
        # Top-center BookStory white/red logo
        pl = eo((t - 0.10) / 0.50)
        if pl > 0:
            l2 = lg_top.copy(); l2.putalpha(lg_top.getchannel("A").point(lambda v: int(v * pl)))
            fr.alpha_composite(l2, ((W - lg_top.width) // 2, 110))
        # Red tracked tag + rule
        ptag = eo((t - 0.25) / 0.45)
        if ptag > 0:
            wl = S.text_size(hook_tag, S.font("sans_bold", 22), 6)[0]
            S.draw_text(fr, ((W - wl) // 2, 435), hook_tag, "sans_bold", 22, C_RED, spacing=6, alpha=ptag)
            gw = int(48 * ptag)
            ImageDraw.Draw(fr).rectangle([W // 2 - gw, 456, W // 2 + gw, 460], fill=C_RED + (255,))
        # Main Lora Bold mystery question rising from mask (in BookStory ink)
        pt = eo((t - 0.55) / 0.65)
        if pt > 0:
            f_h = S.font("serif_bold", 84)
            tw = int(round(f_h.getlength(hook_title)))
            S.draw_text(fr, ((W - tw) // 2, 575 + int(22 * (1 - pt))), hook_title, "serif_bold", 84, C_INK, alpha=pt)
        rgb = fr.convert("RGB")
        if t < 0.25:
            rgb = S._fade_black(rgb, 1.0 - t / 0.25)
        if t > dur_hook - 0.25:
            rgb = S._fade_black(rgb, (t - (dur_hook - 0.25)) / 0.25)
        if i == int(nf_hook * 0.65):
            qa_frames["01_hook"] = rgb.copy()
        proc.stdin.write(rgb.tobytes())

    # ---------- ACT 2: VISUAL CLUES ----------
    t_cursor = dur_hook
    for idx, c in enumerate(clues):
        dur_c = float(c.get("dur", 3.5))
        nf_c = int(round(dur_c * FPS))
        sfx_events.append((t_cursor + 0.12, "click"))
        side = "right" if idx % 2 == 0 else "left"
        bg_c = bg_clue_r if side == "right" else bg_clue_l
        kind, asset = clue_assets[idx]
        num_str = f"{idx + 1:02d}"
        tag_str = c.get("tag", f"GỢI Ý {num_str}")
        text_str = c["text"]

        if side == "right":
            card_x, card_y = 910, 230
            txt_x, txt_w = 130, 710
            wm_x = 120
        else:
            card_x, card_y = 130, 230
            txt_x, txt_w = 1080, 710
            wm_x = 1070

        for i in range(nf_c):
            t = i / FPS
            p = i / max(1, nf_c - 1)
            fr = bg_c.copy()
            # Subtle oversized watermarked clue number in warm parchment
            S.draw_text(fr, (wm_x, 380), num_str, "serif_bold", 210, C_INK_SOFT, alpha=0.10)
            # Top-right BookStory ink+red logo bug
            fr.alpha_composite(lg_clue, (W - 68 - lg_clue.width, 64))

            # Visual card entrance
            pc = eo(t / 0.42)
            slide_off = int(round((1.0 - pc) * (36 if side == "right" else -36)))
            cx = card_x + slide_off
            cy = card_y

            # Card drop shadow + cream plate border
            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle(
                [cx - 4, cy + 10, cx + CARD_W + 4, cy + CARD_H + 16],
                radius=CARD_R + 4, fill=(33, 27, 23, int(86 * pc))
            )
            fr = Image.alpha_composite(fr, sh.filter(ImageFilter.GaussianBlur(22)))

            bd_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(bd_im).rounded_rectangle(
                [cx - 5, cy - 5, cx + CARD_W + 5, cy + CARD_H + 5],
                radius=CARD_R + 5, fill=C_PLATE + (int(255 * pc),), outline=C_SHADE + (int(210 * pc),), width=2
            )
            fr = Image.alpha_composite(fr, bd_im)

            if kind == "video":
                media = asset[i]
            else:
                media = fit_cover_zoom(asset, CARD_W, CARD_H, zoom=1.00 + 0.065 * p, focus_y=float(c.get("focus_y", 0.42)))
            # Apply fade-in alpha on media mask
            m_a = card_mask.point(lambda v: int(v * pc)) if pc < 0.99 else card_mask
            fr.paste(media, (cx, cy), m_a)

            # Clue tag + red bar + rich wrapped text
            pt = eo((t - 0.14) / 0.45)
            if pt > 0:
                S.draw_text(fr, (txt_x, 420), tag_str, "sans_bold", 22, C_RED, spacing=5, alpha=pt)
                ImageDraw.Draw(fr).rectangle([txt_x, 440, txt_x + int(56 * pt), 444], fill=C_RED + (255,))
                draw_rich_wrapped_text(fr, S, text_str, txt_x, 515 + int(14 * (1 - pt)), txt_w,
                                       font_key="sans_semibold", size=40, line_h=58, alpha=pt)

            rgb = fr.convert("RGB")
            if t < 0.20:
                rgb = S._fade_black(rgb, 1.0 - t / 0.20)
            if t > dur_c - 0.22:
                rgb = S._fade_black(rgb, (t - (dur_c - 0.22)) / 0.22)
            if i == int(nf_c * 0.55):
                qa_frames[f"0{idx+2}_clue{idx+1}"] = rgb.copy()
            proc.stdin.write(rgb.tobytes())
        t_cursor += dur_c

    # ---------- ACT 3: SIGNATURE CLIMAX QUOTE (with bottom-center ALL CAPS red + animated underline + swoosh) ----------
    t_quote_start = t_cursor
    lead_text = q["lead_text"]
    lead_t = float(q["lead_t"])
    lead_dur = float(q.get("lead_dur", 1.15))
    climax_text = q["climax_text"].upper()
    climax_t = float(q["climax_t"])

    # Schedule keystroke SFX for typed lead line + click & swoosh for climax + underline
    n_keys = max(4, len(lead_text) // 3)
    for k in range(n_keys):
        sfx_events.append((t_quote_start + lead_t + lead_dur * (k / n_keys), f"key_{k}"))
    sfx_events.append((t_quote_start + climax_t, "click"))
    sfx_events.append((t_quote_start + climax_t + 0.14, "swoosh"))

    f_lead = S.font("sans_medium", 34)
    f_climax = S.font("sans_bold", 62)
    # Use ExtraBold / Black if available
    try:
        from PIL import ImageFont
        f_climax = ImageFont.truetype(os.path.join(SKILL_DIR, "resources", "fonts", "BeVietnamPro-Black.ttf"), 62)
    except Exception:
        pass

    for i in range(nf_q):
        t = i / FPS
        fr = quote_frames[i].convert("RGBA")
        # Subtle slow push-in handled or clean direct studio shot + bottom dark scrim
        fr = Image.alpha_composite(fr, scrim)
        # Top-right BookStory white/red logo on footage
        fr.alpha_composite(lg_vid, (W - 52 - lg_vid.width, 36))

        d = ImageDraw.Draw(fr)
        # Lead-in typed line (centered bottom-above-climax)
        if t >= lead_t:
            prog = clamp((t - lead_t) / max(0.2, lead_dur))
            n_ch = max(1, int(round(len(lead_text) * prog)))
            shown = lead_text[:n_ch]
            lw_full = d.textlength(lead_text, font=f_lead)
            lx = (W - lw_full) / 2.0
            ly = 890
            d.text((lx + 2, ly + 2), shown, font=f_lead, fill=(0, 0, 0, 180), anchor="ls")
            d.text((lx, ly), shown, font=f_lead, fill=C_CREAM + (255,), anchor="ls")

        # Climax ALL CAPS crimson line + animated center-out red underline!
        if t >= climax_t:
            pc = eo((t - climax_t) / 0.35)
            cw = d.textlength(climax_text, font=f_climax)
            cx = (W - cw) / 2.0
            cy = 972 + int(round(18 * (1.0 - pc)))
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dl = ImageDraw.Draw(lay)
            dl.text((cx + 3, cy + 3), climax_text, font=f_climax, fill=(0, 0, 0, int(200 * pc)), anchor="ls")
            dl.text((cx, cy), climax_text, font=f_climax, fill=C_CRIMSON + (int(255 * pc),), anchor="ls")
            # Animated red underline opening smoothly from center
            pu = eo((t - climax_t - 0.12) / 0.42)
            if pu > 0:
                half_u = int(round((cw * 0.5 + 10) * pu))
                uy = cy + 16
                dl.rounded_rectangle([W // 2 - half_u, uy, W // 2 + half_u, uy + 6], radius=3, fill=C_CRIMSON + (255,))
            fr = Image.alpha_composite(fr, lay)

        rgb = fr.convert("RGB")
        if t < 0.16:
            rgb = S._fade_black(rgb, 1.0 - t / 0.16)
        if t > dur_quote - 0.25:
            rgb = S._fade_black(rgb, (t - (dur_quote - 0.25)) / 0.25)
        if i == int(nf_q * 0.82):
            qa_frames["05_climax"] = rgb.copy()
        proc.stdin.write(rgb.tobytes())
    t_cursor += dur_quote

    # ---------- ACT 4: DISTINCT PRESTIGE DARK-EDITORIAL REVEAL IDENT ----------
    t_ident_start = t_cursor
    sfx_events.append((t_ident_start + 0.35, "click"))
    nf_id = int(round(dur_ident * FPS))
    g_name = ri["name"]
    g_roles = ri["roles"]
    g_label = ri.get("label", "TÁC GIẢ  ·  KHÁCH MỜI")
    g_cta = ri.get("cta", "ĐÓN XEM TRÊN KÊNH BOOKSTORY")
    X = 160

    for i in range(nf_id):
        t = i / FPS
        fr = bg_ident.copy()
        # Top-left BookStory ink+red logo + slogan
        pl = eo((t - 0.15) / 0.50)
        if pl > 0:
            l2 = lg_ident.copy(); l2.putalpha(lg_ident.getchannel("A").point(lambda v: int(v * pl)))
            fr.alpha_composite(l2, (X, 118))

        # Crimson label + rule
        ptag = eo((t - 0.35) / 0.45)
        if ptag > 0:
            S.draw_text(fr, (X, 340), g_label, "sans_bold", 22, C_RED, spacing=6, alpha=ptag)
            ImageDraw.Draw(fr).rectangle([X, 360, X + int(64 * ptag), 364], fill=C_RED + (255,))

        # Guest Name in Lora Bold (BookStory ink)
        pn = eo((t - 0.55) / 0.60)
        if pn > 0:
            S.draw_text(fr, (X, 470 + int(20 * (1 - pn))), g_name, "serif_bold", 98, C_INK, alpha=pn)

        # Roles one per line
        ry = 548
        for j, role in enumerate(g_roles):
            pr = eo((t - 0.90 - 0.16 * j) / 0.48)
            if pr > 0:
                S.draw_text(fr, (X, ry + int(12 * (1 - pr))), role, "sans_medium", 30, C_INK_SOFT, alpha=pr)
            ry += 48

        # Divider + CTA pill/bar
        pcta = eo((t - 1.65) / 0.55)
        if pcta > 0:
            ImageDraw.Draw(fr).rectangle([X, ry + 26, X + int(520 * pcta), ry + 28], fill=C_SHADE + (220,))
            ImageDraw.Draw(fr).rounded_rectangle([X, ry + 64, X + 24, ry + 68], radius=2, fill=C_RED + (int(255 * pcta),))
            S.draw_text(fr, (X + 38, ry + 74), g_cta, "sans_bold", 21, C_INK, spacing=4, alpha=pcta)

        # Right static luxury portrait (NO zoom!)
        pp = eo((t - 0.25) / 0.70)
        if pp > 0:
            pl_c = port_plate.copy()
            pl_c.putalpha(int(255 * pp))
            sh_c = port_sh.copy()
            sh_c.putalpha(sh_c.getchannel("A").point(lambda v: int(v * pp)))
            px, py = 1190, 200 + int(22 * (1 - pp))
            fr.alpha_composite(sh_c, (px - 40, py - 40))
            fr.alpha_composite(pl_c, (px, py))

        rgb = fr.convert("RGB")
        if t < 0.28:
            rgb = S._fade_black(rgb, 1.0 - t / 0.28)
        if t > dur_ident - 0.55:
            rgb = S._fade_black(rgb, (t - (dur_ident - 0.55)) / 0.55)
        if i == int(nf_id * 0.65):
            qa_frames["06_reveal_ident"] = rgb.copy()
        proc.stdin.write(rgb.tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("Video encoding failed")

    # ---------- AUDIO MIX (Music bed + Climax voice + Logo sting + SFX -> -16 LUFS) ----------
    n_samples = int(round((total_f / FPS) * SR))
    mix = np.zeros((n_samples, 2), dtype=np.float32)

    # 1. Cinematic music bed across entire trailer (dips gently during climax quote, blooms on Reveal Ident!)
    mus_cfg = cfg["music"]
    _mus_file = os.path.expandvars(mus_cfg["file"])
    mus = read_audio_stereo(_mus_file, float(mus_cfg.get("ss", 0.0)), total_dur + 1.0)
    if len(mus) < n_samples:
        mus = np.pad(mus, ((0, n_samples - len(mus)), (0, 0)))
    mus = mus[:n_samples]

    # Build smooth gain envelope
    env = np.full(n_samples, db(float(mus_cfg.get("base_db", -9.0))), dtype=np.float32)
    q0_s = int(t_quote_start * SR)
    q1_s = int((t_quote_start + dur_quote) * SR)
    ramp = int(0.35 * SR)
    duck_g = db(float(mus_cfg.get("under_voice_db", -16.0)))
    bloom_g = db(float(mus_cfg.get("ident_db", -8.0)))
    env[q0_s:q1_s] = duck_g
    # Smooth dip into quote
    if q0_s - ramp >= 0:
        env[q0_s - ramp:q0_s] = np.linspace(env[q0_s - ramp - 1], duck_g, ramp)
    # Smooth bloom into Reveal Ident
    if q1_s + ramp < n_samples:
        env[q1_s:q1_s + ramp] = np.linspace(duck_g, bloom_g, ramp)
        env[q1_s + ramp:] = bloom_g
    # Fade in 0.4s, fade out 1.4s
    fi_n = int(0.4 * SR); fo_n = int(1.4 * SR)
    env[:fi_n] *= np.linspace(0.0, 1.0, fi_n)
    env[-fo_n:] *= np.linspace(1.0, 0.0, fo_n)
    mix += mus * env[:, None]

    # 2. Climax quote clean voice
    v_arr = read_audio_stereo(q["audio"], float(q["in"]), dur_quote)
    vn = min(len(v_arr), n_samples - q0_s)
    # 18ms cosine fades
    ef = min(int(0.018 * SR), vn // 4)
    v_arr[:ef] *= np.linspace(0, 1, ef)[:, None]
    v_arr[vn - ef:vn] *= np.linspace(1, 0, ef)[:, None]
    mix[q0_s:q0_s + vn] += v_arr[:vn] * db(float(q.get("voice_db", 0.0)))

    # 3. Optional logo sting at Reveal Ident start
    _sting_file = os.path.expandvars(mus_cfg["logo_sting"]) if mus_cfg.get("logo_sting") else ""
    if _sting_file and os.path.exists(_sting_file):
        st_arr = read_audio_stereo(_sting_file, 0.0, min(5.0, dur_ident))
        i0 = int(t_ident_start * SR)
        sn = min(len(st_arr), n_samples - i0)
        mix[i0:i0 + sn] += st_arr[:sn] * db(float(mus_cfg.get("logo_db", -7.0)))

    # 4. Crisp subtle SFX (click, keystroke, swoosh)
    for ts, kind in sfx_events:
        i0 = int(ts * SR)
        if kind == "click":
            s_arr = synth_click(-9.0)
        elif kind == "swoosh":
            s_arr = synth_swoosh(0.42, -9.0)
        else:
            seed = int(kind.split("_")[1]) + 100
            s_arr = synth_keystroke(seed, -13.0)
        sn = min(len(s_arr), n_samples - i0)
        if sn > 0 and i0 >= 0:
            mix[i0:i0 + sn] += s_arr[:sn]

    write_wav_stereo(tmp_wav, mix)

    # Mux video + two-pass loudnorm audio (-16 LUFS, TP -2.0) -> final out_mp4
    # First measure integrated loudness
    r1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", tmp_wav,
         "-af", "loudnorm=I=-16:TP=-2.0:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True
    )
    js_start = r1.stderr.rfind("{")
    js_end = r1.stderr.rfind("}") + 1
    stats = json.loads(r1.stderr[js_start:js_end])
    af = (
        f"loudnorm=I=-16:TP=-2.0:LRA=11:linear=true:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", tmp_vid, "-i", tmp_wav,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
        "-movflags", "+faststart", out_mp4
    ], check=True)
    for f in (tmp_vid, tmp_wav):
        if os.path.exists(f):
            os.remove(f)

    # Save 6-tile QA contact sheet
    if cfg.get("qa_sheet"):
        keys = sorted(qa_frames.keys())
        cols = 3; rows = (len(keys) + cols - 1) // cols
        TW, TH = 640, 360
        sheet = Image.new("RGB", (cols * TW, rows * TH), (15, 15, 15))
        d = ImageDraw.Draw(sheet)
        for i, k in enumerate(keys):
            im = qa_frames[k].resize((TW, TH), Image.Resampling.LANCZOS)
            r_, c_ = divmod(i, cols)
            sheet.paste(im, (c_ * TW, r_ * TH))
            d.rectangle([c_*TW+4, r_*TH+4, c_*TW+240, r_*TH+28], fill=(0, 0, 0))
            d.text((c_*TW+8, r_*TH+8), k, fill=(255, 235, 90))
        os.makedirs(os.path.dirname(cfg["qa_sheet"]), exist_ok=True)
        sheet.save(cfg["qa_sheet"])
        print("[OK] QA sheet:", cfg["qa_sheet"], flush=True)

    print("[DONE] Trailer:", out_mp4, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--trailer", required=True)
    args = ap.parse_args()
    build_trailer(args.trailer)
