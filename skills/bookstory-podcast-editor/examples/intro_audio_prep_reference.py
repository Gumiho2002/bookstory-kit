# BookStory Intro reference — APPROVED on Tập 2 (Diễm Hằng), Dec 2026.
# Pipeline step 1: cut each quote from the master-audio camera, DeepFilterNet3 -D -a 16 (no --pf), warm EQ -> <name>_warm.wav
# Per episode: change EP_DIR/INTRO_DIR, CUTS (source in/out times, 0.04s frame-aligned),
# on-screen text + their reveal times, and the matching SFX event lists in intro_sound_reference.py.

import os
import subprocess
import wave
import numpy as np

EP_DIR = r"D:\Alpha Books\Footage\Books Story\Tập 2"
SRC_MP4 = os.path.join(EP_DIR, "C0002.MP4")
INTRO_DIR = os.path.join(EP_DIR, "_render_tmp", "intro")
os.makedirs(INTRO_DIR, exist_ok=True)

DF_EXE = r"C:\Users\Alpha\.gemini\antigravity\scratch\tools\deep-filter.exe"
SR = 48000
FPS = 25

AF_SMOOTH_WARM = (
    "equalizer=f=170:t=q:w=1.0:g=1.6,"
    "equalizer=f=1800:t=q:w=1.1:g=1.4,"
    "equalizer=f=3600:t=q:w=1.3:g=-2.6,"
    "equalizer=f=6200:t=q:w=1.5:g=-3.0,"
    "lowpass=f=11500:poles=1,"
    "acompressor=threshold=-22dB:ratio=2.0:attack=15:release=120:makeup=1.4,"
    "loudnorm=I=-16:TP=-2.0:LRA=11"
)

# Refined exact 25fps-aligned Intro cuts (name, t_start, t_end)
CUTS = [
    ("c1_story",   74.08,   76.64),   # 2.56s (64f):  "Ai cũng sẽ mang cho mình những cái câu chuyện rất là hay"
    ("c2_vanganh", 1132.28, 1135.96), # 3.68s (92f):  "Cái bộ phim mà lần đầu tiên em đóng, đó là bộ phim Nhật ký Vàng Anh"
    ("c3_exp",     1289.80, 1294.92), # 5.12s (128f): "Em muốn trải nghiệm để tìm ra cho mình cái gì mình giỏi nhất, mình tốt nhất và cảm thấy mình hạnh phúc nhất"
    ("c4_char",    2073.04, 2077.40), # 4.36s (109f): "Em nghĩ rằng mỗi một người khi em gặp trong cuộc sống này sẽ là một cái nhân vật truyện khá là hay"
    ("c5_climax",  2081.32, 2083.52), # 2.20s (55f):  "Biết đâu đấy, anh sẽ tìm thấy chính mình trong đấy!"
]

PAD = 2.0


def main():
    stitched = []
    for name, t0, t1 in CUTS:
        n_frames = int(round((t1 - t0) * FPS))
        exact_dur = n_frames / FPS
        pad_s = max(0.0, t0 - PAD)
        pad_d = (t0 + exact_dur + PAD) - pad_s
        raw_wav = os.path.join(INTRO_DIR, f"{name}_raw.wav")
        df_dir = os.path.join(INTRO_DIR, "df_tmp")
        os.makedirs(df_dir, exist_ok=True)
        warm_padded_wav = os.path.join(INTRO_DIR, f"{name}_warm_padded.wav")
        warm_wav = os.path.join(INTRO_DIR, f"{name}_warm.wav")

        # 1) Extract 48kHz mono padded clip
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{pad_s:.3f}", "-t", f"{pad_d:.3f}", "-i", SRC_MP4, "-vn",
            "-af", "pan=mono|c0=c0,volume=-3.5dB,highpass=f=75:poles=2",
            "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", raw_wav
        ], check=True)

        # 2) DeepFilterNet3 smooth (-D -a 16, NO --pf)
        subprocess.run([DF_EXE, "-D", "-a", "16", "-o", df_dir, raw_wav],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        df_out = os.path.join(df_dir, os.path.basename(raw_wav))

        # 3) Apply warmth/clarity/de-harsh EQ & loudnorm on full padded clip (prevents loudnorm trim drift!)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", df_out,
            "-af", AF_SMOOTH_WARM,
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", warm_padded_wav
        ], check=True)

        # 4) Sample-exact slice (1920 samples per 25fps frame)
        with wave.open(warm_padded_wav, "rb") as w:
            full = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0
        i0 = int(round((t0 - pad_s) * SR))
        n_samp = n_frames * (SR // FPS)
        seg = full[i0:i0 + n_samp].copy()
        assert len(seg) == n_samp, f"{name} len {len(seg)} != {n_samp}"

        with wave.open(warm_wav, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(np.clip(seg * 32767.0, -32768, 32767).astype(np.int16).tobytes())

        # Smooth 18ms fade in/out for preview
        fl = min(int(0.018 * SR), len(seg) // 4)
        ramp = np.linspace(0, 1, fl, dtype=np.float32)[:, None]
        seg[:fl] *= ramp
        seg[-fl:] *= ramp[::-1]
        stitched.append(seg)
        print(f"  [OK] {name}: {exact_dur:.2f}s ({n_frames} frames, {n_samp} samples)")

    full_voice = np.concatenate(stitched, axis=0)
    chk_wav = os.path.join(INTRO_DIR, "voice_cuts_check.wav")
    chk_mp3 = os.path.join(INTRO_DIR, "voice_cuts_check.mp3")
    with wave.open(chk_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(full_voice * 32767.0, -32768, 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", chk_wav, "-b:a", "160k", chk_mp3], check=True)
    print(f"[DONE] Stitched voice preview ({len(full_voice)/SR:.2f}s) -> {chk_mp3}")


if __name__ == "__main__":
    main()
