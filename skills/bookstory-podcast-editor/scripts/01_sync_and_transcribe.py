"""
01_sync_and_transcribe.py
Probes multi-camera podcast files, computes exact audio cross-correlation sync lags
(including multi-part battery-swap files), builds a 25fps speaker energy map,
and generates Vietnamese Transcript (.txt) + Subtitles (.srt) via FFmpeg GPU Whisper.

Usage:
  python 01_sync_and_transcribe.py --config episode_config.json
"""
import os, re, json, argparse, subprocess, wave
import numpy as np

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

WHISPER_MODEL = _find_tool("ggml-large-v3-turbo-q5_0.bin")

def probe_video(path):
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,color_transfer,channels,sample_rate:format=duration,size",
        "-of", "json", path
    ], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)

def extract_mono_wav(src, out_wav, sr=16000, ss=None, dur=None, pan=None):
    cmd = ["ffmpeg", "-y"]
    if ss is not None: cmd += ["-ss", f"{ss:.3f}"]
    if dur is not None: cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", src, "-vn"]
    if pan: cmd += ["-af", pan]
    cmd += ["-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", out_wav]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def read_wav_f32(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return x, sr

def find_lag_seconds(master_wav, slave_wav, approx_offset=0.0, search_window=240.0, slave_start=10.0, seg_sec=90.0):
    """Returns lag such that master_t = slave_t + lag."""
    xm, sr = read_wav_f32(master_wav)
    xs, _ = read_wav_f32(slave_wav)
    # Use 90s slice from slave (offset 10s in to skip slate/noise)
    s0 = min(int(slave_start * sr), max(0, len(xs) - int(30 * sr)))
    seg_len = min(int(seg_sec * sr), len(xs) - s0)
    s_seg = xs[s0:s0 + seg_len]
    s_seg = s_seg - np.mean(s_seg)

    m_center = int(max(0, (approx_offset + s0 / sr) * sr))
    m0 = max(0, m_center - int(search_window * sr))
    m1 = min(len(xm), m_center + seg_len + int(search_window * sr))
    m_seg = xm[m0:m1]
    m_seg = m_seg - np.mean(m_seg)

    nfft = 1 << int(np.ceil(np.log2(len(m_seg) + len(s_seg))))
    cc = np.fft.irfft(np.fft.rfft(m_seg, n=nfft) * np.conj(np.fft.rfft(s_seg, n=nfft)), n=nfft)
    valid = cc[:len(m_seg) - len(s_seg) + 1]
    best_i = int(np.argmax(valid))
    conf = float(valid[best_i] / (np.std(m_seg) * np.std(s_seg) * len(s_seg) + 1e-9))
    master_match_t = (m0 + best_i) / sr
    slave_match_t = s0 / sr
    lag = master_match_t - slave_match_t
    return round(lag, 5), round(conf, 4)

def fmt_srt_time(ms):
    h = ms // 3600000; ms %= 3600000
    m = ms // 60000; ms %= 60000
    s = ms // 1000; ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def fmt_txt_time(ms):
    m = ms // 60000; s = (ms % 60000) // 1000
    return f"{m:02d}:{s:02d}"

def run_whisper_gpu(wav_16k, out_jsonl):
    m_esc = WHISPER_MODEL.replace("\\", "/").replace(":", "\\:")
    j_esc = out_jsonl.replace("\\", "/").replace(":", "\\:")
    af = f"whisper=model='{m_esc}':language=vi:use_gpu=true:destination='{j_esc}':format=json:queue=20"
    subprocess.run([
        "ffmpeg", "-y", "-i", wav_16k, "-af", af, "-f", "null", "-"
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="Path to episode_config.json")
    args = ap.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    ep_dir = cfg["episode_dir"]
    ep_num = cfg["episode_number"]
    tmp = os.path.join(ep_dir, "_render_tmp")
    os.makedirs(tmp, exist_ok=True)

    master_cam = os.path.join(ep_dir, cfg["master_audio_camera"])
    print(f"=== 1. Probing master camera: {cfg['master_audio_camera']} ===")
    m_info = probe_video(master_cam)
    m_dur = float(m_info["format"]["duration"])
    print(f"  Duration: {m_dur:.2f}s ({m_dur/60:.2f} min)")

    master_16k = os.path.join(tmp, "master_16k.wav")
    extract_mono_wav(master_cam, master_16k, sr=16000)

    sync_results = {}
    for cam_entry in cfg.get("secondary_cameras", []):
        fn = cam_entry["file"]
        cpath = os.path.join(ep_dir, fn)
        cinfo = probe_video(cpath)
        cdur = float(cinfo["format"]["duration"])
        swav = os.path.join(tmp, f"{os.path.splitext(fn)[0]}_16k.wav")
        pan = cam_entry.get("audio_pan")  # e.g., "pan=mono|c0=c0" if Left channel only
        extract_mono_wav(cpath, swav, sr=16000, pan=pan)
        approx = cam_entry.get("approx_offset_sec", 0.0)
        win = cam_entry.get("search_window_sec", 240.0)
        lag, conf = find_lag_seconds(master_16k, swav, approx_offset=approx, search_window=win)
        # Tap 2: kiem tra lai o GIUA file (phat hien troi / sai lag)
        lag2, conf2 = find_lag_seconds(master_16k, swav, approx_offset=lag, search_window=20.0,
                                       slave_start=cdur * 0.5, seg_sec=60.0)
        if abs(lag2 - lag) > 0.04:
            print(f"  [CANH BAO] {fn}: lag giua file {lag2:.3f}s khac lag dau file {lag:.3f}s -> kiem tra troi/sai dong bo!")
        sync_results[fn] = {"lag_sec": lag, "confidence": conf, "duration": round(cdur, 3),
                            "mid_check_lag": lag2, "mid_check_conf": conf2,
                            "covers_master": [round(lag, 2), round(lag + cdur, 2)]}
        print(f"  [SYNC] {fn}: master_t = slave_t + {lag:.5f}s (conf={conf:.4f}, dur={cdur:.1f}s) "
              f"-> phu master {lag/60:.2f}m .. {(lag+cdur)/60:.2f}m")

    sync_path = os.path.join(tmp, "sync_report.json")
    with open(sync_path, "w", encoding="utf-8") as f:
        json.dump({"master": cfg["master_audio_camera"], "master_duration": m_dur, "cameras": sync_results}, f, indent=2)
    print(f"  Saved sync report -> {sync_path}")

    print("\n=== 2. Running GPU Whisper Vietnamese transcription ===")
    jsonl_path = os.path.join(tmp, f"whisper_ep{ep_num}.jsonl")
    run_whisper_gpu(master_16k, jsonl_path)

    segs = []
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line: continue
            try:
                obj = json.loads(line)
            except Exception:   # Tap 2: Whisper ghi dau " trong text khong escape -> parse tay
                m = re.match(r'\{"start":(\d+),"end":(\d+),"text":"(.*)","language".*', line)
                if not m: continue
                obj = {"start": int(m[1]), "end": int(m[2]), "text": m[3].replace('\\"', '"')}
            txt = obj.get("text", "").strip()
            if txt and not re.search(r"subscribe|Ghiền Mì Gõ|đăng ký kênh|ủng hộ kênh", txt, re.I):
                segs.append((int(obj["start"]), int(obj["end"]), txt))

    # Tap 2: .srt de trong thu muc rieng (trinh phat tu bat .srt cung ten nam canh video -> "phu de chay suot video")
    sub_dir = os.path.join(ep_dir, "Phu de rieng"); os.makedirs(sub_dir, exist_ok=True)
    srt_path = os.path.join(sub_dir, f"BookStory_Tap{ep_num}_Subtitles_goc.srt")
    txt_path = os.path.join(ep_dir, f"BookStory_Tap{ep_num}_Transcript.txt")
    if os.path.exists(txt_path):   # Tap 2: KHONG ghi de transcript da bien tap tay
        txt_path = os.path.join(tmp, f"whisper_raw_ep{ep_num}.txt")
        print(f"  [GIU] Transcript da co -> ban Whisper tho ghi vao {txt_path}")
    with open(srt_path, "w", encoding="utf-8") as fs, open(txt_path, "w", encoding="utf-8") as ft:
        ft.write(f"BOOKSTORY - TẬP {ep_num} - TRANSCRIPT\n" + "=" * 60 + "\n\n")
        for idx, (a, b, t) in enumerate(segs, 1):
            fs.write(f"{idx}\n{fmt_srt_time(a)} --> {fmt_srt_time(b)}\n{t}\n\n")
            ft.write(f"[{fmt_txt_time(a)}] {t}\n")
    print(f"  [OK] Exported {len(segs)} segments -> {srt_path} & {txt_path}")

if __name__ == "__main__":
    main()
