"""
03_build_brand_gfx.py
Tao do hoa thuong hieu cho mot tap - TU resources/brand_spec.json qua scripts/bookstory_brand.py (nguon duy nhat):
  - logo_topright.png          (logo "BookStory | TẬP N" goc tren ben phai, suot tap)
  - lt_host.png / lt_guest.png (Lower Third co danh xung Anh/Chị..., ten Bold dung + chuc danh Italic)
  - bookstory_title_card.png   (Title Card mo/dong)
  - brand_manifest.json        (sha cua spec + tung file: 06/04b/qa_ghost kiem tra truoc khi dung)

Claude va Antigravity deu PHAI tao do hoa bang lenh nay - khong ve lai bang code rieng.

Usage:
  python 03_build_brand_gfx.py --config episode_config.json [--agent claude|antigravity]
"""
import os, sys, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bookstory_brand import Brand


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--agent", default=os.environ.get("BOOKSTORY_AGENT", "unknown"))
    args = ap.parse_args()
    cfg = json.load(open(args.config, encoding="utf-8"))
    gfx_dir = os.path.join(cfg["episode_dir"], "_render_tmp", "gfx")
    B = Brand()
    man = B.build_all(cfg, gfx_dir, agent=args.agent)
    print(f"[OK] Do hoa thuong hieu (spec {man['spec_version']}, sha {man['spec_sha256'][:12]}) -> {gfx_dir}")
    print(f"     font: {man['font_dir']}")


if __name__ == "__main__":
    main()
