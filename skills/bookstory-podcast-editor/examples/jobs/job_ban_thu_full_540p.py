# Viec 14/12 lan 6: intro gon 4 cau; outro kieu intro (Cinematic); chia doi can giua theo mat; the chu khong che nguoi;
# cat sach dau/cuoi doan -> Phan 1 DAY DU 540p.  (~35-45 phut)
import os, sys, subprocess, json, time, shutil
os.environ["PYTHONIOENCODING"] = "utf-8"; os.environ["PYTHONUTF8"] = "1"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EP = r"D:\Alpha Books\Footage\Books Story\Tập 1"; TMP = os.path.join(EP, "_render_tmp"); IDIR = os.path.join(TMP, "intro")
SKD = r"D:\Alpha Books\Footage\Books Story\_bookstory_skill"; SK = os.path.join(SKD, "scripts")
CFG = os.path.join(TMP, "episode_config.json"); PLAN = os.path.join(TMP, "video_plan_v1.json")
os.environ["BOOKSTORY_SKILL_DIR"] = SKD; os.environ["BOOKSTORY_FONTS"] = os.path.join(SKD, "resources", "fonts")
os.environ["BOOKSTORY_AGENT"] = "claude"
V3 = os.path.join(SK, "v3_build.py")
def run(args, name, cwd=None):
    print(time.strftime("%H:%M:%S"), "===", name, flush=True)
    if subprocess.run([sys.executable, "-u"] + args, cwd=cwd).returncode: sys.exit(f"[DUNG] {name} loi")
# 1) cat cau intro + outro (cung mot bo intro_cuts.json), loc giong, cat khung
for f in ["prep_intro_audio.py", "prep_and_slim_clips.py"]:
    shutil.copy(os.path.join(SKD, "examples", "intro_json_driven", f), IDIR)
run([os.path.join(SK, "intro_find_cuts.py"), "--config", CFG, "--quotes", os.path.join(TMP, "quotes_v1.json")], "tim diem cat cau intro+outro")
run(["prep_intro_audio.py"], "loc giong tung cau", cwd=IDIR)
run(["prep_and_slim_clips.py"], "cat khung tung cau", cwd=IDIR)
# 2) dung intro + outro, cap nhat do dai vao plan
for js, key in (("intro_v1.json", "intro"), ("outro_v1.json", "outro_file")):
    run([os.path.join(SK, "intro_v3_render.py"), "--config", CFG, "--intro", js], js)
    lay = json.load(open(os.path.join(IDIR, js.replace(".json", "_layout.json"))))
    pl = json.load(open(PLAN, encoding="utf-8")); pl[key]["dur"] = lay["total"]
    json.dump(pl, open(PLAN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# 3) do hoa, cat gon, lich dung, dung hinh ca video 540p
for f in ("tighten_v1.json", "tighten_v1_report.txt"):
    if os.path.exists(os.path.join(TMP, f)): os.remove(os.path.join(TMP, f))
for st in ("gfx", "tighten", "edl"): run([V3, "--config", CFG, "--plan", PLAN, "--stage", st], st)
for st in ("render", "assemble"):
    run([V3, "--config", CFG, "--plan", PLAN, "--stage", st, "--preview", "--minutes", "0", "--height", "540"], st + " (ca video 540p)")
print("[XONG]")
