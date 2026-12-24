# BookStory Technical Presets & Environment Specs

## 1. Installed Local Tools & Fonts (Windows Machine)
- **FFmpeg:** FFmpeg 9.1+ with `h264_nvenc` (NVIDIA RTX 3060 GPU), `ffv1`, `h264_metadata` bitstream filter, and built-in GPU `whisper` filter.
- **DeepFilterNet3 CLI:** `C:\Users\Alpha\.gemini\antigravity\scratch\tools\deep-filter.exe` (standalone Rust binary — avoids Windows App Control DLL blocks on Python wheels).
- **Whisper Model (Vietnamese):** `C:\Users\Alpha\.gemini\antigravity\scratch\tools\ggml-large-v3-turbo-q5_0.bin`.
- **Brand Fonts (`Be Vietnam Pro`, all 18 weights):** Installed in `C:\Windows\Fonts\BeVietnamPro-*.ttf` (backup: `C:\Users\Alpha\Downloads\Font Download\Be Vietnam Pro`).
- **Brand Colors / fonts / sizes:** only in `resources/brand_spec.json` (read through `scripts/bookstory_brand.py`). Current values: `brand_red` `#CD0A08` (LT bar, Title Card bar, highlight bar) · `crimson_text` `#E81812` (big red text) · `logo_red` `#D60C0A` · `white` `#F9FAFC` · `soft` `#DAE0E8` (LT role) · `soft_highlight` `#E0E4EB`. Do not copy these numbers into new scripts — import the module.
- **Fonts lookup:** `%BOOKSTORY_FONTS%` → `C:\Windows\Fonts` → `%LOCALAPPDATA%\Microsoft\Windows\Fonts` → `<skill>\resources\fonts`. A missing Be Vietnam Pro weight stops the run (no fallback font).

## 2. Smooth Non-Scratchy Podcast Voice Chain
> **Tập 2 default = two mics:** each person's voice from their OWN camera (Guest ← guest camera, Host ← host camera), each denoised separately with DeepFilterNet3 (no `--pf`), the noisier mic gets a higher `-a` (= `16 + noise difference`, max 28) so both backgrounds match, the two voices are level-matched and switched with 80 ms ramps by the talk map. Implemented in `02_clean_audio_smooth.py --mode dual` (default); `--mode single` keeps the one-file chain below. Client complaint that triggered it: "lúc anh Bình nói có vẻ ồn hơn".
> **Always A/B before a full run:** `02_clean_audio_smooth.py --preview [--mode …] [--eq smooth|clear]` writes 3×20 s clips (guest, host, exchange — same clips for every variant). `--eq clear` (+presence, de-esser, lowpass 14 kHz) answers "giọng đục / mất chữ"; keep `smooth` unless the client prefers `clear` by ear.
Never use `deep-filter.exe -a 100 --pf` (aggressive post-filter introduces subtle digital grain / *"xước nhẹ"* on lavaliers). Always use the verified **smooth `-a 16` chain**:

1. **Pre-filter (48kHz mono PCM, chunked in 10-minute slices with 2s overlap for RAM/speed):**
   ```
   volume=-3.5dB,highpass=f=75:poles=2
   ```
2. **DeepFilterNet3 smooth denoise (NO `--pf`):**
   ```
   deep-filter.exe -D -a 16 -o <out_dir> <chunk_in.wav>
   ```
3. **Final warmth + clarity + de-harsh EQ & loudness (48kHz stereo PCM):**
   ```
   equalizer=f=170:t=q:w=1.0:g=1.6,
   equalizer=f=1800:t=q:w=1.1:g=1.4,
   equalizer=f=3600:t=q:w=1.3:g=-2.6,
   equalizer=f=6200:t=q:w=1.5:g=-3.0,
   lowpass=f=11500:poles=1,
   acompressor=threshold=-22dB:ratio=2.0:attack=15:release=120:makeup=1.4,
   loudnorm=I=-16:TP=-2.0:LRA=11
   ```

## 3. Sony 4K HLG (`arib-std-b67`) -> Rec.709 (`bt709`) Color Grades
These curves transform Sony HLG footage into a refined, soft, natural broadcast look without harsh highlights or sickly pale skin:

- **Female Guest (Fair, Healthy Rosy-Porcelain — NEVER pale/blue-cast):**
  ```
  curves=m='0/0 0.12/0.048 0.35/0.368 0.65/0.695 0.88/0.920 1/1',
  eq=saturation=1.07:contrast=1.00:brightness=0.012:gamma=1.025,
  colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.015:gm=-0.006:bm=-0.003:rh=0.008:gh=-0.003:bh=0.002
  ```
