# (LEGACY) Quy trinh 1 video dai - Tap 2 / 12-2026. Van dung cho cac buoc chung 01-05 va QA; quy trinh chinh hien tai xem SKILL.md (v3, chia 3 video).

# BookStory Two-Camera Podcast Editor

This skill encodes the complete, verified production workflow for **BookStory** episodes: multi-camera audio sync, Vietnamese Whisper transcription, smooth AI noise reduction (`DeepFilterNet3 -a 16`), Sony 4K HLG-to-Rec.709 color grading (healthy rosy female skin + balanced male skin), posture-compensated framing, rapid-fire kinetic Intro, zero-jump-cut editorial tightening, 100% visual reaction auditing, voice-locked animated highlights, ducked/blooming Outro music, and automated final QA.

**Since 12/2026:** no angle held longer than 15–20 s · slow 5–10 % push-in on shots ≥ 10 s · J/L-cuts on speaker changes · wide/split when the two talk fast, split when both talk at once (all automatic in 07 + 06) · a low-quality preview with a minute-by-minute error list before every final render · one shared brand source for Claude and Antigravity · loudness −16 LUFS.

## References & Bundled Assets
- **Brand & Editorial Rules (READ BEFORE EDITING):** [editorial_standards.md](./references/editorial_standards.md)
- **Technical Presets, Color Grades, Audio Chain & Traps:** [presets_and_specs.md](./references/presets_and_specs.md)
- **Brand sync between Claude and Antigravity (READ BEFORE TOUCHING ANY GRAPHIC):** [brand_sync.md](./references/brand_sync.md) — `resources/brand_spec.json` + `scripts/bookstory_brand.py` are the only source of the logo badge, Lower Thirds, Title Card and highlight styles.
- **Config Template:** [episode_config_template.json](./examples/episode_config_template.json)
- **Edit Plan Template (input of the automatic EDL builder, Tập 2):** [edit_plan_template.json](./examples/edit_plan_template.json)
- **Tools added after Tập 2:**
  - [scripts/01b_build_talk_map.py](./scripts/01b_build_talk_map.py) — who is speaking, frame by frame, from each camera's own mic
  - [scripts/07_build_edl.py](./scripts/07_build_edl.py) — automatic `edl_clean.json` (camera follows speaker, true-sync reactions, speaker-matched 2-shot inserts, shake avoidance, opening/gift rules) + `edl_report.txt`
  - [scripts/07b_build_broll_clips.py](./scripts/07b_build_broll_clips.py) — cuts the 2-shot inserts + review sheet + split/wide framing test
  - [scripts/04b_render_highlights_intro_style.py](./scripts/04b_render_highlights_intro_style.py) — highlights in the Intro style (typewriter + keystroke, crimson rise + click)
  - [scripts/10_scan_camera_shake.py](./scripts/10_scan_camera_shake.py) · [scripts/11_frames_sheet.py](./scripts/11_frames_sheet.py) · [scripts/12_qa_final.py](./scripts/12_qa_final.py)
- **Tools added 12/2026:**
  - [scripts/bookstory_brand.py](./scripts/bookstory_brand.py) + [resources/brand_spec.json](./resources/brand_spec.json) — shared brand renderer + manifest check (`--check`, `--print-spec`)
  - [scripts/13_preview_check.py](./scripts/13_preview_check.py) — minute-by-minute error list for a `06 --preview` render (cut sheets, freezes, picture/audio offset, loudness, silences, wrong speaker)
