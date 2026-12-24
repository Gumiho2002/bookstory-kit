"""
08_swap_intro_into_full.py - thay Intro trong ban Full da render bang Intro moi, KHONG render lai than bai.
  - Video: Intro moi + phan con lai cua Full (stream copy tu keyframe ngay sau Intro cu)
  - Audio: Intro moi (wav goc) + phan con lai cua Full, ghep dung tung mau, ma hoa AAC 1 lan
  - Ghi ra file MOI <ten Full>_newintro.mp4 (khong ghi de)
Yeu cau: Intro moi co DUNG so khung bang Intro cu (vd 578 khung = 23.12s) va Full co keyframe tai diem noi.
Chay: python 08_swap_intro_into_full.py --config <cfg> --full <ban Full> [--intro <Intro moi.mp4>] [--intro-wav <wav>]
"""
import os, sys, json, subprocess, argparse

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--full", required=True)
ap.add_argument("--intro")
ap.add_argument("--intro-wav")
A = ap.parse_args()
CFG = json.load(open(A.config, encoding="utf-8"))
N = CFG["episode_number"]
EP_DIR = CFG["episode_dir"]
INTRO_DIR = os.path.join(EP_DIR, "_render_tmp", "intro")
FULL = A.full
NEW_INTRO = A.intro or os.path.join(EP_DIR, f"BookStory_Tap{N}_Intro_Demo.mp4")
NEW_INTRO_WAV = A.intro_wav or os.path.join(INTRO_DIR, f"intro_tap{N}_master.wav")
OUT = os.path.splitext(FULL)[0] + "_newintro.mp4"
TMP = os.path.join(INTRO_DIR, "swap_tmp")
os.makedirs(TMP, exist_ok=True)
FPS = 25


def probe(path, args):
    r = subprocess.run(["ffprobe", "-v", "error"] + args + ["-of", "json", path], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def nb_frames(path):
    j = probe(path, ["-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets"])
    return int(j["streams"][0]["nb_read_packets"])


# 1) intro length (frames) = splice point
n_intro = nb_frames(NEW_INTRO)
INTRO_FRAMES = n_intro
SPLICE = INTRO_FRAMES / FPS
print(f"Intro moi: {n_intro} khung ({SPLICE:.2f}s) - Intro cu trong Full phai dai dung bang nay")

# 2) video: split the Full at the first keyframe K >= splice (segment muxer = frame-exact),
#    re-encode [new intro + Full frames splice..K) as the head, stream-copy everything from K
r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags",
                    "-read_intervals", f"%+{SPLICE + 30:.0f}", "-of", "csv=p=0", FULL], capture_output=True, text=True, check=True).stdout
keys = sorted({int(round(float(l.split(",")[0]) * FPS)) for l in r.splitlines() if l and "K" in l.split(",")[1]})
K = min([k for k in keys if k >= INTRO_FRAMES], default=None)
if K is None:
    sys.exit("[DUNG] Khong tim thay keyframe sau Intro trong 30s dau cua ban Full.")
total = nb_frames(FULL)
for f in os.listdir(TMP):
    if f.startswith("seg_"):
        os.remove(os.path.join(TMP, f))
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", FULL, "-map", "0:v:0", "-c", "copy", "-f", "segment",
                "-segment_frames", str(K), "-reset_timestamps", "1", os.path.join(TMP, "seg_%03d.mp4")], check=True)
seg0, seg1 = os.path.join(TMP, "seg_000.mp4"), os.path.join(TMP, "seg_001.mp4")
assert nb_frames(seg0) == K and nb_frames(seg1) == total - K, "Cat ban Full khong dung so khung"
VENC = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "17"] if os.environ.get("BOOKSTORY_NO_NVENC") else
        ["-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "18", "-maxrate", "14M", "-bufsize", "28M"]) + [
        "-g", "50", "-bf", "2", "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "25", "-video_track_timescale", "12800",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-an"]
head = os.path.join(TMP, "head.mp4")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", NEW_INTRO, "-i", seg0, "-filter_complex",
                f"[0:v]fps=25,scale=1920:1080,setsar=1,format=yuv420p[a];"
                f"[1:v]trim=start_frame={INTRO_FRAMES},setpts=PTS-STARTPTS,setsar=1,format=yuv420p[b];[a][b]concat=n=2:v=1:a=0[v]",
                "-map", "[v]"] + VENC + [head], check=True)
assert nb_frames(head) == K, f"Doan dau {nb_frames(head)} khung != {K}"
lst = os.path.join(TMP, "concat.txt")
with open(lst, "w", encoding="utf-8") as f:
    f.write(f"file '{head}'\nfile '{seg1}'\n")
video_all = os.path.join(TMP, "video_all.mp4")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video_all], check=True)

# 3) audio: new intro wav + Full audio from sample 23.12s*48000, one AAC encode
sr = int(probe(FULL, ["-select_streams", "a:0", "-show_entries", "stream=sample_rate"])["streams"][0]["sample_rate"])
cut_sample = int(round(SPLICE * sr))
fc = (f"[1:a]aresample={sr},atrim=end_sample={cut_sample},asetpts=PTS-STARTPTS[ia];"
      f"[2:a]atrim=start_sample={cut_sample},asetpts=PTS-STARTPTS[ba];"
      f"[ia][ba]concat=n=2:v=0:a=1[a]")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video_all, "-i", NEW_INTRO_WAV, "-i", FULL,
                "-filter_complex", fc, "-map", "0:v:0", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", str(sr),
                "-movflags", "+faststart", OUT], check=True)

# 4) QA
j = probe(OUT, ["-show_entries", "stream=codec_type,width,height,duration,color_primaries,color_transfer,color_space"])
v = next(s for s in j["streams"] if s["codec_type"] == "video")
a = next(s for s in j["streams"] if s["codec_type"] == "audio")
print(f"video {v['width']}x{v['height']} {v.get('color_primaries')}/{v.get('color_transfer')}/{v.get('color_space')}  "
      f"dur v={float(v['duration']):.2f}s a={float(a['duration']):.2f}s")
assert abs(float(v["duration"]) - float(a["duration"])) <= 0.08, "Lech audio/video > 0.08s"
print(f"[XONG] {OUT}")
