"""Shared config/paths for the BookStory ghost-voice QA tools (scripts/qa_ghost/*).

Every tool takes:  --config <episode_dir>\\_render_tmp\\episode_config.json  [--full <master.mp4>]
Work files go to <episode_dir>\\_render_tmp\\ghostfix (keep this folder until the episode is delivered).
"""
import os, json, argparse, glob

GRADES = {
    "female": ("curves=m='0/0 0.12/0.048 0.35/0.368 0.65/0.695 0.88/0.920 1/1',"
               "eq=saturation=1.07:contrast=1.00:brightness=0.012:gamma=1.025,"
               "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.015:gm=-0.006:bm=-0.003:rh=0.008:gh=-0.003:bh=0.002"),
    "male": ("curves=m='0/0 0.12/0.048 0.36/0.355 0.68/0.70 0.90/0.925 1/1',"
             "eq=saturation=1.05:contrast=1.01:brightness=0.005:gamma=1.01,"
             "colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.008:gm=-0.003:bm=-0.002:rh=0.004:bh=0.002"),
}


def grade(g):
    return GRADES.get(g, g)


def load(extra_args=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--full", default=None, help="master MP4 to audit/fix (default: newest BookStory_Tap{N}_Full*.mp4)")
    for a in (extra_args or []):
        ap.add_argument(*a[0], **a[1])
    args = ap.parse_args()
    cfg = json.load(open(args.config, encoding="utf-8"))
    ep = cfg["episode_dir"]
    n = cfg["episode_number"]
    full = args.full
    if not full:
        cands = [p for p in glob.glob(os.path.join(ep, "BookStory_*Full*.mp4"))]
        if not cands:
            raise SystemExit("Khong tim thay ban Full - truyen --full <duong dan>")
        full = max(cands, key=os.path.getmtime)
    host_files = []
    for r in cfg["host"].get("crop_rules", []):
        if r["camera_file"] not in host_files:
            host_files.append(r["camera_file"])
    if not host_files:
        host_files = [c["file"] for c in cfg.get("secondary_cameras", [])]
    work = os.path.join(ep, "_render_tmp", "ghostfix")
    os.makedirs(work, exist_ok=True)
    return args, {
        "cfg": cfg, "ep": ep, "n": n, "full": full, "work": work,
        "cam_g": os.path.join(ep, cfg["guest"]["camera_file"]),
        "cam_h": [os.path.join(ep, f) for f in host_files],
        "grade_g": grade(cfg["guest"].get("grade", "female")),
        "grade_h": grade(cfg["host"].get("grade", "male")),
        "crop_g": cfg["guest"]["crop_expr"],
        "crop_h": cfg["host"]["default_crop_expr"],
        "intro_dur": float(cfg.get("intro_dur", 23.12)),
    }