- **Male Host / Male Guest (Calm, Natural, Balanced 1:1 with Female Guest):**
  ```
  curves=m='0/0 0.12/0.048 0.36/0.355 0.68/0.70 0.90/0.925 1/1',
  eq=saturation=1.05:contrast=1.01:brightness=0.005:gamma=1.01,
  colorbalance=rs=0.004:gs=-0.002:bs=-0.002:rm=0.008:gm=-0.003:bm=-0.002:rh=0.004:bh=0.002
  ```
> Always verify skin tones visually on a test frame when studio lighting or camera picture profile changes (e.g., S-Log3 vs HLG vs Rec.709).

## 4. Mandatory NVENC Output & Bitstream Flags (1080p 25fps `bt709`)
Every video chunk (Intro, Episode Batches, Closing Card) MUST use identical encoding and bitstream VUI flags so lossless `-c copy` concatenation has zero glitches and Sony HLG metadata never leaks into the output file:

```python
VENC_FLAGS = [
    "-c:v", "h264_nvenc", "-preset", "p5", "-rc:v", "vbr", "-cq", "20",
    "-maxrate", "12M", "-bufsize", "24M", "-g", "50", "-bf", "2",
    "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
    "-r", "25", "-video_track_timescale", "12800",
    "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    "-an"
]
```

> **No NVENC (cloud sandbox, another PC):** 06 detects it and uses `libx264 -preset medium -crf 18` with the same VUI flags (several times slower).
> **Preview encode (`06 --preview`):** 960×540 or 1280×720, `h264_nvenc -preset p1 -cq 30` (or `libx264 -preset veryfast -crf 28`), separate chunk folder `vchunks_preview_<h>_<m0>-<m1>`, output `_render_tmp\preview\BookStory_TapN_Preview_<m0>-<m1>_<h>p.mp4` + `preview_map_*.json`.

## 4b. Slow Push-In (zoom) Filter
Per shot with `shot[5] = {"z": [z0, z1], "py": 0.30}` from 07 (z1 = 1.05 at 10 s → 1.10 at ≥ 20 s; punch-in starts at 1.12):
```
<crop>,scale=1920:1080:flags=lanczos,
perspective=x0='(W-W/Z)*0.5':y0='(H-H/Z)*0.30':x1=…:y1=…:x2=…:y2=…:x3=…:y3=…:interpolation=cubic:sense=source:eval=frame
   with Z = (z0+(z1-z0)*in/(frames-1))
```
Measured (12/2026): zoompan stepped back and forth by ±1 px even with 2× supersampling; perspective moves monotonically (sub-pixel). Cost ≈ 1.5× real time per core pair at 1080p cubic; the preview uses `interpolation=linear`.

## 5. Audio Sync & Assembly Architecture (0.000ms Drift)
- Always assemble the entire episode audio in **one single Python/NumPy pass** at `48000 Hz` stereo (`1920 samples per 25fps frame` exactly).
- Never concatenate `.m4a`/AAC chunks (AAC priming frames cause cumulative audio drift!).
- Apply `18ms` cosine fade-in/fade-out at every internal edit splice so cuts are 100% click-free.
- Only apply transparent soft-limiting above `0.90` (`-0.9 dBFS`); leave signal untouched below `0.90`.

