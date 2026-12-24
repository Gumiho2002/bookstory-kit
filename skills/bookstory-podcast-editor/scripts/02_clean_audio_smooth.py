r"""
02_clean_audio_smooth.py  (viet lai sau Tap 2)
Chuoi loc giong BookStory: DeepFilterNet3 (-D, KHONG --pf) + EQ + loudnorm -16 LUFS.

Hai che do:
  --mode dual   (MAC DINH, Tap 2)  may ai dung mic nguoi do: giong Khach tu may Khach, giong Host tu may Host.
                Moi mic khu on rieng; mic nao on hon tu tang -a cho nen 2 ben bang nhau; can bang do to 2 giong;
                chuyen mic muot (80 ms) theo talk_map.npz (01b). Cho khong co may Host -> mic may Khach.
  --mode single chi dung 1 file tieng (master) nhu ban cu - DA SUA LOI noi khuc (ban cu chen thua 2 s moi 10 phut
                -> tieng tre dan, Tap 2 lech ~10 s cuoi tap).
EQ:  --eq smooth (chuoi da duyet Tap 1-2, am)  |  --eq clear (ro chu hon + khu xi; nghe A/B truoc khi doi mac dinh)

  python 02_clean_audio_smooth.py --config <cfg> --preview       -> _render_tmp\voice_ab\preview_<mode>_<eq>.mp3 (3 doan 20 s)
  python 02_clean_audio_smooth.py --config <cfg>                 -> _render_tmp\full_master_smooth_ai_48k.wav
Luon tu kiem tra: do dai = do dai file goc (lech <= 0.05 s) va do lech tieng so voi master o 6 moc (~0 ms).
"""
import os, sys, json, subprocess, wave, shutil, time, argparse
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--mode", choices=["dual", "single"], default="dual")
ap.add_argument("--eq", choices=["smooth", "clear"], default="smooth")
ap.add_argument("--att", type=int, default=16, help="-a cua DeepFilterNet cho mic Khach (Host tu bu neu on hon)")
ap.add_argument("--preview", action="store_true")
ap.add_argument("--clips", default="", help="cac doan nghe thu 't0:dur,t0:dur' (giay master); mac dinh tu chon")
A = ap.parse_args()
cfg = json.load(open(A.config, encoding="utf-8"))
EP = cfg["episode_dir"]; HERE = os.path.join(EP, "_render_tmp")
sync = json.load(open(os.path.join(HERE, "sync_report.json"), encoding="utf-8"))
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

DF = _find_tool("deep-filter.exe")
SR = 48000
MASTER = cfg["master_audio_camera"]
GCAM = cfg["guest"].get("camera_file", MASTER)
G_SRC = os.path.join(EP, GCAM)
lag_of = lambda cam: 0.0 if cam == MASTER else sync["cameras"][cam]["lag_sec"]
H_SRCS = [(c, lag_of(c)) for c in [MASTER] + list(sync["cameras"].keys()) if c != GCAM]
EQ_SMOOTH = ("equalizer=f=170:t=q:w=1.0:g=1.6,equalizer=f=1800:t=q:w=1.1:g=1.4,equalizer=f=3600:t=q:w=1.3:g=-2.6,"
             "equalizer=f=6200:t=q:w=1.5:g=-3.0,lowpass=f=11500:poles=1,"
             "acompressor=threshold=-22dB:ratio=2.0:attack=15:release=120:makeup=1.4,loudnorm=I=-16:TP=-2.0:LRA=11")
EQ_CLEAR = ("highpass=f=80:poles=2,equalizer=f=160:t=q:w=1.0:g=1.0,equalizer=f=320:t=q:w=1.2:g=-1.5,"
            "equalizer=f=2500:t=q:w=1.2:g=1.5,equalizer=f=4800:t=q:w=1.4:g=0.8,deesser=i=0.3:m=0.5:f=0.5:s=o,"
            "lowpass=f=14000:poles=1,acompressor=threshold=-24dB:ratio=2.0:attack=10:release=150:makeup=1.5,"
            "loudnorm=I=-16:TP=-2.0:LRA=9")
