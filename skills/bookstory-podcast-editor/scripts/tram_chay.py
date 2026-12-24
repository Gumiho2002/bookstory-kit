# TRAM CHAY - de Claude tu chay viec tren may nay (chay 1 lan, de cua so mo).
# Claude dat file viec (*.py) vao thu muc _jobs\  ->  tram tu chay lan luot, ghi log vao _jobs\logs\.
# Dung: Ctrl + C. Chi chay file .py nam trong _jobs\ (khong nhan lenh tu noi khac).
import os, sys, time, shutil, subprocess, datetime
os.environ["PYTHONIOENCODING"] = "utf-8"; os.environ["PYTHONUTF8"] = "1"
ROOT = os.path.dirname(os.path.abspath(__file__))
for d in ("logs", "running", "done", "fail"): os.makedirs(os.path.join(ROOT, d), exist_ok=True)
ALIVE = os.path.join(ROOT, "_alive.txt")
def now(): return datetime.datetime.now().strftime("%H:%M:%S")
def alive(state):
    with open(ALIVE, "w", encoding="utf-8") as f: f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} | {state}\n")
print(f"[{now()}] TRAM CHAY dang cho viec trong {ROOT}  (Ctrl+C de dung; dung bam chuot vao cua so nay)", flush=True)
while True:
    jobs = sorted([f for f in os.listdir(ROOT) if f.endswith(".py") and not f.startswith(("_", "tram_chay"))],
                  key=lambda f: os.path.getmtime(os.path.join(ROOT, f)))
    if not jobs:
        alive("cho viec"); time.sleep(5); continue
    job = jobs[0]; name = job[:-3]
    time.sleep(2)                                    # cho file ghi xong
    run_p = os.path.join(ROOT, "running", job); shutil.move(os.path.join(ROOT, job), run_p)
    log_p = os.path.join(ROOT, "logs", name + ".log")
    print(f"\n[{now()}] >>> BAT DAU {job}", flush=True)
    t0 = time.time()
    with open(log_p, "w", encoding="utf-8") as lg:
        lg.write(f"[{now()}] BAT DAU {job}\n"); lg.flush()
        p = subprocess.Popen([sys.executable, "-u", run_p], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             cwd=ROOT, text=True, encoding="utf-8", errors="replace", bufsize=1)
        last = 0
        for line in p.stdout:
            print(line, end="", flush=True); lg.write(line); lg.flush()
            if time.time() - last > 10: alive(f"dang chay {job}"); last = time.time()
        rc = p.wait()
        lg.write(f"\n[{now()}] KET THUC {job} ma={rc} ({(time.time() - t0) / 60:.1f} phut)\n")
    shutil.move(run_p, os.path.join(ROOT, "done" if rc == 0 else "fail", job))
    print(f"[{now()}] <<< {'XONG' if rc == 0 else 'LOI'} {job} ({(time.time() - t0) / 60:.1f} phut)", flush=True)
    alive(f"{'xong' if rc == 0 else 'LOI'} {job}")
