r"""
bookstory_series.py - do hoa BookStory "ban 3 video" (12/2026, kich ban dung moi).
Nguon so lieu: resources/brand_spec.json, muc "series". KHONG ve lai cac thanh phan nay o script khac.

Ngon ngu hinh anh (khac CEO Today): trang giay kem am co van giay, chu tieu de co chan (Lora),
dau trang ruy bang do (ribbon bookmark) thay cho thanh vuong, the chuong mo bang hieu ung lat trang,
so chuong La Ma chim trong giay thay cho so do khong lo, logo goc phai chi co chu BookStory.

Thanh phan:
  logo_bug()                    -> PNG 1920x1080 (logo goc tren phai, KHONG co so tap)
  lower_third_frames(...)       -> khung RGBA co chuyen dong (ruy bang roi xuong, the giay mo ra)
  topic_bar(...)                -> PNG thanh chu de chuong (goc duoi trai, hien suot chuong)
  note_frames(...)              -> khung RGBA: ghi chu / trich dan / thap Maslow (ben phai khach, ben trai Host)
  chapter_card_frames(...)      -> khung RGB the chuyen chuong (lat trang)
  ident_frames(...)             -> khung RGB ident 8 s (logo hien -> keo xuong phan khach moi)
  next_card_frames(...)         -> khung RGB end card "Video tiep theo ... To be continued..."
  next_label_frames(...)        -> khung RGBA nhan "VIDEO TIEP THEO" dat tren canh trich doan video sau
Ghi file: write_rgb_mp4(), write_rgba_mkv() (ffv1 bgra, 06 doc nhu cau noi bat).
"""
import os, json, math, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC_PATH = os.path.join(SKILL_DIR, "resources", "brand_spec.json")
LOGO_SRC = os.path.join(SKILL_DIR, "resources", "bookstory_logo.png")
FONT_DIR = os.path.join(SKILL_DIR, "resources", "fonts")
W, H, FPS = 1920, 1080, 25


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def eo(x):            # ease out cubic
    x = clamp(x); return 1 - (1 - x) ** 3


def eio(x):           # ease in-out cubic
    x = clamp(x); return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def eback(x, s=1.3):  # ease out back (nhe)
    x = clamp(x); return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


