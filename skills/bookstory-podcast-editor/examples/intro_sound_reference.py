# BookStory Intro reference — APPROVED on Tập 2 (Diễm Hằng), Dec 2026.
# Pipeline step 3: voice stitch + cinematic underscore + the ONLY 3 approved text SFX -> intro_tap{N}_master.wav
# Per episode: change EP_DIR/INTRO_DIR, CUTS (source in/out times, 0.04s frame-aligned),
# on-screen text + their reveal times, and the matching SFX event lists in intro_sound_reference.py.

import os
import subprocess
import wave
import numpy as np

INTRO_DIR = os.environ.get("INTRO_DIR", r"D:\Alpha Books\Footage\Books Story\Tập 2\_render_tmp\intro")
SR = 48000
FPS = 25

# Exact 25fps-aligned cuts matching prep_intro_audio.py
CUTS = [
    ("c1_story",   74.08,   76.64),   # 0.00 - 2.56 (2.56s, 64f)
    ("c2_vanganh", 1132.28, 1135.96), # 2.56 - 6.24 (3.68s, 92f)
    ("c3_exp",     1289.80, 1294.92), # 6.24 - 11.36 (5.12s, 128f)
    ("c4_char",    2073.04, 2077.40), # 11.36 - 15.72 (4.36s, 109f)
    ("c5_climax",  2081.32, 2083.52), # 15.72 - 17.92 (2.20s, 55f)
]
LOGO_START = 17.92
TOTAL_DUR = 21.20
N = int(round(TOTAL_DUR * SR))  # 1,017,600 samples

# 1. Stitch exact smooth voice track
voice = np.zeros((N, 2), dtype=np.float32)
cursor = 0
for nm, s, e in CUTS:
    with wave.open(os.path.join(INTRO_DIR, f"{nm}_warm.wav"), "rb") as w:
        seg = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0
    seg = seg.copy()
    fl = min(int(0.020 * SR), len(seg) // 4)
    ramp = np.linspace(0, 1, fl, dtype=np.float32)[:, None]
    seg[:fl] *= ramp
    seg[-fl:] *= ramp[::-1]
    end = min(N, cursor + len(seg))
    voice[cursor:end] = seg[:end - cursor]
    cursor = end


def fft_lowpass(sig, cutoff_hz):
    freqs = np.fft.rfftfreq(len(sig), 1.0 / SR)
    H = 1.0 / np.sqrt(1.0 + (freqs / cutoff_hz) ** 4)
    if sig.ndim == 2:
        out = np.zeros_like(sig)
        for ch in range(2):
            out[:, ch] = np.fft.irfft(np.fft.rfft(sig[:, ch]) * H, n=len(sig))
        return out
    return np.fft.irfft(np.fft.rfft(sig) * H, n=len(sig))


def fft_bandpass(sig, lo_hz, hi_hz):
    freqs = np.fft.rfftfreq(len(sig), 1.0 / SR)
    H = (1.0 / np.sqrt(1.0 + (lo_hz / (freqs + 1e-6)) ** 4)) * (1.0 / np.sqrt(1.0 + (freqs / hi_hz) ** 4))
    return np.fft.irfft(np.fft.rfft(sig) * H, n=len(sig))


def add_reverb(stereo, rt60=1.4, mix=0.35):
    rng = np.random.default_rng(42)
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float32) / SR
    decay = np.exp(-6.9 * t_ir / rt60)
    out = stereo.copy()
    nfft = 1 << int(np.ceil(np.log2(len(stereo) + ir_len)))
    for ch in range(2):
        ir = rng.standard_normal(ir_len).astype(np.float32) * decay
        ir = fft_lowpass(ir, 2800.0)
        ir /= (np.sqrt(np.sum(ir ** 2)) + 1e-9)
        wet = np.fft.irfft(np.fft.rfft(stereo[:, ch], n=nfft) * np.fft.rfft(ir, n=nfft), n=nfft)[:len(stereo)]
        out[:, ch] = stereo[:, ch] * (1.0 - mix) + wet * mix
    return out