- **Intro (JSON-driven, recommended for new episodes / remakes — approved Tập 1):** [examples/intro_json_driven/](./examples/intro_json_driven/) — `prep_intro_audio.py` → `prep_and_slim_clips.py` → `compose_intro_sound.py` → `render_intro_video.py`, all reading `_render_tmp\intro\intro_cuts.json` made by [scripts/intro_find_cuts.py](./scripts/intro_find_cuts.py) and the episode config (guest camera, name, episode number). Only the beat/typography block in `render_intro_video.py` and the event lists in `compose_intro_sound.py` are episode-specific.
- **Intro Reference Implementation (approved Tập 2, hard-coded, run in this order):** [intro_audio_prep_reference.py](./examples/intro_audio_prep_reference.py) → [intro_prep_slim_reference.py](./examples/intro_prep_slim_reference.py) → [intro_sound_reference.py](./examples/intro_sound_reference.py) → [intro_video_reference.py](./examples/intro_video_reference.py)
- **Post-render QA & repair tools (learned on Tập 1):**
  - [scripts/qa_ghost/](./scripts/qa_ghost/) — "giọng ma" audit & repair: `audit.py` → `fix.py --plan` → `voice.py` → `fix.py --apply`
  - [scripts/08_swap_intro_into_full.py](./scripts/08_swap_intro_into_full.py) — put a new/redone Intro into a finished Full without re-rendering the body
  - [scripts/09_audio_loudness_gate.py](./scripts/09_audio_loudness_gate.py) — final LUFS/true-peak gate + audio-only fix (video copied)
- **Reusable Brand Assets (`./resources/`):**
  - `bookstory_logo.png` — Master BookStory transparent logo
  - `overlay_split_bookspine.png` — Minimalist Book Spine split-screen divider (1920x1080 RGBA)
  - `outro_music_bed_24s.wav` — Warm uplifting 24s Outro music bed (48kHz stereo PCM)

---

## Before Starting: Confirm Episode Inputs
Ask the user only for missing items before creating `episode_config.json` inside `<episode_dir>/_render_tmp/`:
1. **Episode number** (`Tập N`) and **raw footage folder** (e.g., `D:\Alpha Books\Footage\Books Story\Tập 2`).
2. **Guest polite full name & title(s)** (must include `Anh` / `Chị` / `Cô` / `Chú` / `GS.` / `TS.`) + Guest gender (`female` for fair rosy-porcelain skin grade, `male` for balanced natural grade).
3. Confirm Host details (default: `Anh Nguyễn Cảnh Bình` — *`CTHĐQT Alpha Books và Omega+`*).
4. Confirm any special notes (e.g., battery-swap camera splits, segments to drop). Ask specifically (Tập 2 brought all of these): moments a person drinks/fixes the mic (no reactions there) · where the real talk ends (after it = backstage, cut) · whether the crew recorded a wide 2-shot after the talk (third angle) · gift/handover segments · a host-camera file change mid-shoot.

> **Disk Space Rule:** ALWAYS store `_render_tmp` inside the large footage drive (`D:\...`), NEVER on `C:`. Always call `ffmpeg`/`ffprobe` from Python `subprocess` so Vietnamese paths (`Tập 2`) are never mangled.

---

## 8-Stage Production Workflow

