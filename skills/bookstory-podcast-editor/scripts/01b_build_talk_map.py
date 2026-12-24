"""
01b_build_talk_map.py  (hoc tu Tap 2)
Xac dinh TUNG KHUNG (25 fps, moc master) ai dang noi, dua tren mic cua tung may:
  - may Khach thu giong Khach to nhat, may Host thu giong Host to nhat (Tap 2: may Host nghe Host -14 dB, Khach -22 dB)
  - D = muc may Khach - muc may Host  (dB). Host noi -> D quanh 1 dinh hep (~0 dB); Khach noi -> D +3..+15 (trai rong).
    Nguong tu dong = dinh + 2.3 x do rong nua trai cua dinh.
Chay SAU 01_sync_and_transcribe.py (dung lai cac file *_16k.wav va sync_report.json).

Ket qua: _render_tmp\\talk_map.npz  (host, guest: bool[frames]; D; voiced; valley)  + talk_map_report.txt
Dung cho: 02 (tron 2 mic), 07 (dung EDL theo nguoi noi), kiem tra "giong ma".

  python 01b_build_talk_map.py --config <episode_dir>\\_render_tmp\\episode_config.json
"""
import os, json, wave, argparse
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True); a = ap.parse_args()
cfg = json.load(open(a.config, encoding="utf-8"))
tmp = os.path.join(cfg["episode_dir"], "_render_tmp")
sync = json.load(open(os.path.join(tmp, "sync_report.json"), encoding="utf-8"))
master = cfg["master_audio_camera"]; gcam = cfg["guest"].get("camera_file", master)
FPS, HOP = 25, 640

def lv(p):
    with wave.open(p) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    n = len(x) // HOP
    return 20 * np.log10(np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(1)) + 1e-9)

def wav_of(cam):
    return os.path.join(tmp, "master_16k.wav" if cam == master else f"{os.path.splitext(cam)[0]}_16k.wav")

N = len(lv(wav_of(master)))
def place(cam):
    r = lv(wav_of(cam)); lag = 0.0 if cam == master else sync["cameras"][cam]["lag_sec"]
    o = np.full(N, np.nan); f = np.arange(len(r)) + int(round(lag * FPS)); ok = (f >= 0) & (f < N); o[f[ok]] = r[ok]; return o

G = place(gcam)
H = np.full(N, np.nan)
for cam in [master] + list(sync["cameras"].keys()):
    if cam == gcam: continue
    x = place(cam); H = np.where(np.isnan(H), x, H)
D = G - H
voiced = G > (np.nanpercentile(G, 50) - 7.0)
ok = voiced & ~np.isnan(D)
h, e = np.histogram(D[ok], bins=96, range=(-6, 18))
c = (e[:-1] + e[1:]) / 2
hs = np.convolve(h, np.ones(3) / 3, "same")
pk = int(np.argmax(np.where((c > -4) & (c < 4), hs, 0)))           # dinh "Host noi" (D ~ 0)
if hs.max() > 2.5 * hs[pk]:                                          # Tap 1: dinh Host lech (~ +6 dB) -> lay dinh cao nhat
    pk = int(np.argmax(hs))
li = pk
while li > 0 and hs[li] > hs[pk] / 2: li -= 1
mu = float(c[pk]); sigma = max(0.5, (mu - float(c[li])) / 1.177)     # do rong lay tu nua trai (khong lan khach)
valley = mu + 2.3 * sigma
k = 9; p = np.pad(np.nan_to_num(D, nan=valley + 5), (k // 2, k // 2), mode="edge")
Ds = np.median(np.lib.stride_tricks.sliding_window_view(p, k), axis=1)
host = voiced & (Ds < mu + 1.3 * sigma) & ~np.isnan(H)
if host.sum() < 0.15 * voiced.sum():
    print(f"[CANH BAO] Host chi noi {host.sum() / FPS / 60:.1f} phut - kiem tra lai dinh Host (talk_map_report)")
guest = voiced & (Ds > mu + 2.8 * sigma)
np.savez_compressed(os.path.join(tmp, "talk_map.npz"), host=host, guest=guest, D=Ds.astype(np.float32),
                    voiced=voiced, valley=valley, fps=FPS)
rep = (f"dinh Host {mu:.1f} dB, do rong {sigma:.1f} dB -> nguong {valley:.1f} dB\n"
       f"Host noi   : {host.sum() / FPS / 60:.1f} phut\nKhach noi  : {guest.sum() / FPS / 60:.1f} phut\n"
       f"khong ro/ca hai: {(voiced & ~host & ~guest).sum() / FPS / 60:.1f} phut\n"
       f"khong co may Host: {np.isnan(H).sum() / FPS / 60:.1f} phut\n")
open(os.path.join(tmp, "talk_map_report.txt"), "w", encoding="utf-8").write(rep)
print(rep + f"[DONE] {os.path.join(tmp, 'talk_map.npz')}")