EQ = EQ_SMOOTH if A.eq == "smooth" else EQ_CLEAR
PRE = "volume=-3.5dB,highpass=f=75:poles=2"
run = lambda c: subprocess.run(c, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
tmf = os.path.join(HERE, "talk_map.npz")
if A.mode == "dual" and (not os.path.exists(tmf) or not H_SRCS):
    print("[!] Khong co talk_map.npz (chay 01b) hoac khong co may Host -> chuyen sang --mode single"); A.mode = "single"
HAVE_TM = os.path.exists(tmf)
if HAVE_TM:
    tm = np.load(tmf); TH, TG = tm["host"], tm["guest"]
if A.mode == "single":
    H_SRCS = []
def rd(p):
    with wave.open(p) as w: return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
def wr(p, x, ch=1):
    with wave.open(p, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.clip(x, -32768, 32767).astype(np.int16).tobytes())

def extract(src, ss, dur, dst, pan=True):
    """mic cua may (kenh 0 neu pan) doan [ss, ss+dur] theo moc CUA FILE DO"""
    af = (f"pan=mono|c0=c0,{PRE}" if pan else PRE)
    run(["ffmpeg", "-y", "-ss", f"{max(0.0, ss):.4f}", "-t", f"{dur:.4f}", "-i", src, "-vn",
         "-af", af, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", dst])

def host_track(t0, dur, tmpdir):
    """tieng mic Host tren moc C0002 [t0, t0+dur]; cho khong co may anh Binh = 0"""
    out = np.zeros(int(round(dur * SR)), np.float32); have = np.zeros_like(out, bool)
    for fn, lag in H_SRCS:
        fdur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                     "default=nw=1:nk=1", os.path.join(EP, fn)], capture_output=True, text=True).stdout)
        a, b = max(t0, lag), min(t0 + dur, lag + fdur)          # phan giao tren moc master
        if b - a < 0.05: continue
        p = os.path.join(tmpdir, f"h_{fn}.wav"); extract(os.path.join(EP, fn), a - lag, b - a, p)
        x = rd(p); i0 = int(round((a - t0) * SR)); n = min(len(x), len(out) - i0)
        out[i0:i0 + n] = x[:n]; have[i0:i0 + n] = True
    return out, have

