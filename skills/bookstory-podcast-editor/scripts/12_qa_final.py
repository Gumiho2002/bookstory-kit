r"""
12_qa_final.py  (moi, tu Tap 2) - kiem tra cuoi sau 06 (va sau moi lan dung lai mot vai doan)
  1. Dem khung TUNG doan trong vchunks_final so voi edl_clean.json (Tap 2: ban 06 cu hut 1 khung/doan -> tong lech 0.52 s).
     Doan nao thieu -> nhan ban khung cuoi bu cho du (an toan), roi ghep lai + gan tieng full_audio_final.m4a.
  2. ffprobe: 1920x1080, 25 fps, bt709, |hinh - tieng| <= 0.08 s.
  3. Anh QA 10 khung (thoi diem TU TINH tu EDL: chu duoi ten, cau noi bat Host/Khach, canh 2 nguoi, chia doi,
     Host phut cuoi, khung rong, Logo ket) + 3 doan nghe thu  -> _render_tmp\qa_final\
Chay xong van phai chay 09_audio_loudness_gate.py va qa_ghost (Stage 8).

  python 12_qa_final.py --config <cfg> [--edl <edl_clean.json>]
"""
import os, json, glob, shutil, argparse, subprocess, importlib.util
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True); ap.add_argument("--edl", default=None)
A = ap.parse_args()
cfg = json.load(open(A.config, encoding="utf-8"))
EP = cfg["episode_dir"]; N = cfg["episode_number"]; TMP = os.path.join(EP, "_render_tmp")
edl = json.load(open(A.edl or os.path.join(TMP, "edl_clean.json"), encoding="utf-8"))
spec = importlib.util.spec_from_file_location("r06", os.path.join(os.path.dirname(os.path.abspath(__file__)), "06_render_episode_master.py"))
r06 = importlib.util.module_from_spec(spec); spec.loader.exec_module(r06)
CD = os.path.join(TMP, "vchunks_final")
VENC = r06.VENC_FLAGS if hasattr(r06, "VENC_FLAGS") else None
run = lambda c: subprocess.run(c, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def nfr(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", p], capture_output=True, text=True)
    return int(r.stdout.strip() or 0)

# 1. dem khung tung doan
rows = []
ip = os.path.join(CD, "ch_000_intro.mp4")
if os.path.exists(ip): rows.append((ip, int(round(edl["intro_dur"] * 25))))
for bi, b in enumerate(r06.build_batches(edl["pieces"])):
    rows.append((os.path.join(CD, f"ch_{bi+1:03d}_{os.path.splitext(b['host_file'])[0]}.mp4"),
                 sum(int(round((s[1] - s[0]) * 25)) for s in b["shots"])))
oc = glob.glob(os.path.join(CD, "*_outrocard.mp4"))
if oc: rows.append((oc[0], int(round(edl.get("outro_card_dur", 3.52) * 25))))
tot_e = tot_g = 0; fixed = 0
for p, e in rows:
    g = nfr(p); tot_e += e; tot_g += g
    if g != e:
        print(f"  [LECH] {os.path.basename(p)}: {g}/{e} khung")
        if g < e and VENC:
            tmp = p[:-4] + "_pad.mp4"
            run(["ffmpeg", "-y", "-i", p, "-vf", f"tpad=stop_mode=clone:stop={e - g},setsar=1,format=yuv420p", *VENC, tmp])
            shutil.move(p, p[:-4] + "_orig.bak"); shutil.move(tmp, p); fixed += 1
print(f"TONG ky_vong={tot_e} thuc_te={tot_g} lech={tot_g - tot_e} khung" + (f" -> da bu {fixed} doan" if fixed else ""))

final = max(glob.glob(os.path.join(EP, f"BookStory_Tap{N}_Full*.mp4")), key=os.path.getmtime)
if fixed:
    fv = os.path.join(TMP, "full_video_only.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(TMP, "vconcat_final.txt"), "-c", "copy", fv])
    run(["ffmpeg", "-y", "-i", fv, "-i", os.path.join(TMP, "full_audio_final.m4a"), "-map", "0:v:0", "-map", "1:a:0",
         "-c", "copy", "-movflags", "+faststart", final])

# 2. ffprobe
pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,"
                                "duration,color_primaries,color_transfer,color_space", "-of", "json", final],
                               capture_output=True, text=True).stdout)["streams"]
