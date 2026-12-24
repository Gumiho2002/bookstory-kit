r"""
bookstory_brand.py - module DUY NHAT ve do hoa thuong hieu BookStory (logo goc tren phai, Lower Third, Title Card).
Doc resources/brand_spec.json. Claude, Antigravity va moi script (03, 04b, 06, intro, qa_ghost) deu goi module nay,
nen hai ben luon ra cung mot hinh tung pixel.

  from bookstory_brand import Brand
  B = Brand()                                   # tu tim brand_spec.json canh skill
  B.build_all(cfg, gfx_dir, agent="claude")     # logo_topright.png, lt_host.png, lt_guest.png, title card + brand_manifest.json
  B.check_gfx(cfg, gfx_dir)                     # dung lai neu do hoa trong gfx khong khop spec / ten khach / so tap

Dong lenh:
  python bookstory_brand.py --check  --config <episode_config.json>
  python bookstory_brand.py --print-spec
"""
import os, sys, json, hashlib, datetime, argparse

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC_PATH = os.path.join(SKILL_DIR, "resources", "brand_spec.json")
LOGO_SRC = os.path.join(SKILL_DIR, "resources", "bookstory_logo.png")
MODULE_VERSION = "1.1"


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


class BrandError(SystemExit):
    pass


class Brand:
    def __init__(self, spec_path=None):
        self.spec_path = spec_path or SPEC_PATH
        raw = open(self.spec_path, "rb").read()
        self.spec = json.loads(raw.decode("utf-8"))
        # sha tren noi dung chuan hoa (khong phu thuoc xuong dong CRLF/LF giua Windows va cloud)
        self.spec_sha = hashlib.sha256(json.dumps(self.spec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        self.W, self.H = self.spec["canvas"]["w"], self.spec["canvas"]["h"]
        self._font_dir = None

    # ---------------- tokens ----------------
    def color(self, c):
        if isinstance(c, str):
            c = self.spec["colors"][c]
        return tuple(c)

    def font_path(self, role_or_file):
        fn = self.spec["fonts"].get(role_or_file, role_or_file)
        if self._font_dir and os.path.exists(os.path.join(self._font_dir, fn)):
            return os.path.join(self._font_dir, fn)
        for d in self.spec["fonts"]["search_dirs"]:
            d = d.replace("{skill}", SKILL_DIR)
            d = os.path.expandvars(d.replace("%BOOKSTORY_FONTS%", os.environ.get("BOOKSTORY_FONTS", "%BOOKSTORY_FONTS%")))
            if "%" in d:
                continue
            d = d.replace("\\", os.sep) if os.sep == "/" else d
            p = os.path.join(d, fn)
            if os.path.exists(p):
                self._font_dir = d
                return p
        raise BrandError(f"[DUNG] Khong tim thay font {fn}. Cai Be Vietnam Pro (du 18 kieu) hoac dat bien BOOKSTORY_FONTS. "
                         f"Khong duoc thay font khac - logo/Lower Third se lech voi ban Antigravity.")

    def font(self, role, size):
        from PIL import ImageFont
        return ImageFont.truetype(self.font_path(role), size)

    def highlight_styles(self):
        """{style: (font_file, size, rgba, kind)} cho 04b / intro."""
        out = {}
        for k, (role, size, col, kind) in self.spec["highlight"]["styles"].items():
            out[k] = (self.spec["fonts"].get(role, role), size, self.color(col), kind)
        return out

    # ---------------- logo ----------------
    def logo_white_red(self):
        import numpy as np
        from PIL import Image
        im = Image.open(LOGO_SRC).convert("RGBA")
        arr = np.array(im)
        ys, xs = np.where(arr[:, :, 3] > 15)
        wm = arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
        r, g, b, a = [wm[:, :, i].astype(np.float32) for i in range(4)]
        is_red = (r - np.maximum(g, b)) > 25
        red, wht = self.spec["colors"]["logo_red"], self.spec["colors"]["logo_white"]
        out = np.zeros_like(wm)
        for i in range(3):
            out[:, :, i] = np.where(is_red, red[i], wht[i])
        out[:, :, 3] = a.astype(np.uint8)
        return Image.fromarray(out, "RGBA")

    def build_logo_topright(self, ep_num, out_path):
        from PIL import Image, ImageDraw
        if "series" in self.spec and not self.spec["logo_topright"].get("text"):
            # 12/2026 (3 video): logo goc phai CHI co chu BookStory, khong so tap -> ve bang bookstory_series
            from bookstory_series import Series
            Series(self.spec_path).logo_bug(out_path)
            return out_path
        S = self.spec["logo_topright"]
        logo = self.logo_white_red()
        canvas = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        lh = S["logo_h"]; lw = int(round(logo.width * lh / logo.height))
        l_sm = logo.resize((lw, lh), Image.Resampling.LANCZOS)
        f_ep = self.font(S["font"], S["font_size"])
        txt = S["text"].format(ep=ep_num)
        dr = ImageDraw.Draw(canvas)
        bb = dr.textbbox((0, 0), txt, font=f_ep); ew = bb[2] - bb[0]
        box_w = S["pad_x"] + lw + S["gap"] + S["sep_w"] + S["gap"] + ew + S["pad_x"]
        box_h = lh + S["pad_y"] * 2
        x0, y0 = self.W - S["margin_right"] - box_w, S["margin_top"]
        dr.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=S["radius"], fill=self.color(S["fill"]),
                             outline=tuple(S["outline"]), width=1)
        canvas.alpha_composite(l_sm, (x0 + S["pad_x"], y0 + S["pad_y"]))
        sep_x = x0 + S["pad_x"] + lw + S["gap"]
        dr.line([(sep_x, y0 + S["sep_inset"]), (sep_x, y0 + box_h - S["sep_inset"])], fill=tuple(S["sep_color"]), width=S["sep_w"])
        dr.text((sep_x + S["gap"], y0 + (box_h - (bb[3] - bb[1])) // 2 - bb[1]), txt, font=f_ep, fill=self.color(S["text_color"]))
        canvas.save(out_path)
        return out_path

    # ---------------- lower third ----------------
    def check_polite(self, name):
        if not any(name.startswith(h + " ") or name.startswith(h) and h.endswith(".") for h in self.spec["lower_third"]["honorifics"]):
            raise BrandError(f"[DUNG] Ten '{name}' thieu danh xung (Anh/Chi/Co/Chu/GS./TS. ...). Khong hien ten tran.")

    def build_lower_third(self, name, title_lines, out_path, align="right"):
        from PIL import Image, ImageDraw
        S = self.spec["lower_third"]
        self.check_polite(name)
        canvas = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(canvas)
        f_name = self.font(S["name_font"], S["name_size"]); f_role = self.font(S["role_font"], S["role_size"])
        nbb = dr.textbbox((0, 0), name, font=f_name); nw, nh = nbb[2] - nbb[0], nbb[3] - nbb[1]
        rbbs = [dr.textbbox((0, 0), ln, font=f_role) for ln in title_lines]
        rw = max((b[2] - b[0] for b in rbbs), default=0)
        rh_total = sum((b[3] - b[1]) + S["line_gap"] for b in rbbs)
        box_w = max(nw, rw) + S["pad_l"] + S["pad_r"]
        box_h = nh + S["name_gap"] + rh_total + S["pad_v"] * 2 - 4
        x0 = (self.W - S["margin_side"] - box_w) if align == "right" else S["margin_side"]
        y0 = self.H - S["margin_bottom"] - box_h
        dr.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=S["radius"], fill=self.color(S["fill"]),
                             outline=tuple(S["outline"]), width=1)
        dr.rounded_rectangle([x0, y0, x0 + S["bar_w"], y0 + box_h], radius=S["bar_radius"], fill=self.color(S["bar_color"]))
        tx, ty = x0 + S["pad_l"], y0 + S["pad_v"]
        dr.text((tx - nbb[0], ty - nbb[1]), name, font=f_name, fill=self.color(S["name_color"]))
        cy = ty + nh + S["name_gap"]
        for ln, bb in zip(title_lines, rbbs):
            dr.text((tx - bb[0], cy - bb[1]), ln, font=f_role, fill=self.color(S["role_color"]))
            cy += (bb[3] - bb[1]) + S["line_gap"]
        canvas.save(out_path)
        return out_path

    # ---------------- title card ----------------
    def build_title_card(self, ep_num, guest_polite_name, out_path):
        import numpy as np
        from PIL import Image, ImageDraw
        S = self.spec["title_card"]; W, H = self.W, self.H
        y_g, x_g = np.mgrid[0:H, 0:W]
        dist = np.sqrt(((x_g - 960.0) / 960.0) ** 2 + ((y_g - 520.0) / 540.0) ** 2)
        glow = np.clip(1.0 - dist * 0.85, 0.0, 1.0) ** 1.6
        bg = np.zeros((H, W, 3), dtype=np.uint8)
        bg[:, :, 0] = np.clip(10 + glow * 24, 0, 255).astype(np.uint8)
        bg[:, :, 1] = np.clip(11 + glow * 20, 0, 255).astype(np.uint8)
        bg[:, :, 2] = np.clip(15 + glow * 22, 0, 255).astype(np.uint8)
        for lx in range(120, W, 120):
            bg[:, lx] = np.clip(bg[:, lx].astype(int) + 5, 0, 255).astype(np.uint8)
        canvas = Image.fromarray(bg, "RGB").convert("RGBA")
        logo = self.logo_white_red()
        lh = S["logo_h"]; lw = int(round(logo.width * lh / logo.height))
        canvas.alpha_composite(logo.resize((lw, lh), Image.Resampling.LANCZOS), ((W - lw) // 2, S["logo_y"]))
        dr = ImageDraw.Draw(canvas)
        dr.rounded_rectangle(S["bar"], radius=S["bar_radius"], fill=self.color(S["bar_color"]))
        sub = S["text"].format(ep=ep_num, guest=guest_polite_name)
        f_sub = self.font(S["font"], S["font_size"])
        bb = dr.textbbox((0, 0), sub, font=f_sub)
        dr.text(((W - (bb[2] - bb[0])) // 2 - bb[0], S["text_y"] - bb[1]), sub, font=f_sub, fill=self.color(S["text_color"]))
        canvas.convert("RGB").save(out_path)
        return out_path

    # ---------------- build + manifest ----------------
    def _content(self, cfg):
        return {"episode": cfg["episode_number"],
                "host": [cfg["host"]["polite_name"], cfg["host"]["title_lines"], cfg["host"].get("lt_align", "right")],
                "guest": [cfg["guest"]["polite_name"], cfg["guest"]["title_lines"], cfg["guest"].get("lt_align", "right")]}

    def files(self):
        S = self.spec
        return [S["logo_topright"]["file"], S["lower_third"]["files"]["host"], S["lower_third"]["files"]["guest"], S["title_card"]["file"]]

    def build_all(self, cfg, gfx_dir, agent="unknown"):
        os.makedirs(gfx_dir, exist_ok=True)
        S = self.spec; ep = cfg["episode_number"]
        self.build_logo_topright(ep, os.path.join(gfx_dir, S["logo_topright"]["file"]))
        for who in ("host", "guest"):
            self.build_lower_third(cfg[who]["polite_name"], cfg[who]["title_lines"],
                                   os.path.join(gfx_dir, S["lower_third"]["files"][who]), align=cfg[who].get("lt_align", "right"))
        self.build_title_card(ep, cfg["guest"]["polite_name"], os.path.join(gfx_dir, S["title_card"]["file"]))
        man = {"spec_version": S["spec_version"], "spec_sha256": self.spec_sha, "module_version": MODULE_VERSION,
               "logo_src_sha256": _sha(LOGO_SRC), "font_dir": self._font_dir, "built_by": agent,
               "built_at": datetime.datetime.now().isoformat(timespec="seconds"), "content": self._content(cfg),
               "files": {fn: _sha(os.path.join(gfx_dir, fn)) for fn in self.files()}}
        json.dump(man, open(os.path.join(gfx_dir, "brand_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return man

    def check_gfx(self, cfg, gfx_dir, fatal=True):
        """Dam bao do hoa trong gfx do 03 tao tu DUNG spec hien tai, dung ten/so tap, chua bi ai sua tay."""
        problems = []
        mp = os.path.join(gfx_dir, "brand_manifest.json")
        if not os.path.exists(mp):
            problems.append("chua co brand_manifest.json (do hoa khong do 03_build_brand_gfx.py tao)")
        else:
            man = json.load(open(mp, encoding="utf-8"))
            if man.get("spec_sha256") != self.spec_sha:
                problems.append(f"brand_spec da doi (manifest {man.get('spec_version')} vs hien tai {self.spec['spec_version']}): chay lai 03")
            if man.get("logo_src_sha256") != _sha(LOGO_SRC):
                problems.append("file logo goc da doi: chay lai 03")
            if man.get("content") != json.loads(json.dumps(self._content(cfg), ensure_ascii=False)):
                problems.append("ten / chuc danh / so tap trong config khac luc tao do hoa: chay lai 03")
            for fn, h in man.get("files", {}).items():
                p = os.path.join(gfx_dir, fn)
                if not os.path.exists(p):
                    problems.append(f"thieu {fn}")
                elif _sha(p) != h:
                    problems.append(f"{fn} bi sua/ve lai ngoai 03 (sha khac manifest)")
        if problems and fatal:
            raise BrandError("[DUNG] Do hoa thuong hieu khong dong bo:\n  - " + "\n  - ".join(problems) +
                             "\n  -> python 03_build_brand_gfx.py --config <cfg>  (khong ve logo/Lower Third bang code rieng)")
        return problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config"); ap.add_argument("--check", action="store_true"); ap.add_argument("--print-spec", action="store_true")
    a = ap.parse_args()
    B = Brand()
    if a.print_spec:
        print(f"spec {B.spec['spec_version']} sha {B.spec_sha[:12]}  ({B.spec_path})")
    if a.check:
        cfg = json.load(open(a.config, encoding="utf-8"))
        B.check_gfx(cfg, os.path.join(cfg["episode_dir"], "_render_tmp", "gfx"))
        print("[OK] Do hoa thuong hieu khop brand_spec")
