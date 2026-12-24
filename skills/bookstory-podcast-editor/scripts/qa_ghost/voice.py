"""
qa_ghost/voice.py - Buoc 3: nhan dien GIONG Khach/Host (hoc tu chinh tap nay) va chot canh nao la "giong ma".

  - Hoc giong tu cac canh chinh dai (>= 5s); kiem tra do chinh xac tren phan de rieng (dung lai neu < 85%)
  - Canh tram lay tu thoi diem khac ma co >= 0.2s giong cua CHINH nguoi dang hien hinh (ke ca "vang/u")
      -> THAY_X (hinh dong bo cua nguoi do) hoac THAY_Y (neu canh dang che 1 diem cat: hinh dong bo nguoi kia)
  - Con lai -> GIU (canh tram dung: nguoi do im lang; giu ca nhung cho bien tap tranh canh uong nuoc/nhin giay)
Ghi quyet dinh vao ghost_plan.json + voice_decisions.txt (doc file nay va xem cac moc truoc khi --apply).
Chay:  python voice.py --config "<cfg>" [--own-min 0.2]
"""
import os, sys, json, subprocess, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

ARGS, C = common.load([(("--own-min",), {"type": float, "default": 0.2})])
FULL = C["full"]
WORK = C["work"]
INTRO = C["intro_dur"]
FPS = 25
SR = 16000
HOP = 160          # 10 ms
WIN = 400          # 25 ms
NMEL = 40
SEG = 20           # 0.2 s segments (20 hops)
OWN_MIN = ARGS.own_min   # seconds of the shown person's own voice = ghost


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def mel_fb(n_fft=512, n_mel=NMEL, fmin=60, fmax=7600):
    def hz2mel(f): return 2595 * np.log10(1 + f / 700)
    def mel2hz(m): return 700 * (10 ** (m / 2595) - 1)
    pts = mel2hz(np.linspace(hz2mel(fmin), hz2mel(fmax), n_mel + 2))
    bins = np.floor((n_fft + 1) * pts / SR).astype(int)
    fb = np.zeros((n_mel, n_fft // 2 + 1), np.float32)
    for i in range(n_mel):
        a, b, c = bins[i], bins[i + 1], bins[i + 2]
        fb[i, a:b] = (np.arange(a, b) - a) / max(1, b - a)
        fb[i, b:c] = (c - np.arange(b, c)) / max(1, c - b)
    return fb


def features(x):
    """0.2 s segment features: mean+std of log-mel (80 dims) + energy."""
    n = (len(x) - WIN) // HOP
    fb = mel_fb()
    win = np.hanning(WIN).astype(np.float32)
    logmel = np.empty((n, NMEL), np.float32)
    energy = np.empty(n, np.float32)
    for i in range(0, n, 20000):
        idx = np.arange(i, min(n, i + 20000))[:, None] * HOP + np.arange(WIN)[None, :]
        fr = x[idx] * win
        spec = np.abs(np.fft.rfft(fr, 512)) ** 2
        logmel[i:i + len(fr)] = np.log(spec @ fb.T + 1e-8)
        energy[i:i + len(fr)] = 10 * np.log10(spec.sum(1) + 1e-10)
    ns = n // SEG
    lm = logmel[: ns * SEG].reshape(ns, SEG, NMEL)
    en = energy[: ns * SEG].reshape(ns, SEG)
    feat = np.concatenate([lm.mean(1), lm.std(1)], 1)
    return feat, en.mean(1)


def main():
    t0 = time.time()
    P = json.load(open(os.path.join(WORK, "ghost_plan.json"), encoding="utf-8"))
    rep = json.load(open(os.path.join(WORK, "ghost_report.json"), encoding="utf-8"))
    runs = rep["runs"]
    log("Doc am thanh ban Full ...")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", FULL, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    log("Tinh dac trung giong ...")
    F, E = features(x)
    seg_t = (np.arange(len(F)) * SEG * HOP + WIN / 2) / SR + 0.1    # centre time of each 0.2 s segment
    speech = E > np.percentile(E, 35)

    # training labels from long single-person shots (shown person is almost always the speaker)
    lab = np.zeros(len(F), np.int8)
    for s, e, c in runs:
        if c in (1, 2) and e - s >= 5 * FPS and s > INTRO * FPS:
            a = np.searchsorted(seg_t, s / FPS + 0.5)
            b = np.searchsorted(seg_t, e / FPS - 0.5)
            lab[a:b] = c
    use = (lab > 0) & speech
    Xtr, ytr = F[use], lab[use]
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    Z = (F - mu) / sd
    # hold out every 5th minute for an honest accuracy check
    minute = (seg_t // 60).astype(int)
    tr = use & (minute % 5 != 0)
    te = use & (minute % 5 == 0)

    def fit(mask):
        A = Z[mask]
        y = lab[mask]
        m1, m2 = A[y == 1].mean(0), A[y == 2].mean(0)
        Sw = np.cov(A[y == 1].T) + np.cov(A[y == 2].T) + 1e-2 * np.eye(A.shape[1])
        w = np.linalg.solve(Sw, m1 - m2)
        thr = 0.5 * ((A[y == 1] @ w).mean() + (A[y == 2] @ w).mean())
        return w, thr
    w, thr = fit(tr)
    acc = float((((Z[te] @ w) > thr).astype(int) == (lab[te] == 1).astype(int)).mean())
    # label noise (backchannels in long shots) makes this a LOWER bound of true accuracy
    log(f"   Do chinh xac nhan giong (phan de rieng): {acc * 100:.1f}%  ({te.sum()} doan 0.2s)")
    if acc < 0.85:
        sys.exit("[DUNG] Nhan giong chua du chinh xac - gui voice log cho Claude, KHONG chay --apply.")
    w, thr = fit(use)
    score = Z @ w - thr                     # > 0 : guest voice, < 0 : host voice
    who = np.where(~speech, 0, np.where(score > 0.3, 1, np.where(score < -0.3, 2, 0)))
    # score distribution of each clean voice -> detects a 2nd voice OVERLAPPING the main speaker
    # (a listener's "vang/u" said over the speaker shifts the segment toward the listener's side)
    mg, sg = float(np.median(score[use & (lab == 1)])), float(np.std(score[use & (lab == 1)]))
    mh, sh = float(np.median(score[use & (lab == 2)])), float(np.std(score[use & (lab == 2)]))
    over_h = speech & (who == 1) & (score < mg - 4.0 * sg)     # guest talking, host voice mixed in
    over_g = speech & (who == 2) & (score > mh + 4.0 * sh)     # host talking, guest voice mixed in

    lines, n_fix = [], {"THAY_X": 0, "THAY_Y": 0, "GIU": 0}
    for it in P["items"]:
        if it["status"] == "dong_bo":
            it["decision"] = "GIU"
            continue
        a = np.searchsorted(seg_t, it["f0"] / FPS)
        b = np.searchsorted(seg_t, it["f1"] / FPS)
        mixed = over_g if it["person"] == 1 else over_h
        own = float(((who[a:b] == it["person"]) | mixed[a:b]).sum() * 0.2)
        oth = float((who[a:b] == 3 - it["person"]).sum() * 0.2)
        if own >= OWN_MIN:
            d = "THAY_Y" if it["status"] == "lech_co_diem_cat" else "THAY_X"
        else:
            d = "GIU"
        it["decision"] = d
        it["voice_own_s"], it["voice_other_s"] = round(own, 1), round(oth, 1)
        n_fix[d] += 1
        nm = "Khach" if it["person"] == 1 else "Host "
        lines.append(f"{d:7s} {it['t']:>23s} hien {nm} | giong nguoi hien {own:.1f}s, nguoi kia {oth:.1f}s | {it['status']}")
    P["voice_accuracy"] = acc
    json.dump(P, open(os.path.join(WORK, "ghost_plan.json"), "w", encoding="utf-8"), indent=1)
    with open(os.path.join(WORK, "voice_decisions.txt"), "w", encoding="utf-8") as f:
        f.write(f"Do chinh xac nhan giong: {acc * 100:.1f}%\n")
        f.write(f"Sua bang hinh dong bo nguoi do: {n_fix['THAY_X']} | sua bang hinh nguoi kia: {n_fix['THAY_Y']} | giu nguyen: {n_fix['GIU']}\n\n")
        f.write("\n".join(lines) + "\n")
    log(f"[XONG] sua {n_fix['THAY_X'] + n_fix['THAY_Y']} canh, giu {n_fix['GIU']} -> voice_decisions.txt "
        f"({(time.time() - t0) / 60:.1f} phut)")


if __name__ == "__main__":
    main()
