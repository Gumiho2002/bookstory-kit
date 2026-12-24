# Viec 14/12: XUAT BAN CUOI Phan 1 - 1080p (dung lai hinh tung chuong + ghep). ~40-60 phut.
import os, sys, subprocess, json, time
os.environ["PYTHONIOENCODING"] = "utf-8"; os.environ["PYTHONUTF8"] = "1"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EP = r"D:\Alpha Books\Footage\Books Story\Tập 1"; TMP = os.path.join(EP, "_render_tmp")
SKD = r"D:\Alpha Books\Footage\Books Story\_bookstory_skill"; SK = os.path.join(SKD, "scripts")
CFG = os.path.join(TMP, "episode_config.json"); PLAN = os.path.join(TMP, "video_plan_v1.json")
os.environ["BOOKSTORY_SKILL_DIR"] = SKD; os.environ["BOOKSTORY_FONTS"] = os.path.join(SKD, "resources", "fonts")
os.environ["BOOKSTORY_AGENT"] = "claude"
V3 = os.path.join(SK, "v3_build.py")
def run(args, name):
    print(time.strftime("%H:%M:%S"), "===", name, flush=True)
    if subprocess.run([sys.executable, "-u", V3, "--config", CFG, "--plan", PLAN] + args).returncode: sys.exit(f"[DUNG] {name} loi")
run(["--stage", "edl"], "edl")
run(["--stage", "render"], "dung hinh 1080p")
run(["--stage", "assemble"], "ghep + am thanh 1080p")
pl = json.load(open(PLAN, encoding="utf-8")); out = os.path.join(EP, pl["out_name"])
pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,color_primaries,color_transfer,color_space,duration",
                     "-of", "json", out], capture_output=True, text=True).stdout
print(pr)
r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", out, "-af", "loudnorm=print_format=summary", "-f", "null", "-"], capture_output=True, text=True)
print("\n".join(l for l in r.stderr.splitlines() if "Input Integrated" in l or "Input True Peak" in l))
print("[XONG]", out, round(os.path.getsize(out) / 1e9, 2), "GB")
