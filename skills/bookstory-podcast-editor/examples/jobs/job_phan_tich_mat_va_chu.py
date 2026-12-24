# Viec phan tich 2 (khong sua video): vi tri mat 2 nguoi (can khung chia doi, tranh che nguoi) + moc tung chu o cuoi chuong 3 va doan outro.
import os, sys, subprocess
os.environ["PYTHONIOENCODING"] = "utf-8"; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EP = r"D:\Alpha Books\Footage\Books Story\Tập 1"; TMP = os.path.join(EP, "_render_tmp")
SK = r"D:\Alpha Books\Footage\Books Story\_bookstory_skill\scripts"
OUT = r"D:\Alpha Books\Footage\Books Story\_jobs\out"; os.makedirs(OUT, exist_ok=True)
WAV = os.path.join(TMP, "full_master_smooth_ai_48k.wav")
MODEL = r"C:\Users\Alpha\.gemini\antigravity\scratch\tools\ggml-large-v3-turbo-q5_0.bin"
esc = lambda p: p.replace("\\", "/").replace(":", "\\:")
for a, d in ((1104, 16), (1220, 18), (1835, 30)):
    j = os.path.join(OUT, f"w_{a}.jsonl")
    if os.path.exists(j): os.remove(j)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(a), "-t", str(d), "-i", WAV, "-af",
                    f"whisper=model='{esc(MODEL)}':language=vi:use_gpu=true:destination='{esc(j)}':format=json:max_len=1",
                    "-f", "null", "-"], check=True)
    print("[OK] whisper", a, flush=True)
r = subprocess.run([sys.executable, "-u", os.path.join(SK, "14_face_track.py"), "--config", os.path.join(TMP, "episode_config.json"),
                    "--ranges", "20-1120", "1220-1240", "1835-1865"])
sys.exit(r.returncode)