## 6. Known Windows / FFmpeg / Disk Pitfalls
0. **(Tập 2) Old 02 inserted 2 s of audio at every 10-minute chunk boundary** (it blended the previous tail with the 2 s pre-roll of the next chunk) → the voice drifted 2 s later per 10 min (≈10 s by the end) and every Whisper scan on that file inherited the offset. Fixed in the new 02 (overlap-add at true positions); it prints the length vs the source (must be ±0.05 s) and the lag vs `master_16k.wav` at 6 points (must be ≈0 ms).
0b. **(Tập 2) 06 lost one frame in ~half of the batches** (`concat` of trims) → 13 frames (0.52 s) short; this is the cause of the Tập 1 "picture drift". 06 now forces `trim=end_frame=<EDL frames>` per batch; `12_qa_final.py` counts frames per chunk.
0c. **(Tập 2) Whisper (`queue=20`) writes unescaped `"` inside text** → `json.loads` fails and the SRT is silently missing; and it hallucinates *"Hãy subscribe cho kênh Ghiền Mì Gõ…"* over real speech (30 s at the start, again at 14:14 and 36:10). 01/04 now parse tolerantly and drop those lines; a highlight that falls in such a hallucination cannot be word-locked — drop it or rescan a narrower window.
0d. **(Tập 2) Never overwrite an existing `BookStory_Tap{N}_Transcript.txt`** — it is usually hand-edited with speaker names (01 now writes the raw Whisper text to `_render_tmp` instead).
1. **Disk Space:** Keep `_render_tmp` on the large footage drive (`D:\...`), **NEVER on `C:`**. Delete `_render_tmp` after final QA passes.
2. **Unicode Vietnamese Paths in PowerShell:** Always invoke `ffmpeg`/`ffprobe` from Python `subprocess.run([...])` rather than raw PowerShell command strings to prevent Vietnamese diacritic mangling (`Tập 1`, `Tập 2`).
3. **FFmpeg 9.1 Removed `-filter_complex_script`:** Pass `-filter_complex` directly as a Python argument string.
4. **SAR Mismatch on Concat:** Always append `setsar=1` after every `scale`, `hstack`, and `overlay`.
5. **Frame-Exact Patching of a Finished Master:** do NOT cut with `-ss <idr> -i master -t <dur> -c:v copy` — with B-frames this returns 2 extra frames (verified on Tập 1). Split with the **segment muxer** at keyframe frame numbers instead: `ffmpeg -i master.mp4 -map 0:v -c copy -f segment -segment_frames K1,K2,... -reset_timestamps 1 seg_%04d.mp4`, re-encode only the segments you change (same `VENC_FLAGS`), verify every segment's frame count, `concat -c copy`, then mux the master's untouched audio (`-map 1:a -c copy`). Implemented in `scripts/qa_ghost/fix.py` and `scripts/08_swap_intro_into_full.py`.
6. **RGB pipes into the encoder:** when piping `rgb24` frames from Python into ffmpeg, convert with `-vf scale=out_color_matrix=bt709:out_range=tv,format=yuv420p` — the default conversion uses BT.601 and shifts skin tones.
7. **Silence gates on talk shows:** a talk show is ~90 % speech, so "skip windows below the 30th percentile" skips almost everything (Tập 1 audio mapping matched 5/9 800 windows). Gate only true silence: `min(p5 + 4 dB, median − 12 dB)`.
8. **Camera audio (Tập 1 vs Tập 2):** the two channels INSIDE one camera are identical, but each camera's mic favours its own person (Tập 2: host camera hears Host −14 dB vs Guest −22 dB; guest camera hears both at nearly equal level). The level difference guest-cam − host-cam is a reliable speaker map (98 % agreement with the hand-labelled transcript) → `01b_build_talk_map.py`. Original Tập 1 note: **Camera audio is a single mono lav mix:** on Tập 1 the two channels of `C0001` were identical (corr 0.9999) — speakers can NOT be separated by channel, and male/female pitch alone mislabels a lot. Use the per-episode voice classifier in `scripts/qa_ghost/voice.py` (log-mel + LDA trained on long single-speaker shots, hold-out accuracy ≥ 85 %; Tập 1: 94.8 %).
9. **Picture drift:** on Tập 1 the rendered picture drifted 0 → 4 frames (0.16 s) against the camera audio over 65 minutes. Any frame patched in later must follow the same drift (fitted automatically by `qa_ghost/fix.py --plan` as `lag_model`) or cuts between patched and original shots will jump. Check new episodes with `fix.py --plan` (ref lags) and fix the cause in `06_render_episode_master.py` if the drift appears again.
10. **Do not delete `_render_tmp` early:** the user deleted it after the first QA and the audio-mapping file had to be restored from a copy. Only clean up after the user has approved the final master and audio.

## 7. Final Loudness Gate (Tập 1 shipped at −18.7 LUFS)
Always run `scripts/09_audio_loudness_gate.py --full <master>` before delivery: target **−16 LUFS integrated (12/2026; was −15.5), ≤ −2.0 dBTP**. 02, the intro scripts and 09 all use −16. If it fails, `--fix` re-encodes only the audio with two-pass *linear* loudnorm (no pumping) and copies the video.
Measured on Tập 1 (for reference): residual room noise ≈ 32 dB below speech after the `-a 16` chain; the de-harsh EQ (−2.6 dB @ 3.6 kHz, −3 dB @ 6.2 kHz) leaves 2.8–5.6 kHz about 2–3 dB below the raw lav — if voices sound dull, try `equalizer=f=3300:t=q:w=1.0:g=2.2` + `deesser` after denoise and compare by ear (A/B at the same loudness) before changing the default chain.