# 2. Modern Intellectual Documentary / Cinematic Underscore (120 BPM, Dm -> Bb -> C -> A7sus4 -> Dm)
chords = [
    (0.00,  4.00, [73.42, 110.00, 174.61, 293.66]),
    (4.00,  8.50, [58.27,  87.31, 146.83, 220.00]),
    (8.50, 13.00, [65.41,  98.00, 164.81, 261.63]),
    (13.00, 17.92, [55.00,  82.41, 146.83, 220.00]),
    (17.92, 21.20, [73.42, 110.00, 146.83, 220.00]),
]

pad = np.zeros((N, 2), dtype=np.float32)
for cs, ce, freqs in chords:
    i0, i1 = int(cs * SR), min(N, int(ce * SR))
    tc = np.arange(i1 - i0, dtype=np.float32) / SR
    env = np.ones_like(tc)
    fi = min(int(0.45 * SR), len(tc) // 3)
    fo = min(int(0.55 * SR), len(tc) // 3)
    env[:fi] = np.linspace(0, 1, fi) ** 1.4
    env[-fo:] = np.linspace(1, 0, fo) ** 1.4
    for f0 in freqs:
        sL = np.sin(2 * np.pi * f0 * tc) + 0.35 * np.sin(2 * np.pi * (f0 * 2.002) * tc) + 0.12 * np.sin(2 * np.pi * (f0 * 3.001) * tc)
        sR = np.sin(2 * np.pi * (f0 * 0.9985) * tc + 0.4) + 0.35 * np.sin(2 * np.pi * (f0 * 1.998) * tc) + 0.12 * np.sin(2 * np.pi * (f0 * 2.999) * tc)
        pad[i0:i1, 0] += sL * env * 0.11
        pad[i0:i1, 1] += sR * env * 0.11

pad = fft_lowpass(pad, 780.0)

pulse = np.zeros((N, 2), dtype=np.float32)
arp_notes = [293.66, 440.0, 349.23, 440.0, 293.66, 392.0, 349.23, 329.63]
beat_idx = 0
bt = 0.25
while bt < LOGO_START - 0.15:
    f_note = arp_notes[beat_idx % len(arp_notes)]
    i0 = int(bt * SR)
    d_len = min(int(0.28 * SR), N - i0)
    tn = np.arange(d_len, dtype=np.float32) / SR
    env = (1.0 - np.exp(-tn / 0.008)) * np.exp(-tn / 0.095)
    gain = (0.045 + 0.035 * (bt / LOGO_START)) * (1.0 if beat_idx % 2 == 0 else 0.65)
    tone = (np.sin(2 * np.pi * f_note * tn) + 0.22 * np.sin(2 * np.pi * 2 * f_note * tn) * np.exp(-tn / 0.04)) * env * gain
    pan = 0.42 if (beat_idx % 2 == 0) else 0.58
    pulse[i0:i0 + d_len, 0] += tone * (1.0 - pan) * 1.4
    pulse[i0:i0 + d_len, 1] += tone * pan * 1.4
    if beat_idx % 4 == 0:
        kl = min(int(0.24 * SR), N - i0)
        tk = np.arange(kl, dtype=np.float32) / SR
        f_sub = 78.0 * np.exp(-tk / 0.045) + 46.0
        kick = np.sin(2 * np.pi * np.cumsum(f_sub) / SR) * np.exp(-tk / 0.085) * (0.14 + 0.08 * (bt / LOGO_START))
        pulse[i0:i0 + kl, 0] += kick
        pulse[i0:i0 + kl, 1] += kick
    bt += 0.25
    beat_idx += 1

pulse = fft_lowpass(pulse, 1600.0)
music = add_reverb(pad + pulse, rt60=1.5, mix=0.35)

# 3. Text-animation SFX (3 types only, frame-locked to render_intro_video.py)
#    - Mechanical keyboard  -> every typewriter character
#    - Mouse click          -> every big / crimson text reveal
#    - Swoosh               -> the final crimson underline only
sfx_dry = np.zeros((N, 2), dtype=np.float32)
sfx_wet = np.zeros((N, 2), dtype=np.float32)
rng = np.random.default_rng(123)

# Master level for all text SFX (1.0 = subtle, 1.5 = clear, 2.0 = bold)
TEXT_SFX_GAIN = 1.5


def _put(buf, sig, t0, pan=0.5):
    i0 = int(round(t0 * SR))
    if i0 >= N:
        return
    L = min(len(sig), N - i0)
    s = sig[:L] * TEXT_SFX_GAIN
    buf[i0:i0 + L, 0] += s * (1.0 - pan) * 2.0
    buf[i0:i0 + L, 1] += s * pan * 2.0


def _decay_noise(L, lo, hi, tau):
    tt = np.arange(L, dtype=np.float32) / SR
    n = fft_bandpass(rng.standard_normal(L).astype(np.float32), lo, hi)
    n /= (np.max(np.abs(n)) + 1e-6)
    return n * np.exp(-tt / tau)


def _ring(L, f, tau, phase=0.0):
    tt = np.arange(L, dtype=np.float32) / SR
    return np.sin(2 * np.pi * f * tt + phase) * np.exp(-tt / tau)


def mech_key(t, gain=0.10, pan=0.5, space=False):
    """Clicky mechanical switch: sharp click-jacket tick + plastic 'thock' bottom-out + spring ring."""
    L = int(0.09 * SR)
    v = rng.uniform(0.80, 1.15)
    p = rng.uniform(0.93, 1.07)
    sig = np.zeros(L, dtype=np.float32)
    # click jacket (actuation)
    sig += _decay_noise(L, 2800 * p, 9000, 0.0022) * 0.85
    sig += _ring(L, 4100 * p, 0.003) * 0.25
    # bottom-out thock ~12 ms later
    off = int(rng.uniform(0.010, 0.014) * SR)
    th = _decay_noise(L - off, 250, 1600, 0.009) * 0.75 + _ring(L - off, (300 if not space else 210) * p, 0.012) * 0.55
    sig[off:] += th
    # faint spring/plate ping
    sig[off:] += _ring(L - off, 2300 * p, 0.018) * 0.05
    if space:
        sig *= 1.15
    _put(sfx_dry, sig * gain * v, t, pan)


def mouse_click(t, gain=0.16, pan=0.5):
    """Crisp mouse button: press click + softer release click ~70 ms later."""
    L = int(0.03 * SR)
    def one(level, f):
        return (_decay_noise(L, 1800, 7500, 0.0016) * 0.7 + _ring(L, f, 0.0028) * 0.45) * level
    _put(sfx_dry, one(1.0, 3200) * gain, t, pan)
    _put(sfx_dry, one(0.45, 3600) * gain, t + 0.072, pan)


def swoosh(t_start, dur=0.42, gain=0.15, left_to_right=True):
    """Airy swoosh that follows the underline drawing out from the centre."""
    L = int(dur * SR)
    tw = np.linspace(0, 1, L, dtype=np.float32)
    # pitch-swept band via short-time stacking of two bands crossfaded over time
    lo = fft_bandpass(rng.standard_normal(L).astype(np.float32), 500, 2200)
    hi = fft_bandpass(rng.standard_normal(L).astype(np.float32), 2200, 9000)
    lo /= np.max(np.abs(lo)) + 1e-6
    hi /= np.max(np.abs(hi)) + 1e-6
    sweep = lo * (1.0 - tw) + hi * tw
    env = (tw ** 0.5) * np.exp(-tw * 3.6)
    env /= env.max() + 1e-6
    sig = sweep * env * gain * TEXT_SFX_GAIN
    i0 = int(round(t_start * SR))
    L = min(L, N - i0)
    pan = np.linspace(0.30, 0.70, L, dtype=np.float32) if left_to_right else np.linspace(0.70, 0.30, L, dtype=np.float32)
    sfx_wet[i0:i0 + L, 0] += sig[:L] * (1.0 - pan) * 2.0
    sfx_wet[i0:i0 + L, 1] += sig[:L] * pan * 2.0


# --- Typewriter lines: one keystroke per frame where new characters appear ---
TYPEWRITERS = [
    (0.04, 1.14, "Ai cũng mang cho mình", 0.38),
    (6.24, 0.94, "Em muốn trải nghiệm", 0.36),
    (7.28, 1.07, "để tìm ra cho mình...", 0.36),
    (14.80, 0.72, "truyện khá là hay", 0.66),
    (15.76, 1.08, "Biết đâu đấy, anh sẽ tìm thấy...", 0.50),
]
for t_s, d, txt, pan in TYPEWRITERS:
    prev_n = 0
    f0 = int(np.ceil(t_s * FPS - 1e-6))
    for f in range(f0, f0 + int(d * FPS) + 3):
        tf = f / FPS
        prog = (tf - t_s) / d
        if prog <= 0:
            continue
        n_ch = max(1, min(len(txt), int(round(min(1.0, prog) * len(txt)))))
        if n_ch > prev_n:
            new_chars = txt[prev_n:n_ch]
            mech_key(tf + rng.uniform(0.0, 0.008), gain=0.10, pan=pan, space=(new_chars.strip() == ""))
            prev_n = n_ch
        if n_ch >= len(txt):
            break

# --- Mouse click on every big / crimson text reveal ---
CLICKS = [
    (1.32, 0.40),          # CÂU CHUYỆN
    (5.48, 0.66),          # NHẬT KÝ VÀNG ANH
    (8.92, 0.38),          # GIỎI NHẤT
    (9.44, 0.64),          # TỐT NHẤT
    (10.60, 0.64),         # HẠNH PHÚC NHẤT
    (14.16, 0.66),         # MỘT NHÂN VẬT
    (16.92, 0.50),         # CHÍNH MÌNH TRONG ĐẤY!
    (LOGO_START + 0.30, 0.50),  # TẬP 2 (title card)
]
for tc_, pn in CLICKS:
    mouse_click(tc_, gain=0.16, pan=pn)

# --- Swoosh for the only crimson underline (final climax line) ---
swoosh(16.96, dur=0.42, gain=0.15)

sfx = sfx_dry + add_reverb(sfx_wet, rt60=0.9, mix=0.22)
b0 = int(LOGO_START * SR)

# 4. Sidechain-duck music under voice
v_env = np.sqrt(np.mean(voice ** 2, axis=1))
k_sz = int(0.15 * SR)
v_smooth = np.convolve(v_env, np.ones(k_sz, dtype=np.float32) / k_sz, mode="same")
duck = np.where(v_smooth > 0.015, 0.52, 0.92).astype(np.float32)
k_s2 = int(0.12 * SR)
duck = np.convolve(duck, np.ones(k_s2, dtype=np.float32) / k_s2, mode="same")

fo_n = int(0.85 * SR)
master_env = np.ones(N, dtype=np.float32)
master_env[-fo_n:] = np.linspace(1.0, 0.0, fo_n) ** 1.5
music_gain = 0.55 * duck
music_gain[b0:] = 0.85

mix = (voice * 1.05 + music * music_gain[:, None] + sfx * 0.85) * master_env[:, None]
peak = np.max(np.abs(mix))
if peak > 0.85:
    mix = np.tanh(mix / peak * 1.15) * 0.84
mix_int16 = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)

mix_wav = os.path.join(INTRO_DIR, "intro_tap2_raw_mix.wav")
with wave.open(mix_wav, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(mix_int16.tobytes())

final_wav = os.path.join(INTRO_DIR, "intro_tap2_master.wav")
final_mp3 = os.path.join(INTRO_DIR, "intro_tap2_master.mp3")
subprocess.run([
    "ffmpeg", "-y", "-v", "error", "-i", mix_wav,
    "-af", "loudnorm=I=-16:TP=-1.5:LRA=10",
    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", final_wav
], check=True)
subprocess.run([
    "ffmpeg", "-y", "-v", "error", "-i", final_wav, "-b:a", "160k", final_mp3
], check=True)
print(f"[DONE] Composed Tập 2 intro audio ({TOTAL_DUR:.2f}s) -> {final_mp3}")
