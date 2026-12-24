"""probe_cuts.py - NGHE THU diem cat bang Whisper (bat buoc truoc khi chot diem cat intro/outro/dau-cuoi doan).
Cat thu nhieu vi tri cach nhau 0.1 s, cho Whisper nghe doan ngan va in ra chu dau/cuoi nghe duoc -> chon vi tri SACH
(chu dau dung chu can vao, khong dinh tu truoc; chu cuoi tron, khong lot tu sau).

python probe_cuts.py --config <cfg> --probes probes.json
probes.json = [
  {"name": "c1 dau",  "src": "intro/c1_8tuoi_warm.wav", "mode": "start", "at": [8.3, 8.4, 8.5], "len": 1.4},
  {"name": "c2 cuoi", "src": "intro/c2_kimono_warm.wav", "mode": "end",  "at": [9.0, 9.1, 9.2], "len": 2.0},
  {"name": "mo dau",  "src": "master",                   "mode": "start", "at": [23.2, 23.6], "len": 2.2}]
src: duong dan trong _render_tmp, hoac "master" (= full_master_smooth_ai_48k.wav, giay master).
Ghi chu: Whisper hay "ao giac" cau 'Hay subscribe cho kenh...' o doan im/nhac - bo qua cau do. Doan qua ngan co the ra rong.
"""
import os, sys, json, argparse, subprocess
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
try: sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception: pass
def _find_tool(filename):
    here = os.path.dirname(os.path.abspath(__file__))
    skill_dir = os.path.dirname(here)
    cands = [
        os.environ.get("BOOKSTORY_TOOLS_DIR", ""),
        os.path.join(skill_dir, "resources", "models"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(skill_dir))), "BookStory_Assets", "tools"),
        os.path.join(os.path.expanduser("~"), ".bookstory", "tools"),
        os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "scratch", "tools"),
    ]
    for d in cands:
        if d:
            p = os.path.join(d, filename)
            if os.path.exists(p):
                return p
    return os.path.join(os.environ.get("BOOKSTORY_TOOLS_DIR") or os.path.join(os.path.expanduser("~"), ".bookstory", "tools"), filename)

ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True); ap.add_argument("--probes", required=True)
ap.add_argument("--model", default=_find_tool("ggml-large-v3-turbo-q5_0.bin"))
A = ap.parse_args()
CFG = json.load(open(A.config, encoding="utf-8")); TMP = os.path.join(CFG["episode_dir"], "_render_tmp")
OUT = os.path.join(TMP, "probe_cuts"); os.makedirs(OUT, exist_ok=True)
esc = lambda p: p.replace("\\", "/").replace(":", "\\:")
HALLU = ("subscribe", "Ghiền Mì Gõ", "đăng kí cho kênh", "like và share")
res = []
for p in json.load(open(A.probes, encoding="utf-8")):
    src = os.path.join(TMP, "full_master_smooth_ai_48k.wav") if p["src"] == "master" else os.path.join(TMP, p["src"])
    for t in p["at"]:
        s = t if p["mode"] == "start" else t - p["len"]
        j = os.path.join(OUT, "p.jsonl")
        if os.path.exists(j): os.remove(j)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, s):.2f}", "-t", f"{p['len']:.2f}", "-i", src, "-af",
                        f"apad=pad_dur=1,whisper=model='{esc(A.model)}':language=vi:use_gpu=true:destination='{esc(j)}':format=json",
                        "-f", "null", "-"], check=True)
        txt = " ".join(json.loads(l)["text"] for l in open(j, encoding="utf-8") if l.strip())
        for h in HALLU:
            if h in txt: txt = txt[:txt.find(h)].strip() + " [ao giac nhac]"; break
        print(f"{p['name']:14s} {p['mode']:5s} {t:7.2f}  |  {txt}", flush=True)
        res.append({"name": p["name"], "mode": p["mode"], "at": t, "text": txt})
json.dump(res, open(os.path.join(OUT, "ket_qua.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("[XONG]", os.path.join(OUT, "ket_qua.json"))
