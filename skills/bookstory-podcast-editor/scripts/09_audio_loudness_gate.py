"""
09_audio_loudness_gate.py - cong kiem tra am luong cuoi cung (Stage 8). Tap 1 xuat ra chi -18.7 LUFS du dich la -15.5 (dich hien tai: -16).

  python 09_audio_loudness_gate.py --full <ban Full>            -> chi DO (LUFS, true peak, LRA, on nen)
  python 09_audio_loudness_gate.py --full <ban Full> --fix      -> neu lech > 0.7 LU: chinh tieng bang loudnorm
                                                                   2 luot (linear, khong lam bom/xep tieng),
                                                                   video COPY nguyen, ghi <ten>_lufs.mp4
Muc tieu mac dinh: -16 LUFS (12/2026) / -2.0 dBTP (presets_and_specs.md).
"""
import os, re, sys, json, argparse, subprocess

ap = argparse.ArgumentParser()
ap.add_argument("--full", required=True)
ap.add_argument("--fix", action="store_true")
ap.add_argument("--target", type=float, default=-16.0)
ap.add_argument("--tp", type=float, default=-2.0)
A = ap.parse_args()


def measure(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-vn", "-af",
                        f"loudnorm=I={A.target}:TP={A.tp}:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    j = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    return j


m = measure(A.full)
I, TP, LRA, TH = float(m["input_i"]), float(m["input_tp"]), float(m["input_lra"]), float(m["input_thresh"])
print(f"Am luong: {I:.1f} LUFS (dich {A.target}) | true peak {TP:.1f} dBTP (toi da {A.tp}) | LRA {LRA:.1f} LU")
ok = abs(I - A.target) <= 0.7 and TP <= A.tp + 0.3
print("[DAT]" if ok else "[CHUA DAT]")
if ok or not A.fix:
    sys.exit(0)

out = os.path.splitext(A.full)[0] + "_lufs.mp4"
af = (f"loudnorm=I={A.target}:TP={A.tp}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
      f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
      f"aresample=48000")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", A.full, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                "-af", af, "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", out], check=True)
m2 = measure(out)
print(f"Sau khi chinh: {float(m2['input_i']):.1f} LUFS | true peak {float(m2['input_tp']):.1f} dBTP -> {out}")