v = [s for s in pr if s["codec_type"] == "video"][0]; a = [s for s in pr if s["codec_type"] == "audio"][0]
vd, ad = float(v["duration"]), float(a["duration"])
print(f"[PROBE] {v['width']}x{v['height']} {v['r_frame_rate']} {v.get('color_primaries')}/{v.get('color_transfer')}/"
      f"{v.get('color_space')} v={vd:.2f}s a={ad:.2f}s lech={abs(vd - ad):.3f}s {'DAT' if abs(vd - ad) <= 0.08 else 'CHUA DAT'}")

# 3. thoi diem QA tu EDL (moc master -> moc ban Full)
def out_t(src):
    t = edl["intro_dur"]
    for p in edl["pieces"]:
        if p["start"] <= src < p["end"]: return t + src - p["start"]
        t += sum(s[1] - s[0] for s in p["shots"])
    return None
shots = [s for p in edl["pieces"] for s in p["shots"]]
ovs = [o for p in edl["pieces"] for o in p["overlays"]]
hl = {}
hp = os.path.join(TMP, "highlights.json")
if os.path.exists(hp):
    for h in json.load(open(hp, encoding="utf-8")): hl[h["id"] + ".mkv"] = h
picks = [(10.0, "Intro")]
for o in ovs:
    if o["type"] == "png": picks.append((out_t(o["s"] + 2.0), "Chu duoi ten " + o["file"][3:-4]))
for side in ("left", "right"):
    o = next((o for o in ovs if o["type"] == "mkv" and hl.get(o["file"], {}).get("side", "right") == side), None)
    if o:
        tin = max([l[2] for l in hl.get(o["file"], {}).get("lines", [[0, 0, 1.5]])]) + 0.9
        picks.append((out_t(min(o["s"] + tin, o["e"] - 0.3)), f"Cau noi bat {o['file'][:-4]} ({'Host' if side == 'left' else 'Khach'})"))
br = [s for s in shots if s[4]]
if br: s = br[len(br) // 2]; picks.append((out_t((s[0] + s[1]) / 2), f"Canh 2 nguoi {s[4][:-4]}"))
late = [s for s in shots if s[2] == "HOST" and not s[4] and s[0] > shots[-1][1] * 0.85 and s[1] - s[0] > 3]
if late: picks.append((out_t(late[0][0] + 1.5), "Host cuoi tap"))
sp = [s for s in shots if s[2] == "SPLIT"]
if sp: picks.append((out_t((sp[-1][0] + sp[-1][1]) / 2), "Chia doi cuoi"))
picks.append((out_t((shots[-1][0] + shots[-1][1]) / 2), "Canh cuoi (tang qua/chao)"))
picks.append((vd - 1.5, "Logo ket"))
picks = [(t, l) for t, l in picks if t is not None][:10]
QD = os.path.join(TMP, "qa_final"); os.makedirs(QD, exist_ok=True)
W, H = 960, 540
g = Image.new("RGB", (W * 2, H * ((len(picks) + 1) // 2)), (10, 10, 12))
for i, (t, lab) in enumerate(picks):
    p = os.path.join(QD, "_q.jpg")
    run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", final, "-frames:v", "1", "-vf", f"scale={W}:{H}", p])
    im = Image.open(p).convert("RGB"); d = ImageDraw.Draw(im)
    if "Chia doi" in lab: d.line([(0, int(H * 0.36)), (W, int(H * 0.36))], fill=(255, 220, 60), width=1)
    d.rectangle([0, 0, 330, 22], fill=(0, 0, 0)); d.text((6, 5), f"{lab} @{int(t // 60)}:{t % 60:04.1f}", fill=(255, 230, 80))
    g.paste(im, ((i % 2) * W, (i // 2) * H))
os.remove(os.path.join(QD, "_q.jpg")); g.save(os.path.join(QD, "qa_grid.jpg"), quality=88)
hl_t = next((t for t, l in picks if l.startswith("Cau noi bat")), vd / 2)
for name, ss, dur in [("a1_intro_mo_dau", 0.0, edl["intro_dur"] + 15), ("a2_cau_noi_bat", max(0, hl_t - 8), 16.0),
                      ("a3_ket_logo", vd - 26.5, 26.5)]:
    run(["ffmpeg", "-y", "-ss", f"{ss:.2f}", "-t", f"{dur:.2f}", "-i", final, "-vn", "-c:a", "libmp3lame", "-b:a", "192k",
         os.path.join(QD, name + ".mp3")])
print("Moc QA: " + " | ".join(f"{l} {int(t // 60)}:{t % 60:04.1f}" for t, l in picks))
print(f"[DONE] {QD}\\qa_grid.jpg + a1/a2/a3 .mp3")