def noise_floor(x):
    f = x[:len(x) // 1920 * 1920].reshape(-1, 1920); r = 20 * np.log10(np.sqrt((f ** 2).mean(1)) + 1e-3)
    return float(np.percentile(r, 8))

def df(x, att, tmpdir, tag):
    """DeepFilterNet tung khuc 10 phut, noi lai dung vi tri (khong chen thua)"""
    CH, OV = 600.0 * SR, 2.0 * SR; n = len(x); out = np.zeros(n, np.float32); wsum = np.zeros(n, np.float32)
    s = 0
    while s < n:
        a = int(max(0, s - OV)); b = int(min(n, s + CH + OV))
        pi = os.path.join(tmpdir, f"{tag}_in.wav"); wr(pi, x[a:b])
        dd = os.path.join(tmpdir, f"{tag}_df"); os.makedirs(dd, exist_ok=True)
        run([DF, "-D", "-a", str(att), "-o", dd, pi]); y = rd(os.path.join(dd, os.path.basename(pi)))[:b - a]
        w = np.ones(b - a, np.float32); r = int(OV)
        if a > 0: w[:r] = np.linspace(0, 1, r)
        if b < n: w[-r:] = np.linspace(1, 0, r)
        out[a:a + len(y)] += y * w[:len(y)]; wsum[a:a + len(y)] += w[:len(y)]
        s += int(CH)
    return out / np.maximum(wsum, 1e-6)

def weights(t0, n, have_h):
    """trong so mic Host (0..1) theo ai dang noi, giu trang thai khi im lang, ramp 80 ms"""
    f0 = int(round(t0 * 25)); nf = int(np.ceil(n / SR * 25)) + 1
    h = TH[f0:f0 + nf].astype(bool); g = TG[f0:f0 + nf].astype(bool)
    st = np.zeros(nf, np.float32); cur = 0.0
    for i in range(len(h)):
        if h[i] and not g[i]: cur = 1.0
        elif g[i] and not h[i]: cur = 0.0
        elif h[i] and g[i]: cur = 0.5
        st[i] = cur
    wf = np.repeat(st, SR // 25)[:n]
    if len(wf) < n: wf = np.pad(wf, (0, n - len(wf)), mode="edge")
    k = int(0.08 * SR); c = np.concatenate([[0.0], np.cumsum(wf, dtype=np.float64)]); idx = np.arange(n)
    lo = np.clip(idx - k // 2, 0, n); hi = np.clip(idx + k // 2, 0, n); wf = ((c[hi] - c[lo]) / np.maximum(hi - lo, 1)).astype(np.float32)
    wf[~have_h] = 0.0
    return wf

def build(t0, dur, tmpdir, report=True):
    gp = os.path.join(tmpdir, "g.wav"); extract(G_SRC, t0, dur, gp, pan=(A.mode == "dual")); g = rd(gp)
    if A.mode == "single":
        return df(g, A.att, tmpdir, "g")
    h, have = host_track(t0, dur, tmpdir); n = min(len(g), len(h)); g, h, have = g[:n], h[:n], have[:n]
    ng, nh = noise_floor(g), noise_floor(h[have]) if have.any() else -60
    att_g = A.att; att_h = int(min(28, A.att + max(0.0, nh - ng)))
    if report: print(f"  on nen: mic Khach {ng:.1f} dB, mic Host {nh:.1f} dB -> DeepFilter -a {att_g} / -a {att_h}")
    gd = df(g, att_g, tmpdir, "g"); hd = df(h, att_h, tmpdir, "h") if have.any() else h
    wh = weights(t0, n, have)
    # can bang do to: muc giong khi chinh nguoi do noi
    fr = lambda x: 20 * np.log10(np.sqrt((x[:len(x) // 1920 * 1920].reshape(-1, 1920) ** 2).mean(1)) + 1e-3)
    m = wh[:len(wh) // 1920 * 1920].reshape(-1, 1920).mean(1)
    lg = np.percentile(fr(gd)[m < 0.1], 70) if (m < 0.1).any() else 0; lh = np.percentile(fr(hd)[m > 0.9], 70) if (m > 0.9).any() else lg
    gain_h = 10 ** ((lg - lh) / 20) if have.any() else 1.0
    if report: print(f"  giong Khach {lg:.1f} dB, giong Host {lh:.1f} dB -> bu mic Host {20*np.log10(gain_h):+.1f} dB")
    mix = gd * (1 - wh) + hd * gain_h * wh
    return mix


def total_dur():
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", G_SRC],
                                capture_output=True, text=True).stdout)

if A.preview:
    out = os.path.join(HERE, "voice_ab"); os.makedirs(out, exist_ok=True); tmp = os.path.join(out, "_tmp"); os.makedirs(tmp, exist_ok=True)
    if A.clips:
        clips = [tuple(float(v) for v in c.split(":")) for c in A.clips.split(",")]
    else:   # tu chon: 1 doan Khach noi dai, 1 doan Host noi dai, 1 doan doi dap (theo talk_map)
        T = total_dur(); clips = [(T * 0.05, 20.0), (T * 0.08, 20.0), (T * 0.55, 20.0)]
        if HAVE_TM:
            def best(mask, lo, hi):
                k = 500; m = np.convolve(mask.astype(float), np.ones(k) / k, "valid"); i0, i1 = int(lo * 25), int(min(hi * 25, len(m)))
                return (i0 + int(np.argmax(m[i0:i1]))) / 25
            sw = np.abs(np.diff(TH.astype(int))) + np.abs(np.diff(TG.astype(int)))
            clips = [(best(TG & ~TH, 60, T * 0.5), 20.0), (best(TH & ~TG, 60, T * 0.5), 20.0), (best(sw > 0, T * 0.3, T * 0.9), 20.0)]
    parts = []
    for i, (ss, d) in enumerate(clips):
        mix = build(ss - 2.0, d + 4.0, tmp)[int(2 * SR):int((2 + d) * SR)]
        p = os.path.join(tmp, f"m{i}.wav"); wr(p, mix)
        q = os.path.join(tmp, f"p{i}.wav"); run(["ffmpeg", "-y", "-i", p, "-af", EQ, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", q])
        parts.append(q); print(f"  doan {i+1}: {ss/60:.0f}:{ss%60:04.1f} ({d:.0f}s)")
    sil = os.path.join(tmp, "sil.wav"); run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1", "-c:a", "pcm_s16le", sil])
    lst = os.path.join(tmp, "l.txt"); open(lst, "w", encoding="utf-8").write("".join(f"file '{p}'\nfile '{sil}'\n" for p in parts))
    allw = os.path.join(tmp, "all.wav"); run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:a", "pcm_s16le", allw])
    name = os.path.join(out, f"preview_{A.mode}_{A.eq}.mp3")
    run(["ffmpeg", "-y", "-i", allw, "-c:a", "libmp3lame", "-b:a", "256k", name])
    print(f"[DONE] Nghe {name}  (cung lenh voi --mode/--eq khac de so A/B, cung 3 doan)")
    sys.exit(0)
t = time.time(); tmp = os.path.join(HERE, "voice_tmp"); os.makedirs(tmp, exist_ok=True)
total = total_dur()
# muc on nen 2 mic (doan mau 1-6 phut) -> chon -a
gs = os.path.join(tmp, "gs.wav"); extract(G_SRC, 60, 300, gs, pan=(A.mode == "dual"))
att_g = A.att; att_h = A.att
if A.mode == "dual":
    hs, hv = host_track(60, 300, tmp); ng, nh = noise_floor(rd(gs)), noise_floor(hs[hv])
    att_h = int(min(28, A.att + max(0.0, nh - ng)))
else:
    ng, nh = noise_floor(rd(gs)), float("nan")
print(f"on nen: mic Khach {ng:.1f} dB, mic Host {nh:.1f} dB -> DeepFilter -a {att_g} / -a {att_h}")
BL, OV = 600.0, 2.0
starts = list(np.arange(0.0, total, BL)); blocks = []
fr = lambda x: 20 * np.log10(np.sqrt((x[:len(x) // 1920 * 1920].reshape(-1, 1920) ** 2).mean(1)) + 1e-3)
LG, LH = [], []
for bi, s0 in enumerate(starts):                      # luot 1: khu on tung khuc, luu ra dia
    a = max(0.0, s0 - OV); b = min(total, s0 + BL + OV)
    gp = os.path.join(tmp, "g.wav"); extract(G_SRC, a, b - a, gp, pan=(A.mode == "dual")); g = rd(gp)
    if A.mode == "dual":
        h, have = host_track(a, b - a, tmp); n = min(len(g), len(h)); g, h, have = g[:n], h[:n], have[:n]
    else:
        n = len(g); h = np.zeros(n, np.float32); have = np.zeros(n, bool)
    gd = df(g, att_g, tmp, "g"); hd = df(h, att_h, tmp, "h") if have.any() else h
    wh = weights(a, n, have) if A.mode == "dual" else np.zeros(n, np.float32)
    m = wh[:n // 1920 * 1920].reshape(-1, 1920).mean(1)
    if (m < 0.1).any(): LG.append(fr(gd)[m < 0.1])
    if (m > 0.9).any(): LH.append(fr(hd)[m > 0.9])
    np.save(os.path.join(tmp, f"b{bi}_g.npy"), gd.astype(np.float32)); np.save(os.path.join(tmp, f"b{bi}_h.npy"), hd.astype(np.float32))
    np.save(os.path.join(tmp, f"b{bi}_w.npy"), wh.astype(np.float32)); blocks.append((a, b))
    print(f"  [OK] khuc {bi+1}/{len(starts)} ({s0/60:.0f}-{min(total, s0+BL)/60:.0f} phut)")
lg = np.percentile(np.concatenate(LG), 70) if LG else 0.0; lh = np.percentile(np.concatenate(LH), 70) if LH else lg
gain_h = 10 ** ((lg - lh) / 20)
print(f"giong Khach {lg:.1f} dB, giong Host {lh:.1f} dB -> bu mic Host {20*np.log10(gain_h):+.1f} dB")
mp = os.path.join(tmp, "mix_mono.wav")             # luot 2: tron + noi khuc (crossfade 2s giua)
NT = int(round(total * SR)); written = 0; prev = None
with wave.open(mp, "wb") as wo:
    wo.setnchannels(1); wo.setsampwidth(2); wo.setframerate(SR)
    for bi, (a, b) in enumerate(blocks):
        gd = np.load(os.path.join(tmp, f"b{bi}_g.npy")); hd = np.load(os.path.join(tmp, f"b{bi}_h.npy")); wh = np.load(os.path.join(tmp, f"b{bi}_w.npy"))
        x = gd * (1 - wh) + hd * gain_h * wh; off = int(round(a * SR))
        if prev is not None:
            s0 = starts[bi]; c0, c1 = int(round((s0 - OV / 2) * SR)), int(round((s0 + OV / 2) * SR))
            px, po = prev
            wo.writeframes(np.clip(px[written - po:c0 - po], -32768, 32767).astype(np.int16).tobytes())
            r = np.linspace(0, 1, c1 - c0, dtype=np.float32)
            wo.writeframes(np.clip(px[c0 - po:c1 - po] * (1 - r) + x[c0 - off:c1 - off] * r, -32768, 32767).astype(np.int16).tobytes())
            written = c1
        prev = (x, off)
    px, po = prev; end = min(NT, po + len(px))
    wo.writeframes(np.clip(px[written - po:end - po], -32768, 32767).astype(np.int16).tobytes())
final = os.path.join(HERE, "full_master_smooth_ai_48k.wav")
bak = final + ".bak"
if os.path.exists(final) and not os.path.exists(bak): shutil.move(final, bak)
run(["ffmpeg", "-y", "-i", mp, "-af", EQ, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", final])
with wave.open(final) as w: d = w.getnframes() / SR
for f in os.listdir(tmp):
    if f.endswith(".npy"): os.remove(os.path.join(tmp, f))
print(f"[DONE] {final}: {d:.2f}s (goc {total:.2f}s, lech {d-total:+.3f}s) trong {(time.time()-t)/60:.1f} phut")

# kiem tra lech tieng so voi master_16k o 6 moc
m16 = os.path.join(HERE, "master_16k.wav")
if os.path.exists(m16) and GCAM == MASTER:
    xm = rd(m16)
    for tt in np.linspace(total * 0.08, total * 0.9, 6):
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{tt:.1f}", "-t", "20", "-i", final, "-ac", "1", "-ar", "16000",
                              "-f", "s16le", "-"], capture_output=True).stdout
        xs = np.frombuffer(pcm, np.int16).astype(np.float32); m = xm[int((tt - 3) * 16000):int((tt + 23) * 16000)]
        xs -= xs.mean(); m = m - m.mean(); nn = 1 << int(np.ceil(np.log2(len(m) + len(xs))))
        cc = np.fft.irfft(np.fft.rfft(m, nn) * np.conj(np.fft.rfft(xs, nn)), nn)[:len(m) - len(xs) + 1]
        print(f"  moc {tt/60:5.1f} phut: lech {(int(np.argmax(cc)) - 3 * 16000) / 16:+.0f} ms so voi tieng goc (phai ~0)")