class Series:
    def __init__(self, spec_path=None):
        spec = json.load(open(spec_path or SPEC_PATH, encoding="utf-8"))
        self.S = spec["series"]
        self.C = {k: tuple(v) for k, v in self.S["colors"].items()}
        self._fc = {}
        self._paper = None
        self.ev = []                       # su kien am thanh chu (key / click) cua lan ve gan nhat

    # ---------- SFX chu (chi 2 loai: go phim co + click chuot) ----------
    def ev_reset(self):
        self.ev = []

    def ev_add(self, kind, t, pan=0.5):
        self.ev.append((kind, round(t, 3), pan))

    def take_sfx(self, dur, gain=1.0):
        """Tra ve am thanh (N,2) float32 48 kHz cho cac su kien da ghi khi ve khung (dong bo theo khung hinh)."""
        SR = 48000; n = int(round(dur * SR)); out = np.zeros((n, 2), np.float32)
        rng = np.random.default_rng(11)
        def bp(x, lo, hi):
            f = np.fft.rfftfreq(len(x), 1 / SR); X = np.fft.rfft(x)
            X *= (1 / np.sqrt(1 + (lo / (f + 1e-6)) ** 4)) * (1 / np.sqrt(1 + (f / hi) ** 4)); return np.fft.irfft(X, len(x))
        def dn(L, lo, hi, tau):
            z = bp(rng.standard_normal(L), lo, hi); z /= np.abs(z).max() + 1e-6; return z * np.exp(-np.arange(L) / SR / tau)
        def ring(L, f, tau): t_ = np.arange(L) / SR; return np.sin(2 * np.pi * f * t_) * np.exp(-t_ / tau)
        def key():
            L = int(0.09 * SR); p = rng.uniform(0.93, 1.07); x = dn(L, 2800 * p, 9000, 0.0022) * 0.85 + ring(L, 4100 * p, 0.003) * 0.25
            o = int(rng.uniform(0.010, 0.014) * SR); x[o:] += dn(L - o, 250, 1600, 0.009) * 0.75 + ring(L - o, 300 * p, 0.012) * 0.55
            return x * 0.10 * rng.uniform(0.8, 1.15)
        def click():
            L = int(0.03 * SR); one = lambda lv, f: (dn(L, 1800, 7500, 0.0016) * 0.7 + ring(L, f, 0.0028) * 0.45) * lv
            x = np.zeros(int(0.11 * SR)); x[:L] += one(1.0, 3200); x[int(0.072 * SR):int(0.072 * SR) + L] += one(0.45, 3600); return x * 0.16
        for kind, t, pan in self.ev:
            sig = key() if kind == "key" else click()
            i = int(round(t * SR))
            if i >= n: continue
            L = min(len(sig), n - i)
            out[i:i + L, 0] += sig[:L] * (1 - pan) * 2 * 1.5 * gain; out[i:i + L, 1] += sig[:L] * pan * 2 * 1.5 * gain
        return out

    def type_events(self, t0, text, cps=30.0, pan=0.5):
        """Go tung ky tu tu t0 (cps ky tu/giay): ghi su kien phim theo khung; tra ve ham so ky tu theo t."""
        n = len(text); f_last = -1
        for k in range(1, n + 1):
            tk = t0 + (k - 1) / cps
            f = int(np.ceil(tk * FPS - 1e-6))
            if f != f_last and text[k - 1].strip():
                self.ev_add("key", f / FPS, pan); f_last = f
        return lambda t: max(0, min(n, int((t - t0) * cps) + 1)) if t >= t0 else 0

    # ---------- fonts ----------
    def font(self, role, size):
        key = (role, size)
        if key in self._fc:
            return self._fc[key]
        fn, wght = self.S["fonts"][role]
        p = os.path.join(FONT_DIR, fn)
        if not os.path.exists(p):
            raise SystemExit(f"[DUNG] Thieu font {p} (font di kem skill, resources/fonts)")
        f = ImageFont.truetype(p, size)
        if wght:
            f.set_variation_by_axes([wght])
        self._fc[key] = f
        return f

    def text_size(self, txt, f, spacing=0):
        bb = f.getbbox(txt)
        return bb[2] - bb[0] + spacing * max(0, len(txt) - 1), bb

    def draw_text(self, img, xy, txt, role, size, color, spacing=0, alpha=1.0, anchor="ls"):
        """Ve chu (co gian chu neu spacing). anchor 'ls' = trai + duong chan chu."""
        f = self.font(role, size)
        col = color[:3] + (int(round((color[3] if len(color) > 3 else 255) * alpha)),)
        d = ImageDraw.Draw(img)
        if not spacing:
            d.text(xy, txt, font=f, fill=col, anchor=anchor)
            return f.getlength(txt)
        x, y = xy
        for ch in txt:
            d.text((x, y), ch, font=f, fill=col, anchor=anchor)
            x += f.getlength(ch) + spacing
        return x - xy[0] - spacing

    def text_sprite(self, txt, role, size, color, spacing=0, pad=12):
        f = self.font(role, size)
        w = int((f.getlength(txt) if not spacing else sum(f.getlength(c) + spacing for c in txt) - spacing)) + pad * 2
        asc, desc = f.getmetrics()
        im = Image.new("RGBA", (w, asc + desc + pad * 2), (0, 0, 0, 0))
        self.draw_text(im, (pad, pad + asc), txt, role, size, color, spacing)
        return im, pad, asc

    # ---------- paper ----------
    def paper(self):
        if self._paper is not None:
            return self._paper
        rng = np.random.default_rng(1234)
        base = np.array(self.C["paper"], np.float32)
        n1 = rng.normal(0, 1, (H // 4, W // 4)).astype(np.float32)
        n1 = np.array(Image.fromarray(((n1 * 18) + 128).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
                      .filter(ImageFilter.GaussianBlur(6)), np.float32) - 128
        n2 = rng.normal(0, 1, (H, W)).astype(np.float32) * 3.0          # hat giay
        fib = np.zeros((H, W), np.float32)                                 # soi giay ngang rat nhe
        for _ in range(900):
            y = rng.integers(0, H); x = rng.integers(0, W); L = rng.integers(20, 90)
            fib[y, x:x + L] += rng.uniform(-6, 6)
        fib = np.array(Image.fromarray((fib + 128).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), np.float32) - 128
        yy, xx = np.mgrid[0:H, 0:W]
        vig = (((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.70)) ** 2)
        shade = (vig.clip(0, 1.6) * 14).astype(np.float32)
        tex = n1 * 0.35 + n2 + fib * 0.5 - shade
        arr = base[None, None, :] + tex[:, :, None] * np.array([1.0, 0.96, 0.9], np.float32)
        self._paper = Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGB")
        return self._paper

    def paper_patch(self, w, h, ox=137, oy=91):
        p = self.paper()
        return p.crop((ox % (W - w), oy % (H - h), ox % (W - w) + w, oy % (H - h) + h)).convert("RGBA")

    # ---------- logo ----------
    def logo_color(self):
        im = Image.open(LOGO_SRC).convert("RGBA")
        a = np.array(im)
        ys, xs = np.where(a[:, :, 3] > 15)
        return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))

    def logo_split(self):
        """Tach logo goc thanh (chu 'BookStory', dong tagline + 2 gach do) theo thanh phan lien thong:
        thanh phan nao bat dau tren dong tagline thuoc ve chu (vd. duoi chu y)."""
        import cv2
        lg = self.logo_color(); a = np.array(lg)
        al = (a[:, :, 3] > 20).astype(np.uint8)
        rows = al.sum(1)
        cand = [y for y in range(int(lg.height * 0.55), lg.height) if rows[y] > lg.width * 0.12]
        cut = cand[0] - 2 if cand else lg.height
        n, lab, st, _ = cv2.connectedComponentsWithStats(al, connectivity=8)
        wmask = np.zeros_like(al, bool)
        for k in range(1, n):
            if st[k, cv2.CC_STAT_TOP] < cut:
                wmask |= lab == k
        def part(mask):
            b = a.copy(); b[:, :, 3] = np.where(mask, a[:, :, 3], 0)
            ys, xs = np.where(b[:, :, 3] > 15)
            return Image.fromarray(b, "RGBA").crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        return part(wmask), part(~wmask)

    def logo_parts(self):
        """(logo day du, hop chu BookStory, hop slogan) theo toa do logo goc - GIU khoang cach goc giua chu va slogan."""
        lg = self.logo_color(); a = np.array(lg)[:, :, 3]
        word, tag = self.logo_split()
        def box(im):
            # tim vi tri im trong logo bang khop hinh nho
            import cv2
            res = cv2.matchTemplate(a.astype(np.float32), np.array(im)[:, :, 3].astype(np.float32), cv2.TM_CCORR_NORMED)
            _, _, _, (x, y) = cv2.minMaxLoc(res); return (x, y, im.width, im.height)
        return lg, box(word), box(tag)

    def recolor_white_red(self, im):
        a = np.array(im).astype(np.float32)
        red = (a[:, :, 0] - np.maximum(a[:, :, 1], a[:, :, 2])) > 25
        out = np.zeros_like(a)
        for i in range(3):
            out[:, :, i] = np.where(red, self.C["red"][i], self.C["cream_text"][i])
        out[:, :, 3] = a[:, :, 3]
        return Image.fromarray(out.astype(np.uint8), "RGBA")

    def logo_white_red(self):
        lg = self.logo_color(); a = np.array(lg).astype(np.float32)
        red = (a[:, :, 0] - np.maximum(a[:, :, 1], a[:, :, 2])) > 25
        out = np.zeros_like(a)
        for i in range(3):
            out[:, :, i] = np.where(red, self.C["red"][i], self.C["cream_text"][i])
        out[:, :, 3] = a[:, :, 3]
        return Image.fromarray(out.astype(np.uint8), "RGBA")

    def logo_bug(self, out_path=None):
        """Logo goc tren phai: chu BookStory + slogan 'Ai cũng có thể làm tác giả.' ngay duoi (slogan xuyen suot chuong trinh)."""
        S = self.S["logo_bug"]
        word, _ = self.logo_split()
        wr = self.recolor_white_red(word)
        lh = S["h"]; lw = int(round(wr.width * lh / wr.height))
        sm = wr.resize((lw, lh), Image.LANCZOS)
        slogan = S.get("slogan", "Ai cũng có thể làm tác giả.")
        fs = S.get("slogan_size", 15); f = self.font("sans_medium", fs)
        while f.getlength(slogan) > lw * 0.80 and fs > 9:
            fs -= 1; f = self.font("sans_medium", fs)
        tw = f.getlength(slogan); dash = max(8, int(lw * 0.06)); gap = 6
        tot_w = int(tw + 2 * (dash + gap))
        bw, bh = max(lw, tot_w), lh + S.get("slogan_gap", 5) + fs + 4
        blk = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        blk.alpha_composite(sm, ((bw - lw) // 2, 0))
        d = ImageDraw.Draw(blk); yl = lh + S.get("slogan_gap", 5) + fs // 2 + 1
        cx = bw // 2
        d.text((cx, yl), slogan, font=f, fill=self.C["cream_text"] + (255,), anchor="mm")
        d.line([(cx - tw / 2 - gap - dash, yl), (cx - tw / 2 - gap, yl)], fill=self.C["red"] + (255,), width=2)
        d.line([(cx + tw / 2 + gap, yl), (cx + tw / 2 + gap + dash, yl)], fill=self.C["red"] + (255,), width=2)
        cv = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        x0, y0 = W - S["margin_right"] - bw, S["margin_top"]
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sh.paste(Image.new("RGBA", blk.size, (0, 0, 0, 255)), (x0 + 2, y0 + 3), blk.getchannel("A").point(lambda p: int(p * S["shadow"])))
        cv = Image.alpha_composite(cv, sh.filter(ImageFilter.GaussianBlur(4)))
        o = blk.copy(); o.putalpha(blk.getchannel("A").point(lambda p: int(p * S["opacity"])))
        cv.alpha_composite(o, (x0, y0))
        if out_path:
            cv.save(out_path)
        return cv

    # ---------- shared pieces ----------
    def ribbon(self, w, h, notch, color=None):
        """Dau trang ruy bang (doc), duoi co rang cua chu V."""
        color = color or self.C["red"]
        ss = 3
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.polygon([(0, 0), (w * ss, 0), (w * ss, h * ss), (w * ss // 2, (h - notch) * ss), (0, h * ss)], fill=color)
        # nep vai nhe
        d.rectangle([0, 0, w * ss, 3 * ss], fill=tuple(int(c * 0.82) for c in color[:3]) + (255,))
        return im.resize((w, h), Image.LANCZOS)

    def shadow_of(self, im, blur=10, op=0.35, off=(0, 6)):
        sh = Image.new("RGBA", (im.width + 80, im.height + 80), (0, 0, 0, 0))
        a = im.getchannel("A").point(lambda p: int(p * op))
        sh.paste(Image.new("RGBA", im.size, (20, 14, 10, 255)), (40 + off[0], 40 + off[1]), a)
        return sh.filter(ImageFilter.GaussianBlur(blur))

    def wrap(self, txt, role, size, maxw):
        f = self.font(role, size); out = []; cur = ""
        for w_ in txt.split():
            t = (cur + " " + w_).strip()
            if f.getlength(t) <= maxw or not cur:
                cur = t
            else:
                out.append(cur); cur = w_
        if cur:
            out.append(cur)
        return out

    # ---------- lower third ----------
    # ---------- the be (cung mau giay voi Ident) ----------
    def card_bg(self, w, h, seed=0):
        """Khoi giay be CUNG MAU Ident (lay giua trang giay, khong dinh vien toi) + vach do ngan mep tren."""
        cx, cy = 560 + (seed * 97) % 300, 300 + (seed * 53) % 200
        card = self.paper().crop((cx, cy, cx + w, cy + h)).convert("RGBA")
        ImageDraw.Draw(card).rectangle([0, 0, self.S["card"]["accent_w"], self.S["card"]["accent_h"] - 1], fill=self.C["red"] + (255,))
        return card

    def card_shadow(self, card):
        S = self.S["card"]
        return self.shadow_of(card, blur=S["shadow_blur"], op=S["shadow_op"], off=(0, S["shadow_off"]))

    # ---------- lower third ----------
    def lower_third_card(self, name, roles):
        """Khoi be gon (toi da max_w px) de KHONG de len nguoi noi. Ten Be Vietnam Pro Bold, chuc danh Regular,
        moi chuc danh 1 dong (thu nho chu toi thieu 18 truoc khi phai xuong dong)."""
        S = self.S["lower_third"]
        px, py = S["pad_x"], S["pad_y"]
        maxw = S["max_w"] - px * 2
        rs = S["role_size"]
        while rs > 18 and max(self.font(S["role_font"], rs).getlength(r) for r in roles) > maxw:
            rs -= 1
        fN, fR = self.font(S["name_font"], S["name_size"]), self.font(S["role_font"], rs)
        lines = []
        for r in roles:
            lines += self.wrap(r, S["role_font"], rs, maxw)
        tw = max([fN.getlength(name)] + [fR.getlength(r) for r in lines])
        cw = int(px * 2 + tw)
        lh = int(rs * 1.48)
        name_base = py + int(S["name_size"] * 0.80)
        r0 = name_base + S["gap"] + int(rs * 0.95)
        ch = int(r0 + (len(lines) - 1) * lh + int(rs * 0.35) + py)
        card = self.card_bg(cw, ch, 1)
        self._lt_rs = rs
        return card, (px, name_base), lines, [(px, r0 + k * lh) for k in range(len(lines))]

    def lower_third_frames(self, name, roles, dur, side="left"):
        """Khoi be mo ngang 0.15-0.65 s (vach do mep tren chay truoc), TEN hien (click chuot) 0.45 s,
        chuc danh go tung chu (phim co) tu 0.75 s; ra nguoc lai 0.45 s. Am thanh: self.take_sfx(dur)."""
        S = self.S["lower_third"]
        self.ev_reset()
        card, name_xy, lines, role_xy = self.lower_third_card(name, roles)
        cw, ch = card.size
        x0 = S["margin_x"] if side == "left" else W - S["margin_x"] - cw
        y0 = H - S["margin_bottom"] - ch
        sh = self.card_shadow(card)
        fN, fR = self.font(S["name_font"], S["name_size"]), self.font(S["role_font"], self._lt_rs)
        pan = 0.3 if side == "left" else 0.7
        self.ev_add("click", 0.45, pan)
        t_role = 0.75; typers = []
        for ln in lines:
            typers.append(self.type_events(t_role, ln, 34.0, pan)); t_role += len(ln) / 34.0 + 0.08
        n = int(round(dur * FPS)); out_t = dur - 0.45
        for i in range(n):
            t = i / FPS
            fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            if t < out_t:
                p_open = eo((t - 0.15) / 0.5); p_txt = 1.0
            else:
                k = (t - out_t) / 0.45
                p_open = 1 - eio(k * 1.2); p_txt = 1 - eo(k * 2.2)
            vis_w = int(round(cw * p_open))
            if vis_w > 2:
                c2 = card.copy(); d = ImageDraw.Draw(c2)
                an = eo((t - 0.45) / 0.3) * p_txt
                if an > 0:
                    d.text((name_xy[0], name_xy[1] + int(8 * (1 - an))), name, font=fN, fill=self.C["ink"] + (int(255 * an),), anchor="ls")
                for ln, xy, ty in zip(lines, role_xy, typers):
                    k_ = ty(t)
                    if k_ > 0 and p_txt > 0:
                        d.text(xy, ln[:k_], font=fR, fill=self.C["ink_soft"] + (int(255 * p_txt),), anchor="ls")
                c2 = c2.crop((0, 0, vis_w, ch)) if side == "left" else c2.crop((cw - vis_w, 0, cw, ch))
                s2 = sh.crop((0, 0, vis_w + 80, sh.height)) if side == "left" else sh.crop((cw - vis_w, 0, sh.width, sh.height))
                s2.putalpha(s2.getchannel("A").point(lambda p: int(p * p_open)))
                xo = x0 if side == "left" else x0 + cw - vis_w
                fr.alpha_composite(s2, (xo - 40, y0 - 40))
                fr.alpha_composite(c2, (xo, y0))
            yield fr

    def topic_bar(self, chapter_no, title, sub=None, out_path=None):
        """Dai be gon: 'CHUONG n' (do, in hoa gian chu) | ten chuong - khong keo dai de len nguoi noi."""
        S = self.S["topic_bar"]; h = S["h"]
        lab = f"CHƯƠNG {chapter_no}"
        fL = self.font(S["label_font"], S["label_size"]); fT = self.font(S["title_font"], S["title_size"])
        sp = S["label_spacing"]
        lw = int(sum(fL.getlength(c) + sp for c in lab) - sp)
        px = S["pad_x"]; gap = S["gap"]
        w = int(px + lw + gap + 1 + gap + fT.getlength(title) + px)
        cv = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        x0, y0 = S["margin_x"], H - S["margin_bottom"] - h
        card = self.card_bg(w, h, 2)
        cv.alpha_composite(self.card_shadow(card), (x0 - 40, y0 - 40))
        cv.alpha_composite(card, (x0, y0))
        self.draw_text(cv, (x0 + px, y0 + h // 2 + 1), lab, S["label_font"], S["label_size"], self.C["red"], spacing=sp, anchor="lm")
        xs = x0 + px + lw + gap
        ImageDraw.Draw(cv).line([(xs, y0 + 10), (xs, y0 + h - 10)], fill=self.C["ink"] + (150,), width=2)   # gach doc chia "CHUONG n" | ten
        ImageDraw.Draw(cv).text((xs + 1 + gap, y0 + h // 2 + 1), title, font=fT, fill=self.C["ink"] + (255,), anchor="lm")
        if out_path:
            cv.save(out_path)
        return cv

    def note_layout(self, kind, lines, author=None, max_w=None):
        """Bo cuc the ghi chu (khoi be + vach do mep tren) trong be rong toi da max_w (tu xuong dong)
        -> (card nen, [(text, role, size, color, xy)]).  Dong co ' · ': ve truoc = dam muc den, ve sau = manh mau do."""
        S = dict(self.S["note"]); px, py = S["pad_x"], S["pad_y"]
        if max_w: S["max_w"] = int(max_w)               # cho trong ben canh nguoi noi (tinh tu vi tri mat) - khong de len nguoi
        maxw = S["max_w"] - px * 2
        items = []
        if kind == "quote":
            sz = S["quote_size"]; fq = S["quote_font"]
            ls = []
            for l in lines: ls += self.wrap(l, fq, sz, maxw)
            while max(self.font(fq, sz).getlength(l) for l in ls) > maxw and sz > 28: sz -= 2
            fa = self.font(S["author_font"], 20)
            cw = int(max([self.font(fq, sz).getlength(l) for l in ls] + ([fa.getlength(author) + 48] if author else []))) + px * 2
            cw = max(cw, 240)
            y = py + 46 + sz * 0.9
            for l in ls:
                items.append((l, fq, sz, self.C["ink"], (px, y))); y += sz * 1.28
            if author:
                y += 6
                items.append((author, S["author_font"], 20, self.C["ink_soft"], (px + 48, y)))
                y += 20
            ch = int(y - (0 if author else sz * 1.28) + py + (0 if author else sz * 0.35))
            card = self.card_bg(cw, ch, 3); d = ImageDraw.Draw(card)
            d.text((px - 4, py + 58), "“", font=self.font("sans_bold", 84), fill=self.C["red"] + (255,), anchor="ls")
            if author:
                d.line([(px, items[-1][4][1] - 7), (px + 32, items[-1][4][1] - 7)], fill=self.C["red"], width=2)
        elif kind == "maslow":
            cw = min(S["max_w"], 480); ch = int(cw * 0.78)
            card = self.card_bg(cw, ch, 4); d = ImageDraw.Draw(card)
            items.append(("THÁP NHU CẦU MASLOW", "sans_bold", 16, self.C["red"], (px, py + 18)))
            n = len(lines); top, bot = 86, ch - 28; th = (bot - top) / n; half = cw * 0.26; cx = px + half
            for k, lab in enumerate(lines):
                yb = bot - k * th; yt = yb - th + 5
                hw_b = half * (1 - k / n); hw_t = half * (1 - (k + 1) / n)
                col = self.C["red"] if k == n - 1 else tuple(int(a + (b - a) * (k / (n - 1)) * 0.6) for a, b in zip(self.C["ink"], self.C["red"]))
                d.polygon([(cx - hw_b, yb), (cx + hw_b, yb), (cx + hw_t, yt), (cx - hw_t, yt)], fill=col + (255,))
                ym = (yb + yt) / 2; lx = cx + half + 22
                d.line([(cx + (hw_b + hw_t) / 2 + 6, ym), (lx - 8, ym)], fill=self.C["paper_shade"] + (255,), width=1)
                items.append((lab, "sans_medium", 21, self.C["red"] if k == n - 1 else self.C["ink"], (lx, ym + 8)))
        else:
            # 12/2026: *chu nhan* = DO (cung kieu chu dam); moi dong trong plan = 1 dong tren the.
            # Dong qua dai -> thu chu (toi thieu 26) roi moi xuong dong CAN DOI (khong de mot chu le loi dong duoi).
            sz = S["fact_size"]; fA = S["fact_font"]; f = lambda: self.font(fA, sz)
            plain = [l.replace("*", "") for l in lines]
            while sz > 34 and max(f().getlength(l) for l in plain) > maxw:      # 17/12: chu to hon (khach), khong thu duoi 34 -> xuong dong
                sz -= 1
            def segs(l):                                   # "a *b* c" -> [("a ",0),("b",1),(" c",0)]
                out_, red = [], False
                for k_, part in enumerate(l.split("*")):
                    if part: out_.append((part, red))
                    red = not red
                return out_
            def balanced(l):                               # chia 2 dong sao cho dong dai nhat ngan nhat
                ws = l.split(" "); best = None
                for k_ in range(1, len(ws)):
                    a_, b_ = " ".join(ws[:k_]), " ".join(ws[k_:])
                    m_ = max(f().getlength(a_.replace("*", "")), f().getlength(b_.replace("*", "")))
                    if best is None or m_ < best[0]: best = (m_, a_, b_)
                a_, b_ = best[1], best[2]
                if a_.count("*") % 2: a_ += "*"; b_ = "*" + b_     # dong mo dau * bi cat ngang
                return [a_, b_]
            rows = []
            for l in lines:
                rows += balanced(l) if f().getlength(l.replace("*", "")) > maxw else [l]
            cw = int(max(f().getlength(r.replace("*", "")) for r in rows)) + px * 2
            y = py + 10 + sz * 0.9
            for r in rows:
                x = px
                for txt, red in segs(r):
                    items.append((txt, fA, sz, self.C["red"] if red else self.C["ink"], (x, y)))
                    x += f().getlength(txt)
                y += sz * 1.42
            ch = int(y - sz * 1.42 + sz * 0.32 + py)
            card = self.card_bg(cw, ch, 5)
        return card, items

    def note_card(self, kind, lines, author=None):
        card, items = self.note_layout(kind, lines, author)
        for txt, role, sz, col, xy in items:
            ImageDraw.Draw(card).text(xy, txt, font=self.font(role, sz), fill=col + (255,), anchor="ls")
        return card

    def note_frames(self, kind, lines, dur, side="right", author=None, y=None, max_w=None):
        """The giay truot vao tu canh man hinh (click chuot), chu GO TUNG KY TU (phim co), ra 0.4 s.
        Dat trong vung trong hai ben nguoi noi (be rong toi da max_w) - khong de len nguoi."""
        S = self.S["note"]
        self.ev_reset()
        card, items = self.note_layout(kind, lines, author, max_w)
        cw, ch = card.size
        x_end = W - S["margin_x"] - cw if side == "right" else S["margin_x"]
        y0 = y if y is not None else S["y"]
        sh = self.card_shadow(card)
        pan = 0.7 if side == "right" else 0.3
        self.ev_add("click", 0.08, pan)
        t0 = 0.5; typers = []
        for txt, role, sz, col, xy in items:
            cps = 26.0 if kind != "maslow" else 60.0
            typers.append(self.type_events(t0, txt, cps, pan)); t0 += len(txt) / cps + 0.06
        n = int(round(dur * FPS)); out_t = dur - 0.4
        for i in range(n):
            t = i / FPS
            fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            p = eback(t / 0.5, 0.9) if t < out_t else 1 - eio((t - out_t) / 0.4)
            a = clamp(t / 0.22) if t < out_t else clamp(1 - (t - out_t) / 0.4)
            dx = int(round((1 - p) * (80 if side == "right" else -80)))
            c2 = card.copy(); d = ImageDraw.Draw(c2)
            for (txt, role, sz, col, xy), ty in zip(items, typers):
                k = ty(t)
                if k: d.text(xy, txt[:k], font=self.font(role, sz), fill=col + (255,), anchor="ls")
            c2.putalpha(c2.getchannel("A").point(lambda v: int(v * a)))
            s2 = sh.copy(); s2.putalpha(sh.getchannel("A").point(lambda v: int(v * a)))
            fr.alpha_composite(s2, (x_end + dx - 40, y0 - 40))
            fr.alpha_composite(c2, (x_end + dx, y0))
            yield fr

    def _fade_black(self, img, a):
        if a <= 0.001:
            return img
        return Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), clamp(a))

    def chapter_card_frames(self, no, title, sub, footer, total=None, dur=5.0):
        """The chuyen chuong: trang giay lat vao tu phai (bong mep), chu hien dan, so La Ma chim."""
        S = self.S["chapter_card"]
        self.ev_reset(); self.ev_add("click", 0.7)
        roman = ["", "I", "II", "III", "IV", "V", "VI"][no] if no < 7 else str(no)
        base = self.paper().copy().convert("RGBA")
        wm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fw = self.font("serif_bold", S["numeral_size"])
        ImageDraw.Draw(wm).text((W - 140, H // 2 + 40), roman, font=fw, fill=self.C["paper_shade"] + (255,), anchor="rm")
        wm2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))     # vien chu so (nhe)
        ImageDraw.Draw(wm2).text((W - 140, H // 2 + 40), roman, font=fw, fill=(0, 0, 0, 0), anchor="rm",
                                 stroke_width=2, stroke_fill=self.C["ink"][:3] + (26,))
        lab = f"CHƯƠNG {no:02d}"
        subl = self.wrap(sub, "serif_italic", S["sub_size"], 980)
        sub_typers = []; ts_ = 1.2
        for l in subl:
            sub_typers.append(self.type_events(ts_, l, 34.0)); ts_ += len(l) / 34.0 + 0.05
        n = int(round(dur * FPS))
        X = S["x"]
        tsz = S["title_size"]                # 17/12 (Tap 2): ten chuong dai -> thu nho cho vua khung, khong tran mep phai
        while tsz > 90 and self.font("serif_bold", tsz).getlength(title) > W - X - 120:
            tsz -= 2
        for i in range(n):
            t = i / FPS
            fr = base.copy()
            pw = eio((t - 0.25) / 1.6)
            if pw > 0:
                w1 = wm.copy(); w1.putalpha(wm.getchannel("A").point(lambda v: int(v * pw)))
                fr = Image.alpha_composite(fr, w1); fr = Image.alpha_composite(fr, wm2)
            # nhan chuong + gach
            pa = eo((t - 0.45) / 0.4)
            if pa > 0:
                self.draw_text(fr, (X, S["label_y"]), lab, "sans_bold", S["label_size"], self.C["red"], spacing=6, alpha=pa)
                gw = int(70 * eo((t - 0.55) / 0.45))
                if gw > 1:
                    ImageDraw.Draw(fr).rectangle([X, S["label_y"] + 24, X + gw, S["label_y"] + 28], fill=self.C["red"] + (255,))
            # tieu de: tung chu cai noi len tu duoi mat na
            pt = (t - 0.7) / 0.7
            if pt > 0:
                sp, pad, asc = self.text_sprite(title, "serif_bold", tsz, self.C["ink"] + (255,))
                k = eo(pt); vis = int(sp.height * k)
                if vis > 1:
                    crop = sp.crop((0, 0, sp.width, sp.height))
                    off = int((1 - k) * sp.height * 0.55)
                    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    layer.alpha_composite(crop, (X - pad, S["title_y"] - asc - pad + off))
                    m = Image.new("L", (W, H), 0)
                    ImageDraw.Draw(m).rectangle([0, 0, W, S["title_y"] + 50], fill=255)
                    layer.putalpha(Image.fromarray(np.minimum(np.array(layer.getchannel("A")), np.array(m))))
                    fr = Image.alpha_composite(fr, layer)
            y = S["sub_y"]
            for j, l in enumerate(subl):
                k_ = sub_typers[j](t)
                if k_ > 0:
                    self.draw_text(fr, (X, y), l[:k_], "serif_italic", S["sub_size"], self.C["ink_soft"])
                y += int(S["sub_size"] * 1.3)
            # chan trang: cham chuong + footer
            pf = eo((t - 1.6) / 0.5)
            if pf > 0 and total:
                d = ImageDraw.Draw(fr)
                for k2 in range(1, total + 1):
                    cx = X + (k2 - 1) * 44
                    col = self.C["red"] if k2 == no else self.C["ink_soft"]
                    d.rectangle([cx, 960, cx + 30, 964], fill=col + (int(255 * pf),))
                self.draw_text(fr, (X + total * 44 + 20, 968), footer, "sans_medium", 22, self.C["ink_soft"], alpha=pf)
            rgb = fr.convert("RGB")
            # lat trang vao: trang moi truot tu phai sang, mep co bong; phia sau la den
            if t < 0.55:
                k = eio(t / 0.55)
                xo = int(round(W * (1 - k)))
                bg = Image.new("RGB", (W, H), (8, 7, 6))
                bg.paste(rgb.crop((0, 0, W - xo, H)), (xo, 0))
                if xo > 0:
                    sh = np.zeros((H, 60), np.float32)
                    sh += np.linspace(0.55, 0, 60)[None, :]
                    arr = np.array(bg).astype(np.float32)
                    x1 = min(W, xo + 60)
                    arr[:, xo:x1] *= (1 - sh[:, :x1 - xo, None] * 0.6)
                    bg = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
                rgb = bg
            if t > dur - 0.35:
                rgb = self._fade_black(rgb, (t - (dur - 0.35)) / 0.35)
            yield rgb

    def photo_plate(self, photo, w, h, border=16):
        im = photo.convert("RGB")
        r = max(w / im.width, h / im.height)
        im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
        return im

    def ident_frames(self, guest_name, roles, video_label, video_title, photo=None, dur=8.0, photo_focus=(0.5, 0.33), prefix=None):
        """Ident 8 s: logo hien tren trang giay (gach do mo, chu noi len, tagline) -> trang keo xuong (cuon len)
        lo phan khach moi: anh khung ben phai, ten + chuc danh + 'VIDEO n | ten video' ben trai."""
        S = self.S["ident"]
        self.ev_reset()
        full, (wx, wy, ww0, wh0), (tx, ty, tw0, th0) = self.logo_parts()
        sc0 = S["logo_w"] / full.width
        word_img = full.crop((wx, wy, wx + ww0, wy + wh0)); tag_img = full.crop((tx, ty, tx + tw0, ty + th0))
        word_mask = Image.new("L", full.size, 0); word_mask.paste(255, (0, 0, full.width, ty - 2))
        base = self.paper().copy()
        # Richer luxury editorial book-page framing (subtle double parchment hairline + faint corner accents)
        b_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bd_draw = ImageDraw.Draw(b_ov)
        bd_draw.rectangle([42, 42, W - 43, H - 43], outline=(196, 182, 160, 130), width=1)
        bd_draw.rectangle([52, 52, W - 53, H - 53], outline=(210, 198, 178, 90), width=1)
        # Subtle diagonal paper sheen & warm editorial corner ticks
        c_red = self.C["red"] + (165,)
        bd_draw.line([(42, 42), (76, 42)], fill=c_red, width=2)
        bd_draw.line([(42, 42), (42, 76)], fill=c_red, width=2)
        bd_draw.line([(W - 76, H - 43), (W - 43, H - 43)], fill=c_red, width=2)
        bd_draw.line([(W - 43, H - 76), (W - 43, H - 43)], fill=c_red, width=2)
        base = Image.alpha_composite(base.convert("RGBA"), b_ov).convert("RGB")

        # Load optional thematic editorial ink art (multiply-blended seamlessly onto cream paper)
        art_path = os.path.join(SKILL_DIR, "resources", "ident_art_book_brush_mic.jpg")
        art_rgb = None
        if os.path.exists(art_path):
            raw_art = Image.open(art_path).convert("RGB")
            # Crop vertical whitespace tightly around the ink drawing
            g_arr = np.array(raw_art.convert("L"))
            ys_a, xs_a = np.where(g_arr < 245)
            if len(ys_a) > 0:
                pad_a = 18
                raw_art = raw_art.crop((
                    max(0, int(xs_a.min()) - pad_a), max(0, int(ys_a.min()) - pad_a),
                    min(raw_art.width, int(xs_a.max()) + pad_a), min(raw_art.height, int(ys_a.max()) + pad_a)
                ))
            aw = 760
            ah = int(round(raw_art.height * (aw / raw_art.width)))
            art_rgb = raw_art.resize((aw, ah), Image.LANCZOS)

        n = int(round(dur * FPS))
        T_SCROLL0, T_SCROLL1 = S["scroll"]
        self.ev_add("click", T_SCROLL1 - 0.35); self.ev_add("click", T_SCROLL1 + 0.45)
        ph_plate = None
        if photo is not None:
            # Static (NO zoom) crisp gallery photo plate
            pw_, phh = S["photo_w"], S["photo_h"]
            im = photo.convert("RGB")
            r = max(pw_ / im.width, phh / im.height)
            bb = im.resize((int(round(im.width * r)), int(round(im.height * r))), Image.LANCZOS)
            fx, fy = photo_focus
            cx0 = int(clamp(fx * bb.width - pw_ / 2, 0, bb.width - pw_))
            cy0 = int(clamp(fy * bb.height - phh * 0.36, 0, bb.height - phh))
            crop = bb.crop((cx0, cy0, cx0 + pw_, cy0 + phh)).convert("RGBA")
            bd = S["photo_border"]
            plate = Image.new("RGBA", (pw_ + bd * 2, phh + bd * 2), self.C["plate"] + (255,))
            plate.alpha_composite(crop, (bd, bd))
            # Subtle warm hairline around the outer gallery mat
            ImageDraw.Draw(plate).rectangle([0, 0, plate.width - 1, plate.height - 1], outline=(204, 192, 174, 220), width=1)
            ph_plate = plate
        name_y = S["name_y"] + (62 if prefix else 0)          # vd. "Doanh nhân, Họa sĩ" ngay tren ten -> doc lien thanh 1 cum
        roles_y0 = name_y + 70
        for i in range(n):
            t = i / FPS
            fr = base.copy().convert("RGBA")
            sc = eio((t - T_SCROLL0) / (T_SCROLL1 - T_SCROLL0))       # 0 -> 1
            # --- logo + slogan (khoang cach GOC, slogan luon di cung logo) ---
            lsc = sc0 * (1 - (1 - S["dock_scale"]) * sc)
            cy = (H / 2 - 20) * (1 - sc) + S["dock_y"] * sc
            fw, fh = int(full.width * lsc), int(full.height * lsc)
            ox, oy0 = int(W / 2 - fw / 2), int(cy - fh / 2)
            pr = eo((t - 0.25) / 0.75)                                  # chu BookStory noi len tu duoi vach slogan
            if pr > 0:
                wimg = word_img.resize((max(1, int(ww0 * lsc)), max(1, int(wh0 * lsc))), Image.LANCZOS)
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                off = int((1 - pr) * wh0 * lsc * 0.9)
                lay.alpha_composite(wimg, (ox + int(wx * lsc), oy0 + int(wy * lsc) + off))
                m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).rectangle([0, 0, W, oy0 + int((wy + wh0) * lsc)], fill=255)
                lay.putalpha(Image.fromarray(np.minimum(np.array(lay.getchannel("A")), np.array(m))))
                fr = Image.alpha_composite(fr, lay)
            ptg = eo((t - 0.9) / 0.6)                                   # slogan hien ngay sau, giu nguyen vi tri goc
            if ptg > 0:
                timg = tag_img.resize((max(1, int(tw0 * lsc)), max(1, int(th0 * lsc))), Image.LANCZOS)
                timg.putalpha(timg.getchannel("A").point(lambda v: int(v * ptg)))
                fr.alpha_composite(timg, (ox + int(tx * lsc), oy0 + int(ty * lsc)))
            # --- phan khach moi (duoi, cuon len) ---
            if sc > 0:
                oy = int(round((1 - sc) * S["scroll_px"]))
                X = S["x"]
                pl = eo((t - T_SCROLL1 + 0.55) / 0.5)
                if pl > 0:
                    self.draw_text(fr, (X, S["label_y"] + oy), "KHÁCH MỜI", "sans_bold", 26, self.C["red"], spacing=6, alpha=pl)
                    gw = int(60 * pl)
                    ImageDraw.Draw(fr).rectangle([X, S["label_y"] + 18 + oy, X + gw, S["label_y"] + 22 + oy], fill=self.C["red"] + (255,))
                pn = eo((t - T_SCROLL1 + 0.35) / 0.6)
                if pn > 0:
                    if prefix:
                        self.draw_text(fr, (X, S["name_y"] - 18 + oy + int(16 * (1 - pn))), prefix, "serif_semibold", 50, self.C["ink"], alpha=pn)
                    self.draw_text(fr, (X, name_y + oy + int(16 * (1 - pn))), guest_name, "serif_bold", S["name_size"], self.C["ink"], alpha=pn)
                y = roles_y0
                for j, r in enumerate(roles):
                    pr2 = eo((t - T_SCROLL1 - 0.05 - 0.15 * j) / 0.5)
                    if pr2 > 0:
                        self.draw_text(fr, (X, y + oy), r, "sans_medium", 34, self.C["ink_soft"], alpha=pr2)
                    y += 50
                pv = eo((t - T_SCROLL1 - 0.45) / 0.5)
                if pv > 0:
                    yv = y + 50 + oy
                    ImageDraw.Draw(fr).rectangle([X, yv - 50, X + int(560 * pv), yv - 48], fill=self.C["paper_shade"] + (255,))
                    wv = self.draw_text(fr, (X, yv + 10), video_label, "sans_bold", 28, self.C["red"], spacing=4, alpha=pv)
                    self.draw_text(fr, (X + wv + 22, yv + 12), video_title, "serif_bold", 44, self.C["ink"], alpha=pv)
                if art_rgb is not None:
                    pa = eo((t - T_SCROLL1 - 0.50) / 0.65)
                    if pa > 0:
                        ax, ay = X, y + 125 + oy
                        aw, ah = art_rgb.size
                        if ay < H and ay + ah > 0:
                            # Multiply-blend ink art seamlessly onto the cream paper (pure white -> transparent!)
                            patch = fr.crop((ax, ay, ax + aw, ay + ah)).convert("RGB")
                            mult = ImageChops.multiply(patch, art_rgb)
                            blended = Image.blend(patch, mult, 0.88 * pa)
                            fr.paste(blended.convert("RGBA"), (ax, ay))
                # Subtle editorial colophon at bottom-left
                pf = eo((t - T_SCROLL1 - 0.65) / 0.55)
                if pf > 0:
                    self.draw_text(fr, (X, H - 86 + oy), "BOOKSTORY  ·  ALPHA BOOKS & OMEGA+", "sans_medium", 15, self.C["ink_soft"], spacing=3, alpha=0.72 * pf)
                if ph_plate is not None:
                    pp = eo((t - T_SCROLL1 + 0.6) / 0.7)
                    if pp > 0:
                        plate = ph_plate.copy()
                        plate.putalpha(int(255 * pp))
                        sh = self.shadow_of(plate, blur=18, op=0.42 * pp, off=(0, 12))
                        px, py = S["photo_x"], S["photo_y"] + oy + int((1 - pp) * 26)
                        fr.alpha_composite(sh, (px - 40, py - 40))
                        fr.alpha_composite(plate, (px, py))
            rgb = fr.convert("RGB")
            if t < 0.12:
                rgb = self._fade_black(rgb, 1 - t / 0.12)
            if t > dur - 0.4:
                rgb = self._fade_black(rgb, (t - (dur - 0.4)) / 0.4)
            yield rgb

    def next_card_frames(self, label, title, cont="To be continued...", dur=6.0, photo=None, photo_focus=(0.5, 0.33)):
        """End card giu bo cuc giua nhu ban goc, them khung vien trang sach 2 lop + goc nhan do giong Ident."""
        S = self.S["next_card"]
        base = self.paper().copy()
        # Same luxury double parchment hairline + red corner ticks as Ident (NO photo, NO drawing)
        b_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bd_draw = ImageDraw.Draw(b_ov)
        bd_draw.rectangle([42, 42, W - 43, H - 43], outline=(196, 182, 160, 130), width=1)
        bd_draw.rectangle([52, 52, W - 53, H - 53], outline=(210, 198, 178, 90), width=1)
        c_red = self.C["red"] + (165,)
        bd_draw.line([(42, 42), (76, 42)], fill=c_red, width=2)
        bd_draw.line([(42, 42), (42, 76)], fill=c_red, width=2)
        bd_draw.line([(W - 76, H - 43), (W - 43, H - 43)], fill=c_red, width=2)
        bd_draw.line([(W - 43, H - 76), (W - 43, H - 43)], fill=c_red, width=2)
        base = Image.alpha_composite(base.convert("RGBA"), b_ov).convert("RGB")

        self.ev_reset(); self.ev_add("click", 0.5)
        full = self.logo_color()
        lw = S["logo_w"]; lh = int(full.height * lw / full.width); lg = full.resize((lw, lh), Image.LANCZOS)
        cont_typer = self.type_events(1.4, cont, 16.0)
        tl = self.wrap(title, "serif_bold", S["title_size"], 1500)
        n = int(round(dur * FPS))
        for i in range(n):
            t = i / FPS
            fr = base.copy().convert("RGBA")
            pa = eo((t - 0.2) / 0.5)
            if pa > 0:
                wl = self.text_size(label, self.font("sans_bold", 28), 6)[0]
                self.draw_text(fr, ((W - wl) // 2, S["label_y"]), label, "sans_bold", 28, self.C["red"], spacing=6, alpha=pa)
                gw = int(40 * pa)
                ImageDraw.Draw(fr).rectangle([W // 2 - gw, S["label_y"] + 22, W // 2 + gw, S["label_y"] + 26], fill=self.C["red"] + (255,))
            y = S["title_y"]
            for j, l in enumerate(tl):
                pt = eo((t - 0.5 - 0.2 * j) / 0.6)
                if pt > 0:
                    f = self.font("serif_bold", S["title_size"]); w_ = f.getlength(l)
                    self.draw_text(fr, (int((W - w_) / 2), y + int(18 * (1 - pt))), l, "serif_bold", S["title_size"], self.C["ink"], alpha=pt)
                y += int(S["title_size"] * 1.15)
            n_ch = cont_typer(t)
            if n_ch > 0:                                         # "To be continued..." go tung chu (phim co)
                f = self.font("serif_italic", 44); w_ = f.getlength(cont)
                self.draw_text(fr, (int((W - w_) / 2), y + 40), cont[:n_ch], "serif_italic", 44, self.C["ink_soft"])
            pl = eo((t - 2.2) / 0.6)
            if pl > 0:
                l2 = lg.copy(); l2.putalpha(lg.getchannel("A").point(lambda v: int(v * pl)))
                fr.alpha_composite(l2, ((W - lw) // 2, S["logo_y"]))
            rgb = fr.convert("RGB")
            if t < 0.3:
                rgb = self._fade_black(rgb, 1 - t / 0.3)
            if t > dur - 0.6:
                rgb = self._fade_black(rgb, (t - (dur - 0.6)) / 0.6)
            yield rgb

    def next_label_frames(self, label, title, dur):
        """Nhan tren canh trich doan video sau (goc tren trai)."""
        S = self.S["next_label"]
        fL, fT = self.font("sans_bold", 22), self.font("serif_bold", 38)
        wl = sum(fL.getlength(c) + 4 for c in label); wt = fT.getlength(title)
        cw = int(max(wl, wt)) + 60; ch = 112
        card = self.paper_patch(cw, ch, 222, 333); d = ImageDraw.Draw(card)
        self.draw_text(card, (30, 40), label, "sans_bold", 22, self.C["red"], spacing=4)
        d.text((30, 88), title, font=fT, fill=self.C["ink"] + (255,), anchor="ls")
        d.rectangle([0, 0, 7, ch], fill=self.C["red"] + (255,))
        sh = self.shadow_of(card, blur=12, op=0.45)
        n = int(round(dur * FPS))
        for i in range(n):
            t = i / FPS
            a = eo(t / 0.4) * clamp((dur - t) / 0.4)
            fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            c2 = card.copy(); c2.putalpha(int(255 * a))
            s2 = sh.copy(); s2.putalpha(s2.getchannel("A").point(lambda v: int(v * a)))
            x = S["x"] - int((1 - eo(t / 0.5)) * 60)
            fr.alpha_composite(s2, (x - 40, S["y"] - 40)); fr.alpha_composite(c2, (x, S["y"]))
            yield fr


# ---------- writers ----------
def write_rgb_mp4(frames, out, wav=None, preview=False):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if wav:
        cmd += ["-i", wav, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast" if preview else "medium", "-crf", "16", "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-r", str(FPS),
            "-video_track_timescale", "12800", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    k = 0
    for fr in frames:
        p.stdin.write(np.asarray(fr.convert("RGB")).tobytes()); k += 1
    p.stdin.close(); assert p.wait() == 0
    return k


def write_rgba_mkv(frames, out):
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "bgra", out], stdin=subprocess.PIPE)
    k = 0
    for fr in frames:
        p.stdin.write(np.asarray(fr.convert("RGBA")).tobytes()); k += 1
    p.stdin.close(); assert p.wait() == 0
    return k