### Stage 1 — Inspect, Sync Cameras & Transcribe
Create `<episode_dir>/_render_tmp/episode_config.json` from [episode_config_template.json](./examples/episode_config_template.json), then run:
```powershell
python "C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor\scripts\01_sync_and_transcribe.py" --config "<episode_dir>\_render_tmp\episode_config.json"
```
- Delivers `BookStory_Tap{N}_Transcript.txt` to `<episode_dir>` (**never overwrites an existing, hand-edited one** — raw Whisper then goes to `_render_tmp`), the subtitles to `<episode_dir>\Phu de rieng\` (never beside the video: players auto-load it), and exact sync lags + a mid-file re-check (`mid_check_lag`, warns on drift) in `_render_tmp\sync_report.json`.
- Then build the speaker map: `python ...\scripts\01b_build_talk_map.py --config <cfg>` → `talk_map.npz` + `talk_map_report.txt` (Host/Guest minutes; check they look plausible).
- Share the transcript with the user and propose **2–3 rapid-fire Intro hook options** (selecting only the Guest's strongest, punchiest quotes).

### Stage 2 — Smooth AI Voice Cleanup (Full Episode)
Default since Tập 2: **each person's own mic** (`--mode dual`), DeepFilterNet3 `-D` without `--pf` per mic (`-a 16`, the noisier mic gets more), level-matched voices, then EQ + `-16 LUFS`. First an A/B preview (1–2 min), then the full run (20–30 min):
```powershell
python "...\scripts\02_clean_audio_smooth.py" --config "<cfg>" --preview                      # dual + smooth EQ
python "...\scripts\02_clean_audio_smooth.py" --config "<cfg>" --preview --mode single        # old one-file chain, same clips
python "...\scripts\02_clean_audio_smooth.py" --config "<cfg>" --preview --eq clear           # clearer consonants
python "...\scripts\02_clean_audio_smooth.py" --config "<cfg>" [--mode …] [--eq …]           # full episode
```
- Outputs `_render_tmp\full_master_smooth_ai_48k.wav` and prints its length vs the source (must be ±0.05 s) and the lag vs the original at 6 points (must be ≈0 ms). **Never continue if either fails** (Tập 2 lost 10 s of sync to a stitching bug).
- The client picks the variant by ear from `_render_tmp\voice_ab\preview_*.mp3`.
- **Ear Check:** Listen to a 15s test clip via `read_file` to verify zero scratchiness (*"xước nhẹ"*), zero rumble, and clear consonants.

### Stage 3 — Framing, Posture Timeline & Color Verification
Never guess crops from a single frame! Run the full-timeline posture audit on EVERY camera file (including battery-swap part-2 files):
```powershell
python "C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor\scripts\05_audit_framing_and_rx.py" --config "<cfg>" --posture --cam C0001.MP4 --crop "crop=2464:1386:560:210"
python "C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor\scripts\05_audit_framing_and_rx.py" --config "<cfg>" --posture --cam C0002.MP4 --crop "crop=2544:1432:808:72"
```
- Visually inspect each `posture_*.jpg` with `read_file`:
  - Verify **zero cross-frame intrusion** (no hands, sleeves, or props from the other person).
  - Verify the face is centred on the **blue 50% line**, top of head ≈ 5–10 % (just under/at the green line — the client wants little headroom), eyes ≈ 33–36 % (yellow line), same size in every camera file.
  - If either person slouches/leans back later in the shoot OR a battery-swap camera tilts slightly, add time-segmented `crop_rules` and `split_crop_rules` in `episode_config.json` and visually verify 1:1 eye-line parity in Split-Screen!
- Visually verify the rosy female / natural male color grades on test frames before full rendering.
- **Camera shake:** `python ...\scripts\10_scan_camera_shake.py --config <cfg>` (guest camera by default, `--cam` for others; 15–30 min) → `shake_<cam>.json`, used by 07.

### Stage 4 — Generate Brand Graphics & Render Approved Rapid-Fire Intro
1. Generate Top-Right `BookStory | TẬP N` badge, polite Lower Thirds (`Anh`/`Chị`), and Title Card — **only** with 03 (it reads `brand_spec.json` through `bookstory_brand.py` and writes `gfx\brand_manifest.json`; 06 refuses graphics that do not match). Never redraw a badge or Lower Third with your own code, in Claude or in Antigravity:
   ```powershell
   python "C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor\scripts\03_build_brand_gfx.py" --config "<cfg>" --agent claude
   ```
2. **Preferred:** pick the quotes, write `quotes.json` (`[{"name","t0","t1"}]` in guest-camera seconds) and run `python intro_find_cuts.py --config <cfg> --quotes quotes.json` — it extends every quote end to the next pause (no clipped last syllable), snaps to 0.04 s and computes a dead-centre crop per cut (check `framing_check.jpg`). Copy `examples/intro_json_driven/*.py` into `<episode_dir>\_render_tmp\intro\`, adapt only the beats/text/SFX lists, and run the four scripts in order. To **remake an old intro in the new style while keeping its approved quotes** (Tập 1 case), use `--old-intro <old.mp4> --search search.json` instead: it splits the old intro into shots and re-locates each one in the camera by audio correlation (ncc ≈ 0.9). If the Full already exists, finish with `08_swap_intro_into_full.py`.
   **Alternative:** build the ~20–25s rapid-fire kinetic Intro by copying the four approved Tập 2 reference scripts into `<episode_dir>\_render_tmp\intro\` and adapting them (cut times, on-screen text, reveal times, SFX event lists). Run them in order:
   ```powershell
   cd "<episode_dir>\_render_tmp\intro"
   python prep_intro_audio.py        # per-quote DeepFilterNet -a 16 + warm EQ -> c*_warm.wav
   python prep_and_slim_clips.py     # per-cut dead-centre crops + gentle slimming -> c*_slim.mp4
   python compose_intro_sound.py     # voice + underscore + 3 text SFX -> intro_tap{N}_master.wav
   python render_intro_video.py      # typography + title card -> BookStory_Tap{N}_Intro_Demo.mp4 (~5–6 min)
   ```
   - Keep the guest centred (face on the 50% line) in every cut; verify with `slimming_before_after.jpg` and `qa_intro_tap{N}_grid.jpg`.
   - Intro quotes are the Guest's own words. If the transcript's speaker label looks doubtful, ask the user before swapping a quote — they know who said it.
3. **Intro SFX & Underline Rules (approved, mandatory):**
   - Use **only three** text SFX — no whooshes on cuts, no keyword pops, no riser, no logo boom:
     1. **Mechanical-keyboard keystroke** for every character of every typewriter line (one per frame where new characters appear; space bar slightly deeper).
     2. **Mouse click** (press + softer release ~70 ms later) on every big-text or crimson-text reveal, including `TẬP N` on the Title Card.
     3. **Swoosh** only on the final crimson underline (climax line).
   - **Only the final crimson climax line has an underline.** Other crimson keywords never get underlines. The vertical crimson accent bars and the short red divider on the Title Card are not underlines and stay.
   - Overall text-SFX level is one constant, `TEXT_SFX_GAIN` (1.0 subtle · 1.5 default · 2.0 bold).
   - If only the sound changes, re-run `compose_intro_sound.py` and remux the new WAV onto the existing Intro (`-c:v copy`) instead of re-rendering the video.
4. **Mandatory Intro Audio Check:** Listen to the rendered Intro via `read_file` and verify **no final syllable is clipped** on any rapid cut (leave a clean `0.15s–0.25s` breath tail after key ending words). Present `BookStory_Tap{N}_Intro_Demo.mp4` to the user for quick approval if desired.

> **Running long renders on the user's PC:** when the user runs a script in PowerShell, tell them not to click inside the window while it runs (Windows pauses it in select mode; `Esc` resumes) and never to close the window mid-render (it leaves a broken MP4 with no `moov` atom). To stop a run, use `Ctrl + C`. A finished run returns to the `PS ...>` prompt, and the same window can be reused for the next command.

### Stage 5 — Automatic EDL, Reaction Audit & Third Angle (rewritten after Tập 2)
1. Copy [edit_plan_template.json](./examples/edit_plan_template.json) to `_render_tmp\edit_plan.json` and fill: body start/end, `cuts`, `force_cam`, `guest_no_rx`, `splits`, `lower_thirds`, `broll.windows` (clean ranges of the post-show 2-shot, found with `11_frames_sheet.py`), `shake`. Timestamps on the 0.04 s grid, master seconds.
2. `python ...\scripts\07_build_edl.py --config <cfg>` → `edl_clean.json` + `edl_report.txt`. Read the report: "giọng ma" must be 0, shortest shot ≥ 1 s, opening Host-only until the Guest speaks, **"Giu 1 goc lau nhat" ≤ 20 s** (any shot still over the cap is listed with its minute), J/L-cut counts, automatic split/wide moments, number of push-in shots. The rhythm rules (`edit_plan.cut_rules`, defaults in the template) are in [editorial_standards.md §3b](./references/editorial_standards.md): ≤ 15–20 s per angle (true reaction → split/wide → punch-in), 5–10 % push-in on shots ≥ 10 s, J/L-cuts, fast exchange → wide camera recorded at the same time (`cfg.wide`) or split, both talking → split.
3. Reaction audit: `05_audit_framing_and_rx.py --reactions --edl edl_clean.json`, inspect every `rx_sheet_*.jpg`, put the failing ids in `edit_plan.rx.reject_ids`, rerun 07 (other ids/positions stay the same). Rejected reactions return to the speaker — **no bank clips** (Tập 2: they produced 14 ghost-voice shots).
4. Third angle: `python ...\scripts\07b_build_broll_clips.py --config <cfg>`, inspect `rx_audit\broll_sheet.jpg` (silent person must not laugh/open mouth, no drinking/papers/crew, same framing) and `split_wide_test.jpg` (eye-line parity, faces centred). Put bad pieces in `edit_plan.broll.reject`, rerun 07 + 07b.
5. Old manual flow (Tập 1): hand-written `edl.json` + Clean Reaction Bank — only if 07 cannot be used; then obey the listener-must-be-silent rule and run `qa_ghost`.

### Stage 6 — Voice-Locked Animated Kinetic Highlights (10–15 Quotes)
1. Draft `highlights.json` with 10–15 dramatic/climax quotes from the transcript.
2. **Mandatory Word-Level Timing Scan:** Run Whisper (`max_len=14`) on every highlight window:
   ```powershell
   python "C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor\scripts\04_build_kinetic_highlights.py" --config "<cfg>" --highlights "<highlights.json>" --scan-timing
   ```
3. Lock each highlight's `[start, end]` and **every individual line's `t_in`** to the exact second the speaker utters that clause, holding cleanly `1.0s – 1.5s` after the final word (never early, never vanishing mid-sentence). Ensure every highlight lies inside an uninterrupted speech piece.
4. Write the locked times into `highlights.json` (`start`, `end` = last word + 1.0–1.5 s, each line `[text, style, t_in]`, `side`: Guest → `right`, Host → `left`) and render in the **Intro style** (default since Tập 2):
   ```powershell
   python "...\scripts\04b_render_highlights_intro_style.py" --config "<cfg>" --highlights "<highlights.json>"
   ```
   Check `anim_highlights\highlights_preview.jpg`. Then (re)run `07_build_edl.py` — it places the overlays and keeps the camera on the speaker. Scan timing only on the corrected audio of the new 02 (old 02 audio was shifted 2 s per 10 min). The legacy `04 --patch-edl` render (bar wipe + pop) remains available.

### Stage 6b — Low-Quality Preview & Minute-by-Minute Check (mandatory before Stage 7)
1. 10-minute test at low quality (a few minutes; minutes are positions in the Full, Intro included):
   ```powershell
   python "...\scripts\06_render_episode_master.py" --config "<cfg>" --edl "<edl_clean.json>" --preview --from-min 10 --minutes 10 --height 540
   python "...\scripts\13_preview_check.py" --config "<cfg>" --preview "<episode_dir>\_render_tmp\preview\BookStory_Tap{N}_Preview_10-20_540p.mp4"
   ```
2. Read `preview\check_10-20\preview_check.txt` and look at every `cut_sheet_XX.jpg` yourself (Read). Give the client only the list "CAC PHUT CAN XEM" with what to look for at each minute. Fix in `edit_plan.json` / `highlights.json` → rerun 07 → new preview of the same window.
3. Then the whole episode at 540p (`--minutes 0`) + 13 again. Only when that list is clean (or every item accepted by the client) go to Stage 7.
4. Say clearly that the check uses sampled frames + audio measurements: wording, facial expression and content still need a human skim.

### Stage 7 — Render Final 1080p `bt709` Episode Master
```powershell
python "C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor\scripts\06_render_episode_master.py" --config "<cfg>" --edl "<edl_clean.json>"
```
- Stops first if the brand graphics do not match `brand_spec.json` (`[DUNG] Do hoa thuong hieu khong dong bo` → rerun 03).
- Push-in shots use a sub-pixel `perspective` zoom (CPU, ≈ 10–20 % longer render than before); without NVENC it falls back to `libx264 -crf 18`.
- Encodes all batches on GPU (`h264_nvenc` + strict `bt709` bitstream VUI), each batch forced to its exact EDL frame count, concatenates losslessly, stitches sample-perfect 48kHz audio (Intro + smooth body + per-highlight keystroke/click SFX + ducked/blooming 24s Outro music bed over closing wishes & 3.52s Closing BookStory Logo Card), and writes `BookStory_Tap{N}_Full.mp4`.
- **Partial re-render:** 06 skips chunks that already exist in `vchunks_final`. To change a few shots, compute which chunks contain them (`build_batches` in 06), delete only those `ch_XXX_*.mp4`, rerun 06 (≈10 min instead of 50). **Audio-only change** (new 02 output): rerun 06 with all chunks present — only the audio is rebuilt and remuxed. A full re-render: rename `vchunks_final` first.

### Stage 8 — Mandatory Visual/Audio QA & Cleanup
0. `python ...\scripts\12_qa_final.py --config <cfg>` — frame count of every chunk (pads + remuxes if one is short), ffprobe gate, 10-panel `qa_final\qa_grid.jpg` with time points computed from the EDL (both lower thirds, one Host + one Guest highlight, a 2-shot insert, late Host, last split, wide closing shot, logo card) and 3 audio clips. Give the client 3 lip-sync spot checks (≈15', 30', 50').
1. Confirm `ffprobe` output from Stage 7: `1920x1080`, `25fps`, `bt709/bt709/bt709`, `|video_dur - audio_dur| <= 0.08s`.
2. Extract and inspect via `read_file`:
   - A 6-panel visual QA grid (Intro, Early Host + LT, Guest + LT, Mid-Episode Animated Highlight, Late Host minute 55+, Closing Split-Screen with eye-line guide).
   - 3 audio QA snippets from the final MP4: Intro cut endings + Opening transition, mid-episode smooth voice + highlight SFX, and final 26s Outro goodbye + blooming Outro music -> Closing Logo Card.
3. **Loudness gate:** `python 09_audio_loudness_gate.py --full <Full.mp4>` — must read **−16 ±0.7 LUFS** and ≤ −2.0 dBTP (target since 12/2026; Tập 1 shipped at −18.7 LUFS). If not, rerun with `--fix` (two-pass linear loudnorm, video copied).
4. **Ghost-voice audit (mandatory):** in `scripts/qa_ghost/` run, with the same `--config` (and `--full <master>`):
   1. `python audit.py` — which camera is on screen per frame, Full→camera time map (tries guest AND host mics), host-camera offsets. Must report ≥ 80 % of windows matched.
   2. `python fix.py --plan` — every shot ≤ 5 s is compared with the camera at that exact second (motion matching), crop + grade calibrated on nearby main shots, picture drift fitted (`lag_model`). Check `ghost_plan.txt` (ref lags ≈ 0 after drift model, colour MAE ≲ 10) and `plan_sheet_*.jpg` (BEFORE/AFTER).
   3. `python voice.py` — learns the two voices from this episode (stops if hold-out accuracy < 85 %) and marks a bank cutaway as ghost when the shown person's own voice is heard ≥ 0.2 s, including "vâng/ừ" overlapping the speaker. Decisions: `THAY_X` (true sync footage of that person), `THAY_Y` (cutaway covers a splice → true footage of the other person), `GIU` (keep). **Read `voice_decisions.txt` and give the user the timestamps to listen to before applying.**
   4. `python fix.py --apply` — re-renders only the affected GOPs (frame-exact segment-muxer split), audio copied untouched → `<Full>_fixed.mp4`; asserts identical frame count and |v−a| ≤ 0.08 s.
5. Only after ALL of the above pass and the user approves, delete `<episode_dir>/_render_tmp` to reclaim disk space (the QA tools need `_render_tmp\ghostfix` and the intro folder until then), and deliver clickable `file:///` links to `BookStory_Tap{N}_Full.mp4`, `BookStory_Tap{N}_Intro_Demo.mp4`, `.txt`, and `.srt`.

---

## Working From a Cloud Session on the User's PC (lessons from Tập 1)
- The footage (50 GB/camera) and GPU tools live on the user's Windows PC; a cloud session can only read small files and write scripts there. Write each step as a standalone Python script into `<episode_dir>\_render_tmp\...`, test it first on small synthetic footage in the cloud sandbox, then ask the user to run it in PowerShell and report back. Chain commands that are safe to run unattended; put a hard stop (`[DUNG] ...`) in any step whose output must be reviewed before an irreversible render.
- Give realistic time estimates per command and never ask for an `--apply` before you have inspected the plan/decision files yourself.
- Keep naming consistent (`BookStory_Tap{N}_...`, no diacritics in file names — Tập 1 had both `Tập1_Full` and `Tap1_Full`).
- Another agent (e.g. Antigravity) may still be running renders in the same folder: list the folder and watch file times before touching shared files.
- **Same skill, same graphics as Antigravity:** run the scripts from the shared PC folder `C:\Users\Alpha\.gemini\config\skills\bookstory-podcast-editor`; after updating this skill in Claude, copy the updated folder there as well. Check both sides print the same `python bookstory_brand.py --print-spec`. Details: [brand_sync.md](./references/brand_sync.md).

## Client Requests — 12/2026 (each item is now a rule above)
1. Do not hold one angle longer than 15–20 s → 07 `cut_rules.max_hold` (reaction → split/wide → punch-in).
2. Slow 5–10 % zoom-in on talking stretches ≥ 10 s so the frame does not feel static → 07 tags, 06 `perspective` zoom.
3. J/L-cuts when the angle changes → 07 `cut_rules.jl`.
4. Wide shot when the two talk back and forth fast; split screen when both talk at once → 07 `rapid` / `overlap_split`.
5. 10-minute low-quality test with an error list by minute before the full render → `06 --preview` + `13_preview_check.py`.
6. Logo badge and Lower Third came out different in Claude and in Antigravity → one `brand_spec.json` + `bookstory_brand.py` + manifest check.
7. Loudness −16 LUFS (was −15.5).

## Client Feedback Log — Tập 2 (each item is now a rule above)
1. Subtitles "running through the video" → only a `.srt` auto-loaded by the player: keep `.srt` in `Phu de rieng\`.
2. Voice drifted from minute 10 → old 02 stitching bug (+2 s / 10 min). New 02 self-checks length and lag.
3. Host looked small/low, then "not centred, not too tight, little headroom" → centred faces, head top 5–10 %, per-file crops.
4. Gift segment: cut the re-framing/focus pull and the crew carrying the gift; keep only the stable wide shot.
5. Tripod shake on the guest camera → `10_scan_camera_shake` + automatic replacement.
6. "Giọng ma" (person on screen silent while their own voice plays) and 2-shot inserts showing the wrong person talking → no out-of-time bank clips; speaker-matched, picture-only 2-shot inserts.
7. Guest shown listening before she was introduced → Host-only opening.
8. Highlights should look like the Intro → `04b` Intro-style highlights, Host left / Guest right.
9. Host sounded noisier → each person's own mic, per-mic denoise strength, level-matched (`02 --mode dual`).
10. Picture 0.52 s short of the sound → frame-exact batches in 06 + `12_qa_final` chunk count.
