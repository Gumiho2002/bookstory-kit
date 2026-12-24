"""Intro (JSON-driven) - per-quote smooth voice (DeepFilterNet3 -a 16, no --pf) + warm EQ -> c*_warm.wav
Cut list comes from intro_cuts.json (built by scripts/intro_find_cuts.py)."""
import os
import json
import subprocess
import wave
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_CFG = json.load(open(os.path.join(_HERE, "..", "episode_config.json"), encoding="utf-8"))
EP_DIR = _CFG["episode_dir"]
SRC_MP4 = os.path.join(EP_DIR, _CFG["guest"]["camera_file"])
INTRO_DIR = _HERE
os.makedirs(INTRO_DIR, exist_ok=True)

def _find_tool(filename):
    cands = [
        os.environ.get("BOOKSTORY_TOOLS_DIR", ""),
        os.path.join(os.path.dirname(EP_DIR), "BookStory_Assets", "tools"),
        os.path.join(os.path.expanduser("~"), ".bookstory", "tools"),
        os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "scratch", "tools"),
    ]
    for d in cands:
        if d:
            p = os.path.join(d, filename)
            if os.path.exists(p):
                return p
    return os.path.join(os.environ.get("BOOKSTORY_TOOLS_DIR") or os.path.join(os.path.expanduser("~"), ".bookstory", "tools"), filename)

DF_EXE = _find_tool("deep-filter.exe")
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

CFG = json.load(open(os.path.join(INTRO_DIR, "intro_cuts.json"), encoding="utf-8"))
CUTS = [(c["name"], c["t0"], c["t1"], c["ch"]) for c in CFG["cuts"]]
PAD = 2.0


def main():
    stitched = []
    for name, t0, t1, ch in CUTS:
        n_frames = int(round((t1 - t0) * FPS))
        exact_dur = n_frames / FPS
        pad_s = max(0.0, t0 - PAD)
        pad_d = (t0 + exact_dur + PAD) - pad_s
        raw_wav = os.path.join(INTRO_DIR, f"{name}_raw.wav")
        df_dir = os.path.join(INTRO_DIR, "df_tmp")
        os.makedirs(df_dir, exist_ok=True)
        warm_padded_wav = os.path.join(INTRO_DIR, f"{name}_warm_padded.wav")
        warm_wav = os.path.join(INTRO_DIR, f"{name}_warm.wav")

        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{pad_s:.3f}", "-t", f"{pad_d:.3f}", "-i", SRC_MP4, "-vn",
            "-af", f"pan=mono|c0=c{ch},volume=-3.5dB,highpass=f=75:poles=2",
            "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", raw_wav
        ], check=True)

        subprocess.run([DF_EXE, "-D", "-a", "16", "-o", df_dir, raw_wav],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        df_out = os.path.join(df_dir, os.path.basename(raw_wav))

        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", df_out,
            "-af", AF_SMOOTH_WARM,
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", warm_padded_wav
        ], check=True)

        with wave.open(warm_padded_wav, "rb") as w:
            full = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0
        i0 = int(round((t0 - pad_s) * SR))
        n_samp = n_frames * (SR // FPS)
        seg = full[i0:i0 + n_samp].copy()
        if len(seg) < n_samp:
            seg = np.concatenate([seg, np.zeros((n_samp - len(seg), 2), np.float32)])

        with wave.open(warm_wav, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(np.clip(seg * 32767.0, -32768, 32767).astype(np.int16).tobytes())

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
